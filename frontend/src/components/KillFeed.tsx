/**
 * KillFeed — CS2-style kill feed with weapon icons, headshot, smoke, noscope badges.
 *
 * Layout per entry:   attacker  [HS] [smoke] [noscope]  <weapon-icon>  victim
 * Background tinted by attacker's team color.
 */

import { useMemo } from 'react';
import { useAppStore } from '../stores/useAppStore';
import { weaponIconUrl } from '../api/client';
import { KILLFEED_VISIBLE_COUNT } from '../pixi/constants';

/* ── Official CS2 killfeed (deathnotice) icons ───────────────────────── */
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

export default function KillFeed() {
  const { roundData, frameIndex } = useAppStore();

  const visibleKills = useMemo(() => {
    if (!roundData) return [];
    const currentTick = roundData.frames[frameIndex]?.tick ?? 0;
    return roundData.kills
      .filter((k) => k.tick <= currentTick)
      .slice(-KILLFEED_VISIBLE_COUNT);
  }, [roundData, frameIndex]);

  if (!roundData) return null;

  return (
    <div className="killfeed">
      <h3>Kill Feed</h3>
      <div className="killfeed-entries">
        {visibleKills.map((k, i) => (
          <div
            key={`${k.tick}-${i}`}
            className={`kf-entry kf-entry--${k.attacker_side}`}
          >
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
                // Insert weapon text fallback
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
