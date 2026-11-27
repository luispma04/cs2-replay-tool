/**
 * RoundTimer — card displayed above the radar map.
 *
 * Layout:
 *   [ T-score ]  [ ROUND N / BOMB PLANTED / DEFUSING ]  [ CT-score ]
 *                        1:45
 *
 * Bomb mode: depleting yellow→red bar + bomb detonation countdown.
 * Defusing mode: depleting blue bar, defuse countdown next to label,
 *                main clock still shows bomb detonation time.
 * Defused: bar disappears, switches back to round countdown.
 */

import { useMemo } from 'react';
import { useAppStore } from '../stores/useAppStore';
import type { RoundInfo } from '../types/demo';

const TICK_RATE         = 64;
const ROUND_DURATION_S  = 115;   // 1:55
const BOMB_DETONATE_S   = 40;    // CS2 default
const BOMB_WARN_S       = 10;    // switch to red + ms below this
const DEFUSE_KIT_S      = 5;     // seconds with defuse kit
const DEFUSE_NOKIT_S    = 10;    // seconds without defuse kit

function formatRound(remaining: number): string {
  const s = Math.ceil(remaining);
  const clamped = Math.max(0, Math.min(ROUND_DURATION_S, s));
  const m = Math.floor(clamped / 60);
  const sec = clamped % 60;
  return `${m}:${String(sec).padStart(2, '0')}`;
}

function formatBomb(remaining: number, ms: boolean): string {
  if (remaining <= 0) return ms ? '0.00' : '0:00';
  if (ms) return remaining.toFixed(2);
  const s = Math.ceil(remaining);
  return `0:${String(Math.min(s, 40)).padStart(2, '0')}`;
}

/**
 * Returns scores to display on the left (T side team) and right (CT side team),
 * accounting for side swaps at each half boundary.
 *
 * The raw t_score/ct_score are cumulative SIDE wins, not team wins.
 * After halftime the same two numbers still reflect the same sides, but the
 * *teams* have swapped, so we must re-derive each team's total from a pivot
 * taken at the moment of the swap.
 *
 * Regulation: MR12 — half boundary after round 12.
 * Overtime:   MR3  — half boundary every 3 rounds starting at round 25.
 */
function getDisplayScores(
  roundNum: number,
  tScore: number,
  ctScore: number,
  allRounds: RoundInfo[],
): { displayT: number; displayCT: number } {
  const REG_HALF       = 12;
  const OT_START       = 25;
  const OT_HALF_SIZE   = 3;
  const OT_PERIOD_SIZE = 6;

  // Helper: count T / CT side wins in rounds with round_num < upToExclusive
  const tWinsBeforeRound  = (n: number) => allRounds.filter(r => r.round_num < n && r.winner === 't').length;
  const ctWinsBeforeRound = (n: number) => allRounds.filter(r => r.round_num < n && r.winner === 'ct').length;

  // ── Regulation first half ─────────────────────────────────────────────────
  if (roundNum <= REG_HALF) {
    return { displayT: tScore, displayCT: ctScore };
  }

  // ── Regulation second half (rounds 13–24) ────────────────────────────────
  // Pivot = wins at the moment sides swapped (after round 12, i.e. before round 13)
  const t_pivot  = tWinsBeforeRound(REG_HALF + 1);   // = T side wins rounds 1-12
  const ct_pivot = ctWinsBeforeRound(REG_HALF + 1);  // = CT side wins rounds 1-12

  if (roundNum <= REG_HALF * 2) {
    // Team A (originally T) is now CT:  their total = first-half T wins + second-half CT wins
    // Team B (originally CT) is now T:  their total = first-half CT wins + second-half T wins
    const teamA = t_pivot  + (ctScore - ct_pivot);
    const teamB = ct_pivot + (tScore  - t_pivot);
    return { displayT: teamB, displayCT: teamA };
  }

  // ── Overtime ──────────────────────────────────────────────────────────────
  const otOffset      = roundNum - OT_START;
  const otPeriod      = Math.floor(otOffset / OT_PERIOD_SIZE);
  const posInPeriod   = otOffset % OT_PERIOD_SIZE;
  const isSwappedHalf = posInPeriod >= OT_HALF_SIZE;

  const otPeriodStart = OT_START + otPeriod * OT_PERIOD_SIZE;
  const otSwapRound   = otPeriodStart + OT_HALF_SIZE;

  if (!isSwappedHalf) {
    // OT first half — show raw side scores (team assignment same as start of OT period)
    return { displayT: tScore, displayCT: ctScore };
  }

  // OT second half — pivot at the OT half swap point for this period
  const t_ot_pivot  = tWinsBeforeRound(otSwapRound);
  const ct_ot_pivot = ctWinsBeforeRound(otSwapRound);
  const t_ot_ph1_start  = tWinsBeforeRound(otPeriodStart);
  const ct_ot_ph1_start = ctWinsBeforeRound(otPeriodStart);

  // Team X was T in OT first half, now CT; Team Y was CT in OT first half, now T
  const teamX = (t_ot_pivot - t_ot_ph1_start)   + (ctScore - ct_ot_pivot);
  const teamY = (ct_ot_pivot - ct_ot_ph1_start)  + (tScore  - t_ot_pivot);
  return { displayT: teamY, displayCT: teamX };
}

export default function RoundTimer() {
  const roundData  = useAppStore(s => s.roundData);
  const frameIndex = useAppStore(s => s.frameIndex);
  const demoInfo   = useAppStore(s => s.demoInfo);

  const state = useMemo(() => {
    if (!roundData) return null;

    const frame = roundData.frames[frameIndex];
    if (!frame) return null;

    const currentTick    = frame.tick;
    const freeze_end     = roundData.freeze_end_tick;
    const plant_tick     = roundData.bomb_plant_tick ?? null;
    const defuse_tick    = roundData.bomb_defuse_tick ?? null;
    const round_end_tick = roundData.round_end_tick ?? 0;
    const t_score_raw    = roundData.t_score  ?? 0;
    const ct_score_raw   = roundData.ct_score ?? 0;

    // Correct raw side-based scores into team-based scores (accounting for side swaps)
    const { displayT: t_score, displayCT: ct_score } = getDisplayScores(
      roundData.round_num,
      t_score_raw,
      ct_score_raw,
      demoInfo?.rounds ?? [],
    );

    // -- Freeze time
    if (currentTick < freeze_end) {
      return {
        mode: 'freeze' as const,
        text: 'FREEZE',
        labelColor: '#8b949e',
        timerColor: '#8b949e',
        label: `ROUND ${roundData.round_num}`,
        subLabel: null as string | null,
        defuseText: null as string | null,
        pulse: false,
        progressPct: null as number | null,
        progressColor: '#8b949e',
        t_score, ct_score,
        showKitIcon: false,
      };
    }

    const elapsedSec = (currentTick - freeze_end) / TICK_RATE;

    // -- Round over: win/transition screen
    if (round_end_tick > 0 && currentTick >= round_end_tick) {
      const roundInfo  = demoInfo?.rounds.find(r => r.round_num === roundData.round_num);
      const winner     = roundInfo?.winner ?? '?';
      const reason     = (roundInfo?.reason ?? '').toLowerCase();
      const isBombDefused  = reason.includes('defuse');
      const isBombExploded = !isBombDefused && (reason.includes('bomb') || reason.includes('target'));
      const secSinceEnd    = (currentTick - round_end_tick) / TICK_RATE;
      const inTransition   = (isBombDefused || isBombExploded) && secSinceEnd < 1.0;
      const roundLabel     = `ROUND ${roundData.round_num}`;

      if (inTransition && plant_tick !== null) {
        const bombElapsedAtEnd   = (round_end_tick - plant_tick) / TICK_RATE;
        const bombRemainingAtEnd = Math.max(0, BOMB_DETONATE_S - bombElapsedAtEnd);
        if (isBombDefused) {
          return {
            mode: 'win' as const,
            text: formatBomb(bombRemainingAtEnd, false),
            timerColor: '#5b9bd5', labelColor: '#5b9bd5',
            label: 'BOMB DEFUSED', subLabel: null as string | null,
            defuseText: null, pulse: false,
            progressPct: null, progressColor: '#5b9bd5',
            t_score, ct_score, showKitIcon: false,
          };
        } else {
          return {
            mode: 'win' as const,
            text: '0:00',
            timerColor: '#f85149', labelColor: '#f85149',
            label: 'BOMB EXPLODED', subLabel: null as string | null,
            defuseText: null, pulse: false,
            progressPct: null, progressColor: '#f85149',
            t_score, ct_score, showKitIcon: false,
          };
        }
      }

      const isCtWin  = winner === 'ct';
      const winColor = isCtWin ? '#5b9bd5' : '#dbb330';
      return {
        mode: 'win' as const,
        text: isCtWin ? 'CT WINS' : 'T WINS',
        timerColor: winColor, labelColor: '#8b949e',
        label: roundLabel, subLabel: null as string | null,
        defuseText: null, pulse: false,
        progressPct: null, progressColor: winColor,
        t_score, ct_score, showKitIcon: false,
      };
    }

    // -- Bomb planted (and not yet defused)
    if (plant_tick !== null && currentTick >= plant_tick &&
        !(defuse_tick !== null && currentTick >= defuse_tick)) {

      const bombElapsed   = (currentTick - plant_tick) / TICK_RATE;
      const bombRemaining = Math.max(0, BOMB_DETONATE_S - bombElapsed);
      const bombIsWarn    = bombRemaining < BOMB_WARN_S;
      const bombColor     = bombIsWarn ? '#f85149' : '#dbb330';

      // Check if any CT is currently defusing
      const defusingPlayer = frame.players.find(p => p.side === 'ct' && p.is_defusing);
      if (defusingPlayer) {
        const defuseDurationS = defusingPlayer.defuser ? DEFUSE_KIT_S : DEFUSE_NOKIT_S;

        // Scan backward to find when defusing started
        let defuseStartTick = currentTick;
        for (let i = frameIndex - 1; i >= 0; i--) {
          const f = roundData.frames[i];
          if (f.tick < plant_tick) break;
          const wasDefusing = f.players.some(
            p => p.name === defusingPlayer.name && p.is_defusing
          );
          if (!wasDefusing) {
            defuseStartTick = roundData.frames[i + 1]?.tick ?? currentTick;
            break;
          }
        }

        const defuseElapsed   = (currentTick - defuseStartTick) / TICK_RATE;
        const defuseRemaining = Math.max(0, defuseDurationS - defuseElapsed);

        return {
          mode: 'defusing' as const,
          // Main clock: bomb detonation countdown, shown in CT blue
          text: formatBomb(bombRemaining, bombIsWarn),
          timerColor: '#5b9bd5',
          // Label row: CT blue
          labelColor: '#5b9bd5',
          label: 'DEFUSING',
          subLabel: null as string | null,
          // Defuse countdown inline next to label, also CT blue
          defuseText: defuseRemaining.toFixed(1) + 's',
          pulse: false,
          // Progress bar: bomb detonation bar in CT blue
          progressPct: (bombRemaining / BOMB_DETONATE_S) * 100,
          progressColor: '#5b9bd5',
          t_score, ct_score,
          showKitIcon: defusingPlayer.defuser,
        };
      }

      return {
        mode: 'bomb' as const,
        text: formatBomb(bombRemaining, bombIsWarn),
        timerColor: bombColor,
        labelColor: bombColor,
        label: 'BOMB PLANTED',
        subLabel: null as string | null,
        defuseText: null,
        pulse: bombIsWarn && bombRemaining > 0,
        progressPct: (bombRemaining / BOMB_DETONATE_S) * 100,
        progressColor: bombColor,
        t_score, ct_score,
        showKitIcon: false,
      };
    }

    // -- Regular round countdown (also entered after bomb is defused)
    const roundRemaining = Math.max(0, ROUND_DURATION_S - elapsedSec);
    const isWarn = roundRemaining < 10;
    const roundColor = isWarn ? '#f85149' : '#e6edf3';
    return {
      mode: 'round' as const,
      text: formatRound(roundRemaining),
      timerColor: roundColor,
      labelColor: roundColor,
      label: `ROUND ${roundData.round_num}`,
      subLabel: null as string | null,
      defuseText: null,
      pulse: isWarn && roundRemaining > 0,
      progressPct: null,
      progressColor: roundColor,
      t_score, ct_score,
      showKitIcon: false,
    };
  }, [roundData, frameIndex, demoInfo]);

  if (!state) return null;

  const cardClass = [
    'round-timer-card',
    state.mode === 'bomb'      ? 'round-timer-card--bomb'     : '',
    state.mode === 'defusing'  ? 'round-timer-card--defusing' : '',
    state.mode === 'win'       ? 'round-timer-card--win'      : '',
    state.pulse                ? 'round-timer-card--pulse'    : '',
  ].filter(Boolean).join(' ');

  return (
    <div className={cardClass}>
      {/* Progress bar -- bomb detonation bar (yellow→red) */}
      {state.progressPct !== null && (
        <div
          className="round-timer-card__progress"
          style={{ width: `${state.progressPct}%`, backgroundColor: state.progressColor }}
        />
      )}

      <div className="round-timer-card__body">
        {/* T score -- left */}
        <div className="round-timer-card__score round-timer-card__score--t">
          <span className="round-timer-card__score-side"></span>
          <span className="round-timer-card__score-value">{state.t_score}</span>
        </div>

        {/* Centre: label (+ optional defuse countdown inline) + main time */}
        <div className="round-timer-card__center">
          <span className="round-timer-card__label" style={{ color: state.labelColor }}>
            {state.showKitIcon && (
              <img
                src="/icons/panorama/images/icons/ui/map_defuse.svg"
                className="round-timer-card__center-icon"
                alt=""
              />
            )}
            {state.label}
            {state.defuseText !== null && (
              <span className="round-timer-card__defuse-countdown">
                {state.defuseText}
              </span>
            )}
          </span>
          {state.subLabel && (
            <span className="round-timer-card__sublabel" style={{ color: state.timerColor }}>
              {state.subLabel}
            </span>
          )}
          <span className="round-timer-card__time" style={{ color: state.timerColor }}>
            {state.text}
          </span>
        </div>

        {/* CT score -- right */}
        <div className="round-timer-card__score round-timer-card__score--ct">
          <span className="round-timer-card__score-value">{state.ct_score}</span>
          <span className="round-timer-card__score-side"></span>
        </div>
      </div>
    </div>
  );
}