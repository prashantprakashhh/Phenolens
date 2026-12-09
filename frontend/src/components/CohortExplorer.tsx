import React, { useEffect, useState } from 'react';
import { Search, ArrowUpRight, Terminal } from 'lucide-react';
import { api } from '../api';
import { CellFeature, SemanticQueryResponse } from '../types';

interface CohortExplorerProps {
  onJumpToCell: (slideId: string, cellId: number) => void;
}

const PRESET_QUERIES = [
  'Find mitotic or apoptotic cells in Paclitaxel treated HeLa slides with high TP53',
  'Show crowded apoptotic cells in Bortezomib with high CASP3',
  'Find hypertrophic cells in RO-5126766 with area > 620',
  'Show all abnormal cells with TRITC > 140',
];

const PHENO_COLOR: Record<string, string> = {
  normal: '#71717A',
  mitotic: '#38BDF8',
  apoptotic: '#EF4444',
  hypertrophic: '#F59E0B',
  biomarker_high: '#10B981',
};

export const CohortExplorer: React.FC<CohortExplorerProps> = ({ onJumpToCell }) => {
  const [query, setQuery] = useState(PRESET_QUERIES[0]);
  const [result, setResult] = useState<SemanticQueryResponse | null>(null);
  const [loading, setLoading] = useState(false);

  const runQuery = async (q: string) => {
    setLoading(true);
    try {
      const res = await api.queryMultimodal(q);
      setResult(res);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    runQuery(PRESET_QUERIES[0]);
  }, []);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (query.trim()) runQuery(query);
  };

  // Scatter plot scaling (Area um2 vs TRITC intensity)
  const cells = result?.matched_cells || [];
  const maxArea = Math.max(120, ...cells.map((c) => c.area_um2));
  const maxTritc = Math.max(240, ...cells.map((c) => c.mean_tritc));

  return (
    <div className="flex-1 h-screen overflow-y-auto bg-[#09090B] p-6 space-y-6">
      <div className="border-b border-zinc-800 pb-4">
        <h1 className="text-lg font-semibold text-zinc-100 tracking-tight">
          Multimodal Phenotype & Cohort Explorer
        </h1>
        <p className="text-xs text-zinc-400 mt-0.5">
          Query across quantitative imaging phenotypes, spatial crowding, compound treatments, and transcriptomic markers (TP53, MKI67, CASP3, VEGFA).
        </p>
      </div>

      {/* Query Bar */}
      <form onSubmit={handleSubmit} className="space-y-3">
        <div className="flex gap-2">
          <div className="relative flex-1">
            <Search className="w-4 h-4 text-zinc-500 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="e.g., Find apoptotic cells in Bortezomib with high CASP3..."
              className="w-full bg-[#111114] border border-zinc-700 rounded pl-9 pr-4 py-2 text-xs text-zinc-100 placeholder-zinc-500 focus:outline-none focus:border-zinc-400"
            />
          </div>
          <button
            type="submit"
            disabled={loading}
            className="px-4 py-2 rounded text-xs font-medium bg-zinc-100 text-zinc-950 hover:bg-white disabled:opacity-50"
          >
            {loading ? 'Querying...' : 'Execute Query'}
          </button>
        </div>

        <div className="flex flex-wrap gap-2">
          {PRESET_QUERIES.map((pq) => (
            <button
              key={pq}
              type="button"
              onClick={() => {
                setQuery(pq);
                runQuery(pq);
              }}
              className="text-[11px] font-mono px-2.5 py-1 rounded bg-[#111114] border border-zinc-800 text-zinc-400 hover:text-zinc-200 hover:border-zinc-600 transition-colors"
            >
              {pq}
            </button>
          ))}
        </div>
      </form>

      {result && (
        <>
          {/* Provenance & Execution Plan */}
          <div className="bg-[#111114] border border-zinc-800 rounded-md p-4 space-y-2.5">
            <div className="flex items-center justify-between">
              <span className="text-[11px] font-mono uppercase tracking-wider text-zinc-400 flex items-center gap-1.5">
                <Terminal className="w-3.5 h-3.5" />
                Executed Query Plan ({result.parsed_intent})
              </span>
              <span className="text-xs font-mono text-emerald-400">{result.summary}</span>
            </div>
            <div className="flex flex-wrap gap-2">
              {result.executed_plan.map((step, i) => (
                <span
                  key={i}
                  className="text-[11px] font-mono px-2 py-1 rounded bg-[#09090B] border border-zinc-800 text-zinc-300"
                >
                  {i + 1}. {step}
                </span>
              ))}
            </div>
          </div>

          {/* Scatter Plot + Matched Cohorts */}
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
            <div className="lg:col-span-2 bg-[#111114] border border-zinc-800 rounded-md p-4">
              <div className="flex items-center justify-between mb-3">
                <h3 className="text-xs font-mono uppercase tracking-wider text-zinc-300">
                  Phenotypic Space: Nuclear Area (um²) vs. TRITC Biomarker (AU)
                </h3>
                <div className="flex items-center gap-3 text-[10px] font-mono text-zinc-400">
                  {Object.entries(PHENO_COLOR).map(([k, col]) => (
                    <span key={k} className="flex items-center gap-1">
                      <span className="w-2 h-2 rounded-full" style={{ backgroundColor: col }} />
                      {k}
                    </span>
                  ))}
                </div>
              </div>

              <svg viewBox="0 0 600 240" className="w-full h-auto bg-[#09090B] rounded border border-zinc-800/80">
                {[0.25, 0.5, 0.75].map((f) => (
                  <g key={f}>
                    <line x1={42} y1={20 + 185 * f} x2={580} y2={20 + 185 * f} stroke="#1F1F24" />
                    <line x1={42 + 538 * f} y1={20} x2={42 + 538 * f} y2={205} stroke="#1F1F24" />
                  </g>
                ))}
                {cells.map((c: CellFeature) => {
                  const cx = 42 + (c.area_um2 / maxArea) * 530;
                  const cy = 205 - (c.mean_tritc / maxTritc) * 180;
                  const fill = PHENO_COLOR[c.phenotype_class] || '#A1A1AA';
                  return (
                    <circle
                      key={`${c.slide_id}-${c.cell_id}`}
                      cx={cx}
                      cy={cy}
                      r="4"
                      fill={fill}
                      fillOpacity="0.85"
                      className="cursor-pointer hover:stroke-white hover:stroke-2"
                      onClick={() => onJumpToCell(c.slide_id, c.cell_id)}
                    >
                      <title>
                        {c.slide_id} Cell #{c.cell_id} ({c.phenotype_class}) · Area: {c.area_um2} um² · TRITC: {c.mean_tritc}
                      </title>
                    </circle>
                  );
                })}
                <text x="310" y="230" textAnchor="middle" fill="#71717A" fontSize="10" fontFamily="JetBrains Mono">
                  Nuclear Area (um²)
                </text>
              </svg>
            </div>

            {/* Matched Slide Transcriptomics */}
            <div className="bg-[#111114] border border-zinc-800 rounded-md p-4 space-y-3">
              <h3 className="text-xs font-mono uppercase tracking-wider text-zinc-300">
                Matched Slides & Transcriptomics
              </h3>
              <div className="space-y-2.5">
                {result.matched_slides.map((s) => (
                  <div key={s.slide_id} className="bg-[#09090B] border border-zinc-800 rounded p-3 space-y-2">
                    <div className="flex justify-between text-xs font-mono">
                      <span className="text-zinc-100 font-semibold">{s.slide_id}</span>
                      <span className="text-zinc-500">{s.cohort.cell_line} · {s.cohort.plate_well}</span>
                    </div>
                    <div className="text-xs text-zinc-300">{s.cohort.compound}</div>
                    <div className="grid grid-cols-4 gap-1 pt-1 border-t border-zinc-800/80 text-[10px] font-mono">
                      {Object.entries(s.cohort.gene_expression).map(([gene, val]) => (
                        <div key={gene} className="text-center bg-zinc-900/70 rounded py-1">
                          <div className="text-zinc-500">{gene}</div>
                          <div className={val >= 2.0 ? 'text-red-400 font-semibold' : 'text-zinc-300'}>
                            {val.toFixed(1)}
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>

          {/* Cell Results Table */}
          <div className="bg-[#111114] border border-zinc-800 rounded-md overflow-hidden">
            <div className="px-4 py-2.5 border-b border-zinc-800 flex justify-between items-center">
              <span className="text-xs font-mono uppercase text-zinc-400">
                Top Matched Cells (showing {Math.min(25, cells.length)} of {result.total_matched_cells})
              </span>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse text-xs font-mono">
                <thead>
                  <tr className="border-b border-zinc-800 text-[11px] text-zinc-500 bg-[#0D0D10]">
                    <th className="py-2 px-4">Slide / Cell</th>
                    <th className="py-2 px-3">Phenotype</th>
                    <th className="py-2 px-3 text-right">Area (um²)</th>
                    <th className="py-2 px-3 text-right">Eccentricity</th>
                    <th className="py-2 px-3 text-right">DAPI</th>
                    <th className="py-2 px-3 text-right">TRITC</th>
                    <th className="py-2 px-3 text-right">NN Dist</th>
                    <th className="py-2 px-4 text-right">Inspect</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-zinc-800/60">
                  {cells.slice(0, 25).map((c) => (
                    <tr key={`${c.slide_id}-${c.cell_id}`} className="hover:bg-zinc-900/60">
                      <td className="py-2 px-4 text-zinc-200">
                        {c.slide_id} · #{c.cell_id}
                      </td>
                      <td className="py-2 px-3">
                        <span
                          className="inline-block w-2 h-2 rounded-full mr-2"
                          style={{ backgroundColor: PHENO_COLOR[c.phenotype_class] || '#A1A1AA' }}
                        />
                        {c.phenotype_class}
                      </td>
                      <td className="py-2 px-3 text-right text-zinc-300">{c.area_um2}</td>
                      <td className="py-2 px-3 text-right text-zinc-300">{c.eccentricity}</td>
                      <td className="py-2 px-3 text-right text-blue-400">{c.mean_dapi}</td>
                      <td className="py-2 px-3 text-right text-red-400">{c.mean_tritc}</td>
                      <td className="py-2 px-3 text-right text-zinc-400">{c.nn_distance_px} px</td>
                      <td className="py-2 px-4 text-right">
                        <button
                          onClick={() => onJumpToCell(c.slide_id, c.cell_id)}
                          className="inline-flex items-center gap-1 text-[11px] text-zinc-300 hover:text-white"
                        >
                          View <ArrowUpRight className="w-3 h-3" />
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
    </div>
  );
};
