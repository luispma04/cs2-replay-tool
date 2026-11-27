"""
models.py — Pydantic models for FastAPI JSON serialization.

These mirror the dataclasses in parser.py but use Pydantic for
automatic JSON encoding and OpenAPI schema generation.
"""

from __future__ import annotations

from pydantic import BaseModel


# ─── Round replay models ──────────────────────────────────────────────────────

class PlayerStateModel(BaseModel):
    name: str
    side: str
    x: float
    y: float
    z: float
    alive: bool
    health: int
    yaw: float = 0.0
    flash_duration: float = 0.0
    weapon: str = ""
    money: int = 0
    kills: int = 0
    deaths: int = 0
    armor: int = 0
    helmet: bool = False
    defuser: bool = False
    is_defusing: bool = False
    inventory: list[str] = []


class FrameModel(BaseModel):
    tick: int
    players: list[PlayerStateModel]


class KillEventModel(BaseModel):
    tick: int
    attacker: str
    attacker_side: str
    victim: str
    victim_side: str
    weapon: str
    headshot: bool
    thrusmoke: bool
    noscope: bool
    attackerblind: bool
    attackerinair: bool
    penetrated: int


class GrenadeTrajectoryModel(BaseModel):
    entity_id: int
    grenade_type: str
    thrower: str
    thrower_side: str
    path: list[list[float]]  # [[x, y, tick], ...]
    start_tick: int
    land_tick: int


class SmokeEventModel(BaseModel):
    x: float
    y: float
    start_tick: int
    end_tick: int
    thrower: str
    thrower_side: str


class InfernoEventModel(BaseModel):
    x: float
    y: float
    start_tick: int
    end_tick: int
    thrower: str
    thrower_side: str


class BlindEventModel(BaseModel):
    player: str
    tick: int
    duration: float  # total blind duration in seconds (peak/initial value)


class BuyEventModel(BaseModel):
    player: str
    tick: int
    item: str    # item display name e.g. "AK-47", "Flashbang", "Kevlar Vest"
    cost: int = 0


class BombDropEventModel(BaseModel):
    from_tick: int   # tick when bomb was dropped
    until_tick: int  # tick when bomb was picked up / planted
    x: float         # world X of the landing position
    y: float         # world Y of the landing position
    drop_x: float    # world X of dropper at drop tick (animation start)
    drop_y: float    # world Y of dropper at drop tick (animation start)


class RoundInfoModel(BaseModel):
    round_num: int
    winner: str
    reason: str
    bomb_site: str


class RoundDataModel(BaseModel):
    map_name: str
    round_num: int
    frames: list[FrameModel]
    kill_ticks: list[int]
    freeze_end_tick: int
    round_start_tick: int
    kills: list[KillEventModel]
    grenades: list[GrenadeTrajectoryModel]
    smokes: list[SmokeEventModel]
    infernos: list[InfernoEventModel]
    blinds: list[BlindEventModel] = []
    buys: list[BuyEventModel] = []
    bomb_drops: list[BombDropEventModel] = []
    bomb_plant_tick: int | None = None
    bomb_plant_x: float | None = None
    bomb_plant_y: float | None = None
    bomb_defuse_tick: int | None = None
    round_end_tick: int = 0
    t_score: int = 0
    ct_score: int = 0


# ─── Demo info models ─────────────────────────────────────────────────────────

class MapMetaModel(BaseModel):
    pos_x: float
    pos_y: float
    scale: float


class DemoInfoModel(BaseModel):
    map_name: str
    map_meta: MapMetaModel
    rounds: list[RoundInfoModel]
    players: list[str]


# ─── Player models ────────────────────────────────────────────────────────────

class PlayerRoundFrameModel(BaseModel):
    round_num: int
    tick: int
    x: float
    y: float
    z: float
    alive: bool
    health: int
    time_sec: float
    yaw: float = 0.0


class AggregatedPlayerDataModel(BaseModel):
    player_name: str
    side: str
    map_name: str
    rounds_included: list[int]
    frames: list[PlayerRoundFrameModel]
    kills: list[KillEventModel]
    deaths: list[KillEventModel]
    grenades: list[GrenadeTrajectoryModel]


# ─── Statistics models ────────────────────────────────────────────────────────

class UntradedDeathModel(BaseModel):
    round_num: int
    tick: int
    victim_x: float
    victim_y: float
    attacker: str
    attacker_x: float
    attacker_y: float
    weapon: str
    headshot: bool
    time_sec: float
    side: str = ""


class FirstContactModel(BaseModel):
    round_num: int
    tick: int
    player_x: float
    player_y: float
    opponent_x: float
    opponent_y: float
    player_got_kill: bool
    opponent_name: str
    weapon: str
    time_sec: float
    side: str = ""


class PlayerStatsModel(BaseModel):
    player_name: str
    map_name: str
    # Per-side position data: {side_key: [[x, y], ...]}
    all_positions: dict[str, list[list[float]]]
    pre_death_positions: dict[str, list[list[float]]]
    death_positions: dict[str, list[list[float]]]
    untraded_deaths: dict[str, list[UntradedDeathModel]]
    first_contacts: dict[str, list[FirstContactModel]]


# ─── Heatmap models ──────────────────────────────────────────────────────────

class HeatmapDataModel(BaseModel):
    """Pre-computed KDE heatmap as a 2D grid for the frontend."""
    grid: list[list[float]]  # 2D density grid [rows][cols]
    x_min: float
    x_max: float
    y_min: float
    y_max: float


# ─── Statistics / Scoreboard models ──────────────────────────────────────────

class PlayerRoundRecordModel(BaseModel):
    """Per-round performance record for one player."""
    round_num: int
    side: str
    kills: int = 0
    headshots: int = 0
    assists: int = 0
    deaths: int = 0
    damage: int = 0
    survived: bool = False
    traded: bool = False
    kast: bool = False
    eco_kill_points: float = 0.0
    multi_kill: int = 0


class PlayerScoreboardStatsModel(BaseModel):
    """Full scoreboard statistics for one player."""
    player_name: str
    team_side: str           # "ct" or "t"
    rounds_played: int = 0
    kills: int = 0
    headshots: int = 0
    assists: int = 0
    deaths: int = 0
    adr: float = 0.0
    kast: float = 0.0        # [0, 1]
    hs_pct: float = 0.0      # [0, 1]
    kd: float = 0.0
    eco_kill_points_per_round: float = 0.0
    doubles: int = 0
    triples: int = 0
    quads: int = 0
    aces: int = 0
    multi_kill_rating: float = 0.0
    round_swing: float = 0.0  # average %-point swing per round
    rating: float = 1.0
    kast_rounds: list[bool] = []
    per_round: list[PlayerRoundRecordModel] = []


class ScoreboardModel(BaseModel):
    """Full match scoreboard: all players."""
    players: list[PlayerScoreboardStatsModel]


# ─── Round Swing timeline models ─────────────────────────────────────────────

class KillSwingEventModel(BaseModel):
    """Win-probability change from a single kill."""
    tick: int
    kill_index: int
    attacker: str
    attacker_side: str
    victim: str
    victim_side: str
    weapon: str
    t_alive_before: int
    ct_alive_before: int
    t_alive_after: int
    ct_alive_after: int
    prob_t_before: float
    prob_t_after: float
    raw_swing_t: float           # change in T win probability
    credits: dict[str, float]    # player_name → swing credit received
    credit_breakdown: dict[str, dict[str, float]]  # player_name → {component: amount}


class NonKillSwingEventModel(BaseModel):
    """Win-probability change from a non-kill event (bomb plant, defuse, etc.)."""
    event_type: str              # "bomb_plant" | "bomb_defused" | "bomb_exploded" | "time_ran_out" | "ct_killed" | "t_killed"
    tick: int
    player: str | None           # planter / defuser name if applicable
    site: str | None             # "A" or "B" for bomb events
    prob_t_before: float
    prob_t_after: float
    raw_swing_t: float           # change in T win probability
    credits: dict[str, float]    # player_name → swing credit


class RoundSwingDataModel(BaseModel):
    """Complete swing timeline for one round."""
    round_num: int
    initial_prob_t: float
    events: list[KillSwingEventModel]
    non_kill_events: list[NonKillSwingEventModel]
    player_swings: dict[str, float]  # cumulative per-player swing this round
    winner: str
    final_prob_t: float
    round_reason: str
