"""
parser.py — CS2 demo parsing using awpy.

Parses a .dem file and extracts per-round, per-tick player data
into structured dataclasses ready for rendering.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import polars as pl
from awpy import Demo

from .config import get_map_meta, MapMeta


# ─── Data Structures ─────────────────────────────────────────────────────────

@dataclass
class PlayerState:
    """State of a single player at a single tick."""
    name: str
    side: str           # "ct" or "t"
    x: float
    y: float
    z: float
    alive: bool
    health: int
    yaw: float = 0.0              # view angle in degrees
    flash_duration: float = 0.0   # seconds of flash remaining (0 = not flashed)
    weapon: str = ""              # active weapon display name (e.g. "AK-47")
    money: int = 0                # cash balance = start_balance − cash_spent_this_round
    kills: int = 0                # kills so far in the round
    deaths: int = 0               # deaths so far in the round
    armor: int = 0                # armor value (0 = no armor)
    helmet: bool = False          # has helmet
    defuser: bool = False         # has defuse kit (CT only)
    is_defusing: bool = False        # currently defusing the bomb
    inventory: list[str] = field(default_factory=list)  # all items in player's inventory


@dataclass
class Frame:
    """All player states at a single tick."""
    tick: int
    players: list[PlayerState] = field(default_factory=list)


@dataclass
class RoundInfo:
    """Summary info for a round (used to populate the round list UI)."""
    round_num: int
    winner: str         # "ct" or "t"
    reason: str         # e.g. "t_killed", "bomb_defused"
    bomb_site: str      # "A", "B", or "not_planted"


@dataclass
class KillEvent:
    """A single kill that occurred in the round."""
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


@dataclass
class GrenadeTrajectory:
    """Full flight path of a single grenade entity."""
    entity_id: int
    grenade_type: str   # "CSmokeGrenade","CFlashbang","CMolotovGrenade","CHEGrenade","CIncGrenade"
    thrower: str
    thrower_side: str
    # List of (world_x, world_y, tick) along the flight path
    path: list[tuple[float, float, int]] = field(default_factory=list)

    @property
    def start_tick(self) -> int:
        return self.path[0][2] if self.path else 0

    @property
    def land_tick(self) -> int:
        return self.path[-1][2] if self.path else 0


@dataclass
class SmokeEvent:
    """A smoke grenade that is active between start_tick and end_tick."""
    x: float            # world X of smoke center
    y: float            # world Y of smoke center
    start_tick: int
    end_tick: int
    thrower: str
    thrower_side: str


@dataclass
class InfernoEvent:
    """A molotov/incendiary fire active between start_tick and end_tick."""
    x: float
    y: float
    start_tick: int
    end_tick: int
    thrower: str
    thrower_side: str


@dataclass
class BlindEvent:
    """A single player-blind flash event from the game engine."""
    player: str         # player name who was blinded
    tick: int           # tick when the flash hit
    duration: float     # total blind duration in seconds (the initial/peak value)


@dataclass
class BuyEvent:
    """An item_purchase game event — player bought an item in the buy phase."""
    player: str   # player name (from event 'name' field)
    tick: int
    item: str     # item display name e.g. "AK-47", "Flashbang", "Kevlar Vest"
    cost: int = 0


@dataclass
class BombDropEvent:
    """A period during which the bomb is on the ground (dropped but not yet picked up/planted)."""
    from_tick: int   # tick when the bomb was dropped
    until_tick: int  # tick when the bomb was picked up or planted (or round end)
    x: float         # world X of the landing position (where it came to rest)
    y: float         # world Y of the landing position
    drop_x: float    # world X of the dropper at drop tick (animation start)
    drop_y: float    # world Y of the dropper at drop tick (animation start)


@dataclass
class RoundData:
    """Full parsed data for a single round, ready for replay."""
    map_name: str
    map_meta: MapMeta
    round_num: int
    frames: list[Frame]
    kill_ticks: list[int]           # Ticks where kills occurred (for slider markers)
    freeze_end_tick: int            # Tick when freeze time ends (t=0 for round timer)
    round_start_tick: int           # Tick when the round begins (including freeze time)
    kills: list[KillEvent]          # All kills in this round
    grenades: list[GrenadeTrajectory]   # Grenade flight paths
    smokes: list[SmokeEvent]        # Smoke grenade events
    infernos: list[InfernoEvent]    # Molotov/incendiary fire events
    blinds: list[BlindEvent] = field(default_factory=list)  # Flash blind events
    buys: list[BuyEvent] = field(default_factory=list)       # Item purchase events
    bomb_drops: list[BombDropEvent] = field(default_factory=list)  # Dropped bomb intervals
    bomb_plant_tick: int | None = None   # Tick when bomb was planted (None if not planted)
    bomb_plant_x: float | None = None    # World X of plant position
    bomb_plant_y: float | None = None    # World Y of plant position
    bomb_defuse_tick: int | None = None  # Tick when bomb was defused (None if not defused)
    round_end_tick: int = 0              # Tick when the round officially ended
    t_score: int = 0    # T rounds won before this round
    ct_score: int = 0   # CT rounds won before this round


@dataclass
class DemoInfo:
    """Top-level info extracted after parsing a demo."""
    map_name: str
    map_meta: MapMeta
    rounds: list[RoundInfo]
    # Raw DataFrames kept in memory for fast per-round extraction
    _ticks_df: pl.DataFrame
    _kills_df: pl.DataFrame
    _rounds_df: pl.DataFrame
    _grenades_df: pl.DataFrame
    _smokes_df: pl.DataFrame
    _infernos_df: pl.DataFrame
    _blinds_df: pl.DataFrame = field(default_factory=pl.DataFrame)
    _purchases_df: pl.DataFrame = field(default_factory=pl.DataFrame)
    _bomb_dropped_df: pl.DataFrame = field(default_factory=pl.DataFrame)
    _bomb_pickup_df: pl.DataFrame = field(default_factory=pl.DataFrame)
    _bomb_planted_df: pl.DataFrame = field(default_factory=pl.DataFrame)
    _bomb_defused_df: pl.DataFrame = field(default_factory=pl.DataFrame)
    _damage_df: pl.DataFrame = field(default_factory=pl.DataFrame)


@dataclass
class PlayerRoundFrame:
    """A single player's state at a single tick, tagged with round info."""
    round_num: int
    tick: int
    x: float
    y: float
    z: float
    alive: bool
    health: int
    # Seconds elapsed since freeze_end of that round
    time_sec: float
    yaw: float = 0.0


@dataclass
class AggregatedPlayerData:
    """All data for one player across multiple rounds."""
    player_name: str
    side: str                           # "ct" or "t"
    map_name: str
    map_meta: MapMeta
    rounds_included: list[int]          # which round numbers are included
    frames: list[PlayerRoundFrame]      # all positions across all rounds
    kills: list[KillEvent]              # all kills by this player
    deaths: list[KillEvent]             # all deaths of this player (victim)
    grenades: list[GrenadeTrajectory]   # all grenade trajectories thrown by player


# ─── Statistics data structures ──────────────────────────────────────────────

TRADE_WINDOW_TICKS = 5 * 64  # 5 seconds at 64 Hz


@dataclass
class UntradedDeath:
    """A death that was NOT traded (no enemy killed within trade window)."""
    round_num: int
    tick: int
    victim_x: float
    victim_y: float
    attacker: str
    attacker_x: float
    attacker_y: float
    weapon: str
    headshot: bool
    time_sec: float  # seconds into the round (after freeze)
    side: str = ""   # "ct" or "t"


@dataclass
class FirstContact:
    """The first kill of a round involving the selected player."""
    round_num: int
    tick: int
    player_x: float
    player_y: float
    opponent_x: float
    opponent_y: float
    player_got_kill: bool   # True = player got the opening kill, False = died first
    opponent_name: str
    weapon: str
    time_sec: float
    side: str = ""   # "ct" or "t"


@dataclass
class PlayerStats:
    """All statistics for a single player across the demo."""
    player_name: str
    map_name: str
    map_meta: MapMeta
    # Per-side data: keys are "ct", "t", "all"
    all_positions: dict[str, list[tuple[float, float]]]
    pre_death_positions: dict[str, list[tuple[float, float]]]
    death_positions: dict[str, list[tuple[float, float]]]  # exact death locations
    untraded_deaths: dict[str, list[UntradedDeath]]
    first_contacts: dict[str, list[FirstContact]]

def load_demo(demo_path: str) -> DemoInfo:
    """Parse a CS2 demo file and return top-level metadata.

    This parses the full demo once — subsequent round loads are
    fast DataFrame filters, no re-parsing required.

    Args:
        demo_path: Path to the .dem file.

    Returns:
        DemoInfo with map name, round list, and raw DataFrames.

    Raises:
        FileNotFoundError: If demo_path does not exist.
        KeyError: If the demo's map is not in our registry.
    """
    import pathlib
    if not pathlib.Path(demo_path).exists():
        raise FileNotFoundError(f"Demo file not found: {demo_path}")

    dem = Demo(demo_path)
    dem.parse(player_props=["X", "Y", "Z", "health", "yaw", "flash_duration",
                             "active_weapon_name",
                             "kills_total", "deaths_total",
                             "armor", "has_helmet", "has_defuser", "is_defusing",
                             "start_balance", "cash_spent_this_round",
                             "inventory"])

    map_name: str = dem.header["map_name"]
    map_meta = get_map_meta(map_name)
    rounds_info = _extract_round_info(dem.rounds)

    # Parse game events for accurate flash timing, item purchases, and bomb events
    try:
        events = dem.parse_events(
            ["player_blind", "item_purchase", "bomb_dropped", "bomb_pickup",
             "bomb_planted", "bomb_defused", "player_hurt"]
        )
        blinds_df        = events.get("player_blind",  pl.DataFrame())
        purchases_df     = events.get("item_purchase", pl.DataFrame())
        bomb_dropped_df  = events.get("bomb_dropped",  pl.DataFrame())
        bomb_pickup_df   = events.get("bomb_pickup",   pl.DataFrame())
        bomb_planted_df  = events.get("bomb_planted",  pl.DataFrame())
        bomb_defused_df  = events.get("bomb_defused",  pl.DataFrame())
        damage_df        = events.get("player_hurt",   pl.DataFrame())
    except Exception:
        blinds_df        = pl.DataFrame()
        purchases_df     = pl.DataFrame()
        bomb_dropped_df  = pl.DataFrame()
        bomb_pickup_df   = pl.DataFrame()
        bomb_planted_df  = pl.DataFrame()
        bomb_defused_df  = pl.DataFrame()
        damage_df        = pl.DataFrame()

    # Enrich grenades with thrower_side from ticks (per round, so halftime
    # side-swaps are handled correctly).
    _grenades_raw = dem.grenades
    if "thrower_side" not in _grenades_raw.columns:
        _side_lookup = (
            dem.ticks
            .select(["round_num", "name", "side"])
            .unique(subset=["round_num", "name"])
            .rename({"name": "thrower"})
        )
        _grenades_enriched = _grenades_raw.join(
            _side_lookup, on=["round_num", "thrower"], how="left"
        ).rename({"side": "thrower_side"})
    else:
        _grenades_enriched = _grenades_raw

    return DemoInfo(
        map_name=map_name,
        map_meta=map_meta,
        rounds=rounds_info,
        _ticks_df=dem.ticks,
        _kills_df=dem.kills,
        _rounds_df=dem.rounds,
        _grenades_df=_grenades_enriched,
        _smokes_df=dem.smokes,
        _infernos_df=dem.infernos,
        _blinds_df=blinds_df,
        _purchases_df=purchases_df,
        _bomb_dropped_df=bomb_dropped_df,
        _bomb_pickup_df=bomb_pickup_df,
        _bomb_planted_df=bomb_planted_df,
        _bomb_defused_df=bomb_defused_df,
        _damage_df=damage_df,
    )


def extract_round(
    demo_info: DemoInfo,
    round_num: int,
    decimation: int = 1,
) -> RoundData:
    """Extract all data for a specific round.

    Args:
        demo_info: Previously loaded DemoInfo (from load_demo).
        round_num:  The 1-based round number to extract.
        decimation: Keep every Nth tick (1 = all ticks).

    Returns:
        RoundData with frames, kills, grenade paths, smokes, infernos.

    Raises:
        ValueError: If round_num is out of range.
    """
    total_rounds = len(demo_info.rounds)
    if round_num < 1 or round_num > total_rounds:
        raise ValueError(
            f"round_num {round_num} out of range (1–{total_rounds})"
        )

    # ── Ticks ────────────────────────────────────────────────────────────
    round_ticks = (
        demo_info._ticks_df
        .filter(pl.col("round_num") == round_num)
        .sort("tick")
    )

    # ── Round timing ─────────────────────────────────────────────────────
    rrow = (
        demo_info._rounds_df
        .filter(pl.col("round_num") == round_num)
        .row(0, named=True)
    )
    freeze_end_tick  = int(rrow.get("freeze_end", 0) or 0)
    round_start_tick = int(rrow.get("start", 0) or 0)

    # Trim freeze time: keep only the last 3 seconds of buy-phase.
    LAST_FREEZE_TICKS = 3 * 64  # 192 ticks = 3 s at 64 tps
    round_ticks = round_ticks.filter(
        pl.col("tick") >= (freeze_end_tick - LAST_FREEZE_TICKS)
    )

    # ── Kills ─────────────────────────────────────────────────────────────
    round_kills_df = demo_info._kills_df.filter(pl.col("round_num") == round_num)
    kills = _extract_kills(round_kills_df)
    kill_ticks = sorted({k.tick for k in kills})

    # ── Grenade trajectories ───────────────────────────────────────────────
    grenade_trajectories = _extract_grenade_trajectories(
        demo_info._grenades_df, round_num
    )

    # ── Smokes ────────────────────────────────────────────────────────────
    smokes = _extract_smokes(demo_info._smokes_df, round_num)

    # ── Infernos ──────────────────────────────────────────────────────────
    infernos = _extract_infernos(demo_info._infernos_df, round_num)

    # ── Blind events ───────────────────────────────────────────────────────
    round_end_tick = int(rrow.get("end", round_start_tick + 100_000) or round_start_tick + 100_000)
    blinds = _extract_blinds(demo_info._blinds_df, round_start_tick, round_end_tick)
    buys   = _extract_purchases(demo_info._purchases_df, round_start_tick, round_end_tick + 500)
    bomb_drops = _extract_bomb_events(
        demo_info._bomb_dropped_df,
        demo_info._bomb_pickup_df,
        demo_info._bomb_planted_df,
        round_start_tick,
        round_end_tick,
        demo_info._ticks_df,
    )

    # ── Bomb plant tick + position ───────────────────────────────────────────
    bomb_plant_tick: int | None   = None
    bomb_plant_x:   float | None  = None
    bomb_plant_y:   float | None  = None
    if not demo_info._bomb_planted_df.is_empty() and "tick" in demo_info._bomb_planted_df.columns:
        planted_in_round = demo_info._bomb_planted_df.filter(
            (pl.col("tick") >= round_start_tick) & (pl.col("tick") <= round_end_tick)
        ).sort("tick")
        if len(planted_in_round) > 0:
            plant_row = planted_in_round.row(0, named=True)
            bomb_plant_tick = int(plant_row["tick"])
            # Look up planter's position from ticks_df at plant tick
            plant_sid = plant_row.get("user_steamid")
            if plant_sid is not None and not demo_info._ticks_df.is_empty() and "steamid" in demo_info._ticks_df.columns:
                pos_m = demo_info._ticks_df.filter(
                    (pl.col("tick") == bomb_plant_tick) & (pl.col("steamid") == plant_sid)
                )
                if len(pos_m) > 0:
                    bomb_plant_x = float(pos_m["X"][0] or 0.0)
                    bomb_plant_y = float(pos_m["Y"][0] or 0.0)

    # ── Bomb defuse tick ─────────────────────────────────────────────────
    bomb_defuse_tick: int | None = None
    if not demo_info._bomb_defused_df.is_empty() and "tick" in demo_info._bomb_defused_df.columns:
        defused_in_round = demo_info._bomb_defused_df.filter(
            (pl.col("tick") >= round_start_tick) & (pl.col("tick") <= round_end_tick)
        ).sort("tick")
        if len(defused_in_round) > 0:
            bomb_defuse_tick = int(defused_in_round["tick"][0])

    # ── Frames ────────────────────────────────────────────────────────────
    frames = _build_frames(round_ticks, decimation)

    # ── Scores (count wins in completed rounds before this one) ─────────
    completed = demo_info.rounds[:round_num - 1]
    t_score  = sum(1 for r in completed if r.winner == 't')
    ct_score = sum(1 for r in completed if r.winner == 'ct')

    return RoundData(
        map_name=demo_info.map_name,
        map_meta=demo_info.map_meta,
        round_num=round_num,
        frames=frames,
        kill_ticks=kill_ticks,
        freeze_end_tick=freeze_end_tick,
        round_start_tick=round_start_tick,
        kills=kills,
        grenades=grenade_trajectories,
        smokes=smokes,
        infernos=infernos,
        blinds=blinds,
        buys=buys,
        bomb_drops=bomb_drops,
        bomb_plant_tick=bomb_plant_tick,
        bomb_plant_x=bomb_plant_x,
        bomb_plant_y=bomb_plant_y,
        bomb_defuse_tick=bomb_defuse_tick,
        round_end_tick=round_end_tick,
        t_score=t_score,
        ct_score=ct_score,
    )


def extract_player_rounds(
    demo_info: DemoInfo,
    player_name: str,
    side: str,                          # "ct" or "t"
    decimation: int = 1,
) -> AggregatedPlayerData:
    """Extract all rounds where player played on the given side.

    Args:
        demo_info:    Previously loaded DemoInfo.
        player_name:  Exact player name string.
        side:         "ct" or "t".
        decimation:   Keep every Nth tick.

    Returns:
        AggregatedPlayerData with positions, kills, deaths, grenades.
    """
    from . import config as _cfg

    side = side.lower()
    all_frames:   list[PlayerRoundFrame]   = []
    all_kills:    list[KillEvent]          = []
    all_deaths:   list[KillEvent]          = []
    all_grenades: list[GrenadeTrajectory]  = []
    rounds_included: list[int]            = []

    for rinfo in demo_info.rounds:
        rn = rinfo.round_num

        # ── Check if this player played this side this round ───────────────
        round_ticks = (
            demo_info._ticks_df
            .filter(
                (pl.col("round_num") == rn) &
                (pl.col("name") == player_name) &
                (pl.col("side") == side)
            )
            .sort("tick")
        )
        if len(round_ticks) == 0:
            continue

        rounds_included.append(rn)

        # ── Round timing for time_sec calculation ──────────────────────────
        rrow = (
            demo_info._rounds_df
            .filter(pl.col("round_num") == rn)
            .row(0, named=True)
        )
        freeze_end = int(rrow.get("freeze_end", 0) or 0)

        # Trim freeze time: keep only the last 3 seconds of buy-phase.
        LAST_FREEZE_TICKS = 3 * 64
        round_ticks = round_ticks.filter(
            pl.col("tick") >= (freeze_end - LAST_FREEZE_TICKS)
        )

        # ── Player frames ──────────────────────────────────────────────────
        unique_ticks: list[int] = round_ticks["tick"].unique().sort().to_list()
        if decimation > 1:
            unique_ticks = unique_ticks[::decimation]

        for tick in unique_ticks:
            row = round_ticks.filter(pl.col("tick") == tick).row(0, named=True)
            hp = int(row.get("health", 0) or 0)
            all_frames.append(PlayerRoundFrame(
                round_num=rn,
                tick=tick,
                x=float(row.get("X", 0.0) or 0.0),
                y=float(row.get("Y", 0.0) or 0.0),
                z=float(row.get("Z", 0.0) or 0.0),
                alive=hp > 0,
                health=hp,
                time_sec=max(0.0, (tick - freeze_end) / _cfg.TICK_RATE),
                yaw=float(row.get("yaw", 0.0) or 0.0),
            ))

        # ── Kills & deaths ─────────────────────────────────────────────────
        round_kills_df = demo_info._kills_df.filter(pl.col("round_num") == rn)
        kills  = _extract_kills(round_kills_df.filter(pl.col("attacker_name") == player_name))
        deaths = _extract_kills(round_kills_df.filter(pl.col("victim_name")   == player_name))
        all_kills.extend(kills)
        all_deaths.extend(deaths)

        # ── Grenades thrown by player ──────────────────────────────────────
        gren_trajectories = _extract_grenade_trajectories(demo_info._grenades_df, rn)
        all_grenades.extend(g for g in gren_trajectories if g.thrower == player_name)

    return AggregatedPlayerData(
        player_name=player_name,
        side=side,
        map_name=demo_info.map_name,
        map_meta=demo_info.map_meta,
        rounds_included=rounds_included,
        frames=all_frames,
        kills=all_kills,
        deaths=all_deaths,
        grenades=all_grenades,
    )


def extract_player_stats(
    demo_info: DemoInfo,
    player_name: str,
) -> PlayerStats:
    """Extract statistics for a player across ALL rounds (both sides).

    Returns:
        PlayerStats with untraded deaths, pre-death heatmap positions,
        overall position heatmap, and first-contact data.
    """
    from . import config as _cfg

    # Per-side buckets
    all_positions: dict[str, list[tuple[float, float]]] = {"ct": [], "t": [], "all": []}
    pre_death_positions: dict[str, list[tuple[float, float]]] = {"ct": [], "t": [], "all": []}
    death_positions: dict[str, list[tuple[float, float]]] = {"ct": [], "t": [], "all": []}
    untraded_deaths: dict[str, list[UntradedDeath]] = {"ct": [], "t": [], "all": []}
    first_contacts: dict[str, list[FirstContact]] = {"ct": [], "t": [], "all": []}

    PRE_DEATH_SECS = 5.0
    pre_death_ticks = int(PRE_DEATH_SECS * _cfg.TICK_RATE)

    for rinfo in demo_info.rounds:
        rn = rinfo.round_num

        # Round timing
        rrow = (
            demo_info._rounds_df
            .filter(pl.col("round_num") == rn)
            .row(0, named=True)
        )
        freeze_end = int(rrow.get("freeze_end", 0) or 0)

        # ── Player ticks for position heatmap (sample every 8th tick) ──────
        player_ticks = (
            demo_info._ticks_df
            .filter(
                (pl.col("round_num") == rn) &
                (pl.col("name") == player_name) &
                (pl.col("health") > 0)
            )
            .sort("tick")
        )
        if len(player_ticks) == 0:
            continue

        unique_ticks = player_ticks["tick"].unique().sort().to_list()

        # Get this player's side in this round
        player_side = str(player_ticks.row(0, named=True).get("side", "")).lower()
        side_key = "ct" if "ct" in player_side else "t"

        # Filter out freeze time: only keep ticks after freeze_end
        # and skip positions where the player hasn't moved (stationary at spawn)
        prev_x: float | None = None
        prev_y: float | None = None
        MOVE_THRESHOLD = 2.0  # world units – ignore micro-jitter
        for t in unique_ticks[::8]:
            if t < freeze_end:
                continue
            row = player_ticks.filter(pl.col("tick") == t).row(0, named=True)
            x = float(row.get("X", 0.0) or 0.0)
            y = float(row.get("Y", 0.0) or 0.0)
            # Skip if still in the exact same spot (spawn/afk)
            if prev_x is not None:
                dx = x - prev_x
                dy = y - prev_y
                if (dx * dx + dy * dy) < MOVE_THRESHOLD * MOVE_THRESHOLD:
                    continue
            prev_x, prev_y = x, y
            all_positions[side_key].append((x, y))
            all_positions["all"].append((x, y))

        # ── Round kills ────────────────────────────────────────────────────
        round_kills_df = demo_info._kills_df.filter(
            pl.col("round_num") == rn
        ).sort("tick")
        round_kills_rows = list(round_kills_df.iter_rows(named=True))

        # ── First contact ──────────────────────────────────────────────────
        # First kill of the round that involves the player
        for krow in round_kills_rows:
            a_name = str(krow.get("attacker_name", "") or "")
            v_name = str(krow.get("victim_name", "") or "")
            if a_name == player_name or v_name == player_name:
                got_kill = a_name == player_name
                ktick = int(krow.get("tick", 0) or 0)
                fc = FirstContact(
                    round_num=rn,
                    tick=ktick,
                    player_x=float(krow.get("attacker_X" if got_kill else "victim_X", 0) or 0),
                    player_y=float(krow.get("attacker_Y" if got_kill else "victim_Y", 0) or 0),
                    opponent_x=float(krow.get("victim_X" if got_kill else "attacker_X", 0) or 0),
                    opponent_y=float(krow.get("victim_Y" if got_kill else "attacker_Y", 0) or 0),
                    player_got_kill=got_kill,
                    opponent_name=v_name if got_kill else a_name,
                    weapon=str(krow.get("weapon", "?") or "?"),
                    time_sec=max(0.0, (ktick - freeze_end) / _cfg.TICK_RATE),
                    side=side_key,
                )
                first_contacts[side_key].append(fc)
                first_contacts["all"].append(fc)
                break  # only the FIRST kill involving the player

        # ── Deaths + untraded deaths ───────────────────────────────────────
        for ki, krow in enumerate(round_kills_rows):
            v_name = str(krow.get("victim_name", "") or "")
            if v_name != player_name:
                continue
            death_tick = int(krow.get("tick", 0) or 0)
            vx = float(krow.get("victim_X", 0) or 0)
            vy = float(krow.get("victim_Y", 0) or 0)
            a_name = str(krow.get("attacker_name", "") or "")
            ax_ = float(krow.get("attacker_X", 0) or 0)
            ay_ = float(krow.get("attacker_Y", 0) or 0)
            a_side = str(krow.get("attacker_side", "") or "").lower()

            # Record exact death position
            death_positions[side_key].append((vx, vy))
            death_positions["all"].append((vx, vy))

            # Pre-death heatmap: player positions in last N seconds before death
            # (skip freeze time ticks)
            for t in unique_ticks:
                if t < freeze_end:
                    continue
                if death_tick - pre_death_ticks <= t <= death_tick:
                    row = player_ticks.filter(pl.col("tick") == t).row(0, named=True)
                    if int(row.get("health", 0) or 0) > 0:
                        pos = (
                            float(row.get("X", 0.0) or 0.0),
                            float(row.get("Y", 0.0) or 0.0),
                        )
                        pre_death_positions[side_key].append(pos)
                        pre_death_positions["all"].append(pos)

            # Check if this death was traded: did a teammate kill an enemy
            # within TRADE_WINDOW_TICKS after this death?
            traded = False
            for krow2 in round_kills_rows[ki + 1:]:
                t2 = int(krow2.get("tick", 0) or 0)
                if t2 - death_tick > TRADE_WINDOW_TICKS:
                    break
                # A trade = a teammate (same side as victim) killed an enemy
                a2_side = str(krow2.get("attacker_side", "") or "").lower()
                if a2_side == player_side:
                    traded = True
                    break

            if not traded:
                ud = UntradedDeath(
                    round_num=rn,
                    tick=death_tick,
                    victim_x=vx,
                    victim_y=vy,
                    attacker=a_name,
                    attacker_x=ax_,
                    attacker_y=ay_,
                    weapon=str(krow.get("weapon", "?") or "?"),
                    headshot=bool(krow.get("headshot", False)),
                    time_sec=max(0.0, (death_tick - freeze_end) / _cfg.TICK_RATE),
                    side=side_key,
                )
                untraded_deaths[side_key].append(ud)
                untraded_deaths["all"].append(ud)

    return PlayerStats(
        player_name=player_name,
        map_name=demo_info.map_name,
        map_meta=demo_info.map_meta,
        all_positions=all_positions,
        pre_death_positions=pre_death_positions,
        death_positions=death_positions,
        untraded_deaths=untraded_deaths,
        first_contacts=first_contacts,
    )


# ─── Internal helpers ─────────────────────────────────────────────────────────

def _extract_round_info(rounds_df: pl.DataFrame) -> list[RoundInfo]:
    infos: list[RoundInfo] = []
    for row in rounds_df.iter_rows(named=True):
        site = row.get("bomb_site") or "not_planted"
        infos.append(RoundInfo(
            round_num=int(row["round_num"]),
            winner=str(row.get("winner", "?")),
            reason=str(row.get("reason", "?")),
            bomb_site=site,
        ))
    return infos


def _extract_kills(kills_df: pl.DataFrame) -> list[KillEvent]:
    events: list[KillEvent] = []
    for row in kills_df.iter_rows(named=True):
        events.append(KillEvent(
            tick=int(row.get("tick", 0) or 0),
            attacker=str(row.get("attacker_name", "?") or "?"),
            attacker_side=str(row.get("attacker_side", "?") or "?").lower(),
            victim=str(row.get("victim_name", "?") or "?"),
            victim_side=str(row.get("victim_side", "?") or "?").lower(),
            weapon=str(row.get("weapon", "?") or "?"),
            headshot=bool(row.get("headshot", False)),
            thrusmoke=bool(row.get("thrusmoke", False)),
            noscope=bool(row.get("noscope", False)),
            attackerblind=bool(row.get("attackerblind", False)),
            attackerinair=bool(row.get("attackerinair", False)),
            penetrated=int(row.get("penetrated", 0) or 0),
        ))
    return sorted(events, key=lambda k: k.tick)


# ── Stasis detection (HE / Flash frozen-tail fix) ────────────────────────────

_STASIS_EPSILON = 0.1
_STASIS_TYPES   = {"CHEGrenadeProjectile", "CFlashbangProjectile"}


def _find_stasis_index(path: list[tuple[float, float, int]]) -> int | None:
    """Return the index of the first tick where (X, Y) stops changing."""
    if len(path) < 2:
        return None
    for i in range(len(path) - 1):
        x0, y0, _ = path[i]
        x1, y1, _ = path[i + 1]
        if abs(x1 - x0) <= _STASIS_EPSILON and abs(y1 - y0) <= _STASIS_EPSILON:
            return i
    return None


# Maps awpy grenade class variants to the 6 canonical types used throughout the app.
# NOTE: Non-Projectile entities (CFlashbang, CSmokeGrenade, etc.) always have null
# positions in awpy and are filtered out by is_not_null() before this mapping runs.
# CIncendiaryGrenade is also null-position only; both T Molotov and CT Incendiary
# fly as CMolotovProjectile, so both map to CMolotovGrenade.
_GRENADE_TYPE_NORMALIZE: dict[str, str] = {
    "CFlashbangProjectile":    "CFlashbang",
    "CSmokeGrenadeProjectile": "CSmokeGrenade",
    "CHEGrenadeProjectile":    "CHEGrenade",
    "CMolotovProjectile":      "CMolotovGrenade",
    "CDecoyProjectile":        "CDecoyGrenade",
}


def _extract_grenade_trajectories(
    grenades_df: pl.DataFrame,
    round_num: int,
) -> list[GrenadeTrajectory]:
    """Build per-entity grenade flight paths from the grenades DataFrame."""
    round_grens = (
        grenades_df
        .filter(
            (pl.col("round_num") == round_num) &
            pl.col("X").is_not_null() &
            pl.col("Y").is_not_null()
        )
        .sort("tick")
    )

    entities: dict[int, GrenadeTrajectory] = {}
    for row in round_grens.iter_rows(named=True):
        eid = int(row["entity_id"])
        if eid not in entities:
            raw_type = str(row.get("grenade_type", "") or "")
            entities[eid] = GrenadeTrajectory(
                entity_id=eid,
                grenade_type=_GRENADE_TYPE_NORMALIZE.get(raw_type, raw_type),
                thrower=str(row.get("thrower", "") or ""),
                thrower_side=str(row.get("thrower_side", "") or "").lower(),
                path=[],
            )
        entities[eid].path.append((
            float(row["X"]),
            float(row["Y"]),
            int(row["tick"]),
        ))

    # Trim ALL grenade paths at the first stasis point (frozen tail fix)
    for g in entities.values():
        stasis_idx = _find_stasis_index(g.path)
        if stasis_idx is not None:
            g.path = g.path[: stasis_idx + 1]

    return [g for g in entities.values() if len(g.path) >= 2]


def _extract_smokes(smokes_df: pl.DataFrame, round_num: int) -> list[SmokeEvent]:
    round_smokes = smokes_df.filter(pl.col("round_num") == round_num)
    events: list[SmokeEvent] = []
    for row in round_smokes.iter_rows(named=True):
        events.append(SmokeEvent(
            x=float(row.get("X", 0.0) or 0.0),
            y=float(row.get("Y", 0.0) or 0.0),
            start_tick=int(row.get("start_tick", 0) or 0),
            end_tick=int(row.get("end_tick", 0) or 0),
            thrower=str(row.get("thrower_name", "") or ""),
            thrower_side=str(row.get("thrower_side", "") or "").lower(),
        ))
    return events


def _extract_infernos(infernos_df: pl.DataFrame, round_num: int) -> list[InfernoEvent]:
    round_inf = infernos_df.filter(pl.col("round_num") == round_num)
    events: list[InfernoEvent] = []
    for row in round_inf.iter_rows(named=True):
        events.append(InfernoEvent(
            x=float(row.get("X", 0.0) or 0.0),
            y=float(row.get("Y", 0.0) or 0.0),
            start_tick=int(row.get("start_tick", 0) or 0),
            end_tick=int(row.get("end_tick", 0) or 0),
            thrower=str(row.get("thrower_name", "") or ""),
            thrower_side=str(row.get("thrower_side", "") or "").lower(),
        ))
    return events


def _extract_purchases(
    purchases_df: pl.DataFrame,
    round_start_tick: int,
    round_end_tick: int,
) -> list[BuyEvent]:
    """Extract item_purchase events that fall within the round's tick range.

    Refunds: awpy may include a boolean 'is_refund' column. We skip those rows.
    We also deduplicate: if the same player buys the same item at the exact same
    tick twice (awpy duplicate emission), we keep only one entry.
    """
    if purchases_df.is_empty() or "tick" not in purchases_df.columns:
        return []
    round_purchases = purchases_df.filter(
        (pl.col("tick") >= round_start_tick) &
        (pl.col("tick") <= round_end_tick)
    )

    # Drop refund rows if awpy provides the flag  (column may be absent)
    if "is_refund" in round_purchases.columns:
        round_purchases = round_purchases.filter(
            pl.col("is_refund").is_null() | (pl.col("is_refund") == False)  # noqa: E712
        )

    seen: set[tuple[str, int, str]] = set()
    events: list[BuyEvent] = []
    for row in round_purchases.iter_rows(named=True):
        player = str(row.get("name", "") or "")
        item   = str(row.get("item_name", "") or "")
        tick   = int(row.get("tick", 0))
        if not player or not item:
            continue
        key = (player, tick, item)
        if key in seen:
            continue
        seen.add(key)
        events.append(BuyEvent(
            player=player,
            tick=tick,
            item=item,
            cost=int(row.get("cost", 0) or 0),
        ))
    return events


def _extract_blinds(
    blinds_df: pl.DataFrame,
    round_start_tick: int,
    round_end_tick: int,
) -> list[BlindEvent]:
    """Extract player_blind events that fall within the round's tick range."""
    if blinds_df.is_empty() or "tick" not in blinds_df.columns:
        return []
    round_blinds = blinds_df.filter(
        (pl.col("tick") >= round_start_tick) &
        (pl.col("tick") <= round_end_tick)
    )
    events: list[BlindEvent] = []
    for row in round_blinds.iter_rows(named=True):
        events.append(BlindEvent(
            player=str(row.get("user_name", "") or ""),
            tick=int(row.get("tick", 0)),
            duration=float(row.get("blind_duration", 0.0) or 0.0),
        ))
    return events


def _extract_bomb_events(
    dropped_df: pl.DataFrame,
    pickup_df: pl.DataFrame,
    planted_df: pl.DataFrame,
    round_start_tick: int,
    round_end_tick: int,
    ticks_df: pl.DataFrame | None = None,
) -> list[BombDropEvent]:
    """Build a list of intervals during which the bomb is on the ground.

    Coordinates are looked up from ticks_df by (tick, steamid) because
    parse_events() does not include user_X/user_Y position columns.
    """
    if dropped_df.is_empty() or "tick" not in dropped_df.columns:
        return []

    # Filter each event type to this round's tick window
    def _in_round(df: pl.DataFrame) -> pl.DataFrame:
        if df.is_empty() or "tick" not in df.columns:
            return pl.DataFrame()
        return df.filter(
            (pl.col("tick") >= round_start_tick) &
            (pl.col("tick") <= round_end_tick)
        ).sort("tick")

    round_dropped = _in_round(dropped_df)
    if len(round_dropped) == 0:
        return []

    round_pickup  = _in_round(pickup_df)
    round_planted = _in_round(planted_df)

    # Collect all end-of-drop ticks (pickup or planted)
    end_ticks: list[int] = []
    for df in (round_pickup, round_planted):
        if not df.is_empty() and "tick" in df.columns:
            end_ticks.extend(df["tick"].to_list())
    end_ticks.sort()

    # Build pickup rows list for cross-referencing with drop end ticks
    pickup_rows: list[dict] = (
        list(round_pickup.iter_rows(named=True)) if not round_pickup.is_empty() else []
    )

    def _lookup_pos(tick: int, steamid: object) -> tuple[float, float]:
        """Look up a player's X/Y from ticks_df at the given tick."""
        if ticks_df is None or steamid is None or "steamid" not in ticks_df.columns:
            return 0.0, 0.0
        match = ticks_df.filter(
            (pl.col("tick") == tick) & (pl.col("steamid") == steamid)
        )
        if len(match) > 0:
            return float(match["X"][0] or 0.0), float(match["Y"][0] or 0.0)
        return 0.0, 0.0

    results: list[BombDropEvent] = []
    for row in round_dropped.iter_rows(named=True):
        drop_tick = int(row.get("tick", 0))

        # Find first pickup/plant strictly after this drop tick
        until_tick = round_end_tick
        pickup_tick: int | None = None
        pickup_steamid: object = None
        for et in end_ticks:
            if et > drop_tick:
                until_tick = et
                break

        # Check if the end event is a pickup (not a plant) and grab the picker's steamid.
        # The pickup position is where the bomb actually landed — more accurate than
        # the dropper's position, which may differ due to physics rolling.
        for prow in pickup_rows:
            pt = int(prow.get("tick", 0))
            if pt == until_tick:
                pickup_tick = pt
                pickup_steamid = prow.get("user_steamid")
                break

        # Always capture dropper position as animation start point
        drop_x, drop_y = _lookup_pos(drop_tick, row.get("user_steamid"))

        if pickup_tick is not None and pickup_steamid is not None:
            # Use picker's position — they walked to where the bomb came to rest
            x, y = _lookup_pos(pickup_tick, pickup_steamid)
        else:
            # No pickup found (planted or round ended) — landing = drop position
            x, y = drop_x, drop_y

        results.append(BombDropEvent(
            from_tick=drop_tick,
            until_tick=until_tick,
            x=x,
            y=y,
            drop_x=drop_x,
            drop_y=drop_y,
        ))

    return results


def _build_frames(round_ticks: pl.DataFrame, decimation: int) -> list[Frame]:
    """Group tick rows by tick value and build Frame objects."""
    unique_ticks: list[int] = round_ticks["tick"].unique().sort().to_list()

    if decimation > 1:
        unique_ticks = unique_ticks[::decimation]

    frames: list[Frame] = []
    for tick in unique_ticks:
        tick_rows = round_ticks.filter(pl.col("tick") == tick)
        players: list[PlayerState] = []
        for row in tick_rows.iter_rows(named=True):
            hp = int(row.get("health", 0) or 0)
            players.append(PlayerState(
                name=str(row.get("name", "?")),
                side=str(row.get("side", "?")).lower(),
                x=float(row.get("X", 0.0) or 0.0),
                y=float(row.get("Y", 0.0) or 0.0),
                z=float(row.get("Z", 0.0) or 0.0),
                alive=hp > 0,
                health=hp,
                yaw=float(row.get("yaw", 0.0) or 0.0),
                flash_duration=float(row.get("flash_duration", 0.0) or 0.0),
                weapon=str(row.get("active_weapon_name", "") or ""),
                money=max(0, int(row.get("start_balance", 0) or 0) - int(row.get("cash_spent_this_round", 0) or 0)),
                kills=int(row.get("kills_total", 0) or 0),
                deaths=int(row.get("deaths_total", 0) or 0),
                armor=int(row.get("armor", 0) or 0),
                helmet=bool(row.get("has_helmet", False) or False),
                defuser=bool(row.get("has_defuser", False) or False),
                is_defusing=bool(row.get("is_defusing", False) or False),
                inventory=list(row.get("inventory") or []),
            ))
        frames.append(Frame(tick=tick, players=players))

    return frames
