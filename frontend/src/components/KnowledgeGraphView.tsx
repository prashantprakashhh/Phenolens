import React, { useEffect, useState } from 'react';
import { Play, Download, Share2, Loader2 } from 'lucide-react';
import { api } from '../api';

export const KnowledgeGraphView: React.FC = () => {
  const [tripleCount, setTripleCount] = useState<number>(0);
  const [presets, setPresets] = useState<Array<{ title: string; query: string }>>([]);
  const [sparql, setSparql] = useState<string>('');
  const [result, setResult] = useState<{
    columns: string[];
    rows: Array<Record<string, string>>;
    row_count: number;
  } | null>(null);
  const [lastRunMs, setLastRunMs] = useState<number | null>(null);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const execute = async (q: string) => {
    setRunning(true);
    setError(null);
    const t0 = performance.now();
    try {
      const res = await api.runSparql(q);
      setResult(res);
      setLastRunMs(Math.max(1, Math.round(performance.now() - t0)));
    } catch (e) {
      setError(e instanceof Error ? e.message : 'SPARQL execution failed');
    } finally {
      setRunning(false);
    }
  };

  useEffect(() => {
    let cancelled = false;
    api
      .getKgSummary()
      .then((data) => {
        if (cancelled) return;
        setTripleCount(data.triple_count);
        setPresets(data.presets);
        if (data.presets.length > 0) {
          setSparql(data.presets[0].query);
        }
      })
      .catch((e) => {
        if (cancelled) return;
        setError(e instanceof Error ? e.message : 'Failed to load Knowledge Graph summary');
      });
    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <div className="flex-1 h-screen overflow-y-auto bg-[#09090B] p-6 space-y-6">
      <div className="flex items-center justify-between border-b border-zinc-800 pb-4">
        <div>
          <h1 className="text-lg font-semibold text-zinc-100 tracking-tight">
            Multimodal Knowledge Graph (RDF / SPARQL 1.1)
          </h1>
          <p className="text-xs text-zinc-400 mt-0.5">
            Semantic layer fusing OME-Zarr slides, compound pathways, transcriptomics, single-cell phenotypes, and CV model provenance.
          </p>
        </div>
        <div className="flex items-center gap-3">
          <span className="font-mono text-xs px-2.5 py-1 rounded bg-[#111114] border border-zinc-800 text-zinc-300">
            {tripleCount.toLocaleString()} RDF Triples
          </span>
          <a
            href={api.kgExportUrl()}
            download="phenolens_kg.ttl"
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded text-xs font-mono bg-[#111114] border border-zinc-700 text-zinc-200 hover:bg-zinc-800"
          >
            <Download className="w-3.5 h-3.5" />
            Export .TTL
          </a>
        </div>
      </div>

      {/* Ontology Concept View */}
      <section className="bg-[#111114] border border-zinc-800 rounded-md p-4 space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-xs font-mono uppercase tracking-wider text-zinc-300 flex items-center gap-2">
            <Share2 className="w-3.5 h-3.5" />
            Ontology Concept Schema (pheno: + prov:)
          </h2>
          <span className="text-[11px] font-mono text-zinc-500">
            Namespace: https://phenolens.bio/ontology#
          </span>
        </div>

        <svg viewBox="0 0 820 175" className="w-full h-auto bg-[#09090B] rounded border border-zinc-800/80">
          <defs>
            <marker id="arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
              <path d="M 0 1 L 10 5 L 0 9 z" fill="#52525B" />
            </marker>
          </defs>

          {/* Edges */}
          <line x1="150" y1="88" x2="255" y2="42" stroke="#52525B" strokeWidth="1.5" markerEnd="url(#arrow)" />
          <line x1="150" y1="88" x2="255" y2="88" stroke="#52525B" strokeWidth="1.5" markerEnd="url(#arrow)" />
          <line x1="150" y1="88" x2="255" y2="136" stroke="#52525B" strokeWidth="1.5" markerEnd="url(#arrow)" />
          <line x1="405" y1="42" x2="500" y2="42" stroke="#52525B" strokeWidth="1.5" markerEnd="url(#arrow)" />
          <path d="M 653 88 L 620 88 L 620 165 L 85 165 L 85 113" fill="none" stroke="#52525B" strokeWidth="1.5" markerEnd="url(#arrow)" />

          {/* Nodes */}
          {[
            { x: 20, y: 66, w: 130, h: 44, title: 'pheno:Slide', sub: 'OME-Zarr · Well', stroke: '#38BDF8' },
            { x: 258, y: 20, w: 146, h: 44, title: 'pheno:Compound', sub: 'Drug Perturbation', stroke: '#F59E0B' },
            { x: 503, y: 20, w: 146, h: 44, title: 'pheno:Pathway', sub: 'MAPK / Apoptosis', stroke: '#EF4444' },
            { x: 258, y: 66, w: 146, h: 44, title: 'pheno:Transcriptome', sub: 'TP53 · CASP3 · MKI67', stroke: '#10B981' },
            { x: 258, y: 114, w: 146, h: 44, title: 'pheno:CellInstance', sub: 'Area · TRITC · Class', stroke: '#A1A1AA' },
            { x: 653, y: 66, w: 146, h: 44, title: 'pheno:SegRun', sub: 'Model · PQ · AJI · QC', stroke: '#C084FC' },
          ].map((n) => (
            <g key={n.title}>
              <rect x={n.x} y={n.y} width={n.w} height={n.h} rx="4" fill="#111114" stroke={n.stroke} strokeWidth="1.2" />
              <text x={n.x + n.w / 2} y={n.y + 19} textAnchor="middle" fill="#F4F4F5" fontSize="11" fontFamily="JetBrains Mono">
                {n.title}
              </text>
              <text x={n.x + n.w / 2} y={n.y + 34} textAnchor="middle" fill="#71717A" fontSize="9.5" fontFamily="Inter">
                {n.sub}
              </text>
            </g>
          ))}
        </svg>
      </section>

      {/* Preset SPARQL Buttons + Editor */}
      <section className="bg-[#111114] border border-zinc-800 rounded-md p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap gap-2">
            {presets.map((p) => {
              const isSelected = sparql === p.query;
              return (
                <button
                  key={p.title}
                  onClick={() => {
                    setSparql(p.query);
                    setError(null);
                  }}
                  className={`text-[11px] font-mono px-2.5 py-1 rounded bg-[#09090B] border transition-colors ${
                    isSelected
                      ? 'border-zinc-400 text-zinc-100'
                      : 'border-zinc-800 text-zinc-300 hover:border-zinc-500'
                  }`}
                >
                  {p.title}
                </button>
              );
            })}
          </div>
          <button
            onClick={() => execute(sparql)}
            disabled={running || !sparql.trim()}
            className="inline-flex items-center gap-1.5 px-4 py-1.5 rounded text-xs font-medium bg-zinc-100 text-zinc-950 hover:bg-white disabled:opacity-50"
          >
            {running ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Play className="w-3.5 h-3.5 fill-current" />}
            Run SPARQL
          </button>
        </div>

        <textarea
          value={sparql}
          onChange={(e) => setSparql(e.target.value)}
          rows={8}
          spellCheck={false}
          className="w-full bg-[#09090B] border border-zinc-800 rounded p-3 font-mono text-xs text-zinc-200 focus:outline-none focus:border-zinc-600"
        />

        {error && (
          <div className="p-2.5 rounded border border-red-900 bg-red-950/40 text-xs font-mono text-red-300">
            {error}
          </div>
        )}
      </section>

      {/* SPARQL Results Table */}
      {result ? (
        <section className="bg-[#111114] border border-zinc-800 rounded-md overflow-hidden">
          <div className="px-4 py-2.5 border-b border-zinc-800 flex justify-between items-center text-xs font-mono text-zinc-400">
            <span>SPARQL Bindings</span>
            <span>
              {result.row_count} row(s)
              {lastRunMs !== null ? ` · ${lastRunMs} ms` : ''}
            </span>
          </div>
          {result.rows.length === 0 ? (
            <div className="px-4 py-6 text-center text-xs font-mono text-zinc-500">
              Query succeeded with 0 matching rows.
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse text-xs font-mono">
                <thead>
                  <tr className="border-b border-zinc-800 bg-[#0D0D10] text-zinc-500">
                    {result.columns.map((c) => (
                      <th key={c} className="py-2 px-4">?{c}</th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-zinc-800/60">
                  {result.rows.map((row, i) => (
                    <tr key={i} className="hover:bg-zinc-900/50">
                      {result.columns.map((c) => (
                        <td key={c} className="py-2 px-4 text-zinc-200">{row[c]}</td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      ) : (
        <section className="bg-[#111114] border border-dashed border-zinc-800 rounded-md px-4 py-6 text-center text-xs font-mono text-zinc-500">
          Select a preset or edit the query above, then click <span className="text-zinc-300">Run SPARQL</span> to execute.
        </section>
      )}
    </div>
  );
};