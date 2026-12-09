import React, { useEffect, useMemo, useRef, useState } from 'react';
import { ZoomIn, ZoomOut, RotateCcw, Crosshair, Sliders, AlertTriangle } from 'lucide-react';
import { api } from '../api';
import {
  CellFeature,
  DriftType,
  OverlayOption,
  SegmentationMetrics,
  SlideSummary,
} from '../types';

interface SlideInspectorProps {
  slide: SlideSummary;
  initialHighlightCellId?: number | null;
}

const DRIFT_LABELS: Record<DriftType, string> = {
  none: 'None (Clean Reference)',
  defocus_blur: 'Optical Defocus (PSF Blur)',
  illumination_vignette: 'Flat-Field Vignetting',
  shot_noise: 'Low-SNR Photon Shot Noise',
  channel_shift: 'Chromatic Registration Shift',
  stain_attenuation: 'Photobleaching Decay',
};

const OVERLAY_LABELS: Record<OverlayOption, { label: string; dot: string }> = {
  none: { label: 'Raw Fluorescence Only', dot: 'bg-zinc-600' },
  gt: { label: 'Ground Truth Masks', dot: 'bg-amber-400' },
  cellpose_cyto3: { label: 'Cellpose (cyto3)', dot: 'bg-sky-400' },
  microsam_vit_b: { label: 'MicroSAM (ViT-B)', dot: 'bg-violet-400' },
  unet_2d_baseline: { label: 'UNet-2D Baseline', dot: 'bg-orange-400' },
};

const PHENO_BADGE: Record<string, string> = {
  normal: 'border-zinc-700 text-zinc-300 bg-zinc-900',
  mitotic: 'border-sky-800 text-sky-300 bg-sky-950/50',
  apoptotic: 'border-red-800 text-red-300 bg-red-950/50',
  hypertrophic: 'border-amber-800 text-amber-300 bg-amber-950/50',
  biomarker_high: 'border-emerald-800 text-emerald-300 bg-emerald-950/50',
};

export const SlideInspector: React.FC<SlideInspectorProps> = ({ slide, initialHighlightCellId }) => {
  const [dapi, setDapi] = useState(1.0);
  const [gfp, setGfp] = useState(0.95);
  const [tritc, setTritc] = useState(1.0);
  const [overlay, setOverlay] = useState<OverlayOption>('cellpose_cyto3');
  const [overlayOpacity, setOverlayOpacity] = useState(0.5);
  const [driftType, setDriftType] = useState<DriftType>('none');
  const [severity, setSeverity] = useState(0.0);

  const [zoom, setZoom] = useState(1.0);
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const [dragging, setDragging] = useState(false);
  const dragStart = useRef({ x: 0, y: 0, panX: 0, panY: 0 });

  const [cells, setCells] = useState<CellFeature[]>([]);
  const [metrics, setMetrics] = useState<SegmentationMetrics[]>([]);
  const [selectedCellId, setSelectedCellId] = useState<number | null>(initialHighlightCellId ?? null);
  const [imgLoading, setImgLoading] = useState(false);

  const imgRef = useRef<HTMLImageElement | null>(null);

  useEffect(() => {
    setSelectedCellId(initialHighlightCellId ?? null);
  }, [slide.slide_id, initialHighlightCellId]);

  // Fetch cell features whenever slide or overlay model changes
  useEffect(() => {
    const modelForCells = overlay === 'none' ? 'cellpose_cyto3' : overlay;
    api
      .getSlideCells(slide.slide_id, modelForCells)
      .then((data) => setCells(data))
      .catch(() => setCells([]));
  }, [slide.slide_id, overlay]);

  // Fetch live evaluation metrics whenever slide or drift parameters change
  useEffect(() => {
    const timer = setTimeout(() => {
      api
        .getSlideMetrics(slide.slide_id, driftType, severity)
        .then(setMetrics)
        .catch(() => setMetrics([]));
    }, 180);
    return () => clearTimeout(timer);
  }, [slide.slide_id, driftType, severity]);

  const activeMetric = useMemo(
    () => metrics.find((m) => m.model_name === overlay) || metrics[0] || null,
    [metrics, overlay]
  );

  const selectedCell = useMemo(
    () => cells.find((c) => c.cell_id === selectedCellId) || null,
    [cells, selectedCellId]
  );

  const imageUrl = useMemo(
    () =>
      api.renderUrl({
        slideId: slide.slide_id,
        dapi,
        gfp,
        tritc,
        overlay,
        overlayOpacity,
        driftType,
        severity,
        highlightCellId: selectedCellId,
      }),
    [slide.slide_id, dapi, gfp, tritc, overlay, overlayOpacity, driftType, severity, selectedCellId]
  );

  const handleWheel = (e: React.WheelEvent) => {
    e.preventDefault();
    const delta = e.deltaY < 0 ? 0.15 : -0.15;
    setZoom((z) => Math.min(4.0, Math.max(0.75, Number((z + delta).toFixed(2)))));
  };

  const handleMouseDown = (e: React.MouseEvent) => {
    setDragging(true);
    dragStart.current = { x: e.clientX, y: e.clientY, panX: pan.x, panY: pan.y };
  };

  const handleMouseMove = (e: React.MouseEvent) => {
    if (!dragging) return;
    setPan({
      x: dragStart.current.panX + (e.clientX - dragStart.current.x),
      y: dragStart.current.panY + (e.clientY - dragStart.current.y),
    });
  };

  const handleMouseUp = () => setDragging(false);

  // Click-on-cell hit-testing in slide coordinates
  const handleImageClick = (e: React.MouseEvent<HTMLImageElement>) => {
    if (Math.hypot(e.clientX - dragStart.current.x, e.clientY - dragStart.current.y) > 5) return;
    const rect = e.currentTarget.getBoundingClientRect();
    const relX = ((e.clientX - rect.left) / rect.width) * slide.width;
    const relY = ((e.clientY - rect.top) / rect.height) * slide.height;

    let closest: CellFeature | null = null;
    let bestDist = 26;
    for (const c of cells) {
      const d = Math.hypot(c.centroid_x - relX, c.centroid_y - relY);
      if (d < bestDist) {
        bestDist = d;
        closest = c;
      }
    }
    setSelectedCellId(closest ? closest.cell_id : null);
  };

  const resetView = () => {
    setZoom(1.0);
    setPan({ x: 0, y: 0 });
  };

  return (
    <div className="flex flex-1 h-screen overflow-hidden bg-[#09090B]">
      {/* Center Microscopy Canvas */}
      <div className="flex-1 flex flex-col min-w-0">
        {/* Top Instrumentation Bar */}
        <header className="h-12 px-4 border-b border-zinc-800 bg-[#111114] flex items-center justify-between gap-4 shrink-0">
          <div className="flex items-center gap-3 min-w-0">
            <span className="font-mono text-xs font-semibold text-zinc-100">{slide.name}</span>
            <span className="text-[11px] font-mono text-zinc-500 border-l border-zinc-800 pl-3">
              {slide.width}x{slide.height}px · {slide.cohort.pixel_size_um} um/px
            </span>
            <span className="text-[11px] font-mono px-2 py-0.5 rounded bg-zinc-900 border border-zinc-800 text-zinc-300">
              {slide.cohort.compound}
            </span>
          </div>

          <div className="flex items-center gap-1.5">
            <button
              onClick={() => setZoom((z) => Math.max(0.75, Number((z - 0.25).toFixed(2))))}
              className="p-1.5 rounded border border-zinc-800 bg-zinc-900 text-zinc-300 hover:bg-zinc-800"
              title="Zoom Out"
            >
              <ZoomOut className="w-3.5 h-3.5" />
            </button>
            <span className="font-mono text-[11px] text-zinc-300 w-12 text-center">
              {Math.round(zoom * 100)}%
            </span>
            <button
              onClick={() => setZoom((z) => Math.min(4.0, Number((z + 0.25).toFixed(2))))}
              className="p-1.5 rounded border border-zinc-800 bg-zinc-900 text-zinc-300 hover:bg-zinc-800"
              title="Zoom In"
            >
              <ZoomIn className="w-3.5 h-3.5" />
            </button>
            <button
              onClick={resetView}
              className="p-1.5 rounded border border-zinc-800 bg-zinc-900 text-zinc-300 hover:bg-zinc-800 ml-1"
              title="Reset Viewport"
            >
              <RotateCcw className="w-3.5 h-3.5" />
            </button>
          </div>
        </header>

        {/* Interactive Viewport */}
        <div
          className="flex-1 relative overflow-hidden bg-[#050507] flex items-center justify-center cursor-grab active:cursor-grabbing"
          onWheel={handleWheel}
          onMouseDown={handleMouseDown}
          onMouseMove={handleMouseMove}
          onMouseUp={handleMouseUp}
          onMouseLeave={handleMouseUp}
        >
          {/* Subtle coordinate grid backdrop */}
          <div
            className="absolute inset-0 opacity-[0.06] pointer-events-none"
            style={{
              backgroundImage:
                'linear-gradient(to right, #a1a1aa 1px, transparent 1px), linear-gradient(to bottom, #a1a1aa 1px, transparent 1px)',
              backgroundSize: '32px 32px',
            }}
          />

          <div
            style={{
              transform: `translate(${pan.x}px, ${pan.y}px) scale(${zoom})`,
              transition: dragging ? 'none' : 'transform 120ms ease-out',
            }}
            className="relative shadow-2xl border border-zinc-800"
          >
            <img
              ref={imgRef}
              src={imageUrl}
              alt={slide.name}
              draggable={false}
              onLoad={() => setImgLoading(false)}
              onClick={handleImageClick}
              className="w-[512px] h-[512px] max-w-none block select-none cursor-crosshair"
            />
          </div>

          {/* Bottom-Left HUD Scale & Hint */}
          <div className="absolute bottom-3 left-3 flex items-center gap-3 bg-[#111114]/90 border border-zinc-800 px-3 py-1.5 rounded text-[11px] font-mono text-zinc-400 backdrop-blur-sm">
            <span className="flex items-center gap-1.5">
              <Crosshair className="w-3 h-3 text-zinc-500" />
              Click any nucleus to inspect
            </span>
            <span className="text-zinc-700">|</span>
            <span>Scale: 50 um</span>
            {imgLoading && <span className="text-zinc-300">Rendering...</span>}
          </div>

          {/* Active Drift Warning Pill */}
          {driftType !== 'none' && severity > 0 && (
            <div className="absolute top-3 left-3 flex items-center gap-2 bg-red-950/80 border border-red-800/80 px-3 py-1 rounded text-[11px] font-mono text-red-200">
              <AlertTriangle className="w-3.5 h-3.5 text-red-400" />
              LIVE DRIFT: {DRIFT_LABELS[driftType]} ({Math.round(severity * 100)}%)
            </div>
          )}
        </div>
      </div>

      {/* Right Control & Telemetry Rail */}
      <aside className="w-80 shrink-0 border-l border-zinc-800 bg-[#111114] overflow-y-auto p-4 space-y-5">
        {/* Channel LUT Mixer */}
        <section className="space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-[11px] font-mono uppercase tracking-wider text-zinc-400 flex items-center gap-1.5">
              <Sliders className="w-3.5 h-3.5" />
              Channel LUT Gain
            </h3>
            <button
              onClick={() => {
                setDapi(1.0);
                setGfp(0.95);
                setTritc(1.0);
              }}
              className="text-[10px] font-mono text-zinc-500 hover:text-zinc-300"
            >
              Reset
            </button>
          </div>

          {[
            { label: 'DAPI · Nuclei', val: dapi, set: setDapi, dot: 'bg-blue-500' },
            { label: 'GFP · Actin / Cyto', val: gfp, set: setGfp, dot: 'bg-emerald-500' },
            { label: 'TRITC · Biomarker', val: tritc, set: setTritc, dot: 'bg-red-500' },
          ].map((ch) => (
            <div key={ch.label} className="space-y-1">
              <div className="flex items-center justify-between text-xs">
                <span className="flex items-center gap-2 text-zinc-300">
                  <span className={`w-2 h-2 rounded-full ${ch.dot}`} />
                  {ch.label}
                </span>
                <span className="font-mono text-[11px] text-zinc-400">{ch.val.toFixed(2)}x</span>
              </div>
              <input
                type="range"
                min={0}
                max={2}
                step={0.05}
                value={ch.val}
                onChange={(e) => ch.set(parseFloat(e.target.value))}
                className="w-full h-1 bg-zinc-800 rounded-lg cursor-pointer"
              />
            </div>
          ))}
        </section>

        {/* Segmentation Overlay Controls */}
        <section className="pt-4 border-t border-zinc-800 space-y-3">
          <h3 className="text-[11px] font-mono uppercase tracking-wider text-zinc-400">
            Segmentation Mask Overlay
          </h3>
          <div className="space-y-1">
            {(Object.keys(OVERLAY_LABELS) as OverlayOption[]).map((opt) => (
              <button
                key={opt}
                onClick={() => setOverlay(opt)}
                className={`w-full flex items-center justify-between px-2.5 py-1.5 rounded text-xs border transition-colors ${
                  overlay === opt
                    ? 'bg-zinc-800/90 border-zinc-600 text-zinc-100'
                    : 'bg-[#0C0C0F] border-zinc-800/80 text-zinc-400 hover:border-zinc-700'
                }`}
              >
                <span className="flex items-center gap-2">
                  <span className={`w-2 h-2 rounded-full ${OVERLAY_LABELS[opt].dot}`} />
                  {OVERLAY_LABELS[opt].label}
                </span>
                {overlay === opt && <span className="font-mono text-[10px] text-zinc-400">ON</span>}
              </button>
            ))}
          </div>

          <div className="space-y-1 pt-1">
            <div className="flex justify-between text-[11px] font-mono text-zinc-400">
              <span>Overlay Opacity</span>
              <span>{Math.round(overlayOpacity * 100)}%</span>
            </div>
            <input
              type="range"
              min={0}
              max={1}
              step={0.05}
              value={overlayOpacity}
              onChange={(e) => setOverlayOpacity(parseFloat(e.target.value))}
              className="w-full h-1 bg-zinc-800 rounded-lg cursor-pointer"
            />
          </div>
        </section>

        {/* Live Drift Simulation */}
        <section className="pt-4 border-t border-zinc-800 space-y-2.5">
          <h3 className="text-[11px] font-mono uppercase tracking-wider text-zinc-400">
            Live Acquisition Drift
          </h3>
          <select
            value={driftType}
            onChange={(e) => {
              const dt = e.target.value as DriftType;
              setDriftType(dt);
              if (dt === 'none') setSeverity(0);
              else if (severity === 0) setSeverity(0.5);
            }}
            className="w-full bg-[#0C0C0F] border border-zinc-800 rounded px-2.5 py-1.5 text-xs text-zinc-200 focus:outline-none focus:border-zinc-600"
          >
            {(Object.keys(DRIFT_LABELS) as DriftType[]).map((k) => (
              <option key={k} value={k}>
                {DRIFT_LABELS[k]}
              </option>
            ))}
          </select>

          {driftType !== 'none' && (
            <div className="space-y-1">
              <div className="flex justify-between text-[11px] font-mono text-zinc-400">
                <span>Severity</span>
                <span className="text-red-400">{Math.round(severity * 100)}%</span>
              </div>
              <input
                type="range"
                min={0}
                max={1}
                step={0.1}
                value={severity}
                onChange={(e) => setSeverity(parseFloat(e.target.value))}
                className="w-full h-1 bg-zinc-800 rounded-lg cursor-pointer"
              />
            </div>
          )}
        </section>

        {/* Live Model Metrics Readout */}
        {activeMetric && (
          <section className="pt-4 border-t border-zinc-800 space-y-2.5">
            <div className="flex items-center justify-between">
              <h3 className="text-[11px] font-mono uppercase tracking-wider text-zinc-400">
                Active Model Quality
              </h3>
              <span className="font-mono text-[10px] text-zinc-500">
                {activeMetric.inference_ms}ms
              </span>
            </div>
            <div className="grid grid-cols-3 gap-2">
              {[
                { k: 'PQ', v: activeMetric.panoptic_quality.toFixed(3) },
                { k: 'AJI', v: activeMetric.aji.toFixed(3) },
                { k: 'Dice', v: activeMetric.dice_score.toFixed(3) },
              ].map((item) => (
                <div
                  key={item.k}
                  className="bg-[#0C0C0F] border border-zinc-800 rounded p-2 text-center"
                >
                  <div className="text-[10px] font-mono text-zinc-500">{item.k}</div>
                  <div className="text-sm font-mono font-semibold text-zinc-100 mt-0.5">
                    {item.v}
                  </div>
                </div>
              ))}
            </div>
            <div className="flex justify-between text-[11px] font-mono text-zinc-500 px-0.5">
              <span>TP: {activeMetric.true_positives}</span>
              <span>Splits: {activeMetric.split_errors}</span>
              <span>Merges: {activeMetric.merge_errors}</span>
            </div>
          </section>
        )}

        {/* Selected Cell Inspector */}
        <section className="pt-4 border-t border-zinc-800 space-y-2.5">
          <h3 className="text-[11px] font-mono uppercase tracking-wider text-zinc-400">
            Selected Cell Telemetry
          </h3>
          {selectedCell ? (
            <div className="bg-[#0C0C0F] border border-zinc-800 rounded p-3 space-y-2.5">
              <div className="flex items-center justify-between">
                <span className="font-mono text-xs font-semibold text-zinc-100">
                  Cell #{selectedCell.cell_id}
                </span>
                <span
                  className={`text-[10px] font-mono uppercase px-2 py-0.5 rounded border ${
                    PHENO_BADGE[selectedCell.phenotype_class] || PHENO_BADGE.normal
                  }`}
                >
                  {selectedCell.phenotype_class}
                </span>
              </div>
              <div className="grid grid-cols-2 gap-y-1.5 gap-x-3 text-[11px] font-mono">
                <div className="flex justify-between">
                  <span className="text-zinc-500">Area</span>
                  <span className="text-zinc-200">{selectedCell.area_um2} um²</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-zinc-500">Eccent.</span>
                  <span className="text-zinc-200">{selectedCell.eccentricity}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-zinc-500">Solidity</span>
                  <span className="text-zinc-200">{selectedCell.solidity}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-zinc-500">NN Dist</span>
                  <span className="text-zinc-200">{selectedCell.nn_distance_px} px</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-blue-400">DAPI</span>
                  <span className="text-zinc-200">{selectedCell.mean_dapi}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-emerald-400">GFP</span>
                  <span className="text-zinc-200">{selectedCell.mean_gfp}</span>
                </div>
                <div className="flex justify-between col-span-2">
                  <span className="text-red-400">TRITC Biomarker</span>
                  <span className="text-zinc-200">{selectedCell.mean_tritc} AU</span>
                </div>
              </div>
            </div>
          ) : (
            <div className="bg-[#0C0C0F] border border-zinc-800/70 rounded p-3 text-xs text-zinc-500">
              Click any segmented nucleus on the canvas to inspect its morphology, fluorescence profile, and spatial distance.
            </div>
          )}
        </section>
      </aside>
    </div>
  );
};
