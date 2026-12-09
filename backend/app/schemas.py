from typing import Literal, Optional
from pydantic import BaseModel, Field


DriftType = Literal[
    "none",
    "defocus_blur",
    "illumination_vignette",
    "shot_noise",
    "channel_shift",
    "stain_attenuation",
]

ModelName = Literal["cellpose_cyto3", "microsam_vit_b", "unet_2d_baseline"]


class CohortMetadata(BaseModel):
    compound: str
    concentration_nm: float
    cell_line: str
    timepoint_hr: int
    plate_well: str
    donor_batch: str
    modality: str = "Fluorescence Microscopy (3-Channel)"
    pixel_size_um: float = 0.325
    gene_expression: dict[str, float] = Field(default_factory=dict)


class SlideSummary(BaseModel):
    slide_id: str
    name: str
    width: int
    height: int
    channels: list[str]
    zarr_path: str
    pyramid_levels: int
    gt_cell_count: int
    cohort: CohortMetadata
    created_at: str


class CellFeature(BaseModel):
    cell_id: int
    slide_id: str
    model_name: str
    centroid_x: float
    centroid_y: float
    bbox: list[int]  # [min_row, min_col, max_row, max_col]
    area_px: int
    area_um2: float
    perimeter_px: float
    eccentricity: float
    solidity: float
    major_axis_length: float
    mean_dapi: float
    mean_gfp: float
    mean_tritc: float
    nn_distance_px: float
    phenotype_class: str


class SegmentationMetrics(BaseModel):
    model_name: str
    slide_id: str
    drift_type: DriftType = "none"
    drift_severity: float = 0.0
    gt_count: int
    pred_count: int
    true_positives: int
    false_positives: int
    false_negatives: int
    split_errors: int
    merge_errors: int
    precision: float
    recall: float
    f1_score: float
    mean_iou: float
    dice_score: float
    aji: float
    segmentation_quality: float
    recognition_quality: float
    panoptic_quality: float
    inference_ms: float


class DriftSweepRequest(BaseModel):
    slide_id: str
    drift_type: DriftType
    models: list[ModelName] = ["cellpose_cyto3", "microsam_vit_b", "unet_2d_baseline"]
    severities: list[float] = [0.0, 0.2, 0.4, 0.6, 0.8, 1.0]


class DriftSweepPoint(BaseModel):
    severity: float
    metrics: SegmentationMetrics


class DriftSweepModelSeries(BaseModel):
    model_name: ModelName
    audc_pq: float
    resilience_score: float
    points: list[DriftSweepPoint]


class DriftSweepResponse(BaseModel):
    slide_id: str
    drift_type: DriftType
    series: list[DriftSweepModelSeries]


class IngestSlideRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=80)
    compound: str = "RO-5126766 (RAF/MEK)"
    concentration_nm: float = 100.0
    cell_line: str = "HeLa"
    timepoint_hr: int = 24
    plate_well: str = "C04"
    donor_batch: str = "BATCH-2026-Q4"
    cell_density: Literal["low", "medium", "high"] = "medium"
    seed: Optional[int] = None


class SemanticQueryRequest(BaseModel):
    query: str = Field(..., min_length=2, max_length=500)


class SemanticQueryResponse(BaseModel):
    query: str
    parsed_intent: str
    executed_plan: list[str]
    matched_slides: list[SlideSummary]
    matched_cells: list[CellFeature]
    summary: str
    total_matched_cells: int


class ZarrMetadataResponse(BaseModel):
    slide_id: str
    store_path: str
    ome_ngff_version: str
    axes: list[dict]
    datasets: list[dict]
    total_bytes: int
    chunk_shape: list[int]
    dtype: str
    compressor: str
