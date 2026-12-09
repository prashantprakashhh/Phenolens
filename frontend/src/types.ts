export type DriftType =
  | 'none'
  | 'defocus_blur'
  | 'illumination_vignette'
  | 'shot_noise'
  | 'channel_shift'
  | 'stain_attenuation';

export type ModelName = 'cellpose_cyto3' | 'microsam_vit_b' | 'unet_2d_baseline';

export type OverlayOption = 'none' | 'gt' | ModelName;

export interface CohortMetadata {
  compound: string;
  concentration_nm: number;
  cell_line: string;
  timepoint_hr: number;
  plate_well: string;
  donor_batch: string;
  modality: string;
  pixel_size_um: number;
  gene_expression: Record<string, number>;
}

export interface SlideSummary {
  slide_id: string;
  name: string;
  width: number;
  height: number;
  channels: string[];
  zarr_path: string;
  pyramid_levels: number;
  gt_cell_count: number;
  cohort: CohortMetadata;
  created_at: string;
}

export interface CellFeature {
  cell_id: number;
  slide_id: string;
  model_name: string;
  centroid_x: number;
  centroid_y: number;
  bbox: [number, number, number, number];
  area_px: number;
  area_um2: number;
  perimeter_px: number;
  eccentricity: number;
  solidity: number;
  major_axis_length: number;
  mean_dapi: number;
  mean_gfp: number;
  mean_tritc: number;
  nn_distance_px: number;
  phenotype_class: string;
}

export interface SegmentationMetrics {
  model_name: string;
  slide_id: string;
  drift_type: DriftType;
  drift_severity: number;
  gt_count: number;
  pred_count: number;
  true_positives: number;
  false_positives: number;
  false_negatives: number;
  split_errors: number;
  merge_errors: number;
  precision: number;
  recall: number;
  f1_score: number;
  mean_iou: number;
  dice_score: number;
  aji: number;
  segmentation_quality: number;
  recognition_quality: number;
  panoptic_quality: number;
  inference_ms: number;
}

export interface DriftSweepPoint {
  severity: number;
  metrics: SegmentationMetrics;
}

export interface DriftSweepModelSeries {
  model_name: ModelName;
  audc_pq: number;
  resilience_score: number;
  points: DriftSweepPoint[];
}

export interface DriftSweepResponse {
  slide_id: string;
  drift_type: DriftType;
  series: DriftSweepModelSeries[];
}

export interface SemanticQueryResponse {
  query: string;
  parsed_intent: string;
  executed_plan: string[];
  matched_slides: SlideSummary[];
  matched_cells: CellFeature[];
  summary: string;
  total_matched_cells: number;
}

export interface ZarrMetadataResponse {
  slide_id: string;
  store_path: string;
  ome_ngff_version: string;
  axes: Array<{ name: string; type: string; unit?: string }>;
  datasets: Array<{
    path: string;
    shape: number[];
    coordinateTransformations: Array<{ type: string; scale: number[] }>;
  }>;
  total_bytes: number;
  chunk_shape: number[];
  dtype: string;
  compressor: string;
}
