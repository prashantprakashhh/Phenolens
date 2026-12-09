import React, { useEffect, useState } from 'react';
import { Database, Plus, Loader2 } from 'lucide-react';
import { api } from '../api';
import { SlideSummary, ZarrMetadataResponse } from '../types';

interface ZarrRegistryProps {
  slide: SlideSummary;
  onSlideIngested: (newSlide: SlideSummary) => void;
}

export const ZarrRegistry: React.FC<ZarrRegistryProps> = ({ slide, onSlideIngested }) => {
  const [meta, setMeta] = useState<ZarrMetadataResponse | null>(null);
  const [ingesting, setIngesting] = useState(false);

  const [name, setName] = useState('HeLa_RO5126766_200nM_E03');
  const [compound, setCompound] = useState('RO-5126766 (RAF/MEK)');
  const [cellLine, setCellLine] = useState('HeLa');
  const [well, setWell] = useState('E03');
  const [density, setDensity] = useState<'low' | 'medium' | 'high'>('high');

  useEffect(() => {
    api.getZarrMetadata(slide.slide_id).then(setMeta).catch(() => setMeta(null));
  }, [slide.slide_id]);

  const handleIngest = async (e: React.FormEvent) => {
    e.preventDefault();
    setIngesting(true);
    try {
      const created = await api.ingestSlide({
        name,
        compound,
        concentration_nm: 200,
        cell_line: cellLine,
        timepoint_hr: 24,
        plate_well: well,
        donor_batch: 'BATCH-2026-Q4',
        cell_density: density,
      });
      onSlideIngested(created);
    } finally {
      setIngesting(false);
    }
  };

  return (
    <div className="flex-1 h-screen overflow-y-auto bg-[#09090B] p-6 space-y-6">
      <div className="border-b border-zinc-800 pb-4">
        <h1 className="text-lg font-semibold text-zinc-100 tracking-tight">
          OME-Zarr Multiscale Store & Ingestion Pipeline
        </h1>
        <p className="text-xs text-zinc-400 mt-0.5">
          Inspect OME-NGFF v0.4 chunked pyramid metadata and trigger new slide ingestion + 3-model CV indexing.
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* OME-Zarr Pyramid Inspector */}
        <section className="bg-[#111114] border border-zinc-800 rounded-md p-5 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-xs font-mono uppercase tracking-wider text-zinc-300 flex items-center gap-2">
              <Database className="w-3.5 h-3.5" />
              OME-NGFF Pyramid Descriptor ({slide.slide_id})
            </h2>
            {meta && (
              <span className="text-[11px] font-mono text-zinc-400">
                {(meta.total_bytes / 1024).toFixed(1)} KB on disk
              </span>
            )}
          </div>

          {meta ? (
            <div className="space-y-4">
              <div className="grid grid-cols-2 gap-3 text-xs font-mono">
                <div className="bg-[#09090B] border border-zinc-800 rounded p-2.5">
                  <div className="text-[10px] text-zinc-500">NGFF SPEC</div>
                  <div className="text-zinc-100 mt-0.5">v{meta.ome_ngff_version}</div>
                </div>
                <div className="bg-[#09090B] border border-zinc-800 rounded p-2.5">
                  <div className="text-[10px] text-zinc-500">CHUNK SHAPE (C, Y, X)</div>
                  <div className="text-zinc-100 mt-0.5">[{meta.chunk_shape.join(', ')}]</div>
                </div>
                <div className="bg-[#09090B] border border-zinc-800 rounded p-2.5">
                  <div className="text-[10px] text-zinc-500">DTYPE</div>
                  <div className="text-zinc-100 mt-0.5">{meta.dtype}</div>
                </div>
                <div className="bg-[#09090B] border border-zinc-800 rounded p-2.5">
                  <div className="text-[10px] text-zinc-500">COMPRESSOR</div>
                  <div className="text-zinc-100 mt-0.5">{meta.compressor}</div>
                </div>
              </div>

              <div className="space-y-2">
                <div className="text-[11px] font-mono uppercase text-zinc-500">
                  Resolution Pyramid Levels
                </div>
                <table className="w-full text-xs font-mono border border-zinc-800 rounded overflow-hidden">
                  <thead className="bg-[#09090B] text-zinc-500">
                    <tr>
                      <th className="py-2 px-3 text-left">Level</th>
                      <th className="py-2 px-3 text-left">Shape (C, Y, X)</th>
                      <th className="py-2 px-3 text-right">Pixel Size (um)</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-zinc-800/80">
                    {meta.datasets.map((ds) => (
                      <tr key={ds.path}>
                        <td className="py-2 px-3 text-zinc-200">/{ds.path}</td>
                        <td className="py-2 px-3 text-zinc-300">[{ds.shape.join(' x ')}]</td>
                        <td className="py-2 px-3 text-right text-zinc-400">
                          {ds.coordinateTransformations[0]?.scale[1]?.toFixed(3)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          ) : (
            <div className="text-xs font-mono text-zinc-500">Loading OME-Zarr metadata...</div>
          )}
        </section>

        {/* Ingest New Slide Form */}
        <section className="bg-[#111114] border border-zinc-800 rounded-md p-5 space-y-4">
          <h2 className="text-xs font-mono uppercase tracking-wider text-zinc-300 flex items-center gap-2">
            <Plus className="w-3.5 h-3.5" />
            Ingest & Index New Microscopy Slide
          </h2>
          <p className="text-xs text-zinc-500">
            Generates a 3-channel (DAPI/GFP/TRITC) acquisition stack, writes a 3-level OME-Zarr pyramid, runs Cellpose + MicroSAM + UNet-2D, and indexes cell features.
          </p>

          <form onSubmit={handleIngest} className="space-y-3 text-xs">
            <div>
              <label className="block text-[11px] font-mono text-zinc-400 mb-1">Slide Identifier</label>
              <input
                value={name}
                onChange={(e) => setName(e.target.value)}
                required
                className="w-full bg-[#09090B] border border-zinc-800 rounded px-3 py-2 text-zinc-100 focus:outline-none focus:border-zinc-600"
              />
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-[11px] font-mono text-zinc-400 mb-1">Compound</label>
                <select
                  value={compound}
                  onChange={(e) => setCompound(e.target.value)}
                  className="w-full bg-[#09090B] border border-zinc-800 rounded px-3 py-2 text-zinc-100"
                >
                  <option value="Control DMSO">Control DMSO</option>
                  <option value="Paclitaxel 50nM">Paclitaxel 50nM</option>
                  <option value="Bortezomib 20nM">Bortezomib 20nM</option>
                  <option value="RO-5126766 (RAF/MEK)">RO-5126766 (RAF/MEK)</option>
                </select>
              </div>
              <div>
                <label className="block text-[11px] font-mono text-zinc-400 mb-1">Cell Line</label>
                <select
                  value={cellLine}
                  onChange={(e) => setCellLine(e.target.value)}
                  className="w-full bg-[#09090B] border border-zinc-800 rounded px-3 py-2 text-zinc-100"
                >
                  <option value="HeLa">HeLa</option>
                  <option value="A549">A549</option>
                  <option value="U2OS">U2OS</option>
                </select>
              </div>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-[11px] font-mono text-zinc-400 mb-1">Plate Well</label>
                <input
                  value={well}
                  onChange={(e) => setWell(e.target.value)}
                  className="w-full bg-[#09090B] border border-zinc-800 rounded px-3 py-2 text-zinc-100 font-mono"
                />
              </div>
              <div>
                <label className="block text-[11px] font-mono text-zinc-400 mb-1">Cell Density</label>
                <select
                  value={density}
                  onChange={(e) => setDensity(e.target.value as 'low' | 'medium' | 'high')}
                  className="w-full bg-[#09090B] border border-zinc-800 rounded px-3 py-2 text-zinc-100"
                >
                  <option value="low">Low (~34 cells)</option>
                  <option value="medium">Medium (~56 cells)</option>
                  <option value="high">High (~82 cells)</option>
                </select>
              </div>
            </div>

            <button
              type="submit"
              disabled={ingesting}
              className="w-full mt-2 inline-flex items-center justify-center gap-2 px-4 py-2 rounded font-medium bg-zinc-100 text-zinc-950 hover:bg-white disabled:opacity-50"
            >
              {ingesting ? (
                <>
                  <Loader2 className="w-3.5 h-3.5 animate-spin" />
                  Writing OME-Zarr & Running Models...
                </>
              ) : (
                'Ingest & Index Slide'
              )}
            </button>
          </form>
        </section>
      </div>
    </div>
  );
};
