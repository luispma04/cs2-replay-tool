/**
 * RoundList — Sidebar panel showing all rounds with colored indicators.
 */

import { useAppStore } from '../stores/useAppStore';
import type { DemoInfo } from '../types/demo';

const ICON_BASE = '/icons/panorama/images/icons/ui';

function roundIcon(reason: string): string | null {
  switch (reason) {
    case 'bomb_exploded': return `${ICON_BASE}/bomb_c4.svg`;
    case 'bomb_defused':  return `${ICON_BASE}/map_defuse.svg`;
    case 't_killed':
    case 'ct_killed':    return `${ICON_BASE}/kill.svg`;
    default:             return null;
  }
}

interface RoundSegment {
  label: string;
  rounds: DemoInfo['rounds'];
}

function buildSegments(rounds: DemoInfo['rounds']): RoundSegment[] {
  const segments: RoundSegment[] = [];
  const reg1 = rounds.filter(r => r.round_num <= 12);
  const reg2 = rounds.filter(r => r.round_num >= 13 && r.round_num <= 24);
  const ot   = rounds.filter(r => r.round_num > 24);

  if (reg1.length) segments.push({ label: '1st Half', rounds: reg1 });
  if (reg2.length) segments.push({ label: '2nd Half', rounds: reg2 });

  // Overtime in groups of 6
  for (let i = 0; i < ot.length; i += 6) {
    const chunk = ot.slice(i, i + 6);
    segments.push({ label: `OT${Math.floor(i / 6) + 1}`, rounds: chunk });
  }

  return segments;
}

export default function RoundList() {
  const { demoInfo, currentRound, selectRound, roundLoading } = useAppStore();

  if (!demoInfo) return null;

  const segments = buildSegments(demoInfo.rounds);

  return (
    <div className="round-list">
      <h3>Rounds</h3>
      {segments.map((seg, si) => (
        <div key={seg.label} className="round-segment">
          {si > 0 && <div className="round-segment-sep" />}
          <div className="round-segment-label">{seg.label}</div>
          <div className="round-grid">
            {seg.rounds.map((r) => {
              const icon = roundIcon(r.reason);
              return (
                <button
                  key={r.round_num}
                  className={`round-btn ${r.winner} ${r.round_num === currentRound ? 'selected' : ''}`}
                  onClick={() => selectRound(r.round_num)}
                  disabled={roundLoading}
                  title={`Round ${r.round_num} — ${r.winner.toUpperCase()} win (${r.reason})`}
                >
                  {icon && (
                    <img
                      src={icon}
                      className="round-btn__icon"
                      aria-hidden="true"
                    />
                  )}
                  <span className="round-btn__num">{r.round_num}</span>
                </button>
              );
            })}
          </div>
        </div>
      ))}
    </div>
  );
}
