import React, { useEffect, useState } from 'react';
import { api } from './api';
import { SlideSummary } from './types';
import { ActiveTab, Sidebar } from './components/Sidebar';
import { SlideInspector } from './components/SlideInspector';
import { BenchmarkLab } from './components/BenchmarkLab';
import { CohortExplorer } from './components/CohortExplorer';
import { KnowledgeGraphView } from './components/KnowledgeGraphView';
import { ZarrRegistry } from './components/ZarrRegistry';

export default function App() {
  const [activeTab, setActiveTab] = useState<ActiveTab>('inspector');
  const [slides, setSlides] = useState<SlideSummary[]>([]);
  const [activeSlideId, setActiveSlideId] = useState<string>('');
  const [highlightCellId, setHighlightCellId] = useState<number | null>(null);
  const [apiOnline, setApiOnline] = useState(false);
  const [bootError, setBootError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([api.health(), api.listSlides()])
      .then(([, slideList]) => {
        setApiOnline(true);
        setSlides(slideList);
        if (slideList.length > 0) {
          setActiveSlideId(slideList[0].slide_id);
        }
      })
      .catch((err) => {
        setApiOnline(false);
        setBootError(err instanceof Error ? err.message : 'Unable to reach PhenoLens API');
      });
  }, []);

  const activeSlide = slides.find((s) => s.slide_id === activeSlideId) || slides[0];

  const handleJumpToCell = (slideId: string, cellId: number) => {
    setActiveSlideId(slideId);
    setHighlightCellId(cellId);
    setActiveTab('inspector');
  };

  const handleSlideIngested = (newSlide: SlideSummary) => {
    setSlides((prev) => [...prev, newSlide]);
    setActiveSlideId(newSlide.slide_id);
    setActiveTab('inspector');
  };

  return (
    <div className="flex h-screen w-screen overflow-hidden bg-[#09090B] text-zinc-100">
      <Sidebar
        activeTab={activeTab}
        onSelectTab={setActiveTab}
        slides={slides}
        activeSlideId={activeSlideId}
        onSelectSlide={(id) => {
          setActiveSlideId(id);
          setHighlightCellId(null);
        }}
        apiOnline={apiOnline}
      />

      {!activeSlide ? (
        <main className="flex-1 flex items-center justify-center p-8">
          <div className="max-w-md bg-[#111114] border border-zinc-800 rounded-md p-6 space-y-2 text-center">
            <div className="text-sm font-semibold text-zinc-100">
              {bootError ? 'Backend API Unreachable' : 'Initializing PhenoLens Workspace...'}
            </div>
            <p className="text-xs font-mono text-zinc-400">
              {bootError || 'Connecting to FastAPI & OME-Zarr store on port 8000...'}
            </p>
          </div>
        </main>
      ) : (
        <>
          {activeTab === 'inspector' && (
            <SlideInspector slide={activeSlide} initialHighlightCellId={highlightCellId} />
          )}
          {activeTab === 'benchmark' && <BenchmarkLab slide={activeSlide} />}
          {activeTab === 'cohort' && <CohortExplorer onJumpToCell={handleJumpToCell} />}
          {activeTab === 'kg' && <KnowledgeGraphView />}
          {activeTab === 'registry' && (
            <ZarrRegistry slide={activeSlide} onSlideIngested={handleSlideIngested} />
          )}
        </>
      )}
    </div>
  );
}