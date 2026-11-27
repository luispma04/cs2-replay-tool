/**
 * TypeScript types matching the backend Pydantic models.
 */

export interface MapMeta {
  pos_x: number;
  pos_y: number;
  scale: number;
}

export interface PlayerState {
  name: string;
  side: string; // "ct" | "t"
  x: number;
  y: number;
  z: number;
  alive: boolean;
  health: number;
  yaw: number;
  flash_duration: number; // seconds of flash (0 = not flashed)
  weapon: string;         // active weapon display name, e.g. "AK-47"
  money: number;          // cash balance = start_balance - cash_spent_this_round
  kills: number;
  deaths: number;
  armor: number;          // 0 = no armor, >0 = has armor
  helmet: boolean;
  defuser: boolean;       // CT defuse kit
  is_defusing: boolean;   // currently performing a defuse action
  inventory: string[];    // full item list from awpy tick data (display names)
}

export interface Frame {
  tick: number;
  players: PlayerState[];
}

export interface KillEvent {
  tick: number;
  attacker: string;
  attacker_side: string;
  victim: string;
  victim_side: string;
  weapon: string;
  headshot: boolean;
  thrusmoke: boolean;
  noscope: boolean;
  attackerblind: boolean;
  attackerinair: boolean;
  penetrated: number;
}

export interface GrenadeTrajectory {
  entity_id: number;
  grenade_type: string;
  thrower: string;
  thrower_side: string;
  path: number[][]; // [[x, y, tick], ...]
  start_tick: number;
  land_tick: number;
}

export interface SmokeEvent {
  x: number;
  y: number;
  start_tick: number;
  end_tick: number;
  thrower: string;
  thrower_side: string;
}

export interface InfernoEvent {
  x: number;
  y: number;
  start_tick: number;
  end_tick: number;
  thrower: string;
  thrower_side: string;
}

export interface BlindEvent {
  player: string;     // name of the blinded player
  tick: number;       // tick when the flash hit
  duration: number;   // total blind duration in seconds (peak value)
}

export interface BuyEvent {
  player: string;
  tick: number;
  item: string;   // display name: "AK-47", "Flashbang", "Kevlar Vest", "Defuse Kit", etc.
  cost: number;
}

export interface BombDropEvent {
  from_tick: number;   // tick when bomb was dropped
  until_tick: number;  // tick when bomb was picked up or planted
  x: number;           // world X of the landing position
  y: number;           // world Y of the landing position
  drop_x: number;      // world X of dropper at drop tick (animation start)
  drop_y: number;      // world Y of dropper at drop tick (animation start)
}

export interface RoundInfo {
  round_num: number;
  winner: string;
  reason: string;
  bomb_site: string;
}

export interface RoundData {
  map_name: string;
  round_num: number;
  frames: Frame[];
  kill_ticks: number[];
  freeze_end_tick: number;
  round_start_tick: number;
  kills: KillEvent[];
  grenades: GrenadeTrajectory[];
  smokes: SmokeEvent[];
  infernos: InfernoEvent[];
  blinds: BlindEvent[];
  buys: BuyEvent[];
  bomb_drops: BombDropEvent[];  // dropped while on ground; empty if none
  bomb_plant_tick: number | null;  // tick when bomb was planted; null if not planted
  bomb_plant_x: number | null;     // world X of plant position
  bomb_plant_y: number | null;     // world Y of plant position
  bomb_defuse_tick: number | null; // tick when bomb was defused; null if not defused
  round_end_tick: number;          // tick when round officially ended
  t_score: number;   // T rounds won before this round
  ct_score: number;  // CT rounds won before this round
}

export interface DemoInfo {
  map_name: string;
  map_meta: MapMeta;
  rounds: RoundInfo[];
  players: string[];
}

export interface PlayerRoundFrame {
  round_num: number;
  tick: number;
  x: number;
  y: number;
  z: number;
  alive: boolean;
  health: number;
  time_sec: number;
  yaw: number;
}

export interface AggregatedPlayerData {
  player_name: string;
  side: string;
  map_name: string;
  rounds_included: number[];
  frames: PlayerRoundFrame[];
  kills: KillEvent[];
  deaths: KillEvent[];
  grenades: GrenadeTrajectory[];
}

export interface UntradedDeath {
  round_num: number;
  tick: number;
  victim_x: number;
  victim_y: number;
  attacker: string;
  attacker_x: number;
  attacker_y: number;
  weapon: string;
  headshot: boolean;
  time_sec: number;
  side: string;
}

export interface FirstContact {
  round_num: number;
  tick: number;
  player_x: number;
  player_y: number;
  opponent_x: number;
  opponent_y: number;
  player_got_kill: boolean;
  opponent_name: string;
  weapon: string;
  time_sec: number;
  side: string;
}

export interface PlayerStats {
  player_name: string;
  map_name: string;
  all_positions: Record<string, number[][]>;
  pre_death_positions: Record<string, number[][]>;
  death_positions: Record<string, number[][]>;
  untraded_deaths: Record<string, UntradedDeath[]>;
  first_contacts: Record<string, FirstContact[]>;
}

// ─── Player View types ─────────────────────────────────────────────────────

/** A single round's data tagged with which demo it came from. */
export interface PlayerViewRound {
  demo_index: number;
  round_num: number;
  round_data: RoundData;
}

/** Response from the /players/{name}/view endpoint. */
export interface PlayerViewData {
  player_name: string;
  map_name: string;
  rounds: PlayerViewRound[];
}

// ─── Statistics / Scoreboard types ────────────────────────────────────────

export interface PlayerRoundRecord {
  round_num: number;
  side: string;
  kills: number;
  headshots: number;
  assists: number;
  deaths: number;
  damage: number;
  survived: boolean;
  traded: boolean;
  kast: boolean;
  eco_kill_points: number;
  multi_kill: number;
}

export interface PlayerScoreboardStats {
  player_name: string;
  team_side: string;       // "ct" | "t"
  rounds_played: number;
  kills: number;
  headshots: number;
  assists: number;
  deaths: number;
  adr: number;
  kast: number;            // [0, 1]
  hs_pct: number;          // [0, 1]
  kd: number;
  eco_kill_points_per_round: number;
  doubles: number;
  triples: number;
  quads: number;
  aces: number;
  multi_kill_rating: number;
  round_swing: number;     // average %-point swing per round
  rating: number;
  kast_rounds: boolean[];
  per_round: PlayerRoundRecord[];
}

export interface Scoreboard {
  players: PlayerScoreboardStats[];
}

// ─── Round Swing types ─────────────────────────────────────────────────────

export interface KillSwingEvent {
  tick: number;
  kill_index: number;
  attacker: string;
  attacker_side: string;
  victim: string;
  victim_side: string;
  weapon: string;
  t_alive_before: number;
  ct_alive_before: number;
  t_alive_after: number;
  ct_alive_after: number;
  prob_t_before: number;
  prob_t_after: number;
  raw_swing_t: number;           // change in T win probability
  credits: Record<string, number>; // player_name → swing credit
  credit_breakdown: Record<string, Record<string, number>>; // player_name → {component: amount}
}

export interface NonKillSwingEvent {
  event_type: string;            // "bomb_plant" | "bomb_defused" | "bomb_exploded" | "time_ran_out" | "ct_killed" | "t_killed"
  tick: number;
  player: string | null;         // planter / defuser name if applicable
  site: string | null;           // "A" or "B"
  prob_t_before: number;
  prob_t_after: number;
  raw_swing_t: number;
  credits: Record<string, number>;  // player_name → swing credit (bomb_plant only)
}

export interface RoundSwingData {
  round_num: number;
  initial_prob_t: number;
  events: KillSwingEvent[];
  non_kill_events: NonKillSwingEvent[];
  player_swings: Record<string, number>;  // cumulative per-player swing
  winner: string;
  final_prob_t: number;
  round_reason: string;
}
