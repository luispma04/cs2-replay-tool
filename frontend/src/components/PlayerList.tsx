/**
 * PlayerList — Sidebar listing all players across loaded demos.
 * Clicking a player loads their rounds for the Player View overlay.
 */

import { useAppStore } from '../stores/useAppStore';

export default function PlayerList() {
  const {
    allPlayers,
    selectedPlayer,
    selectedSide,
    setSelectedSide,
    playerViewLoading,
    loadPlayerView,
    playerViewData,
  } = useAppStore();

  if (allPlayers.length === 0) {
    return (
      <div className="player-list">
        <h3>Players</h3>
        <p className="no-data">Load a demo first</p>
      </div>
    );
  }

  return (
    <div className="player-list">
      <h3>Players</h3>
      <div className="side-filter">
        {(['both', 't', 'ct'] as const).map((s) => (
          <button
            key={s}
            className={`side-btn ${s} ${selectedSide === s ? 'active' : ''}`}
            onClick={() => setSelectedSide(s)}
          >
            {s === 'both' ? 'Both' : s.toUpperCase()}
          </button>
        ))}
      </div>
      <div className="player-buttons">
        {allPlayers.map((name) => {
          const isSelected = selectedPlayer === name;
          const roundCount = playerViewData?.player_name === name
            ? playerViewData.rounds.length
            : null;

          return (
            <button
              key={name}
              className={`player-btn ${isSelected ? 'selected' : ''}`}
              onClick={() => loadPlayerView(name)}
              disabled={playerViewLoading}
              title={roundCount != null ? `${roundCount} rounds` : name}
            >
              <span className="player-btn-name">{name}</span>
              {roundCount != null && (
                <span className="player-btn-rounds">{roundCount}r</span>
              )}
            </button>
          );
        })}
      </div>
      {playerViewLoading && (
        <div className="player-loading">
          <div className="spinner small" />
          <span>Loading rounds...</span>
        </div>
      )}
    </div>
  );
}
