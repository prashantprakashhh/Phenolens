import React, { useEffect, useState } from 'react';
import { Play, Loader2, TrendingDown } from 'lucide-react';
import { api } from '../api';
import {
  DriftSweepResponse,
  DriftType,
  ModelName,
  SegmentationMetrics,
  SlideSummary,
} from '../types';

interface BenchmarkLabProps {
  slide: SlideSummary;
}

const MODEL_META: Record<ModelName, { label: string; color: string; stroke: string }> = {
  cellpose_cyto3: { label: 'Cellpose (cyto3)', color: 'text-sky-400', stroke: '#38BDF8' },
  microsam_vit_b: { label: 'MicroSAM (ViT-B)', color: 'text-violet-400', stroke: '#C084FC' },
  unet_2d_baseline: { label: 'UNet-2D Baseline', color: 'text-orange-400', stroke: '#FB923C' },
};

const DRIFT_OPTIONS: Array<{ value: DriftType; label: string; desc: string }> = [
  { value: 'defocus_blur', label: 'Optical Defocus Blur', desc: 'Z-axis PSF widening (sigma 0.6 -> 5.4px)' },
  { value: 'illumination_vignette', label: 'Flat-Field Vignetting', desc: 'Uneven peripheral illumination dropoff' },
  { value: 'shot_noise', label: 'Photon Shot Noise', desc: 'Low-SNR Poisson + sensor readout noise' },
  { value: 'channel_shift', label: 'Chromatic Shift', desc: 'Lateral DAPI/GFP/TRITC registration drift' },
  { value: 'stain_attenuation', label: 'Photobleaching Decay', desc: 'Fluorescence signal attenuation + haze' },
];

export const BenchmarkLab: React.FC<BenchmarkLabProps> = ({ slide }) => {
  const [baseline, setBaseline] = useState<SegmentationMetrics[]>([]);
  const [driftType, setDriftType] = useState<DriftType>('defocus_blur');
  const [sweep, setSweep] = useState<DriftSweepResponse | null>(null);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.getSlideMetrics(slide.slide_id, 'none', 0).then(setBaseline).catch(() => setBaseline([]));
    setSweep(null);
  }, [slide.slide_id]);

  const handleRunSweep = async () => {
    setRunning(true);
    setError(null);
    try {
      const res = await api.runDriftSweep(slide.slide_id, driftType);
      setSweep(res);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Sweep failed');
    } finally {
      setRunning(false);
    }
  };

  // SVG chart dimensions
  const W = 680;
  const H = 260;
  const PAD = { top: 20, right: 24, bottom: 36, left: 48 };
  const plotW = W - PAD.left - PAD.right;
  const plotH = H - PAD.top - PAD.bottom;

  return (
    <div className="flex-1 h-screen overflow-y-auto bg-[#09090B] p-6 space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between border-b border-zinc-800 pb-4">
        <div>
          <h1 className="text-lg font-semibold text-zinc-100 tracking-tight">
            Model Evaluation & Drift Stress-Test Lab
          </h1>
          <p className="text-xs text-zinc-400 mt-0.5">
            Instance-level Hungarian matching (IoU &ge; 0.50) across {slide.name} ({slide.gt_cell_count} GT nuclei)
          </p>
        </div>
        <span className="font-mono text-xs px-2.5 py-1 rounded bg-[#111114] border border-zinc-800 text-zinc-300">
          {slide.slide_id} · {slide.cohort.compound}
        </span>
      </div>

      {/* Baseline Comparison Table */}
      <section className="bg-[#111114] border border-zinc-800 rounded-md overflow-hidden">
        <div className="px-4 py-3 border-b border-zinc-800 flex items-center justify-between">
          <h2 className="text-xs font-mono uppercase tracking-wider text-zinc-300">
            Clean Reference Benchmark (Severity = 0.0)
          </h2>
          <span className="text-[11px] font-mono text-zinc-500">
            Metrics: PQ = SQ &times; RQ · AJI (Kumar et al.)
          </span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="border-b border-zinc-800 text-[11px] font-mono uppercase text-zinc-500 bg-[#0D0D10]">
                <th className="py-2.5 px-4">Model</th>
                <th className="py-2.5 px-3 text-right">PQ</th>
                <th className="py-2.5 px-3 text-right">AJI</th>
                <th className="py-2.5 px-3 text-right">Dice</th>
                <th className="py-2.5 px-3 text-right">F1</th>
                <th className="py-2.5 px-3 text-right">Pred / GT</th>
                <th className="py-2.5 px-3 text-right">Splits</th>
                <th className="py-2.5 px-3 text-right">Merges</th>
                <th className="py-2.5 px-4 text-right">Latency</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-zinc-800/70 text-xs font-mono">
              {baseline.map((m) => {
                const meta = MODEL_META[m.model_name as ModelName];
                return (
                  <tr key={m.model_name} className="hover:bg-zinc-900/50">
                    <td className="py-3 px-4 font-sans font-medium">
                      <span className={meta?.color || 'text-zinc-200'}>
                        {meta?.label || m.model_name}
                      </span>
                    </td>
                    <td className="py-3 px-3 text-right font-semibold text-zinc-100">
                      {m.panoptic_quality.toFixed(3)}
                    </td>
                    <td className="py-3 px-3 text-right text-zinc-300">{m.aji.toFixed(3)}</td>
                    <td className="py-3 px-3 text-right text-zinc-300">{m.dice_score.toFixed(3)}</td>
                    <td className="py-3 px-3 text-right text-zinc-300">{m.f1_score.toFixed(3)}</td>
                    <td className="py-3 px-3 text-right text-zinc-400">
                      {m.pred_count} / {m.gt_count}
                    </td>
                    <td className="py-3 px-3 text-right text-zinc-400">{m.split_errors}</td>
                    <td className="py-3 px-3 text-right text-zinc-400">{m.merge_errors}</td>
                    <td className="py-3 px-4 text-right text-zinc-400">{m.inference_ms} ms</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>

      {/* Synthetic Drift Stress-Test Runner */}
      <section className="bg-[#111114] border border-zinc-800 rounded-md p-5 space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-4 border-b border-zinc-800 pb-4">
          <div>
            <h2 className="text-xs font-mono uppercase tracking-wider text-zinc-200 flex items-center gap-2">
              <TrendingDown className="w-4 h-4 text-red-400" />
              Acquisition Drift Stress-Test Suite
            </h2>
            <p className="text-xs text-zinc-500 mt-1">
              Evaluates all 3 vision models across 6 severity levels (0% to 100%) to measure robustness and AUDC.
            </p>
          </div>

          <div className="flex items-center gap-3">
            <select
              value={driftType}
              onChange={(e) => setDriftType(e.target.value as DriftType)}
              className="bg-[#09090B] border border-zinc-700 rounded px-3 py-1.5 text-xs text-zinc-100 focus:outline-none focus:border-zinc-500"
            >
              {DRIFT_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>

            <button
              onClick={handleRunSweep}
              disabled={running}
              className="inline-flex items-center gap-2 px-4 py-1.5 rounded text-xs font-medium bg-zinc-100 text-zinc-950 hover:bg-white disabled:opacity-50 transition-colors"
            >
              {running ? (
                <>
                  <Loader2 className="w-3.5 h-3.5 animate-spin" />
                  Running Sweep...
                </>
              ) : (
                <>
                  <Play className="w-3.5 h-3.5 fill-current" />
                  Run Drift Sweep
                </>
              )}
            </button>
          </div>
        </div>

        {error && (
          <div className="p-3 rounded border border-red-900 bg-red-950/40 text-xs text-red-300 font-mono">
            {error}
          </div>
        )}

        {sweep ? (
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-5 items-start">
            {/* SVG Degradation Curve */}
            <div className="lg:col-span-2 bg-[#09090B] border border-zinc-800 rounded p-4">
              <div className="flex items-center justify-between mb-3">
                <span className="text-[11px] font-mono uppercase text-zinc-400">
                  Panoptic Quality (PQ) vs. {driftType} Severity
                </span>
                <div className="flex items-center gap-4 text-[11px] font-mono">
                  {sweep.series.map((s) => (
                    <span key={s.model_name} className="flex items-center gap-1.5 text-zinc-300">
                      <span
                        className="w-2.5 h-0.5 inline-block"
                        style={{ backgroundColor: MODEL_META[s.model_name].stroke }}
                      />
                      {MODEL_META[s.model_name].label.split(' ')[0]}
                    </span>
                  ))}
                </div>
              </div>

              <svg viewBox={`0 0 ${W} ${H}`} className="w-full h-auto">
                {/* Horizontal grid lines */}
                {[0.0, 0.25, 0.5, 0.75, 1.0].map((v) => {
                  const y = PAD.top + plotH * (1 - v);
                  return (
                    <g key={v}>
                      <line
                        x1={PAD.left}
                        y1={y}
                        x2={W - PAD.right}
                        y2={y}
                        stroke="#27272A"
                        strokeDasharray="3 3"
                      />
                      <text
                        x={PAD.left - 8}
                        y={y + 4}
                        textAnchor="end"
                        fill="#71717A"
                        fontSize="10"
                        fontFamily="JetBrains Mono, monospace"
                      >
                        {v.toFixed(2)}
                      </text>
                    </g>
                  );
                })}

                {/* X-axis ticks */}
                {[0.0, 0.2, 0.4, 0.6, 0.8, 1.0].map((sev) => {
                  const x = PAD.left + sev * plotW;
                  return (
                    <text
                      key={sev}
                      x={x}
                      y={H - 10}
                      textAnchor="middle"
                      fill="#71717A"
                      fontSize="10"
                      fontFamily="JetBrains Mono, monospace"
                    >
                      {Math.round(sev * 100)}%
                    </text>
                  );
                })}

                {/* Series polylines & data dots */}
                {sweep.series.map((s) => {
                  const stroke = MODEL_META[s.model_name].stroke;
                  const pts = s.points
                    .map((pt) => {
                      const x = PAD.left + pt.severity * plotW;
                      const y = PAD.top + plotH * (1 - pt.metrics.panoptic_quality);
                      return `${x},${y}`;
                    })
                    .join(' ');
                  return (
                    <g key={s.model_name}>
                      <polyline
                        fill="none"
                        stroke={stroke}
                        strokeWidth="2.2"
                        points={pts}
                      />
                      {s.points.map((pt) => {
                        const x = PAD.left + pt.severity * plotW;
                        const y = PAD.top + plotH * (1 - pt.metrics.panoptic_quality);
                        return (
                          <circle
                            key={pt.severity}
                            cx={x}
                            cy={y}
                            r="3.5"
                            fill="#09090B"
                            stroke={stroke}
                            strokeWidth="2"
                          >
                            <title>
                              {s.model_name} @ {Math.round(pt.severity * 100)}%: PQ=
                              {pt.metrics.panoptic_quality.toFixed(3)}, AJI=
                              {pt.metrics.aji.toFixed(3)}
                            </title>
                          </circle>
                        );
                      })}
                    </g>
                  );
                })}
              </svg>
            </div>

            {/* Resilience Summary Cards */}
            <div className="space-y-3">
              {sweep.series
                .slice()
                .sort((a, b) => b.audc_pq - a.audc_pq)
                .map((s, idx) => {
                  const meta = MODEL_META[s.model_name];
                  const last = s.points[s.points.length - 1]?.metrics;
                  return (
                    <div
                      key={s.model_name}
                      className="bg-[#09090B] border border-zinc-800 rounded p-3.5 space-y-2"
                    >
                      <div className="flex items-center justify-between">
                        <span className={`text-xs font-semibold ${meta.color}`}>{meta.label}</span>
                        {idx === 0 && (
                          <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-emerald-950/60 border border-emerald-800 text-emerald-300">
                            MOST ROBUST
                          </span>
                        )}
                      </div>
                      <div className="grid grid-cols-2 gap-2 font-mono text-xs">
                        <div>
                          <div className="text-[10px] text-zinc-500">AUDC (PQ)</div>
                          <div className="text-zinc-100 font-semibold">{s.audc_pq.toFixed(3)}</div>
                        </div>
                        <div>
                          <div className="text-[10px] text-zinc-500">Resilience</div>
                          <div className="text-zinc-100 font-semibold">
                            {(s.resilience_score * 100).toFixed(1)}%
                          </div>
                        </div>
                      </div>
                      {last && (
                        <div className="text-[11px] font-mono text-zinc-500 pt-1 border-t border-zinc-800/80 flex justify-between">
                          <span>@ 100% Drift PQ: {last.panoptic_quality.toFixed(3)}</span>
                          <span>Merges: {last.merge_errors}</span>
                        </div>
                      )}
                    </div>
                  );
                })}
            </div>
          </div>
        ) : (
          <div className="bg-[#09090B] border border-dashed border-zinc-800 rounded p-10 text-center space-y-2">
            <div className="text-xs font-mono text-zinc-400">
              Select a microscopy perturbation above and click <strong className="text-zinc-200">Run Drift Sweep</strong>.
            </div>
            <div className="text-[11px] text-zinc-500">
              {DRIFT_OPTIONS.find((d) => d.value === driftType)?.desc}
            </div>
          </div>
        )}
      </section>
    </div>
  );
};
