/**
 * StatsView.tsx — Statistics tab main view.
 *
 * Shows:
 *  - Scoreboard table (K/A/D/ADR/KAST/Swing/Rating)
 *  - Round Swing overview (per-player average swing bar chart)
 */

import { useEffect, useState, useCallback } from 'react';
import type { Scoreboard, RoundSwingData, PlayerScoreboardStats } from '../types/demo';
import * as api from '../api/client';
import RoundSwingTimeline from './RoundSwingTimeline';

interface Props {
  demoIndex?: number;
}

export default function StatsView({ demoIndex = 0 }: Props) {
  const [scoreboard, setScoreboard] = useState<Scoreboard | null>(null);
  const [swingData, setSwingData] = useState<RoundSwingData[] | null>(null);
  const [selectedRound, setSelectedRound] = useState<RoundSwingData | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadStats = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [sb, swing] = await Promise.all([
        api.getScoreboard(demoIndex),
        api.getAllRoundSwing(demoIndex),
      ]);
      setScoreboard(sb);
      setSwingData(swing);
      setSelectedRound(null);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : 'Failed to load statistics');
    } finally {
      setLoading(false);
    }
  }, [demoIndex]);

  useEffect(() => { loadStats(); }, [loadStats]);

  if (loading) {
    return (
      <div className="stats-loading">
        <div className="spinner" />
        <p>Computing statistics…</p>
      </div>
    );
  }

  if (error) {
    return (
      <div className="stats-error">
        <p>Error: {error}</p>
        <button onClick={loadStats}>Retry</button>
      </div>
    );
  }

  if (!scoreboard) return null;

  // Split players by side
  const ctPlayers = scoreboard.players.filter(p => p.team_side === 'ct');
  const tPlayers  = scoreboard.players.filter(p => p.team_side === 't');

  return (
    <div className="stats-view-inner">
      {/* ── Scoreboard ─────────────────────────────────────────────────── */}
      <section className="stats-section">
        <h2 className="stats-section-title">Scoreboard</h2>
        <ScoreboardTable players={ctPlayers} side="ct" />
        <ScoreboardTable players={tPlayers}  side="t"  />
      </section>

      {/* ── Round Swing overview ────────────────────────────────────────── */}
      {swingData && swingData.length > 0 && (
        <section className="stats-section">
          <h2 className="stats-section-title">Round Swing Overview</h2>
          <p className="stats-section-subtitle">
            Average team-signed win-probability swing per round (%-points). Higher is better.
          </p>
          <SwingOverview scoreboard={scoreboard} />

          <h3 className="stats-section-subtitle" style={{ marginTop: 16 }}>
            Round-by-round win probability — click a round to inspect
          </h3>
          <RoundButtonGrid
            swingData={swingData}
            selected={selectedRound}
            onSelect={setSelectedRound}
          />

          {selectedRound && (
            <RoundSwingTimeline data={selectedRound} />
          )}
        </section>
      )}
    </div>
  );
}


// ─── Scoreboard Table ─────────────────────────────────────────────────────────

function ScoreboardTable({
  players,
  side,
}: {
  players: PlayerScoreboardStats[];
  side: 'ct' | 't';
}) {
  if (players.length === 0) return null;

  const sideLabel = side === 'ct' ? 'CT' : 'T';
  const sideColor = side === 'ct' ? '#5B9BD5' : '#E84040';

  return (
    <div className="scoreboard-table-wrap" style={{ marginBottom: 16 }}>
      <div
        className="scoreboard-team-header"
        style={{ background: sideColor }}
      >
        {sideLabel} Side
      </div>
      <table className="scoreboard-table">
        <thead>
          <tr>
            <th className="col-player">Player</th>
            <th className="col-num">K</th>
            <th className="col-num">A</th>
            <th className="col-num">D</th>
            <th className="col-num">K/D</th>
            <th className="col-num">ADR</th>
            <th className="col-num">KAST</th>
            <th className="col-num">HS%</th>
            <th className="col-num">Swing</th>
            <th className="col-rating">Rating</th>
          </tr>
        </thead>
        <tbody>
          {players.map(p => (
            <ScoreboardRow key={p.player_name} player={p} />
          ))}
        </tbody>
      </table>
    </div>
  );
}


function ScoreboardRow({ player: p }: { player: PlayerScoreboardStats }) {
  const ratingColor = ratingToColor(p.rating);
  const swingColor  = swingToColor(p.round_swing);

  return (
    <tr className="scoreboard-row">
      <td className="col-player">{p.player_name}</td>
      <td className="col-num">{p.kills}</td>
      <td className="col-num">{p.assists}</td>
      <td className="col-num">{p.deaths}</td>
      <td className="col-num">{p.kd.toFixed(2)}</td>
      <td className="col-num">{p.adr.toFixed(1)}</td>
      <td className="col-num">{(p.kast * 100).toFixed(1)}%</td>
      <td className="col-num">{(p.hs_pct * 100).toFixed(0)}%</td>
      <td className="col-num" style={{ color: swingColor, fontWeight: 600 }}>
        {p.round_swing >= 0 ? '+' : ''}{p.round_swing.toFixed(1)}
      </td>
      <td className="col-rating">
        <span className="rating-badge" style={{ background: ratingColor }}>
          {p.rating.toFixed(2)}
        </span>
      </td>
    </tr>
  );
}


// ─── Swing Overview bar chart ─────────────────────────────────────────────────

function SwingOverview({ scoreboard }: { scoreboard: Scoreboard }) {
  const sorted = [...scoreboard.players].sort((a, b) => b.round_swing - a.round_swing);
  const maxAbs = Math.max(...sorted.map(p => Math.abs(p.round_swing)), 1);

  return (
    <div className="swing-overview">
      {sorted.map(p => {
        const barWidth = Math.abs(p.round_swing) / maxAbs * 100;
        const isPositive = p.round_swing >= 0;
        const color = p.team_side === 'ct' ? '#5B9BD5' : '#E84040';
        return (
          <div key={p.player_name} className="swing-row">
            <span className="swing-name">{p.player_name}</span>
            <div className="swing-bar-wrap">
              <div
                className="swing-bar"
                style={{
                  width: `${barWidth}%`,
                  background: color,
                  opacity: isPositive ? 0.85 : 0.45,
                  marginLeft: isPositive ? 0 : 'auto',
                }}
              />
            </div>
            <span
              className="swing-value"
              style={{ color: swingToColor(p.round_swing) }}
            >
              {p.round_swing >= 0 ? '+' : ''}{p.round_swing.toFixed(1)}
            </span>
          </div>
        );
      })}
    </div>
  );
}


// ─── Round button grid ────────────────────────────────────────────────────────

function RoundButtonGrid({
  swingData,
  selected,
  onSelect,
}: {
  swingData: RoundSwingData[];
  selected: RoundSwingData | null;
  onSelect: (r: RoundSwingData) => void;
}) {
  return (
    <div className="round-button-grid">
      {swingData.map(r => {
        const isSelected = selected?.round_num === r.round_num;
        const winnerClass = r.winner === 'ct' ? 'round-btn--ct' : 'round-btn--t';
        return (
          <button
            key={r.round_num}
            className={`round-btn ${winnerClass}${isSelected ? ' round-btn--active' : ''}`}
            onClick={() => onSelect(r)}
            title={`Round ${r.round_num} — ${r.winner.toUpperCase()} win`}
          >
            {r.round_num}
          </button>
        );
      })}
    </div>
  );
}


// ─── Utility: color scales ────────────────────────────────────────────────────

function ratingToColor(rating: number): string {
  if (rating >= 1.40) return '#4caf50';
  if (rating >= 1.20) return '#8bc34a';
  if (rating >= 1.00) return '#cddc39';
  if (rating >= 0.80) return '#ff9800';
  return '#f44336';
}

function swingToColor(swing: number): string {
  if (swing >= 2.0)  return '#4caf50';
  if (swing >= 0.5)  return '#8bc34a';
  if (swing >= -0.5) return '#aaaaaa';
  if (swing >= -2.0) return '#ff9800';
  return '#f44336';
}
