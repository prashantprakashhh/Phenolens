"""
PhenoLens API Server (FastAPI).

Exposes REST endpoints for:
- OME-Zarr slide registry & multiscale metadata
- Interactive multi-channel microscopy compositing + mask overlays (PNG)
- Instance segmentation benchmarking & synthetic drift stress-testing
- Quantitative phenotypic cell profiling
- Multimodal semantic cohort & cell retrieval
- RDF/SPARQL Knowledge Graph querying & Turtle export
- Prometheus-compatible telemetry (/metrics)
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse, Response

from app.config import settings
from app.evaluation.metrics import evaluate_instance_segmentation
from app.imaging.models import MODEL_REGISTRY, get_model
from app.imaging.renderer import render_composite_png
from app.kg.graph import kg
from app.query.engine import execute_multimodal_query
from app.schemas import (
    CellFeature,
    DriftSweepRequest,
    DriftSweepResponse,
    DriftType,
    IngestSlideRequest,
    SegmentationMetrics,
    SemanticQueryRequest,
    SemanticQueryResponse,
    SlideSummary,
    ZarrMetadataResponse,
)
from app.storage.repository import repo


@asynccontextmanager
async def lifespan(_: FastAPI):
    repo.bootstrap()
    kg.sync_from_repository(repo)
    yield


app = FastAPI(
    title="PhenoLens Bioimaging AI Platform",
    version=settings.app_version,
    description="Cloud-native bioimaging segmentation, drift evaluation, and multimodal phenotypic profiling.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins + ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health():
    return {
        "status": "ok",
        "service": settings.app_name,
        "version": settings.app_version,
        "slides_indexed": len(repo.slides),
        "models_loaded": list(MODEL_REGISTRY.keys()),
    }


@app.get("/metrics", response_class=PlainTextResponse)
def prometheus_metrics():
    lines = [
        "# HELP phenolens_slides_total Number of OME-Zarr slides indexed.",
        "# TYPE phenolens_slides_total gauge",
        f"phenolens_slides_total {len(repo.slides)}",
        "# HELP phenolens_inferences_total Total segmentation model inferences executed.",
        "# TYPE phenolens_inferences_total counter",
        f"phenolens_inferences_total {repo.total_inferences}",
        "# HELP phenolens_drift_sweeps_total Total drift stress-test sweeps executed.",
        "# TYPE phenolens_drift_sweeps_total counter",
        f"phenolens_drift_sweeps_total {repo.total_drift_sweeps}",
    ]
    return "\n".join(lines) + "\n"


@app.get("/api/slides", response_model=list[SlideSummary])
def list_slides():
    return list(repo.slides.values())


@app.post("/api/slides/ingest", response_model=SlideSummary)
def ingest_slide(req: IngestSlideRequest):
    slide = repo.ingest_slide(req)
    kg.sync_from_repository(repo)
    return slide


@app.get("/api/slides/{slide_id}/zarr-metadata", response_model=ZarrMetadataResponse)
def get_zarr_metadata(slide_id: str):
    if slide_id not in repo.slides:
        raise HTTPException(status_code=404, detail="Slide not found")
    return ZarrMetadataResponse(**repo.store.get_metadata(slide_id))


@app.get("/api/slides/{slide_id}/render")
def render_slide(
    slide_id: str,
    dapi: float = Query(1.0, ge=0.0, le=2.0),
    gfp: float = Query(1.0, ge=0.0, le=2.0),
    tritc: float = Query(1.0, ge=0.0, le=2.0),
    overlay: str = Query("cellpose_cyto3"),
    overlay_opacity: float = Query(0.45, ge=0.0, le=1.0),
    drift_type: DriftType = Query("none"),
    severity: float = Query(0.0, ge=0.0, le=1.0),
    highlight_cell_id: int | None = Query(None),
):
    if slide_id not in repo.slides:
        raise HTTPException(status_code=404, detail="Slide not found")

    img = repo.get_image(slide_id, drift_type=drift_type, severity=severity)
    mask = None
    if overlay != "none":
        try:
            mask = repo.get_mask(slide_id, overlay, drift_type=drift_type, severity=severity)
        except (KeyError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    png_bytes = render_composite_png(
        image_cyx=img,
        dapi_gain=dapi,
        gfp_gain=gfp,
        tritc_gain=tritc,
        overlay_mask=mask,
        overlay_key=overlay,
        overlay_opacity=overlay_opacity,
        highlight_cell_id=highlight_cell_id,
    )
    return Response(content=png_bytes, media_type="image/png")


@app.get("/api/slides/{slide_id}/cells", response_model=list[CellFeature])
def list_slide_cells(
    slide_id: str,
    model_name: str = Query("cellpose_cyto3"),
):
    if slide_id not in repo.slides:
        raise HTTPException(status_code=404, detail="Slide not found")
    key = (slide_id, model_name)
    if key not in repo.features:
        raise HTTPException(status_code=404, detail=f"Features not found for model {model_name}")
    return repo.features[key]


@app.get("/api/slides/{slide_id}/metrics", response_model=list[SegmentationMetrics])
def get_slide_metrics(
    slide_id: str,
    drift_type: DriftType = Query("none"),
    severity: float = Query(0.0, ge=0.0, le=1.0),
):
    if slide_id not in repo.slides:
        raise HTTPException(status_code=404, detail="Slide not found")

    if drift_type == "none" or severity <= 0.0:
        return [repo.metrics[(slide_id, m)] for m in MODEL_REGISTRY.keys()]

    drifted = repo.get_image(slide_id, drift_type=drift_type, severity=severity)
    gt_mask = repo.masks[(slide_id, "gt")]
    out: list[SegmentationMetrics] = []
    for model_name in MODEL_REGISTRY.keys():
        pred_mask, elapsed_ms = get_model(model_name).predict(drifted)
        repo.total_inferences += 1
        out.append(
            evaluate_instance_segmentation(
                gt_mask=gt_mask,
                pred_mask=pred_mask,
                model_name=model_name,
                slide_id=slide_id,
                inference_ms=elapsed_ms,
                drift_type=drift_type,
                drift_severity=severity,
            )
        )
    return out


@app.post("/api/benchmark/drift-sweep", response_model=DriftSweepResponse)
def run_drift_sweep(req: DriftSweepRequest):
    try:
        return repo.run_drift_sweep(req)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@app.post("/api/query/multimodal", response_model=SemanticQueryResponse)
def query_multimodal(req: SemanticQueryRequest):
    cells_by_slide = {
        sid: repo.features[(sid, "cellpose_cyto3")]
        for sid in repo.slides.keys()
    }
    return execute_multimodal_query(
        query=req.query,
        slides=list(repo.slides.values()),
        cells_by_slide=cells_by_slide,
    )


@app.get("/api/kg/summary")
def get_kg_summary():
    return kg.summary()


@app.post("/api/kg/sparql")
def run_kg_sparql(payload: dict):
    query = str(payload.get("query", "")).strip()
    if not query:
        raise HTTPException(status_code=400, detail="SPARQL query is required")
    try:
        return kg.run_sparql(query)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"SPARQL error: {exc}")


@app.get("/api/kg/export.ttl", response_class=PlainTextResponse)
def export_kg_turtle():
    return kg.export_turtle()