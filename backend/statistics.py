"""
statistics.py — Player scoreboard statistics for the Statistics tab.

Computes per-player:
  K   Kills (total and eco-adjusted)
  A   Assists (40+ damage threshold, CS2 standard)
  D   Deaths
  ADR Average Damage per Round
  KAST  % of rounds with a Kill / Assist / Survived / Traded-death
  HS%   Headshot percentage
  Round Swing  (average team-signed swing per round, from round_swing.py)
  Rating  composite score (from rating.py)
"""

from __future__ import annotations

from dataclasses import dataclass, field

import polars as pl

from .economy import (
    EcoTier,
    ECO_NORMALIZER,
    eco_adjusted_kill_points,
    get_attacker_win_rate,
    get_eco_tier,
)
from .round_swing import RoundSwingData

TRADE_WINDOW_TICKS = 5 * 64   # 5 seconds at 64 Hz
ASSIST_DAMAGE_THRESHOLD = 40   # CS2 / HLTV 3.0 standard


# ─── Per-round player record ──────────────────────────────────────────────────

@dataclass
class PlayerRoundRecord:
    """Detailed per-round performance record for one player."""
    round_num: int
    side: str          # "t" or "ct"
    kills: int = 0
    headshots: int = 0
    assists: int = 0
    deaths: int = 0
    damage: int = 0    # total damage dealt this round
    survived: bool = False
    traded: bool = False        # death was traded by a teammate
    kast: bool = False          # was this round a KAST round?
    eco_kill_points: float = 0.0  # sum of eco-adjusted kill points
    multi_kill: int = 0        # highest multi-kill in this round (0=none, 2=double, etc.)
    eco_weight: float = 1.0    # (1 − win_rate_vs_enemies) / ECO_NORMALIZER at player's last alive tick


# ─── Full scoreboard stats for one player ─────────────────────────────────────

@dataclass
class PlayerScoreboardStats:
    """Aggregated statistics for a single player across the full demo."""
    player_name: str
    team_side: str   # primary side across most rounds ("ct" or "t")

    # Basic
    rounds_played: int = 0
    kills: int = 0
    headshots: int = 0
    assists: int = 0
    deaths: int = 0

    # Computed
    adr: float = 0.0      # average damage per round
    kast: float = 0.0     # KAST % [0,1]
    hs_pct: float = 0.0   # headshot %
    kd: float = 0.0       # kill/death ratio

    # Eco-adjusted kills
    eco_kill_points_per_round: float = 0.0  # eco-adjusted kills / round

    # Eco-adjusted sub-ratings (per-round eco difficulty weighted)
    eco_adr: float = 0.0              # damage × eco_weight, averaged per round
    eco_survival_rate: float = 0.0    # eco_weight accumulated on survived rounds / rounds_played
    eco_kast_score: float = 0.0       # eco_weight accumulated on KAST rounds / rounds_played
    eco_multikill_rating: float = 0.0 # k² × eco_weight per multi-kill round / rounds_played

    # Multi-kill
    doubles: int = 0
    triples: int = 0
    quads: int = 0
    aces: int = 0
    multi_kill_rating: float = 0.0  # weighted multi-kill score per round

    # Round Swing
    round_swing: float = 0.0   # average team-signed swing per round (percentage points)

    # Composite
    rating: float = 1.0

    # Per-round breakdown (for detailed views)
    per_round: list[PlayerRoundRecord] = field(default_factory=list)

    # KAST breakdown
    kast_rounds: list[bool] = field(default_factory=list)


# ─── Main computation ─────────────────────────────────────────────────────────

def calculate_scoreboard(
    demo_info,         # DemoInfo
    swing_data: list[RoundSwingData] | None = None,
) -> list[PlayerScoreboardStats]:
    """Compute full scoreboard statistics for all players in a demo.

    Args:
        demo_info:   DemoInfo from parser.py
        swing_data:  Pre-computed round swing data (from calculate_all_rounds_swing).
                     Pass None to skip swing and rating calculation.

    Returns:
        List of PlayerScoreboardStats, sorted by rating descending.
    """
    from .rating import calculate_rating  # local import to avoid circular

    # ── Build swing lookup: player_name → {round_num: swing} ─────────────────
    swing_by_player: dict[str, dict[int, float]] = {}
    if swing_data:
        for rsd in swing_data:
            for player, swing_val in rsd.player_swings.items():
                swing_by_player.setdefault(player, {})
                swing_by_player[player][rsd.round_num] = swing_val

    # ── Build round→side map for team-filtering of damage ────────────────────
    # round_side_map[round_num][player_name] = "ct" | "t"
    round_side_map: dict[int, dict[str, str]] = {}
    if not demo_info._ticks_df.is_empty() and "round_num" in demo_info._ticks_df.columns:
        for row in (
            demo_info._ticks_df
            .select(["round_num", "name", "side"])
            .unique(subset=["round_num", "name"])
            .iter_rows(named=True)
        ):
            rn = int(row["round_num"])
            name = str(row.get("name") or "")
            side_raw = str(row.get("side") or "").lower()
            side = "ct" if "ct" in side_raw else "t"
            if name and name != "?":
                round_side_map.setdefault(rn, {})[name] = side

    # ── Collect all player names ─────────────────────────────────────────────
    player_names: list[str] = []
    if not demo_info._ticks_df.is_empty() and "name" in demo_info._ticks_df.columns:
        player_names = (
            demo_info._ticks_df["name"]
            .drop_nulls()
            .unique()
            .sort()
            .to_list()
        )

    player_stats: dict[str, PlayerScoreboardStats] = {}

    for pname in player_names:
        stats = _compute_player_stats(demo_info, pname, swing_by_player, round_side_map)
        if stats.rounds_played > 0:
            player_stats[pname] = stats

    # ── Compute per-match averages for rating normalization ──────────────────
    all_stats = list(player_stats.values())
    if all_stats:
        avg = _compute_match_averages(all_stats)
        for stats in all_stats:
            stats.rating = round(calculate_rating(stats, avg), 3)

    return sorted(all_stats, key=lambda s: -s.rating)


def _compute_player_stats(
    demo_info,
    player_name: str,
    swing_by_player: dict[str, dict[int, float]],
    round_side_map: dict[int, dict[str, str]] | None = None,
) -> PlayerScoreboardStats:
    """Compute all stats for one player across the full demo."""

    kills_df = demo_info._kills_df
    ticks_df = demo_info._ticks_df
    rounds_df = demo_info._rounds_df
    damage_df = demo_info._damage_df

    stats = PlayerScoreboardStats(player_name=player_name, team_side="ct")

    per_round: list[PlayerRoundRecord] = []
    total_damage = 0

    for rinfo in demo_info.rounds:
        rn = rinfo.round_num

        # ── Player's side and presence in this round ──────────────────────────
        player_ticks_in_round = ticks_df.filter(
            (pl.col("round_num") == rn) & (pl.col("name") == player_name)
        )
        if len(player_ticks_in_round) == 0:
            continue

        side_raw = str(player_ticks_in_round.row(0, named=True).get("side", "ct") or "ct").lower()
        side = "ct" if "ct" in side_raw else "t"

        # Enemy names for this round (used to exclude self/team damage)
        enemy_names: set[str] | None = None
        if round_side_map is not None and rn in round_side_map:
            enemy_side = "t" if side == "ct" else "ct"
            enemy_names = {n for n, s in round_side_map[rn].items() if s == enemy_side}

        # Round timing
        rrow = rounds_df.filter(pl.col("round_num") == rn).row(0, named=True)
        freeze_end_tick = int(rrow.get("freeze_end", 0) or 0)
        round_end_tick  = int(rrow.get("end", freeze_end_tick + 100_000) or freeze_end_tick + 100_000)

        # ── Round kills ───────────────────────────────────────────────────────
        round_kills = kills_df.filter(pl.col("round_num") == rn).sort("tick")
        round_kills_list = list(round_kills.iter_rows(named=True))

        player_kills_rows = [
            r for r in round_kills_list if str(r.get("attacker_name", "") or "") == player_name
        ]
        player_death_rows = [
            r for r in round_kills_list if str(r.get("victim_name", "") or "") == player_name
        ]

        rec = PlayerRoundRecord(round_num=rn, side=side)

        # ── Round eco difficulty weight ───────────────────────────────────────
        # Sampled at the player's LAST ALIVE TICK (not freeze-end) so that
        # mid-round weapon pickups (e.g. grabbing a dropped AK after a deagle
        # kill) are reflected in eco_adr, eco_survival_rate, and eco_kast_score.
        # Kill sub-rating already handles this per-kill via eco_kill_points.
        if player_death_rows:
            _player_ref_tick = max(
                int(r.get("tick", freeze_end_tick) or freeze_end_tick)
                for r in player_death_rows
            )
        else:
            _player_ref_tick = round_end_tick
        rec.eco_weight = _get_round_eco_weight(
            ticks_df, rn, _player_ref_tick, player_name, side, round_side_map
        )

        # Kills & headshots
        rec.kills     = len(player_kills_rows)
        rec.headshots = sum(1 for r in player_kills_rows if r.get("headshot", False))
        rec.multi_kill = rec.kills  # raw kill count for the round

        # Deaths
        rec.deaths = len(player_death_rows)
        rec.survived = rec.deaths == 0

        # ── Eco-adjusted kill points ──────────────────────────────────────────
        eco_pts = 0.0
        for krow in player_kills_rows:
            a_side = str(krow.get("attacker_side", side) or side).lower()
            a_side = "ct" if "ct" in a_side else "t"
            # Look up attacker + victim equipment at kill tick
            ktick = int(krow.get("tick", freeze_end_tick) or freeze_end_tick)
            victim_name = str(krow.get("victim_name", "") or "")
            a_tier, v_tier = _get_kill_tiers(
                ticks_df, rn, ktick, player_name, victim_name
            )
            eco_pts += eco_adjusted_kill_points(a_side, a_tier, v_tier)
        rec.eco_kill_points = eco_pts

        # ── Assists (official assister_name + 40-damage threshold) ─────────────
        rec.assists = _count_assists(
            damage_df, round_kills_list, player_name, side,
            int(rrow.get("start", freeze_end_tick) or freeze_end_tick),
            round_end_tick,
            enemy_names=enemy_names,
        )

        # ── Damage (ADR) — enemies only, no self/team damage ──────────────────
        round_damage = _sum_damage(
            damage_df, player_name,
            int(rrow.get("start", freeze_end_tick) or freeze_end_tick),
            round_end_tick,
            enemy_names=enemy_names,
        )
        rec.damage = round_damage
        total_damage += round_damage

        # ── Traded death ──────────────────────────────────────────────────────
        if rec.deaths > 0:
            rec.traded = _was_death_traded(
                player_death_rows, round_kills_list, side
            )

        # ── KAST ─────────────────────────────────────────────────────────────
        rec.kast = bool(rec.kills > 0 or rec.assists > 0 or rec.survived or rec.traded)

        per_round.append(rec)

    if not per_round:
        return stats

    stats.rounds_played       = len(per_round)
    stats.kills               = sum(r.kills for r in per_round)
    stats.headshots           = sum(r.headshots for r in per_round)
    stats.assists             = sum(r.assists for r in per_round)
    stats.deaths              = sum(r.deaths for r in per_round)
    stats.adr                 = round(total_damage / stats.rounds_played, 1)
    stats.kast                = round(sum(r.kast for r in per_round) / stats.rounds_played, 4)
    stats.hs_pct              = round(stats.headshots / stats.kills, 3) if stats.kills else 0.0
    stats.kd                  = round(stats.kills / stats.deaths, 2) if stats.deaths else float(stats.kills)
    stats.eco_kill_points_per_round = round(
        sum(r.eco_kill_points for r in per_round) / stats.rounds_played, 4
    )
    stats.kast_rounds         = [r.kast for r in per_round]
    stats.per_round           = per_round

    # Most common side
    ct_rounds = sum(1 for r in per_round if r.side == "ct")
    stats.team_side           = "ct" if ct_rounds >= stats.rounds_played / 2 else "t"

    # Multi-kill stats
    stats.doubles             = sum(1 for r in per_round if r.multi_kill == 2)
    stats.triples             = sum(1 for r in per_round if r.multi_kill == 3)
    stats.quads               = sum(1 for r in per_round if r.multi_kill == 4)
    stats.aces                = sum(1 for r in per_round if r.multi_kill >= 5)
    # k²-weighted multi-kill rating (HLTV style): 1k=1, 2k=4, 3k=9, 4k=16, 5k=25.
    # Including single-kill rounds ensures every player with kills gets a non-zero score.
    # The match-average denominator in rating.py normalises this to ~1.0 for an average player.
    _singles = sum(1 for r in per_round if r.multi_kill == 1)
    mk_score = (
        _singles      * 1 +
        stats.doubles * 4 +
        stats.triples * 9 +
        stats.quads   * 16 +
        stats.aces    * 25
    )
    stats.multi_kill_rating   = round(mk_score / stats.rounds_played, 4)

    # ── Eco-adjusted sub-rating components ───────────────────────────────────
    # Each component weights the per-round boolean or quantity by the round's
    # eco_weight, expressing the contribution in the same unit as eco kill pts.
    rp = stats.rounds_played
    stats.eco_adr = round(
        sum(r.damage * r.eco_weight for r in per_round) / rp, 1
    )
    stats.eco_survival_rate = round(
        sum(r.eco_weight for r in per_round if r.survived) / rp, 4
    )
    stats.eco_kast_score = round(
        sum(r.eco_weight for r in per_round if r.kast) / rp, 4
    )
    # eco_kill_points is already per-kill equipment-aware (attacker tier at kill tick).
    # Squaring it rewards multi-kill rounds while honouring each kill's individual
    # difficulty — a 3k with a deagle vs rifles scores significantly higher than
    # a 3k with a full buy vs eco.
    stats.eco_multikill_rating = round(
        sum(r.eco_kill_points ** 2 for r in per_round if r.multi_kill > 0) / rp, 4
    )

    # Round Swing — average team-signed swing per round (as percentage points)
    player_swing_rounds = swing_by_player.get(player_name, {})
    if player_swing_rounds:
        total_swing = sum(player_swing_rounds.values())
        # Express as % (multiply by 100) averaged per round played
        stats.round_swing = round(total_swing * 100.0 / stats.rounds_played, 3)
    else:
        stats.round_swing = 0.0

    return stats


# ─── Helper functions ─────────────────────────────────────────────────────────


def _get_round_eco_weight(
    ticks_df: pl.DataFrame,
    round_num: int,
    ref_tick: int,
    player_name: str,
    side: str,
    round_side_map: dict[int, dict[str, str]] | None = None,
) -> float:
    """Return (1 − avg_win_rate_vs_each_enemy) / ECO_NORMALIZER at ref_tick.

    ref_tick should be the player's last alive tick (death tick, or round_end_tick
    if survived) so that mid-round weapon pickups are correctly reflected.
    Same unit as eco kill points (~1.10 for rifle vs rifle):
      - outgunned (eco vs rifles) → high weight (≥1.6)
      - favoured  (rifles vs eco) → low weight  (≈0.5)
    Falls back to 1.0 when tick data are unavailable.
    """
    # Player's tier at ref_tick (reflects any mid-round pickups)
    p_rows = (
        ticks_df.filter(
            (pl.col("round_num") == round_num)
            & (pl.col("name") == player_name)
            & (pl.col("tick") <= ref_tick)
        )
        .sort("tick")
        .tail(1)
    )
    if len(p_rows) == 0:
        return 1.0
    p_row = p_rows.row(0, named=True)
    player_tier = get_eco_tier(
        str(p_row.get("active_weapon_name", "") or ""),
        int(p_row.get("armor", 0) or 0),
        bool(p_row.get("has_helmet", False) or False),
    )

    # Enemy names from round_side_map (most reliable), else fall back to side column
    enemy_side = "t" if side == "ct" else "ct"
    if round_side_map is not None and round_num in round_side_map:
        enemy_names: set[str] | None = {
            n for n, s in round_side_map[round_num].items() if s == enemy_side
        }
    else:
        enemy_names = None

    # Pull last tick ≤ ref_tick for each enemy
    e_rows = ticks_df.filter(
        (pl.col("round_num") == round_num) & (pl.col("tick") <= ref_tick)
    )
    if enemy_names is not None:
        e_rows = e_rows.filter(pl.col("name").is_in(list(enemy_names)))
    else:
        # Side-column fallback: side string contains "ct" for CT players
        if side == "ct":
            e_rows = e_rows.filter(
                ~pl.col("side").cast(pl.Utf8).str.to_lowercase().str.contains("ct")
                & (pl.col("name") != player_name)
            )
        else:
            e_rows = e_rows.filter(
                pl.col("side").cast(pl.Utf8).str.to_lowercase().str.contains("ct")
                & (pl.col("name") != player_name)
            )

    if len(e_rows) == 0:
        return 1.0

    e_rows_last = e_rows.sort("tick").group_by("name").agg(pl.all().last())

    win_rates: list[float] = []
    for row in e_rows_last.iter_rows(named=True):
        e_tier = get_eco_tier(
            str(row.get("active_weapon_name", "") or ""),
            int(row.get("armor", 0) or 0),
            bool(row.get("has_helmet", False) or False),
        )
        win_rates.append(get_attacker_win_rate(side, player_tier, e_tier))

    if not win_rates:
        return 1.0

    avg_win_rate = sum(win_rates) / len(win_rates)
    return (1.0 - avg_win_rate) / ECO_NORMALIZER


def _get_kill_tiers(
    ticks_df: pl.DataFrame,
    round_num: int,
    tick: int,
    attacker: str,
    victim: str,
) -> tuple[EcoTier, EcoTier]:
    """Look up equipment tiers for both players at the kill tick."""
    def _tier_for(name: str) -> EcoTier:
        rows = ticks_df.filter(
            (pl.col("round_num") == round_num) &
            (pl.col("name") == name) &
            (pl.col("tick") <= tick)
        ).sort("tick").tail(1)
        if len(rows) == 0:
            return EcoTier.RIFLE  # sensible default
        row = rows.row(0, named=True)
        weapon  = str(row.get("active_weapon_name", "") or "")
        armor   = int(row.get("armor", 0) or 0)
        helmet  = bool(row.get("has_helmet", False) or False)
        return get_eco_tier(weapon, armor, helmet)

    return _tier_for(attacker), _tier_for(victim)


def _count_assists(
    damage_df: pl.DataFrame,
    round_kills_list: list[dict],
    player_name: str,
    player_side: str,
    round_start_tick: int,
    round_end_tick: int,
    enemy_names: set[str] | None = None,
) -> int:
    """Count assists for KAST:
    1. Official CS2 assist (assister_name in kills_df).
    2. 40+ damage dealt to a victim killed by someone else (HLTV 3.0 threshold).
    Uses the union of both — de-duplicated by victim.
    """
    assisted_victims: set[str] = set()

    # 1. Official assister_name from kill events
    for krow in round_kills_list:
        if str(krow.get("attacker_name", "") or "") == player_name:
            continue  # player got the kill, not an assist
        if str(krow.get("assister_name", "") or "") == player_name:
            assisted_victims.add(str(krow.get("victim_name", "") or ""))

    # 2. 40-damage threshold from player_hurt events (catches unlisted assists)
    if (
        not damage_df.is_empty()
        and "tick" in damage_df.columns
        and "attacker_name" in damage_df.columns
        and "user_name" in damage_df.columns
    ):
        relevant = damage_df.filter(
            (pl.col("tick") >= round_start_tick) &
            (pl.col("tick") <= round_end_tick) &
            (pl.col("attacker_name") == player_name) &
            (pl.col("user_name") != player_name)  # no self-damage
        )
        if enemy_names is not None:
            relevant = relevant.filter(pl.col("user_name").is_in(list(enemy_names)))

        if len(relevant) > 0:
            # Enemies killed by someone else this round
            killed_by_others = {
                str(r.get("victim_name", "") or "")
                for r in round_kills_list
                if str(r.get("attacker_name", "") or "") != player_name
                and str(r.get("victim_name", "") or "") not in assisted_victims
            }
            per_victim = (
                relevant
                .group_by("user_name")
                .agg(pl.col("dmg_health").sum().alias("total_dmg"))
            )
            for row in per_victim.iter_rows(named=True):
                victim = str(row.get("user_name", "") or "")
                if victim in killed_by_others and int(row.get("total_dmg", 0) or 0) >= ASSIST_DAMAGE_THRESHOLD:
                    assisted_victims.add(victim)

    return len(assisted_victims)


def _sum_damage(
    damage_df: pl.DataFrame,
    player_name: str,
    round_start_tick: int,
    round_end_tick: int,
    enemy_names: set[str] | None = None,
) -> int:
    """Sum actual health damage dealt by player to enemies only (ADR).

    Uses the `health` column (HP remaining after each hit) to derive exact
    damage: actual_dmg = health_before_hit - health_after_hit.
    health_before_hit = health field of the previous event for this victim
    (or 100 if this is their first hit in the round).

    This is exact and requires no artificial capping — the demo itself
    encodes the real HP delta. awpy's dmg_health is raw weapon damage and
    can include overkill (e.g. 119 for a headshot on a 50 HP player), so
    we ignore it entirely for ADR.

    Smoke, decoy, and null-weapon events are excluded — these are CS2 engine
    artefacts (proximity flash, etc.) that don't count as real damage and
    would corrupt the HP sequence for subsequent real hits.

    All hits on enemy victims in the round are included first (from any
    attacker) so that the HP sequence per victim is correct, then filtered
    to only this player's hits before summing.
    """
    if damage_df.is_empty():
        return 0
    if not {"tick", "attacker_name", "user_name", "health"}.issubset(set(damage_df.columns)):
        return 0

    # Weapons that don't deal real damage and must be excluded from the sequence
    _FAKE_WEAPONS = {"smokegrenade", "decoy", ""}

    # All real-damage hits in this round on enemy victims (any attacker — needed
    # for the correct per-victim HP sequence across multi-attacker scenarios)
    round_df = damage_df.filter(
        (pl.col("tick") >= round_start_tick) &
        (pl.col("tick") <= round_end_tick) &
        (~pl.col("weapon").cast(pl.Utf8).fill_null("").is_in(list(_FAKE_WEAPONS))) &
        (pl.col("attacker_name").is_not_null())
    )
    if enemy_names is not None:
        round_df = round_df.filter(pl.col("user_name").is_in(list(enemy_names)))
    else:
        round_df = round_df.filter(pl.col("user_name") != player_name)

    if len(round_df) == 0:
        return 0

    # Sort by (victim, tick) so shift(1) gives the previous hit's health
    # within each victim's event sequence.
    # prev_health is 100 for the first hit on a victim (round-start HP).
    with_actual = (
        round_df
        .sort(["user_name", "tick"])
        .with_columns(
            pl.col("health").shift(1).over("user_name").fill_null(100).alias("prev_health")
        )
        .with_columns(
            (pl.col("prev_health") - pl.col("health")).clip(lower_bound=0).alias("actual_dmg")
        )
    )

    return int(
        with_actual
        .filter(pl.col("attacker_name") == player_name)
        ["actual_dmg"]
        .sum() or 0
    )


def _was_death_traded(
    player_death_rows: list[dict],
    round_kills_list: list[dict],
    player_side: str,
) -> bool:
    """Check if any of the player's deaths were traded.
    A death is traded when the player's killer is killed within TRADE_WINDOW_TICKS.
    """
    for death_row in player_death_rows:
        death_tick = int(death_row.get("tick", 0) or 0)
        killer_name = str(death_row.get("attacker_name", "") or "")
        if not killer_name or killer_name == "?":
            continue
        for krow in round_kills_list:
            ktick = int(krow.get("tick", 0) or 0)
            if ktick <= death_tick:
                continue
            if ktick - death_tick > TRADE_WINDOW_TICKS:
                break
            # Trade: specifically the killer is killed within the window
            if str(krow.get("victim_name", "") or "") == killer_name:
                return True
    return False


# ─── Match average computation (for rating normalization) ─────────────────────

def _compute_match_averages(all_stats: list[PlayerScoreboardStats]) -> dict:
    """Compute per-match averages across all players for rating normalization."""
    import math
    n = len(all_stats)
    if n == 0:
        return {}

    avg_swing = sum(s.round_swing for s in all_stats) / n
    swing_variance = sum((s.round_swing - avg_swing) ** 2 for s in all_stats) / n
    swing_std = math.sqrt(swing_variance)

    return {
        "avg_eco_kpr":          sum(s.eco_kill_points_per_round for s in all_stats) / n,
        "avg_adr":              sum(s.adr for s in all_stats) / n,
        "avg_kast":             sum(s.kast for s in all_stats) / n,
        "avg_survival_rate":    sum((1 - s.deaths / s.rounds_played) for s in all_stats if s.rounds_played > 0) / n,
        "avg_multikill_rating": sum(s.multi_kill_rating for s in all_stats) / n,
        "avg_round_swing":      avg_swing,
        # Standard deviation of swing across all players — used to scale the swing
        # sub-rating so it spans a sensible range regardless of match dynamics.
        # Floored at 1.0 to prevent division by near-zero in degenerate matches.
        "avg_swing_std":        max(1.0, swing_std),
        # Eco-adjusted sub-rating denominators (per-round eco-weighted values)
        "avg_eco_adr":              sum(s.eco_adr for s in all_stats) / n,
        "avg_eco_survival_rate":    sum(s.eco_survival_rate for s in all_stats) / n,
        "avg_eco_kast_score":       sum(s.eco_kast_score for s in all_stats) / n,
        "avg_eco_multikill_rating": sum(s.eco_multikill_rating for s in all_stats) / n,
    }
