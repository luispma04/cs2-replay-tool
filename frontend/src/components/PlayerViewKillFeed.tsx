/**
 * PlayerViewKillFeed — Kill feed for the Player View overlay.
 *
 * Shows kills from ALL overlaid rounds up to the current frame position,
 * each tagged with a round badge in that round's color.
 */

import { useMemo } from 'react';
import { useAppStore } from '../stores/useAppStore';
import { weaponIconUrl } from '../api/client';
import type { KillEvent } from '../types/demo';

const VISIBLE_COUNT = 8;

interface TaggedKill extends KillEvent {
  roundNum: number;
  sortKey: number; // round_index * 1e9 + tick, for stable ordering
}

const KF_ICON = '/icons/killfeed';

function HeadshotIcon() {
  return <img className="kf-badge kf-headshot" src={`${KF_ICON}/icon_headshot.svg`} alt="headshot" />;
}
function ThruSmokeIcon() {
  return <img className="kf-badge kf-smoke" src={`${KF_ICON}/smoke_kill.svg`} alt="thru smoke" />;
}
function NoscopeIcon() {
  return <img className="kf-badge kf-noscope" src={`${KF_ICON}/noscope.svg`} alt="noscope" />;
}
function BlindIcon() {
  return <img className="kf-badge kf-blind" src={`${KF_ICON}/blind_kill.svg`} alt="blind" />;
}
function AirborneIcon() {
  return <img className="kf-badge kf-airborne" src={`${KF_ICON}/inairkill.svg`} alt="airborne" />;
}
function WallbangIcon() {
  return <img className="kf-badge kf-wallbang" src={`${KF_ICON}/penetrate.svg`} alt="wallbang" />;
}

export default function PlayerViewKillFeed() {
  const { playerViewData, frameIndex } = useAppStore();

  const visibleKills = useMemo((): TaggedKill[] => {
    if (!playerViewData) return [];

    const playerName = playerViewData.player_name;
    const tagged: TaggedKill[] = [];

    playerViewData.rounds.forEach((pvRound, roundIdx) => {
      const rd = pvRound.round_data;
      const clampedIdx = Math.min(frameIndex, rd.frames.length - 1);
      const currentTick = rd.frames[clampedIdx]?.tick ?? 0;

      for (const k of rd.kills) {
        if (k.tick > currentTick) continue;
        // Only show kills involving the selected player
        if (k.attacker !== playerName && k.victim !== playerName) continue;
        tagged.push({
          ...k,
          roundNum: pvRound.round_num,
          sortKey: roundIdx * 1_000_000_000 + k.tick,
        });
      }
    });

    // Sort ascending by sortKey, then take last VISIBLE_COUNT
    tagged.sort((a, b) => a.sortKey - b.sortKey);
    return tagged.slice(-VISIBLE_COUNT);
  }, [playerViewData, frameIndex]);

  if (!playerViewData) return null;

  return (
    <div className="killfeed pv-killfeed">
      <h3>Kill Feed</h3>
      <div className="killfeed-entries">
        {visibleKills.length === 0 && (
          <div className="kf-empty">No kills yet</div>
        )}
        {visibleKills.map((k, i) => (
          <div
            key={`${k.roundNum}-${k.tick}-${i}`}
            className={`kf-entry kf-entry--${k.attacker_side}`}
          >
            {/* Round badge */}
            <span className="kf-round-badge">
              R{k.roundNum}
            </span>

            {/* Attacker name */}
            <span className={`kf-name kf-name--${k.attacker_side}`}>
              {k.attacker}
            </span>

            {/* Kill modifier badges */}
            <span className="kf-modifiers">
              {k.headshot && <HeadshotIcon />}
              {k.thrusmoke && <ThruSmokeIcon />}
              {k.noscope && <NoscopeIcon />}
              {k.attackerblind && <BlindIcon />}
              {k.attackerinair && <AirborneIcon />}
              {k.penetrated > 0 && <WallbangIcon />}
            </span>

            {/* Weapon icon */}
            <img
              src={weaponIconUrl(k.weapon)}
              alt={k.weapon}
              className="kf-weapon"
              onError={(e) => {
                const el = e.target as HTMLImageElement;
                el.style.display = 'none';
                const span = document.createElement('span');
                span.className = 'kf-weapon-text';
                span.textContent = k.weapon;
                el.parentElement?.insertBefore(span, el.nextSibling);
              }}
            />

            {/* Victim name */}
            <span className={`kf-name kf-name--${k.victim_side}`}>
              {k.victim}
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}
