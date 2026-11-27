/**
 * RoundSwingTimeline.tsx — Win-probability chart for a single round.
 *
 * X-axis: events (kills + bomb plant/defuse/end) within the round, sorted by tick
 * Y-axis: T win probability 0–100%
 *
 * Shows:
 *  - A line from initial probability through each event
 *  - Kill dots colored by which side benefited (red = T gained, blue = CT gained)
 *  - Bomb-plant vertical guide + diamond marker
 *  - Round-end event (defuse / explosion / time / last kill) at the right edge
 *  - Full event list below with credit chips for kills
 */

import type { KillSwingEvent, NonKillSwingEvent, RoundSwingData } from '../types/demo';

interface Props {
  data: RoundSwingData;
}

const SVG_W = 760;
const SVG_H = 200;
const PAD_L = 44;
const PAD_R = 16;
const PAD_T = 16;
const PAD_B = 32;

const CHART_W = SVG_W - PAD_L - PAD_R;
const CHART_H = SVG_H - PAD_T - PAD_B;

type MergedEvent =
  | { kind: 'kill'; ev: KillSwingEvent; killIdx: number }
  | { kind: 'non_kill'; ev: NonKillSwingEvent };

export default function RoundSwingTimeline({ data }: Props) {
  // Merge kill events and non-kill events sorted by tick
  const mergedEvents: MergedEvent[] = [
    ...data.events.map((ev, i) => ({ kind: 'kill' as const, ev, killIdx: i })),
    ...(data.non_kill_events ?? []).map(ev => ({ kind: 'non_kill' as const, ev })),
  ].sort((a, b) => a.ev.tick - b.ev.tick);

  // Build the probability timeline: start + one point per merged event
  const points: Array<{ x: number; prob_t: number }> = [
    { x: 0, prob_t: data.initial_prob_t },
    ...mergedEvents.map((me, i) => ({ x: i + 1, prob_t: me.ev.prob_t_after })),
  ];

  const totalPoints = points.length;
  const xScale = totalPoints > 1 ? CHART_W / (totalPoints - 1) : CHART_W;

  function px(x: number) { return PAD_L + x * xScale; }
  function py(prob: number) { return PAD_T + CHART_H * (1 - prob); }

  // Build SVG path
  const pathD = points.map((p, i) =>
    `${i === 0 ? 'M' : 'L'}${px(p.x).toFixed(1)},${py(p.prob_t).toFixed(1)}`
  ).join(' ');

  // Fill area under the probability curve (T-side perspective)
  const fillD = pathD +
    ` L${px(points[points.length - 1].x).toFixed(1)},${py(0).toFixed(1)}` +
    ` L${px(0).toFixed(1)},${py(0).toFixed(1)} Z`;

  // Y-axis labels
  const yTicks = [0, 0.25, 0.50, 0.75, 1.0];

  // Round-end label for the header
  const roundEndLabel = ROUND_END_LABELS[data.round_reason] ?? '';

  return (
    <div className="swing-timeline">
      <div className="swing-timeline-header">
        Round {data.round_num} — {data.winner.toUpperCase()} win &nbsp;
        <span style={{ color: '#888', fontSize: '0.85em' }}>
          T start: {(data.initial_prob_t * 100).toFixed(1)}% → end: {(data.final_prob_t * 100).toFixed(1)}%
        </span>
        {roundEndLabel && (
          <>
            &nbsp;
            <span style={{ color: '#bbb', fontSize: '0.85em' }}>{roundEndLabel}</span>
          </>
        )}
      </div>

      <svg
        viewBox={`0 0 ${SVG_W} ${SVG_H}`}
        className="swing-svg"
        role="img"
        aria-label={`Round ${data.round_num} win probability timeline`}
      >
        {/* 50% reference line */}
        <line
          x1={PAD_L} y1={py(0.5)} x2={SVG_W - PAD_R} y2={py(0.5)}
          stroke="#555" strokeWidth={0.75} strokeDasharray="4 3"
        />

        {/* Y-axis ticks and labels */}
        {yTicks.map(t => (
          <g key={t}>
            <line
              x1={PAD_L - 4} y1={py(t)} x2={PAD_L} y2={py(t)}
              stroke="#777" strokeWidth={0.75}
            />
            <text
              x={PAD_L - 6} y={py(t) + 4}
              textAnchor="end" fontSize="9" fill="#999"
            >
              {(t * 100).toFixed(0)}%
            </text>
          </g>
        ))}

        {/* Bomb-plant vertical guide lines (drawn behind fill/path) */}
        {mergedEvents.map((me, i) => {
          if (me.kind !== 'non_kill' || me.ev.event_type !== 'bomb_plant') return null;
          return (
            <line
              key={`plant-guide-${i}`}
              x1={px(i + 1)} y1={PAD_T}
              x2={px(i + 1)} y2={PAD_T + CHART_H}
              stroke="#f5a623" strokeWidth={1} strokeDasharray="3 3" opacity={0.5}
            />
          );
        })}

        {/* Y-axis line */}
        <line
          x1={PAD_L} y1={PAD_T} x2={PAD_L} y2={PAD_T + CHART_H}
          stroke="#666" strokeWidth={0.75}
        />
        {/* X-axis line */}
        <line
          x1={PAD_L} y1={PAD_T + CHART_H} x2={SVG_W - PAD_R} y2={PAD_T + CHART_H}
          stroke="#666" strokeWidth={0.75}
        />

        {/* T-win probability fill */}
        <path d={fillD} fill="#E84040" fillOpacity={0.12} />

        {/* Probability line */}
        <path d={pathD} fill="none" stroke="#E84040" strokeWidth={2} />

        {/* Event markers */}
        {mergedEvents.map((me, i) => {
          const p = points[i + 1];
          if (me.kind === 'kill') {
            return renderKillMarker(me.ev, i, p, px, py);
          } else {
            return renderNonKillMarker(me.ev, i, p, px, py);
          }
        })}

        {/* Y-axis title */}
        <text
          x={10} y={PAD_T + CHART_H / 2}
          textAnchor="middle"
          fontSize="9"
          fill="#888"
          transform={`rotate(-90, 10, ${PAD_T + CHART_H / 2})`}
        >
          T Win %
        </text>
      </svg>

      {/* Combined events list */}
      {mergedEvents.length > 0 && (
        <div className="swing-kill-list">
          {mergedEvents.map((me, i) => {
            if (me.kind === 'kill') {
              return renderKillEntry(me.ev, i);
            } else {
              return renderNonKillEntry(me.ev, i);
            }
          })}
        </div>
      )}
    </div>
  );
}

// ─── SVG Marker renderers ─────────────────────────────────────────────────────

function renderKillMarker(
  ev: KillSwingEvent,
  idx: number,
  p: { x: number; prob_t: number },
  px: (x: number) => number,
  py: (prob: number) => number,
) {
  const swingColor = ev.raw_swing_t > 0 ? '#E84040' : '#5B9BD5';
  const swingPct = (Math.abs(ev.raw_swing_t) * 100).toFixed(1);
  return (
    <g key={`kill-marker-${idx}`}>
      <circle
        cx={px(p.x)} cy={py(p.prob_t)}
        r={4}
        fill={swingColor}
        stroke="#1a1a1a"
        strokeWidth={1}
      >
        <title>
          {ev.attacker} killed {ev.victim} ({ev.weapon})
          {'\n'}T: {ev.t_alive_before}v{ev.ct_alive_before} → {ev.t_alive_after}v{ev.ct_alive_after}
          {'\n'}Swing: {ev.raw_swing_t > 0 ? '+' : ''}{(ev.raw_swing_t * 100).toFixed(1)}%
        </title>
      </circle>
      <text
        x={px(p.x)}
        y={ev.raw_swing_t > 0 ? py(p.prob_t) - 8 : py(p.prob_t) + 15}
        textAnchor="middle"
        fontSize="8"
        fill={swingColor}
        fontWeight="600"
      >
        {ev.raw_swing_t > 0 ? '+' : '-'}{swingPct}%
      </text>
    </g>
  );
}

function renderNonKillMarker(
  ev: NonKillSwingEvent,
  idx: number,
  p: { x: number; prob_t: number },
  px: (x: number) => number,
  py: (prob: number) => number,
) {
  const cx = px(p.x);
  const cy = py(p.prob_t);
  const swingPct = (Math.abs(ev.raw_swing_t) * 100).toFixed(1);
  const sign = ev.raw_swing_t >= 0 ? '+' : '-';

  if (ev.event_type === 'bomb_plant') {
    const labelY = ev.raw_swing_t > 0 ? cy - 10 : cy + 18;
    return (
      <g key={`nk-marker-${idx}`}>
        <polygon
          points={`${cx},${cy - 5} ${cx + 5},${cy} ${cx},${cy + 5} ${cx - 5},${cy}`}
          fill="#f5a623" stroke="#1a1a1a" strokeWidth={1}
        >
          <title>
            💣 Bomb planted{ev.site ? ` at ${ev.site}` : ''}
            {ev.player ? ` by ${ev.player}` : ''}
            {'\n'}Before: {(ev.prob_t_before * 100).toFixed(1)}% → After: {(ev.prob_t_after * 100).toFixed(1)}%
            {'\n'}Swing: {sign}{swingPct}%
          </title>
        </polygon>
        <text x={cx} y={labelY} textAnchor="middle" fontSize="8" fill="#f5a623" fontWeight="600">
          💣{ev.site ? ` ${ev.site}` : ''} {sign}{swingPct}%
        </text>
      </g>
    );
  }

  if (ev.event_type === 'bomb_defused') {
    return (
      <g key={`nk-marker-${idx}`}>
        <polygon
          points={`${cx},${cy - 5} ${cx + 5},${cy} ${cx},${cy + 5} ${cx - 5},${cy}`}
          fill="#4dd0c4" stroke="#1a1a1a" strokeWidth={1}
        >
          <title>
            🛡 Bomb defused{ev.site ? ` at ${ev.site}` : ''}
            {ev.player ? ` by ${ev.player}` : ''}
            {'\n'}CT wins — swing: {sign}{swingPct}%
          </title>
        </polygon>
        <text x={cx} y={cy - 10} textAnchor="middle" fontSize="8" fill="#4dd0c4" fontWeight="600">
          🛡 {sign}{swingPct}%
        </text>
      </g>
    );
  }

  if (ev.event_type === 'bomb_exploded') {
    return (
      <g key={`nk-marker-${idx}`}>
        <polygon
          points={`${cx},${cy - 5} ${cx + 5},${cy} ${cx},${cy + 5} ${cx - 5},${cy}`}
          fill="#ff6b35" stroke="#1a1a1a" strokeWidth={1}
        >
          <title>
            💥 Bomb exploded{ev.site ? ` at ${ev.site}` : ''}
            {'\n'}T wins — swing: {sign}{swingPct}%
          </title>
        </polygon>
        <text x={cx} y={cy + 18} textAnchor="middle" fontSize="8" fill="#ff6b35" fontWeight="600">
          💥 {sign}{swingPct}%
        </text>
      </g>
    );
  }

  if (ev.event_type === 'time_ran_out') {
    return (
      <g key={`nk-marker-${idx}`}>
        <circle cx={cx} cy={cy} r={5} fill="#777" stroke="#1a1a1a" strokeWidth={1}>
          <title>⏱ Time ran out — CT wins — swing: {sign}{swingPct}%</title>
        </circle>
        <text x={cx} y={cy - 10} textAnchor="middle" fontSize="8" fill="#888" fontWeight="600">
          ⏱ {sign}{swingPct}%
        </text>
      </g>
    );
  }

  // ct_killed / t_killed (last enemy eliminated)
  const isTWin = ev.prob_t_after >= 0.5;
  const color = isTWin ? '#E84040' : '#5B9BD5';
  const labelY = isTWin ? cy + 18 : cy - 10;
  return (
    <g key={`nk-marker-${idx}`}>
      <circle cx={cx} cy={cy} r={5} fill={color} stroke="#1a1a1a" strokeWidth={1}>
        <title>
          {isTWin ? '✅ T win' : '✅ CT win'} (enemies eliminated)
          {'\n'}Swing: {sign}{swingPct}%
        </title>
      </circle>
      <text x={cx} y={labelY} textAnchor="middle" fontSize="8" fill={color} fontWeight="600">
        {sign}{swingPct}%
      </text>
    </g>
  );
}

// ─── List entry renderers ─────────────────────────────────────────────────────

function renderKillEntry(ev: KillSwingEvent, idx: number) {
  const swingColor = ev.raw_swing_t > 0 ? '#E84040' : '#5B9BD5';
  const swingLabel = `${ev.raw_swing_t > 0 ? '+' : ''}${(ev.raw_swing_t * 100).toFixed(1)}%`;

  const chips: Array<{ player: string; component: string; value: number }> = [];
  for (const [player, comps] of Object.entries(ev.credit_breakdown)) {
    for (const [comp, val] of Object.entries(comps)) {
      chips.push({ player, component: comp, value: val });
    }
  }
  chips.sort((a, b) => Math.abs(b.value) - Math.abs(a.value));

  return (
    <div key={`kill-entry-${idx}`} className="swing-kill-entry">
      <div className="swing-kill-row">
        <span className="swing-kill-num">{idx + 1}</span>
        <span className="swing-kill-attacker" style={{
          color: ev.attacker_side === 't' ? '#E84040' : '#5B9BD5'
        }}>
          {ev.attacker}
        </span>
        <span className="swing-kill-arrow">→</span>
        <span className="swing-kill-victim" style={{
          color: ev.victim_side === 't' ? '#E84040' : '#5B9BD5'
        }}>
          {ev.victim}
        </span>
        <span className="swing-kill-weapon">[{ev.weapon}]</span>
        <span className="swing-kill-alive">
          {ev.t_alive_before}v{ev.ct_alive_before}→{ev.t_alive_after}v{ev.ct_alive_after}
        </span>
        <span className="swing-kill-swing" style={{ color: swingColor }}>
          {swingLabel}
        </span>
      </div>
      {chips.length > 0 && (
        <div className="swing-kill-credits">
          {chips.map((chip, ci) => {
            const pct = (Math.abs(chip.value) * 100).toFixed(1);
            const sign = chip.value >= 0 ? '+' : '−';
            const compLabel = COMP_LABELS[chip.component] ?? chip.component;
            const chipColor = chip.value >= 0 ? '#5cb85c' : '#d9534f';
            return (
              <span key={ci} className="swing-credit-chip" style={{ borderColor: chipColor }}>
                <span className="swing-credit-player">{chip.player}</span>
                <span className="swing-credit-comp">{compLabel}</span>
                <span className="swing-credit-val" style={{ color: chipColor }}>
                  {sign}{pct}%
                </span>
              </span>
            );
          })}
        </div>
      )}
    </div>
  );
}

function renderNonKillEntry(ev: NonKillSwingEvent, idx: number) {
  const meta = NON_KILL_META[ev.event_type] ?? { icon: '❓', label: ev.event_type, color: '#888' };
  const sign = ev.raw_swing_t >= 0 ? '+' : '';
  const swingStr = `${sign}${(ev.raw_swing_t * 100).toFixed(1)}%`;
  const swingColor = ev.raw_swing_t >= 0 ? '#E84040' : '#5B9BD5';

  let desc = meta.label;
  if (ev.site) desc += ` at ${ev.site}`;
  if (ev.player) desc += ` (${ev.player})`;

  const chips = Object.entries(ev.credits ?? {})
    .filter(([, v]) => Math.abs(v) > 1e-4)
    .sort((a, b) => Math.abs(b[1]) - Math.abs(a[1]));

  return (
    <div key={`nk-entry-${idx}`} className="swing-kill-entry swing-nk-entry">
      <div className="swing-kill-row">
        <span className="swing-kill-num">{idx + 1}</span>
        <span className="swing-nk-icon">{meta.icon}</span>
        <span className="swing-nk-label" style={{ color: meta.color, fontWeight: 600 }}>
          {desc}
        </span>
        <span className="swing-nk-prob" style={{ color: '#666' }}>
          {(ev.prob_t_before * 100).toFixed(1)}% → {(ev.prob_t_after * 100).toFixed(1)}%
        </span>
        <span className="swing-kill-swing" style={{ color: swingColor }}>
          {swingStr}
        </span>
      </div>
      {chips.length > 0 && (
        <div className="swing-kill-credits">
          {chips.map(([player, val], ci) => {
            const pct = (Math.abs(val) * 100).toFixed(1);
            const s = val >= 0 ? '+' : '−';
            const chipColor = val >= 0 ? '#5cb85c' : '#d9534f';
            const isDefuse = ev.event_type === 'bomb_defused';
            const compLabel = isDefuse
              ? (player === ev.player ? '🛡 defuse' : (val >= 0 ? '🛡 support' : '💣 no plant'))
              : (player === ev.player ? '🎯 plant'  : (val >= 0 ? '💣 support' : '🚫 no stop'));
            return (
              <span key={ci} className="swing-credit-chip" style={{ borderColor: chipColor }}>
                <span className="swing-credit-player">{player}</span>
                <span className="swing-credit-comp">{compLabel}</span>
                <span className="swing-credit-val" style={{ color: chipColor }}>{s}{pct}%</span>
              </span>
            );
          })}
        </div>
      )}
    </div>
  );
}

// ─── Label tables ─────────────────────────────────────────────────────────────

const COMP_LABELS: Record<string, string> = {
  killer:        '🔫 kill',
  damage:        '💥 dmg',
  flash:         '⚡ flash',
  flash_penalty: '⚡ bad flash',
  flash_relief:  '💨 flash relief',
  trade:         '🔄 trade',
  victim:        '💀 death',
};

const ROUND_END_LABELS: Record<string, string> = {
  bomb_defused:  '🛡 Defused',
  bomb_exploded: '💥 Exploded',
  time_ran_out:  '⏱ Time',
  ct_killed:     '✅ T clutch',
  t_killed:      '✅ CT clutch',
  unknown:       '',
};

const NON_KILL_META: Record<string, { icon: string; label: string; color: string }> = {
  bomb_plant:    { icon: '💣', label: 'Bomb planted',  color: '#f5a623' },
  bomb_defused:  { icon: '🛡', label: 'Bomb defused',  color: '#4dd0c4' },
  bomb_exploded: { icon: '💥', label: 'Bomb exploded', color: '#ff6b35' },
  time_ran_out:  { icon: '⏱', label: 'Time ran out',  color: '#888' },
  ct_killed:     { icon: '✅', label: 'T win',          color: '#E84040' },
  t_killed:      { icon: '✅', label: 'CT win',          color: '#5B9BD5' },
};