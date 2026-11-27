/**
 * TopBar — Navigation bar with view mode tabs and demo info.
 */

import { useAppStore, type ViewMode } from '../stores/useAppStore';

const TABS: { mode: ViewMode; label: string }[] = [
  { mode: 'round', label: 'Round Replay' },
  { mode: 'player', label: 'Player View' },
  { mode: 'stats', label: 'Statistics' },
];

export default function TopBar() {
  const { demos, demoInfo, viewMode, setViewMode, mapName } = useAppStore();

  const totalRounds = demos.reduce((sum, d) => sum + d.rounds.length, 0);

  return (
    <header className="top-bar">
      <div className="app-title">CS2 Replay Tool</div>
      {demoInfo && (
        <>
          <nav className="view-tabs">
            {TABS.map((tab) => (
              <button
                key={tab.mode}
                className={`tab-btn ${viewMode === tab.mode ? 'active' : ''}`}
                onClick={() => setViewMode(tab.mode)}
              >
                {tab.label}
              </button>
            ))}
          </nav>
          <div className="demo-meta">
            {(mapName ?? demoInfo.map_name).replace('de_', '').toUpperCase()}
            {' · '}
            {demos.length > 1
              ? `${demos.length} demos · ${totalRounds} rounds`
              : `${totalRounds} rounds`}
          </div>
        </>
      )}
    </header>
  );
}
