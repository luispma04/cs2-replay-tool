/**
 * PlayerHUD â€” Vertical player-status panel for one team, flanking the radar.
 *
 * Weapon / Grenades: read directly from `player.inventory` — the per-tick
 *   ground-truth item list provided by awpy. No buy-event inference needed.
 *   Primary slot weapons take priority over secondary (pistols).
 *
 * Armor / Helmet / Defuse kit: from per-tick player state props.
 */

import { useMemo } from 'react';
import { useAppStore } from '../stores/useAppStore';
import type { PlayerState } from '../types/demo';
import { weaponDisplayNameToIconUrl } from '../api/client';

// â”€â”€â”€ Constants â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

const EQUIPMENT_ICON_BASE = '/icons/panorama/images/icons/equipment';

/** Higher = better weapon to keep on display */
const WEAPON_TIER: Record<string, number> = {
  'AWP': 100, 'SCAR-20': 90, 'G3SG1': 90, 'SSG 08': 80,
  'AK-47': 75, 'M4A4': 75, 'M4A1-S': 75, 'AUG': 70, 'SG 553': 70,
  'FAMAS': 65, 'Galil AR': 65,
  'M249': 68, 'Negev': 66,
  'XM1014': 50, 'MAG-7': 50, 'Nova': 48, 'Sawed-Off': 46,
  'P90': 55, 'MP5-SD': 48, 'MP7': 48, 'UMP-45': 48, 'MP9': 45, 'MAC-10': 44, 'PP-Bizon': 43,
  'Desert Eagle': 40, 'R8 Revolver': 40,
  'Five-SeveN': 32, 'Tec-9': 32, 'CZ75-Auto': 32, 'P250': 30, 'Dual Berettas': 26,
  'P2000': 20, 'USP-S': 20, 'Glock-18': 20,
};


/** inventory item display name â†' grenade_type (canonical renderer name) */
const BUY_ITEM_TO_GRENADE_TYPE: Record<string, string> = {
  'Flashbang':              'CFlashbang',
  'High Explosive Grenade': 'CHEGrenade',
  'Smoke Grenade':          'CSmokeGrenade',
  'Molotov':                'CMolotovGrenade',
  'Incendiary Grenade':     'CMolotovGrenade',  // CT incendiary also flies as CMolotovProjectile
  'Decoy Grenade':          'CDecoyGrenade',
};

const GRENADE_ICON: Record<string, string> = {
  'CFlashbang':      'flashbang',
  'CHEGrenade':      'hegrenade',
  'CSmokeGrenade':   'smokegrenade',
  'CMolotovGrenade': 'molotov',
  'CDecoyGrenade':   'decoy',
};

const GRENADE_FILTER: Record<string, string> = {
  'CFlashbang':      'invert(1) sepia(0.5) saturate(2) hue-rotate(200deg) brightness(0.5)',
  'CHEGrenade':      'invert(1) sepia(0.5) saturate(2) hue-rotate(200deg) brightness(0.5)',
  'CSmokeGrenade':   'invert(1) sepia(0.5) saturate(2) hue-rotate(200deg) brightness(0.5)',
  'CMolotovGrenade': 'invert(1) sepia(0.5) saturate(2) hue-rotate(200deg) brightness(0.5)',
  'CDecoyGrenade':   'invert(1) sepia(0.5) saturate(2) hue-rotate(200deg) brightness(0.5)',
};

const NADE_DISPLAY_ORDER = [
  'CSmokeGrenade','CMolotovGrenade','CHEGrenade','CFlashbang','CDecoyGrenade',
];

function hpColor(hp: number): string {
  if (hp >= 85) return '#3fb950';
  if (hp >= 65) return '#a3b93f';
  if (hp >= 35) return '#d2b222';
  if (hp >= 20) return '#f88049';
  return '#9e3030';
}

// â”€â”€â”€ Inventory computation â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

interface Inventory {
  bestWeapon: string | null;
  grenades: Array<{ type: string; iconStem: string; filter: string }>;
}

/**
 * Build weapon + grenade inventory from the per-tick `player.inventory` list
 * provided by awpy. Ground-truth game state — no buy-event inference,
 * no throw-subtraction, no deduplication hacks required.
 */
function computeInventory(sidePlayers: PlayerState[]): Map<string, Inventory> {
  const result = new Map<string, Inventory>();

  for (const p of sidePlayers) {
    const inv = p.inventory ?? [];

    // Best weapon: highest-tier item in inventory (knives / C4 excluded)
    let bestWeapon: string | null = null;
    let bestTier = -1;
    for (const item of inv) {
      if (item.toLowerCase().includes('knife') || item === 'C4 Explosive') continue;
      const tier = WEAPON_TIER[item] ?? -1;
      if (tier > bestTier) { bestTier = tier; bestWeapon = item; }
    }

    // Grenades: count each grenade type present in inventory
    const grenadesMap = new Map<string, number>();
    for (const item of inv) {
      const gt = BUY_ITEM_TO_GRENADE_TYPE[item];
      if (!gt) continue;
      grenadesMap.set(gt, (grenadesMap.get(gt) ?? 0) + 1);
    }

    // Expand to ordered display list
    const grenades: Inventory['grenades'] = [];
    for (const gt of NADE_DISPLAY_ORDER) {
      const cnt = grenadesMap.get(gt) ?? 0;
      for (let i = 0; i < cnt; i++) {
        grenades.push({ type: gt, iconStem: GRENADE_ICON[gt] ?? gt, filter: GRENADE_FILTER[gt] ?? 'invert(1)' });
      }
    }

    result.set(p.name, { bestWeapon, grenades });
  }

  return result;
}

// ── K/D icons (official CS2 panorama SVGs) ────────────────────────────────
const PHUD_ICON_BASE = '/icons/panorama/images/icons/ui';

function KillIcon({ side }: { side: 'ct' | 't' }) {
  const filter = side === 'ct'
    ? 'brightness(0) saturate(100%) invert(77%) sepia(38%) saturate(4497%) hue-rotate(181deg) brightness(87%) contrast(91%)'  // #5b9bd5 blue
    : 'brightness(0) invert(1) sepia(1) saturate(110) hue-rotate(320deg)';               // #dbb330 yellow
  return (
    <img className="phud-kd-icon" src={`${PHUD_ICON_BASE}/crosshair_circle.svg`} alt="kills" style={{ filter }} />
  );
}

const KILLFEED_ICON_BASE = '/icons/killfeed';

function DeathIcon() {
  return (
    <img className="phud-kd-icon" src={`${KILLFEED_ICON_BASE}/icon_suicide.svg`} alt="deaths" />
  );
}

// â”€â”€â”€ Single player card â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

interface CardProps {
  slot: number;
  player: PlayerState;
  inv: Inventory;
  side: 'ct' | 't';
}

function PlayerCard({ slot, player, inv, side }: CardProps) {
  const dead = !player.alive;
  const hp   = Math.max(0, Math.min(100, player.health));

  // Armor / helmet icons (files live in the ui icon folder)
  const hasArmor  = player.armor > 0;
  const hasHelmet = player.helmet;

  return (
    <div className={`phud-card phud-card--${side}${dead ? ' phud-card--dead' : ''}`}>
      {dead && (
        <div className="phud-dead-overlay">
          <DeathIcon />
        </div>
      )}

      {/* Row 1: slot Â· name Â· hp */}
      <div className="phud-row1">
        <span className={`phud-slot phud-slot--${side}`}>{slot}</span>
        <span className="phud-name" title={player.name}>{player.name}</span>
        {player.inventory?.includes('C4 Explosive') && (
          <img
            className="phud-bomb-icon"
            src={`${EQUIPMENT_ICON_BASE}/c4.svg`}
            alt="C4"
            title="Carrying C4"
          />
        )}
        {!dead && <span className="phud-hp-num" style={{ color: hpColor(hp) }}>{hp}</span>}
      </div>

      {/* Row 2: HP bar (hidden when dead) */}
      {!dead && (
        <div className="phud-hpbar-wrap">
          <div className="phud-hpbar-fill" style={{ width: `${hp}%`, background: hpColor(hp) }} />
        </div>
      )}

      {/* Row 3: best weapon + grenade row */}
      <div className="phud-row3">
        {inv.bestWeapon && !dead ? (
          <img
            className="phud-weapon-icon"
            src={weaponDisplayNameToIconUrl(inv.bestWeapon)}
            alt={inv.bestWeapon}
            title={inv.bestWeapon}
            onError={(e) => { (e.currentTarget as HTMLImageElement).style.display = 'none'; }}
          />
        ) : (
          <span className="phud-weapon-placeholder" />
        )}
        {inv.grenades.length > 0 && (
          <span className="phud-nades">
            {inv.grenades.map((g, i) => (
              <img
                key={i}
                className="phud-nade-icon"
                src={`${EQUIPMENT_ICON_BASE}/${g.iconStem}.svg`}
                alt={g.type}
                title={g.type}
                style={{ filter: `brightness(0) saturate(1) ${g.filter}` }}
                onError={(e) => { (e.currentTarget as HTMLImageElement).style.display = 'none'; }}
              />
            ))}
          </span>
        )}
      </div>

      {/* Row 4: K/D · equip value · armor · defuser */}
      <div className="phud-row4">
        <span className="phud-kd">
          <span className="phud-kd-kills" style={{ color: side === 'ct' ? 'var(--ct-color)' : 'var(--t-color)' }}>
            <KillIcon side={side} />{player.kills}
          </span>
          <span className="phud-kd-deaths">
            <DeathIcon />{player.deaths}
          </span>
        </span>
        <span className="phud-equip-val">${player.money.toLocaleString()}</span>
        <span className="phud-equip-badges">
          {hasArmor && (
            <span
              className="phud-armor-badge"
              title={hasHelmet ? 'Kevlar + Helmet' : 'Kevlar Vest'}
            >
              <img
                className="phud-equip-icon"
                src={`${PHUD_ICON_BASE}/armor.svg`}
                alt={hasHelmet ? 'Kevlar + Helmet' : 'Kevlar'}
                onError={(e) => { (e.currentTarget as HTMLImageElement).style.display = 'none'; }}
              />
              {hasHelmet && (
                <img
                  className="phud-armor-badge__helmet"
                  src={`${PHUD_ICON_BASE}/helmet.svg`}
                  alt=""
                />
              )}
            </span>
          )}
          {player.defuser && (
            <img
              className="phud-equip-icon"
              src={`${EQUIPMENT_ICON_BASE}/defuser.svg`}
              alt="Defuse Kit"
              title="Defuse Kit"
              onError={(e) => { (e.currentTarget as HTMLImageElement).style.display = 'none'; }}
            />
          )}
        </span>
      </div>
    </div>
  );
}

// â”€â”€â”€ Public component â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

interface PlayerHUDProps {
  side: 'ct' | 't';
}

export default function PlayerHUD({ side }: PlayerHUDProps) {
  const roundData  = useAppStore(s => s.roundData);
  const frameIndex = useAppStore(s => s.frameIndex);

  const players = useMemo(() => {
    if (!roundData) return [] as PlayerState[];
    const frame = roundData.frames[frameIndex];
    if (!frame) return [] as PlayerState[];
    return frame.players
      .filter(p => p.side === side)
      .sort((a, b) => {
        if (a.alive !== b.alive) return a.alive ? -1 : 1;
        return a.name.localeCompare(b.name);
      });
  }, [roundData, frameIndex, side]);

  const inventory = useMemo(() => {
    if (!roundData || players.length === 0) return new Map<string, Inventory>();
    return computeInventory(players);
  }, [players]);

  if (!roundData || players.length === 0) return null;

  const label      = side === 't' ? 'Terrorists' : 'Counter-Terrorists';
  const aliveCount = players.filter(p => p.alive).length;

  return (
    <div className={`player-hud player-hud--${side}`}>
      <div className={`phud-header phud-header--${side}`}>
        <span className="phud-header-label">{label}</span>
        <span className="phud-header-alive">{aliveCount}v</span>
      </div>
      <div className="phud-cards">
        {players.map((p, i) => (
          <PlayerCard
            key={p.name}
            slot={i + 1}
            player={p}
            inv={inventory.get(p.name) ?? { bestWeapon: null, grenades: [] }}
            side={side}
          />
        ))}
      </div>
    </div>
  );
}


