/**
 * API client for the FastAPI backend.
 */

import type {
  DemoInfo,
  RoundData,
  AggregatedPlayerData,
  PlayerStats,
  PlayerViewData,
  Scoreboard,
  RoundSwingData,
} from '../types/demo';

const BASE = '/api';

async function fetchJSON<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init);
  if (!res.ok) {
    const detail = await res.text();
    throw new Error(`API error ${res.status}: ${detail}`);
  }
  return res.json();
}

/** Load (add) a demo.  Returns {demo, demo_index}. */
export async function loadDemo(
  path: string,
): Promise<{ demo: DemoInfo; demo_index: number }> {
  return fetchJSON<{ demo: DemoInfo; demo_index: number }>(
    `${BASE}/demo/load`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ path }),
    },
  );
}

/** Get info about all loaded demos. */
export async function getAllDemos(): Promise<{
  demos: DemoInfo[];
  map_name: string | null;
}> {
  return fetchJSON(`${BASE}/demo/info`);
}

/** Remove all loaded demos. */
export async function clearDemos(): Promise<void> {
  await fetch(`${BASE}/demo/clear`, { method: 'DELETE' });
}

/** Remove a single demo by index. */
export async function removeDemo(demoIndex: number): Promise<void> {
  await fetch(`${BASE}/demo/${demoIndex}`, { method: 'DELETE' });
}

export async function getRound(
  roundNum: number,
  decimation: number = 2,
  demoIndex: number = 0,
): Promise<RoundData> {
  return fetchJSON<RoundData>(
    `${BASE}/rounds/${roundNum}?decimation=${decimation}&demo_index=${demoIndex}`,
  );
}

export async function getPlayerRounds(
  playerName: string,
  side: string,
  decimation: number = 2,
): Promise<AggregatedPlayerData> {
  return fetchJSON<AggregatedPlayerData>(
    `${BASE}/players/${encodeURIComponent(playerName)}/rounds?side=${side}&decimation=${decimation}`,
  );
}

export async function getPlayerStats(
  playerName: string,
): Promise<PlayerStats> {
  return fetchJSON<PlayerStats>(
    `${BASE}/players/${encodeURIComponent(playerName)}/stats`,
  );
}

/** Fetch all rounds for a player across all loaded demos (for Player View). */
export async function getPlayerView(
  playerName: string,
  decimation: number = 4,
): Promise<PlayerViewData> {
  return fetchJSON<PlayerViewData>(
    `${BASE}/players/${encodeURIComponent(playerName)}/view?decimation=${decimation}`,
  );
}

export function radarImageUrl(mapName: string): string {
  return `${BASE}/assets/map/${mapName}/radar.png`;
}

/** Fetch the match scoreboard (K/A/D/ADR/KAST/Swing/Rating) for all players. */
export async function getScoreboard(demoIndex: number = 0): Promise<Scoreboard> {
  return fetchJSON<Scoreboard>(`${BASE}/stats/scoreboard?demo_index=${demoIndex}`);
}

/** Fetch Round Swing data for all rounds. */
export async function getAllRoundSwing(demoIndex: number = 0): Promise<RoundSwingData[]> {
  return fetchJSON<RoundSwingData[]>(`${BASE}/stats/swing?demo_index=${demoIndex}`);
}

/** Fetch Round Swing data for a specific round. */
export async function getRoundSwing(roundNum: number, demoIndex: number = 0): Promise<RoundSwingData> {
  return fetchJSON<RoundSwingData>(`${BASE}/stats/swing/${roundNum}?demo_index=${demoIndex}`);
}

const EQUIPMENT_ICON_BASE = '/icons/panorama/images/icons/equipment';

/** Weapon name overrides: awpy internal name (after stripping weapon_ prefix) → SVG filename stem */
const WEAPON_ICON_OVERRIDES: Record<string, string> = {
  r8revolver: 'revolver',
};

/**
 * Returns the URL of the local SVG icon for a given weapon name.
 * Handles names with or without the "weapon_" prefix (e.g. "weapon_ak47" or "ak47").
 */
export function weaponIconUrl(weaponName: string): string {
  const base = weaponName.replace(/^weapon_/, '');
  const iconName = WEAPON_ICON_OVERRIDES[base] ?? base;
  return `${EQUIPMENT_ICON_BASE}/${iconName}.svg`;
}

/** Maps awpy active_weapon_name display strings → SVG filename stems */
const WEAPON_DISPLAY_NAME_MAP: Record<string, string> = {
  'AK-47': 'ak47',
  'AWP': 'awp',
  'M4A4': 'm4a1',
  'M4A1-S': 'm4a1_silencer',
  'USP-S': 'usp_silencer',
  'Glock-18': 'glock',
  'Desert Eagle': 'deagle',
  'P2000': 'p2000',
  'P250': 'p250',
  'Five-SeveN': 'fiveseven',
  'Tec-9': 'tec9',
  'Dual Berettas': 'elite',
  'FAMAS': 'famas',
  'Galil AR': 'galilar',
  'MAC-10': 'mac10',
  'MP5-SD': 'mp5sd',
  'MP7': 'mp7',
  'MP9': 'mp9',
  'PP-Bizon': 'bizon',
  'UMP-45': 'ump45',
  'P90': 'p90',
  'SSG 08': 'ssg08',
  'SG 553': 'sg556',
  'AUG': 'aug',
  'SCAR-20': 'scar20',
  'G3SG1': 'g3sg1',
  'XM1014': 'xm1014',
  'Nova': 'nova',
  'MAG-7': 'mag7',
  'Sawed-Off': 'sawedoff',
  'M249': 'm249',
  'Negev': 'negev',
  'Zeus x27': 'taser',
  'C4 Explosive': 'c4',
  'Flashbang': 'flashbang',
  'High Explosive Grenade': 'hegrenade',
  'Smoke Grenade': 'smokegrenade',
  'Molotov': 'molotov',
  'Incendiary Grenade': 'incgrenade',
  'Decoy Grenade': 'decoy',
  'Bayonet': 'bayonet',
  'Bowie Knife': 'knife_bowie',
  'Kukri Knife': 'knife_kukri',
  'Talon Knife': 'knife_tactical',
  'Stiletto Knife': 'knife_stiletto',
  'Ursus Knife': 'knife_ursus',
  'Navaja Knife': 'knife_gypsy_jackknife',
  'Butterfly Knife': 'knife_butterfly',
  'Karambit': 'knife_karambit',
  'M9 Bayonet': 'knife_m9_bayonet',
  'Flip Knife': 'knife_flip',
  'Gut Knife': 'knife_gut',
  'Huntsman Knife': 'knife_tactical',
  'Shadow Daggers': 'knife_push',
  'Paracord Knife': 'knife_cord',
  'Survival Knife': 'knife_canis',
  'Nomad Knife': 'knife_outdoor',
  'Skeleton Knife': 'knife_skeleton',
  'Classic Knife': 'knife_css',
  'knife': 'knife',
  'knife_t': 'knife_t',
};

/**
 * Returns the icon URL for an active_weapon_name display string like "AK-47".
 * Falls back to a generic knife icon if the name is not recognized.
 */
export function weaponDisplayNameToIconUrl(displayName: string): string {
  const stem = WEAPON_DISPLAY_NAME_MAP[displayName];
  if (!stem) return `${EQUIPMENT_ICON_BASE}/knife.svg`;
  return `${EQUIPMENT_ICON_BASE}/${stem}.svg`;
}
