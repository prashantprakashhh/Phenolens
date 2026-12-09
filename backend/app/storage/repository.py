"""
In-memory + OME-Zarr + SQLite-backed Bioimaging Repository.

Seeds 4 representative high-content screening cohorts on first boot, persists
their multiscale OME-Zarr pyramids to disk, runs all 3 registered segmentation
models, and caches evaluation metrics and quantitative cell features.
"""

from __future__ import annotations

from datetime import datetime, timezone
import threading
import uuid
import numpy as np

from app.config import settings
from app.evaluation.metrics import evaluate_instance_segmentation
from app.imaging.drift import apply_drift
from app.imaging.features import extract_cell_features
from app.imaging.generator import generate_microscopy_slide
from app.imaging.models import MODEL_REGISTRY, get_model
from app.schemas import (
    CellFeature,
    CohortMetadata,
    DriftSweepModelSeries,
    DriftSweepPoint,
    DriftSweepRequest,
    DriftSweepResponse,
    DriftType,
    IngestSlideRequest,
    ModelName,
    SegmentationMetrics,
    SlideSummary,
)
from app.storage.ome_zarr import OMEZarrStore


DEFAULT_COHORTS = [
    {
        "slide_id": "SLD-001",
        "name": "HeLa_DMSO_Control_A01",
        "compound": "Control DMSO",
        "concentration_nm": 0.0,
        "cell_line": "HeLa",
        "timepoint_hr": 24,
        "plate_well": "A01",
        "donor_batch": "BATCH-2026-Q4",
        "density": "medium",
        "seed": 101,
    },
    {
        "slide_id": "SLD-002",
        "name": "HeLa_Paclitaxel_50nM_B04",
        "compound": "Paclitaxel 50nM",
        "concentration_nm": 50.0,
        "cell_line": "HeLa",
        "timepoint_hr": 24,
        "plate_well": "B04",
        "donor_batch": "BATCH-2026-Q4",
        "density": "high",
        "seed": 202,
    },
    {
        "slide_id": "SLD-003",
        "name": "A549_Bortezomib_20nM_C07",
        "compound": "Bortezomib 20nM",
        "concentration_nm": 20.0,
        "cell_line": "A549",
        "timepoint_hr": 48,
        "plate_well": "C07",
        "donor_batch": "BATCH-2026-Q4",
        "density": "medium",
        "seed": 303,
    },
    {
        "slide_id": "SLD-004",
        "name": "U2OS_RO5126766_100nM_D11",
        "compound": "RO-5126766 (RAF/MEK)",
        "concentration_nm": 100.0,
        "cell_line": "U2OS",
        "timepoint_hr": 36,
        "plate_well": "D11",
        "donor_batch": "BATCH-2026-Q4",
        "density": "medium",
        "seed": 404,
    },
]


class PhenoLensRepository:
    def __init__(self) -> None:
        self.store = OMEZarrStore(settings.data_dir)
        self._lock = threading.RLock()
        self.slides: dict[str, SlideSummary] = {}
        self.masks: dict[tuple[str, str], np.ndarray] = {}  # (slide_id, model_name) -> int32 mask
        self.metrics: dict[tuple[str, str], SegmentationMetrics] = {}
        self.features: dict[tuple[str, str], list[CellFeature]] = {}
        self.total_inferences: int = 0
        self.total_drift_sweeps: int = 0

    def bootstrap(self) -> None:
        with self._lock:
            if self.slides:
                return
            for cfg in DEFAULT_COHORTS:
                self._create_and_index_slide(
                    slide_id=cfg["slide_id"],
                    name=cfg["name"],
                    compound=cfg["compound"],
                    concentration_nm=cfg["concentration_nm"],
                    cell_line=cfg["cell_line"],
                    timepoint_hr=cfg["timepoint_hr"],
                    plate_well=cfg["plate_well"],
                    donor_batch=cfg["donor_batch"],
                    density=cfg["density"],
                    seed=cfg["seed"],
                )

    def _create_and_index_slide(
        self,
        slide_id: str,
        name: str,
        compound: str,
        concentration_nm: float,
        cell_line: str,
        timepoint_hr: int,
        plate_well: str,
        donor_batch: str,
        density: str,
        seed: int,
    ) -> SlideSummary:
        image_cyx, gt_mask, genes = generate_microscopy_slide(
            size=settings.default_image_size,
            compound=compound,
            density=density,
            seed=seed,
        )
        zarr_path = self.store.write_multiscale(slide_id, image_cyx, gt_mask, pixel_size_um=0.325, levels=3)
        gt_count = int(len(np.unique(gt_mask)) - 1)

        summary = SlideSummary(
            slide_id=slide_id,
            name=name,
            width=int(image_cyx.shape[2]),
            height=int(image_cyx.shape[1]),
            channels=["DAPI", "GFP", "TRITC"],
            zarr_path=str(zarr_path),
            pyramid_levels=3,
            gt_cell_count=gt_count,
            cohort=CohortMetadata(
                compound=compound,
                concentration_nm=concentration_nm,
                cell_line=cell_line,
                timepoint_hr=timepoint_hr,
                plate_well=plate_well,
                donor_batch=donor_batch,
                gene_expression=genes,
            ),
            created_at=datetime.now(timezone.utc).isoformat(),
        )
        self.slides[slide_id] = summary
        self.masks[(slide_id, "gt")] = gt_mask
        self.features[(slide_id, "gt")] = extract_cell_features(
            image_cyx, gt_mask, slide_id=slide_id, model_name="gt"
        )

        # Evaluate all registered CV models on clean baseline
        for model_name, model in MODEL_REGISTRY.items():
            pred_mask, elapsed_ms = model.predict(image_cyx)
            self.total_inferences += 1
            self.masks[(slide_id, model_name)] = pred_mask
            self.metrics[(slide_id, model_name)] = evaluate_instance_segmentation(
                gt_mask=gt_mask,
                pred_mask=pred_mask,
                model_name=model_name,
                slide_id=slide_id,
                inference_ms=elapsed_ms,
            )
            self.features[(slide_id, model_name)] = extract_cell_features(
                image_cyx, pred_mask, slide_id=slide_id, model_name=model_name
            )
        return summary

    def ingest_slide(self, req: IngestSlideRequest) -> SlideSummary:
        with self._lock:
            slide_id = f"SLD-{len(self.slides) + 1:03d}"
            seed = req.seed if req.seed is not None else int(uuid.uuid4().int % 100000)
            return self._create_and_index_slide(
                slide_id=slide_id,
                name=req.name,
                compound=req.compound,
                concentration_nm=req.concentration_nm,
                cell_line=req.cell_line,
                timepoint_hr=req.timepoint_hr,
                plate_well=req.plate_well,
                donor_batch=req.donor_batch,
                density=req.cell_density,
                seed=seed,
            )

    def get_image(self, slide_id: str, drift_type: DriftType = "none", severity: float = 0.0) -> np.ndarray:
        img = self.store.read_level(slide_id, level=0)
        if drift_type != "none" and severity > 0.0:
            return apply_drift(img, drift_type, severity)
        return img

    def get_mask(
        self,
        slide_id: str,
        model_name: str,
        drift_type: DriftType = "none",
        severity: float = 0.0,
    ) -> np.ndarray:
        if model_name == "gt":
            return self.masks[(slide_id, "gt")]
        if drift_type == "none" or severity <= 0.0:
            return self.masks[(slide_id, model_name)]
        drifted = self.get_image(slide_id, drift_type, severity)
        model = get_model(model_name)
        mask, _ = model.predict(drifted)
        self.total_inferences += 1
        return mask

    def run_drift_sweep(self, req: DriftSweepRequest) -> DriftSweepResponse:
        if req.slide_id not in self.slides:
            raise KeyError(f"Slide {req.slide_id} not found")
        base_img = self.store.read_level(req.slide_id, level=0)
        gt_mask = self.masks[(req.slide_id, "gt")]
        series: list[DriftSweepModelSeries] = []

        for model_name in req.models:
            model = get_model(model_name)
            points: list[DriftSweepPoint] = []
            for sev in req.severities:
                drifted = apply_drift(base_img, req.drift_type, sev)
                pred_mask, elapsed_ms = model.predict(drifted)
                self.total_inferences += 1
                m = evaluate_instance_segmentation(
                    gt_mask=gt_mask,
                    pred_mask=pred_mask,
                    model_name=model_name,
                    slide_id=req.slide_id,
                    inference_ms=elapsed_ms,
                    drift_type=req.drift_type,
                    drift_severity=sev,
                )
                points.append(DriftSweepPoint(severity=sev, metrics=m))

            # Area Under Drift Curve (trapezoidal integration of Panoptic Quality)
            xs = np.array([pt.severity for pt in points], dtype=np.float64)
            ys = np.array([pt.metrics.panoptic_quality for pt in points], dtype=np.float64)
            span = float(xs[-1] - xs[0]) if len(xs) > 1 else 1.0
            audc = float(np.trapz(ys, xs) / span) if span > 0 else float(ys[0])
            base_pq = float(ys[0]) if len(ys) > 0 and ys[0] > 0 else 1.0
            resilience = float(np.clip(audc / base_pq, 0.0, 1.0))

            series.append(
                DriftSweepModelSeries(
                    model_name=model_name,
                    audc_pq=round(audc, 4),
                    resilience_score=round(resilience, 4),
                    points=points,
                )
            )

        self.total_drift_sweeps += 1
        return DriftSweepResponse(slide_id=req.slide_id, drift_type=req.drift_type, series=series)


repo = PhenoLensRepository()
