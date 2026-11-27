/**
 * App — Root component.
 */

import { useAppStore } from './stores/useAppStore';
import TopBar from './components/TopBar';
import DemoLoader from './components/DemoLoader';
import RoundList from './components/RoundList';
import RadarCanvas from './components/RadarCanvas';
import PlayerViewRadar from './components/PlayerViewRadar';
import PlaybackControls from './components/PlaybackControls';
import KillFeed from './components/KillFeed';
import PlayerList from './components/PlayerList';
import PlayerViewKillFeed from './components/PlayerViewKillFeed';
import DraggableHUD from './components/DraggableHUD';
import StatsView from './components/StatsView';
import { useState, useRef, useEffect, useCallback } from 'react';

const SIDEBAR_MIN = 180;
const SIDEBAR_MAX = 500;
const SIDEBAR_DEFAULT = 260;

export default function App() {
  const { demoInfo, viewMode, loading } = useAppStore();

  const [sidebarWidth, setSidebarWidth] = useState(SIDEBAR_DEFAULT);
  const isResizing = useRef(false);
  const startX = useRef(0);
  const startWidth = useRef(SIDEBAR_DEFAULT);
  const hudContainerRef = useRef<HTMLDivElement>(null);

  const handleResizeMouseDown = useCallback((e: React.MouseEvent) => {
    isResizing.current = true;
    startX.current = e.clientX;
    startWidth.current = sidebarWidth;
    e.preventDefault();
  }, [sidebarWidth]);

  useEffect(() => {
    const onMouseMove = (e: MouseEvent) => {
      if (!isResizing.current) return;
      const delta = e.clientX - startX.current;
      const newWidth = Math.max(SIDEBAR_MIN, Math.min(SIDEBAR_MAX, startWidth.current + delta));
      setSidebarWidth(newWidth);
    };
    const onMouseUp = () => { isResizing.current = false; };
    window.addEventListener('mousemove', onMouseMove);
    window.addEventListener('mouseup', onMouseUp);
    return () => {
      window.removeEventListener('mousemove', onMouseMove);
      window.removeEventListener('mouseup', onMouseUp);
    };
  }, []);

  const resizeHandle = <div className="sidebar-resize-handle" onMouseDown={handleResizeMouseDown} />;

  return (
    <div className="app-root" style={{ '--sidebar-w': `${sidebarWidth}px` } as React.CSSProperties}>
      <TopBar />

      {!demoInfo && !loading && (
        <div className="welcome-screen">
          <h1>CS2 Replay Tool</h1>
          <p>Load a .dem file to get started</p>
          <DemoLoader />
        </div>
      )}

      {loading && (
        <div className="loading-screen">
          <div className="spinner" />
          <p>Parsing demo file...</p>
        </div>
      )}

      {demoInfo && viewMode === 'round' && (
        <div className="round-view">
          {/* Sidebar: rounds + killfeed */}
          <aside className="sidebar">
            <DemoLoader />
            <RoundList />
            <KillFeed />
            {resizeHandle}
          </aside>

          {/* Main content: T-HUD | radar | CT-HUD, then controls below */}
          <main className="radar-area" ref={hudContainerRef}>
            <div className="radar-column">
              <div className="radar-with-huds">
                <DraggableHUD side="t" containerRef={hudContainerRef} />
                <RadarCanvas />
                <DraggableHUD side="ct" containerRef={hudContainerRef} />
              </div>
              <PlaybackControls />
            </div>
          </main>
        </div>
      )}

      {demoInfo && viewMode === 'player' && (
        <div className="player-view">
          <aside className="sidebar">
            <DemoLoader />
            <PlayerList />
            <PlayerViewKillFeed />
            {resizeHandle}
          </aside>
          <main className="radar-area">
            <PlayerViewRadar />
            <PlaybackControls mode="player" />
          </main>
        </div>
      )}

      {demoInfo && viewMode === 'stats' && (
        <div className="stats-view">
          <aside className="sidebar">
            <DemoLoader />
            {resizeHandle}
          </aside>
          <main className="stats-main">
            <StatsView demoIndex={0} />
          </main>
        </div>
      )}
    </div>
  );
}
