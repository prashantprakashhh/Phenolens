import React from 'react';
import { Microscope, Activity, Database, Search, Layers, Share2 } from 'lucide-react';
import { SlideSummary } from '../types';

export type ActiveTab = 'inspector' | 'benchmark' | 'cohort' | 'kg' | 'registry';

interface SidebarProps {
  activeTab: ActiveTab;
  onSelectTab: (tab: ActiveTab) => void;
  slides: SlideSummary[];
  activeSlideId: string;
  onSelectSlide: (id: string) => void;
  apiOnline: boolean;
}

const NAV_ITEMS: Array<{ id: ActiveTab; label: string; icon: React.ComponentType<{ className?: string }> }> = [
  { id: 'inspector', label: 'Slide Inspector', icon: Microscope },
  { id: 'benchmark', label: 'Benchmark & Drift', icon: Activity },
  { id: 'cohort', label: 'Cohort Explorer', icon: Search },
  { id: 'kg', label: 'Knowledge Graph', icon: Share2 },
  { id: 'registry', label: 'OME-Zarr Store', icon: Database },
];

export const Sidebar: React.FC<SidebarProps> = ({
  activeTab,
  onSelectTab,
  slides,
  activeSlideId,
  onSelectSlide,
  apiOnline,
}) => {
  return (
    <aside className="w-64 shrink-0 border-r border-zinc-800 bg-[#111114] flex flex-col h-screen select-none">
      {/* Brand Header */}
      <div className="px-4 py-4 border-b border-zinc-800 flex items-center justify-between">
        <div className="flex items-center gap-2.5">
          <svg width="24" height="24" viewBox="0 0 24 24" fill="none" aria-label="PhenoLens Logo">
            <rect x="2" y="2" width="20" height="20" rx="4" stroke="#E4E4E7" strokeWidth="1.5" />
            <circle cx="12" cy="12" r="5" stroke="#E4E4E7" strokeWidth="1.5" />
            <circle cx="12" cy="12" r="1.75" fill="#EF4444" />
            <line x1="12" y1="2" x2="12" y2="5" stroke="#52525B" strokeWidth="1.5" />
            <line x1="12" y1="19" x2="12" y2="22" stroke="#52525B" strokeWidth="1.5" />
            <line x1="2" y1="12" x2="5" y2="12" stroke="#52525B" strokeWidth="1.5" />
            <line x1="19" y1="12" x2="22" y2="12" stroke="#52525B" strokeWidth="1.5" />
          </svg>
          <div>
            <div className="text-sm font-semibold tracking-tight text-zinc-100 leading-none">
              PhenoLens
            </div>
            <div className="text-[10px] font-mono text-zinc-500 mt-1 tracking-wider uppercase">
              Bioimaging AI v1.0
            </div>
          </div>
        </div>
        <span
          title={apiOnline ? 'API Connected' : 'API Offline'}
          className={`inline-flex items-center gap-1.5 text-[10px] font-mono px-2 py-0.5 rounded border ${
            apiOnline
              ? 'border-emerald-900/70 bg-emerald-950/40 text-emerald-400'
              : 'border-red-900/70 bg-red-950/40 text-red-400'
          }`}
        >
          <span className={`w-1.5 h-1.5 rounded-full ${apiOnline ? 'bg-emerald-400' : 'bg-red-400'}`} />
          {apiOnline ? 'LIVE' : 'DOWN'}
        </span>
      </div>

      {/* Primary Workspace Navigation */}
      <nav className="p-2.5 space-y-0.5 border-b border-zinc-800">
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          const active = activeTab === item.id;
          return (
            <button
              key={item.id}
              onClick={() => onSelectTab(item.id)}
              className={`w-full flex items-center gap-2.5 px-3 py-2 rounded text-xs font-medium transition-colors ${
                active
                  ? 'bg-zinc-800/90 text-zinc-100 border border-zinc-700/80'
                  : 'text-zinc-400 hover:text-zinc-200 hover:bg-zinc-900 border border-transparent'
              }`}
            >
              <Icon className="w-3.5 h-3.5 shrink-0" />
              <span>{item.label}</span>
            </button>
          );
        })}
      </nav>

      {/* Active Slide Cohort List */}
      <div className="flex-1 overflow-y-auto p-3">
        <div className="flex items-center justify-between px-1 mb-2">
          <span className="text-[10px] font-mono uppercase tracking-wider text-zinc-500 flex items-center gap-1.5">
            <Layers className="w-3 h-3" />
            Indexed Slides ({slides.length})
          </span>
        </div>

        <div className="space-y-1.5">
          {slides.map((s) => {
            const selected = s.slide_id === activeSlideId;
            return (
              <button
                key={s.slide_id}
                onClick={() => onSelectSlide(s.slide_id)}
                className={`w-full text-left p-2.5 rounded border transition-colors ${
                  selected
                    ? 'bg-zinc-900 border-zinc-600 text-zinc-100'
                    : 'bg-[#0C0C0F] border-zinc-800/80 text-zinc-400 hover:border-zinc-700 hover:text-zinc-200'
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono text-[11px] font-semibold text-zinc-200">
                    {s.slide_id}
                  </span>
                  <span className="font-mono text-[10px] text-zinc-500">
                    Well {s.cohort.plate_well}
                  </span>
                </div>
                <div className="text-xs font-medium truncate mt-0.5 text-zinc-300">
                  {s.cohort.compound}
                </div>
                <div className="flex items-center justify-between mt-1.5 text-[10px] font-mono text-zinc-500">
                  <span>{s.cohort.cell_line} · {s.cohort.timepoint_hr}h</span>
                  <span>{s.gt_cell_count} cells</span>
                </div>
              </button>
            );
          })}
        </div>
      </div>

      {/* Footer Specs */}
      <div className="px-4 py-3 border-t border-zinc-800 text-[10px] font-mono text-zinc-500 space-y-1">
        <div className="flex justify-between">
          <span>FORMAT</span>
          <span className="text-zinc-300">OME-NGFF 0.4</span>
        </div>
        <div className="flex justify-between">
          <span>MODELS</span>
          <span className="text-zinc-300">Cellpose · SAM · UNet</span>
        </div>
      </div>
    </aside>
  );
};