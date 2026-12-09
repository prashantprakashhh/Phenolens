import {
  CellFeature,
  DriftSweepResponse,
  DriftType,
  ModelName,
  OverlayOption,
  SegmentationMetrics,
  SemanticQueryResponse,
  SlideSummary,
  ZarrMetadataResponse,
} from './types';

const API_BASE = import.meta.env.VITE_API_BASE || '';

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { 'Content-Type': 'application/json' },
    ...init,
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(`API ${res.status}: ${text}`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  health: () =>
    request<{ status: string; version: string; slides_indexed: number; models_loaded: string[] }>(
      '/health'
    ),

  listSlides: () => request<SlideSummary[]>('/api/slides'),

  getSlideCells: (slideId: string, modelName: string = 'cellpose_cyto3') =>
    request<CellFeature[]>(
      `/api/slides/${slideId}/cells?model_name=${encodeURIComponent(modelName)}`
    ),

  getSlideMetrics: (slideId: string, driftType: DriftType = 'none', severity = 0) =>
    request<SegmentationMetrics[]>(
      `/api/slides/${slideId}/metrics?drift_type=${driftType}&severity=${severity}`
    ),

  runDriftSweep: (slideId: string, driftType: DriftType, models?: ModelName[]) =>
    request<DriftSweepResponse>('/api/benchmark/drift-sweep', {
      method: 'POST',
      body: JSON.stringify({
        slide_id: slideId,
        drift_type: driftType,
        models: models || ['cellpose_cyto3', 'microsam_vit_b', 'unet_2d_baseline'],
        severities: [0.0, 0.2, 0.4, 0.6, 0.8, 1.0],
      }),
    }),

  queryMultimodal: (query: string) =>
    request<SemanticQueryResponse>('/api/query/multimodal', {
      method: 'POST',
      body: JSON.stringify({ query }),
    }),

  getZarrMetadata: (slideId: string) =>
    request<ZarrMetadataResponse>(`/api/slides/${slideId}/zarr-metadata`),

  ingestSlide: (payload: {
    name: string;
    compound: string;
    concentration_nm: number;
    cell_line: string;
    timepoint_hr: number;
    plate_well: string;
    donor_batch: string;
    cell_density: 'low' | 'medium' | 'high';
  }) =>
    request<SlideSummary>('/api/slides/ingest', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  getKgSummary: () =>
    request<{
      triple_count: number;
      namespaces: Record<string, string>;
      presets: Array<{ title: string; query: string }>;
    }>('/api/kg/summary'),

  runSparql: (query: string) =>
    request<{
      columns: string[];
      rows: Array<Record<string, string>>;
      row_count: number;
    }>('/api/kg/sparql', {
      method: 'POST',
      body: JSON.stringify({ query }),
    }),

  kgExportUrl: () => `${API_BASE}/api/kg/export.ttl`,

  renderUrl: (params: {
    slideId: string;
    dapi: number;
    gfp: number;
    tritc: number;
    overlay: OverlayOption;
    overlayOpacity: number;
    driftType: DriftType;
    severity: number;
    highlightCellId?: number | null;
  }) => {
    const q = new URLSearchParams({
      dapi: params.dapi.toFixed(2),
      gfp: params.gfp.toFixed(2),
      tritc: params.tritc.toFixed(2),
      overlay: params.overlay,
      overlay_opacity: params.overlayOpacity.toFixed(2),
      drift_type: params.driftType,
      severity: params.severity.toFixed(2),
    });
    if (params.highlightCellId) {
      q.set('highlight_cell_id', String(params.highlightCellId));
    }
    return `${API_BASE}/api/slides/${params.slideId}/render?${q.toString()}`;
  },
};