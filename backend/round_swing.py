"""
round_swing.py — Round Swing metric calculation (HLTV Rating 3.0).

Algorithm per round:
  1. Start: compute initial T win probability from alive counts + equipment tiers.
  2. Per kill (in tick order):
     a. Record prob_before.
     b. Remove victim from alive team.
     c. Update bomb_planted status.
     d. Record prob_after.
     e. swing = prob_after - prob_before  (from CT perspective: positive = CT gains)
     f. Distribute signed swing credit to the contributing players.
  3. Round end: remaining probability credited back to winners proportionally.

Credit attribution for each kill's swing:
  - 30 %  →  the player who dealt the final blow (the killer)
  - 55 %  →  distributed to all damage dealers in proportion to their damage share
             (killer's own damage is also counted, so total killer share is often > 60%)
  - 5.0%  →  flash assister (who blinded the victim at kill time), else back to killer
  - 10 %  →  always absorbed by the killer (trade adjustment is handled separately)
  - −100% →  the victim receives NEGATIVE credit equal to the full swing magnitude;
             friendly-fire teammates absorb their proportional slice of this deduction.

Trade adjustment (applied directly to player_swings, separate from kill credits):
  - Pool = CREDIT_TRADE (10%) of the traded teammate's death deduction.
  - Traded teammate (already dead): receives +5% of their death deduction as a refund.
  - Killer (who made the trade): receives +5% of that same amount.
  - Current victim (who made the original kill): absorbs the full -10% penalty.
  - Net effect is zero-sum (+5% + 5% - 10% = 0).

Unconverted damage credit (Step 6b):
  After all kills, for every surviving enemy who was damaged, attackers receive
  15 % × virtual_kill_swing × (their_damage / 100 hp) as bonus credit, and the
  surviving enemy pays the matching deduction.  This rewards whittling opponents
  down even when the kill wasn't secured (forcing expensive saves, buying time).

The save credit at round end is balanced by distributing the same total as
negative credit across the losing team.

This makes swing ZERO-SUM per round: sum of all player_swings in a round = 0.
Consequently, the match total swing ≈ 0, so a player above zero helped their team
more than average and a player below zero was a net drag on win probability.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import polars as pl

from .economy import EcoTier, get_eco_tier
from .win_probability import t_win_probability

# ─── Constants ───────────────────────────────────────────────────────────────

TRADE_WINDOW_TICKS = 5 * 64   # 5 seconds at 64 Hz

# Credit weights for swing attribution
CREDIT_KILLER   = 0.45    # base credit to the player who got the kill
CREDIT_DAMAGE   = 0.50    # shared proportionally among all who damaged the victim
CREDIT_FLASH    = 0.05    # to enemy-side flash assister (or absorbed by killer if none)
# Note: CREDIT_KILLER + CREDIT_DAMAGE + CREDIT_FLASH must equal 1.0

CREDIT_TRADE    = 0.10  # fraction of traded teammate's death deduction refunded on a trade

# Bomb plant / defuse proximity scoring: Lorentzian half-width in map units.
# At BOMB_EVENT_SIGMA distance from the bomb a player's proximity score = 0.5.
# Dust2 site-to-site distance ≈ 3000 units → far-site players score ∼ 0.17 (minimal).
BOMB_EVENT_SIGMA = 600.0

# Unconverted damage credit: fraction of the *virtual* kill swing awarded for damage
# dealt to an enemy who survived the round.  Attacker gets +credit, survivor pays -credit.
CREDIT_UNCONVERTED_DMG = 0.50  # 15 % of the virtual-kill swing per 100 hp of damage


# ─── Data Structures ─────────────────────────────────────────────────────────

@dataclass
class KillSwingEvent:
    """Win-probability shift caused by a single kill in the round."""
    tick: int
    kill_index: int           # index in round kill list (0-based)
    attacker: str
    attacker_side: str        # "t" or "ct"
    victim: str
    victim_side: str          # "t" or "ct"
    weapon: str
    t_alive_before: int
    ct_alive_before: int
    t_alive_after: int
    ct_alive_after: int
    prob_t_before: float      # T win prob *before* this kill
    prob_t_after: float       # T win prob *after* this kill
    raw_swing_t: float        # prob_t_after - prob_t_before (+= T gained probability)
    # Credits: player_name → their signed team swing contribution (always positive = good)
    credits: dict[str, float] = field(default_factory=dict)
    # Breakdown: player_name → {component: amount}  (killer/damage/flash/trade/victim)
    credit_breakdown: dict[str, dict[str, float]] = field(default_factory=dict)


@dataclass
class NonKillSwingEvent:
    """Win-probability shift from a non-kill event (bomb plant/defuse, time, explosion)."""
    event_type: str           # "bomb_plant" | "bomb_defused" | "bomb_exploded" | "time_ran_out" | "ct_killed" | "t_killed"
    tick: int
    player: str | None        # planter / defuser name if applicable
    site: str | None          # "A" or "B" for bomb events
    prob_t_before: float
    prob_t_after: float
    raw_swing_t: float        # prob_t_after - prob_t_before
    credits: dict[str, float] = field(default_factory=dict)  # player_name → swing credit


@dataclass
class RoundSwingData:
    """Complete swing analysis for one round."""
    round_num: int
    initial_prob_t: float           # T win prob at round start (after freeze)
    events: list[KillSwingEvent]
    non_kill_events: list[NonKillSwingEvent] = field(default_factory=list)
    # Per-player cumulative team-adjusted swing (positive = helped their team)
    player_swings: dict[str, float] = field(default_factory=dict)
    # Winner of the round
    winner: str = "ct"              # "t" or "ct"
    final_prob_t: float = 0.0      # T win prob just before round end
    round_reason: str = "unknown"  # e.g. "bomb_defused", "bomb_exploded", "time_ran_out", "ct_killed", "t_killed"


# ─── Main calculation function ────────────────────────────────────────────────

def calculate_round_swing(
    round_num: int,
    kills_df: pl.DataFrame,
    ticks_df: pl.DataFrame,
    damage_df: pl.DataFrame,
    round_winner: str,
    freeze_end_tick: int,
    round_start_tick: int,
    round_end_tick: int,
    bomb_plant_tick: int | None,
    round_reason: str = "unknown",
    bomb_planter: str | None = None,
    bomb_defuser: str | None = None,
    bomb_site_label: str | None = None,
    bomb_defuse_tick: int | None = None,
) -> RoundSwingData:
    """Compute Round Swing for a single round.

    Args:
        round_num:         Round number (for context).
        kills_df:          All kills in this round (from DemoInfo._kills_df filtered).
        ticks_df:          Tick data for this round (from DemoInfo._ticks_df filtered).
        damage_df:         player_hurt events in this round.
        round_winner:      "t" or "ct".
        freeze_end_tick:   Tick when freeze time ends.
        round_start_tick:  Tick when round begins.
        round_end_tick:    Tick when round officially ends.
        bomb_plant_tick:   Tick of bomb plant, or None.
        round_reason:      How the round ended (bomb_defused, bomb_exploded, etc.).
        bomb_planter:      Name of the player who planted, if applicable.
        bomb_defuser:      Name of the player who defused, if applicable.
        bomb_site_label:   "A" or "B", or None.
        bomb_defuse_tick:  Tick when defuse completed, or None.
    """

    # ── Step 1: Build player → equipment tier at round start ─────────────────
    player_tiers: dict[str, EcoTier] = {}
    player_sides: dict[str, str] = {}

    # Use the tick closest to (but not after) freeze_end
    start_ticks = ticks_df.filter(pl.col("tick") == freeze_end_tick)
    if len(start_ticks) == 0:
        # Fall back to earliest tick in round
        start_ticks = ticks_df.sort("tick").head(10)  # up to 10 rows

    for row in start_ticks.iter_rows(named=True):
        name = str(row.get("name", "") or "")
        if not name or name == "?":
            continue
        side = str(row.get("side", "ct") or "ct").lower()
        weapon = str(row.get("active_weapon_name", "") or "")
        armor = int(row.get("armor", 0) or 0)
        helmet = bool(row.get("has_helmet", False) or False)
        player_tiers[name] = get_eco_tier(weapon, armor, helmet)
        player_sides[name] = "ct" if "ct" in side else "t"

    # ── Step 2: Determine initial alive sets ─────────────────────────────────
    t_alive_set:  set[str] = {n for n, s in player_sides.items() if s == "t"}
    ct_alive_set: set[str] = {n for n, s in player_sides.items() if s == "ct"}

    def get_tiers(alive_set: set[str]) -> list[EcoTier]:
        return [player_tiers.get(n, EcoTier.RIFLE) for n in alive_set]

    bomb_planted = False

    initial_prob_t = t_win_probability(
        len(t_alive_set),
        len(ct_alive_set),
        bomb_planted,
        get_tiers(t_alive_set),
        get_tiers(ct_alive_set),
    )

    # ── Step 3: Build damage lookup: victim → {attacker: total_dmg} ──────────
    # Damage is capped at 100 HP per victim (no overkill), matching HLTV ADR.
    # Since we only use these values for proportional sharing, the cap doesn't
    # change who gets credit — but it keeps the numbers consistent with ADR.
    _raw_damage_by_victim: dict[str, dict[str, int]] = {}
    if not damage_df.is_empty():
        for row in damage_df.iter_rows(named=True):
            victim   = str(row.get("user_name", "") or row.get("victim_name", "") or "")
            attacker = str(row.get("attacker_name", "") or "")
            dmg      = int(row.get("dmg_health", 0) or 0)
            if victim and attacker and dmg > 0:
                _raw_damage_by_victim.setdefault(victim, {})
                _raw_damage_by_victim[victim][attacker] = (
                    _raw_damage_by_victim[victim].get(attacker, 0) + dmg
                )

    # Apply 100 HP cap per victim: scale all attacker shares proportionally
    damage_by_victim: dict[str, dict[str, int]] = {}
    for victim, attacker_map in _raw_damage_by_victim.items():
        raw_total = sum(attacker_map.values())
        if raw_total <= 100:
            damage_by_victim[victim] = dict(attacker_map)
        else:
            # Scale so total = 100, preserving proportions
            damage_by_victim[victim] = {
                a: max(1, round(d * 100 / raw_total))
                for a, d in attacker_map.items()
            }

    # Also collect per-event (tick, victim, attacker, raw_dmg) for timing-aware
    # virtual swing computation in Step 6b (Fix 2).
    _damage_events_list: list[tuple[int, str, str, int]] = []
    if not damage_df.is_empty() and "tick" in damage_df.columns:
        for row in damage_df.iter_rows(named=True):
            _ev_v = str(row.get("user_name", "") or row.get("victim_name", "") or "")
            _ev_a = str(row.get("attacker_name", "") or "")
            _ev_d = int(row.get("dmg_health", 0) or 0)
            _ev_t = int(row.get("tick", 0) or 0)
            if _ev_v and _ev_a and _ev_d > 0:
                _damage_events_list.append((_ev_t, _ev_v, _ev_a, _ev_d))
    _damage_events_list.sort()

    # ── Step 4: Process each kill in tick order ───────────────────────────────
    # Only kills up to round_end_tick: post-round kills (between the deciding
    # event and official_end) must not generate any swing credit.
    kills_sorted = kills_df.filter(pl.col("tick") <= round_end_tick).sort("tick")

    # ── Pre-loop: death info + bomb position + proximity helpers ─────────────────
    # death_info: (death_tick, X, Y) for every player killed this round.
    death_info: dict[str, tuple[int, float, float]] = {}
    for _dr in kills_sorted.iter_rows(named=True):
        _dv = str(_dr.get("victim_name", "") or "")
        if _dv:
            death_info[_dv] = (
                int(_dr.get("tick", 0) or 0),
                float(_dr.get("victim_X", 0) or 0),
                float(_dr.get("victim_Y", 0) or 0),
            )

    # Bomb plant position: planter's recorded location at plant tick.
    bomb_xy: tuple[float, float] | None = None
    if bomb_plant_tick is not None and bomb_planter:
        _bpl_rows = (
            ticks_df.filter(
                (pl.col("tick") <= bomb_plant_tick) & (pl.col("name") == bomb_planter)
            )
            .sort("tick").tail(1)
        )
        if len(_bpl_rows) > 0:
            _bpl_r = _bpl_rows.row(0, named=True)
            bomb_xy = (
                float(_bpl_r.get("X", 0) or 0),
                float(_bpl_r.get("Y", 0) or 0),
            )

    def _pos_xy(player: str, ref_tick: int) -> tuple[float, float]:
        """Player’s (X, Y) at the last recorded tick ≤ ref_tick."""
        _rows = (
            ticks_df.filter((pl.col("tick") <= ref_tick) & (pl.col("name") == player))
            .sort("tick").tail(1)
        )
        if len(_rows) > 0:
            _r = _rows.row(0, named=True)
            return float(_r.get("X", 0) or 0), float(_r.get("Y", 0) or 0)
        return 0.0, 0.0

    def _lorentz(dist: float) -> float:
        """Lorentzian proximity score: 1.0 at dist=0, 0.5 at dist=BOMB_EVENT_SIGMA."""
        return BOMB_EVENT_SIGMA / (BOMB_EVENT_SIGMA + dist)

    def _t_plant_weights(t_alive_at_plant: frozenset) -> dict[str, float]:
        """weight = time_survival_fraction × lorentz_proximity for every T player.

        Alive Ts at plant time get time=1.0; dead Ts get a fraction proportional
        to how long they survived.  Both then get a proximity score based on their
        distance from the bomb position, so off-site deaths contribute very little.
        """
        _all_t = [p for p, s in player_sides.items() if s == "t"]
        _round_dur = max(1, bomb_plant_tick - freeze_end_tick)  # type: ignore[operator]
        _weights: dict[str, float] = {}
        for _p in _all_t:
            if _p in t_alive_at_plant:
                _t_score = 1.0
                _px, _py = _pos_xy(_p, bomb_plant_tick)  # type: ignore[arg-type]
            else:
                _dinfo = death_info.get(_p, (freeze_end_tick, 0.0, 0.0))
                _t_score = max(0.0, min(1.0, (_dinfo[0] - freeze_end_tick) / _round_dur))
                _px, _py = _dinfo[1], _dinfo[2]
            if bomb_xy:
                _dx = _px - bomb_xy[0]
                _dy = _py - bomb_xy[1]
                _d_score = _lorentz((_dx * _dx + _dy * _dy) ** 0.5)
            else:
                _d_score = 1.0
            _weights[_p] = max(1e-4, _t_score * _d_score)
        return _weights

    def _ct_defuse_weights(ref_tick: int) -> dict[str, float]:
        """Weight for every CT player for the bomb-defused round-end credit.

        Alive CTs: Lorentz proximity to the bomb — players near the bomb site
                   actively helped the defuse; players still on the far site
                   contributed little and score low (~0.17 at 3000 units).
        Dead CTs:  Fixed base weight equal to the worst alive score (proximity=0),
                   then scaled by their time-survival fraction so a CT who died
                   early in the round contributes less than one who died late.
                   There is no distance check — a dead player cannot be faulted
                   for not being next to the bomb.
        """
        _all_ct = [p for p, s in player_sides.items() if s == "ct"]
        _plant_dur = max(1, ref_tick - (bomb_plant_tick or freeze_end_tick))
        _round_dur = max(1, ref_tick - freeze_end_tick)
        _weights: dict[str, float] = {}
        for _p in _all_ct:
            if _p in ct_alive_set:
                # Alive: weight = proximity to bomb
                if bomb_xy:
                    _px, _py = _pos_xy(_p, ref_tick)
                    _dx = _px - bomb_xy[0]
                    _dy = _py - bomb_xy[1]
                    _weights[_p] = _lorentz((_dx * _dx + _dy * _dy) ** 0.5)
                else:
                    _weights[_p] = 1.0
            else:
                # Dead: base = _lorentz(inf) = 0, but give them credit proportional
                # to how long they were alive (time-survival fraction × fixed base).
                # Fixed base = 0.5 so a CT who survived the full round before dying
                # right before defuse scores 0.5, same as being 600 units away alive.
                _dinfo = death_info.get(_p, (freeze_end_tick, 0.0, 0.0))
                _t_score = max(0.0, min(1.0, (_dinfo[0] - freeze_end_tick) / _round_dur))
                _weights[_p] = 0.5 * _t_score
        return _weights

    events: list[KillSwingEvent] = []
    non_kill_events: list[NonKillSwingEvent] = []
    bomb_plant_emitted = False
    # Track cumulative player swings (team-signed: positive = helped team)
    player_swings: dict[str, float] = {}
    # Track the positive_total paid by each victim (kill-event magnitude) for trade refunds
    player_death_deductions: dict[str, float] = {}

    # Game state snapshots: (tick, t_alive_frozen, ct_alive_frozen, bomb_planted, tiers_copy)
    # Recorded at round start and after each kill so Step 6b can look up the state
    # at the time damage was dealt rather than at round-end (Fix 2).
    _state_snaps: list[tuple[int, frozenset, frozenset, bool, dict]] = [
        (freeze_end_tick, frozenset(t_alive_set), frozenset(ct_alive_set), False, dict(player_tiers))
    ]

    # For trade detection: (tick, attacker_name) of recent kills
    recent_kills: list[tuple[int, str, str]] = []  # (tick, attacker, victim)

    for ki, krow in enumerate(kills_sorted.iter_rows(named=True)):
        tick       = int(krow.get("tick", 0) or 0)
        attacker   = str(krow.get("attacker_name", "") or "?")
        victim     = str(krow.get("victim_name", "") or "?")
        weapon     = str(krow.get("weapon", "?") or "?")
        a_side     = str(krow.get("attacker_side", "ct") or "ct").lower()
        v_side     = str(krow.get("victim_side", "t") or "t").lower()
        a_side     = "ct" if "ct" in a_side else "t"
        v_side     = "ct" if "ct" in v_side else "t"

        # Emit bomb_plant NonKillSwingEvent at the first kill tick ≥ plant tick
        if not bomb_plant_emitted and bomb_plant_tick is not None and tick >= bomb_plant_tick:
            prob_before_plant = t_win_probability(
                len(t_alive_set), len(ct_alive_set), False,
                get_tiers(t_alive_set), get_tiers(ct_alive_set),
            )
            prob_after_plant = t_win_probability(
                len(t_alive_set), len(ct_alive_set), True,
                get_tiers(t_alive_set), get_tiers(ct_alive_set),
            )
            _all_ct = [p for p, s in player_sides.items() if s == "ct"]
            plant_credits = _distribute_plant_credits(
                prob_after_plant - prob_before_plant,
                _t_plant_weights(frozenset(t_alive_set)),
                _all_ct,
            )
            for p, val in plant_credits.items():
                player_swings[p] = player_swings.get(p, 0.0) + val
            non_kill_events.append(NonKillSwingEvent(
                event_type="bomb_plant",
                tick=bomb_plant_tick,
                player=bomb_planter,
                site=bomb_site_label,
                prob_t_before=round(prob_before_plant, 4),
                prob_t_after=round(prob_after_plant, 4),
                raw_swing_t=round(prob_after_plant - prob_before_plant, 4),
                credits={k: round(v, 4) for k, v in plant_credits.items()},
            ))
            bomb_plant_emitted = True

        # Check if bomb has been planted by this tick
        if bomb_plant_tick is not None and tick >= bomb_plant_tick:
            bomb_planted = True

        t_alive_before  = len(t_alive_set)
        ct_alive_before = len(ct_alive_set)

        prob_before = t_win_probability(
            t_alive_before,
            ct_alive_before,
            bomb_planted,
            get_tiers(t_alive_set),
            get_tiers(ct_alive_set),
        )

        # Remove victim from alive set
        if v_side == "t":
            t_alive_set.discard(victim)
        else:
            ct_alive_set.discard(victim)

        t_alive_after  = len(t_alive_set)
        ct_alive_after = len(ct_alive_set)

        prob_after = t_win_probability(
            t_alive_after,
            ct_alive_after,
            bomb_planted,
            get_tiers(t_alive_set),
            get_tiers(ct_alive_set),
        )

        # raw_swing_t: positive means T gained probability (T-favored kill)
        raw_swing_t = prob_after - prob_before

        # ── Credit attribution ────────────────────────────────────────────────
        credits: dict[str, float] = {}
        credit_breakdown: dict[str, dict[str, float]] = {}

        swing_abs = abs(raw_swing_t)

        if swing_abs > 1e-6:
            # ── 1. Killer base (40%) ───────────────────────────────────────────
            # No upset multiplier needed — the probability model already rewards
            # "important" kills (e.g. killing the AK on an eco) through larger
            # prob_after − prob_before swings from the eco-adjusted tiers.
            killer_credit = CREDIT_KILLER * swing_abs
            killer_components: dict[str, float] = {"killer": CREDIT_KILLER * swing_abs}

            # ── 2. Damage share (50%) ─────────────────────────────────────────
            victim_damage = damage_by_victim.get(victim, {})
            # Only enemy-side attackers qualify — FF dealers are excluded to avoid
            # crediting teammates who damaged their own player.
            enemy_damage  = {a: d for a, d in victim_damage.items()
                             if player_sides.get(a) != v_side}
            total_damage  = sum(enemy_damage.values())
            damage_pool   = CREDIT_DAMAGE * swing_abs

            if total_damage > 0:
                for dmg_player, dmg_amount in enemy_damage.items():
                    share = dmg_amount / total_damage
                    val   = damage_pool * share
                    _add_credit(credits, dmg_player, val, player_sides)
                    _add_breakdown(credit_breakdown, dmg_player, "damage", val)
            else:
                # No enemy damage data (or only FF/self-damage) → killer absorbs
                killer_credit += damage_pool
                killer_components["damage"] = damage_pool

            # ── 3. Flash credit (10%) — sourced directly from the kill event ─────
            is_flash        = bool(krow.get("assistedflash", False) or False)
            flash_assister  = str(krow.get("assister_name", "") or "") if is_flash else ""
            flash_pool      = CREDIT_FLASH * swing_abs
            is_friendly_flash = False

            if flash_assister and flash_assister != attacker:
                fa_raw  = str(krow.get("assister_side", "") or "").lower()
                fa_side = "ct" if "ct" in fa_raw else "t"
                if fa_side != v_side:   # enemy flash — assister helped the kill
                    _add_credit(credits, flash_assister, flash_pool, player_sides)
                    _add_breakdown(credit_breakdown, flash_assister, "flash", flash_pool)
                else:                   # friendly flash — assister harmed own teammate
                    killer_credit += flash_pool
                    killer_components["flash"] = flash_pool
                    is_friendly_flash = True
            else:
                # No flash → killer absorbs the pool
                killer_credit += flash_pool
                killer_components["flash"] = flash_pool

            # ── 4. Trade check ────────────────────────────────────────────────
            is_trade        = False
            traded_teammate = ""
            for (prev_tick, prev_killer, prev_victim_name) in reversed(recent_kills):
                if tick - prev_tick <= TRADE_WINDOW_TICKS:
                    # Trade = the person I'm killing NOW is the one who killed my teammate
                    if player_sides.get(prev_victim_name) == a_side and prev_killer == victim:
                        is_trade        = True
                        traded_teammate = prev_victim_name
                        break

            # ── Trade adjustment is handled separately via historical deductions ──────
            # No pool from current kill's swing needed.

            # ── Add killer total ──────────────────────────────────────────────
            _add_credit(credits, attacker, killer_credit, player_sides)
            for comp, val in killer_components.items():
                _add_breakdown(credit_breakdown, attacker, comp, val)

            # ── Zero-sum victim deduction ─────────────────────────────────────
            # Victim pays the sum of all positive credits accumulated so far.
            # Friendly-fire teammates share their proportional slice of the deduction
            # (they contributed to the kill by chipping their own teammate).
            positive_total   = sum(v for v in credits.values() if v > 0)
            victim_deduction = -positive_total

            _vdmg_map  = damage_by_victim.get(victim, {})
            _vdmg_total = sum(_vdmg_map.values()) or 1
            _ff_damage  = {
                a: d for a, d in _vdmg_map.items()
                if player_sides.get(a) == v_side and a != victim
            }
            _ff_total = sum(_ff_damage.values())
            _ff_share = _ff_total / _vdmg_total if _vdmg_total > 0 else 0.0

            _victim_own_deduction = victim_deduction * (1.0 - _ff_share)
            credits[victim] = credits.get(victim, 0.0) + _victim_own_deduction
            _add_breakdown(credit_breakdown, victim, "victim", _victim_own_deduction)

            for _ff_player, _ff_dmg in _ff_damage.items():
                _ff_deduction = victim_deduction * (_ff_dmg / _vdmg_total)
                credits[_ff_player] = credits.get(_ff_player, 0.0) + _ff_deduction
                _add_breakdown(credit_breakdown, _ff_player, "ff_victim", _ff_deduction)

            # Record deduction magnitude so a future trade can refund it
            player_death_deductions[victim] = positive_total

            # ── Trade refund/penalty ──────────────────────────────────────────
            # Total pool = CREDIT_TRADE (10%) of the traded teammate's death deduction.
            # Traded teammate (already dead): gets half the pool back (5%).
            # Killer (who made the trade): gets the other half (5%).
            # Current victim (who made the original kill): absorbs the full pool (-10%).
            # Net: +5% + 5% - 10% = 0 → zero-sum preserved.
            if is_trade and traded_teammate:
                _trade_pool = CREDIT_TRADE * player_death_deductions.get(traded_teammate, 0.0)
                if _trade_pool > 1e-9:
                    _half = _trade_pool * 0.5
                    player_swings[traded_teammate] = (
                        player_swings.get(traded_teammate, 0.0) + _half
                    )
                    player_swings[attacker] = (
                        player_swings.get(attacker, 0.0) + _half
                    )
                    credits[victim] = credits.get(victim, 0.0) - _trade_pool
                    _add_breakdown(credit_breakdown, victim, "trade_penalty", -_trade_pool)

            # Friendly flash: penalise flasher and give victim partial relief
            # Net effect: flasher -flash_pool, victim -flash_pool less penalty → zero-sum
            if is_friendly_flash and flash_assister:
                credits[flash_assister] = credits.get(flash_assister, 0.0) - flash_pool
                _add_breakdown(credit_breakdown, flash_assister, "flash_penalty", -flash_pool)
                credits[victim] = credits.get(victim, 0.0) + flash_pool
                _add_breakdown(credit_breakdown, victim, "flash_relief", flash_pool)

        # Track this kill for trade detection
        recent_kills.append((tick, attacker, victim))
        # Prune stale trade window entries
        recent_kills = [
            r for r in recent_kills
            if tick - r[0] <= TRADE_WINDOW_TICKS
        ]

        # Accumulate into player totals
        for player, credit_val in credits.items():
            player_swings[player] = player_swings.get(player, 0.0) + credit_val

        events.append(KillSwingEvent(
            tick=tick,
            kill_index=ki,
            attacker=attacker,
            attacker_side=a_side,
            victim=victim,
            victim_side=v_side,
            weapon=weapon,
            t_alive_before=t_alive_before,
            ct_alive_before=ct_alive_before,
            t_alive_after=t_alive_after,
            ct_alive_after=ct_alive_after,
            prob_t_before=round(prob_before, 4),
            prob_t_after=round(prob_after, 4),
            raw_swing_t=round(raw_swing_t, 4),
            credits={k: round(v, 4) for k, v in credits.items()},
            credit_breakdown={
                k: {comp: round(val, 4) for comp, val in comps.items()}
                for k, comps in credit_breakdown.items()
            },
        ))

        # Fix 1: Update attacker's equipment tier after the kill.
        # They may have picked up the victim's weapon, changing their threat value
        # for subsequent win-probability calculations this round.
        _atk_rows = (
            ticks_df.filter((pl.col("tick") <= tick) & (pl.col("name") == attacker))
            .sort("tick")
            .tail(1)
        )
        if len(_atk_rows) > 0:
            _atk_r  = _atk_rows.row(0, named=True)
            player_tiers[attacker] = get_eco_tier(
                str(_atk_r.get("active_weapon_name", "") or ""),
                int(_atk_r.get("armor", 0) or 0),
                bool(_atk_r.get("has_helmet", False) or False),
            )

        # Record game state snapshot (after kill + tier update) for Step 6b
        _state_snaps.append((
            tick, frozenset(t_alive_set), frozenset(ct_alive_set),
            bomb_planted, dict(player_tiers)
        ))

    # ── Step 5b: Emit bomb_plant if no kill happened after the plant tick ────
    if not bomb_plant_emitted and bomb_plant_tick is not None:
        prob_before_plant = t_win_probability(
            len(t_alive_set), len(ct_alive_set), False,
            get_tiers(t_alive_set), get_tiers(ct_alive_set),
        )
        prob_after_plant = t_win_probability(
            len(t_alive_set), len(ct_alive_set), True,
            get_tiers(t_alive_set), get_tiers(ct_alive_set),
        )
        _all_ct = [p for p, s in player_sides.items() if s == "ct"]
        plant_credits = _distribute_plant_credits(
            prob_after_plant - prob_before_plant,
            _t_plant_weights(frozenset(t_alive_set)),
            _all_ct,
        )
        for p, val in plant_credits.items():
            player_swings[p] = player_swings.get(p, 0.0) + val
        non_kill_events.append(NonKillSwingEvent(
            event_type="bomb_plant",
            tick=bomb_plant_tick,
            player=bomb_planter,
            site=bomb_site_label,
            prob_t_before=round(prob_before_plant, 4),
            prob_t_after=round(prob_after_plant, 4),
            raw_swing_t=round(prob_after_plant - prob_before_plant, 4),
            credits={k: round(v, 4) for k, v in plant_credits.items()},
        ))
        bomb_planted = True  # ensure final_prob_t uses post-plant state

    # ── Step 6: Final probability after all kills ─────────────────────────────
    final_prob_t = t_win_probability(
        len(t_alive_set),
        len(ct_alive_set),
        bomb_planted,
        get_tiers(t_alive_set),
        get_tiers(ct_alive_set),
    )

    # ── Step 6b: Unconverted damage credit (timing-aware) ──────────────────
    # For each surviving enemy who absorbed damage, compute the virtual kill swing
    # at the *weighted-average tick* when that damage was dealt — not at round-end.
    # This prevents a 1v1 end-state from inflating chip damage dealt in a 5v5.
    # Equipment tiers at that tick are also used, reflecting mid-round pickups (Fix 1).
    # Proportional shares come from the 100hp-capped damage_by_victim dict.

    def _snap_at(t: int) -> tuple[frozenset, frozenset, bool, dict]:
        """Last recorded game state at or before tick t."""
        best = _state_snaps[0]
        for s in _state_snaps:
            if s[0] <= t:
                best = s
            else:
                break
        return best[1], best[2], best[3], best[4]

    for _unc_victim, _unc_attacker_map in damage_by_victim.items():
        _unc_v_side: str | None = None
        if _unc_victim in t_alive_set:
            _unc_v_side = "t"
        elif _unc_victim in ct_alive_set:
            _unc_v_side = "ct"
        else:
            continue  # killed — credited at kill time

        _unc_total_dmg = sum(
            d for a, d in _unc_attacker_map.items()
            if player_sides.get(a) != _unc_v_side
        )
        if _unc_total_dmg <= 0:
            continue

        # Weighted-average tick of enemy damage events to this victim
        _unc_evts = [
            (t, d) for (t, v, a, d) in _damage_events_list
            if v == _unc_victim and player_sides.get(a) != _unc_v_side
        ]
        _unc_w = sum(d for _, d in _unc_evts) or 1
        _unc_avg_tick = int(sum(t * d for t, d in _unc_evts) / _unc_w) if _unc_evts else freeze_end_tick

        # Game state (alive sets + tiers) at that average tick
        _s_t_alive, _s_ct_alive, _s_bomb, _s_tiers = _snap_at(_unc_avg_tick)

        def _stiers(alive: frozenset) -> list[EcoTier]:
            return [_s_tiers.get(n, EcoTier.RIFLE) for n in alive]

        _s_t_n  = len(_s_t_alive)
        _s_ct_n = len(_s_ct_alive)

        _unc_base_p = t_win_probability(
            _s_t_n, _s_ct_n, _s_bomb, _stiers(_s_t_alive), _stiers(_s_ct_alive)
        )
        if _unc_v_side == "t":
            _unc_rem = _s_t_alive - {_unc_victim}
            _unc_virt_p = t_win_probability(
                _s_t_n - 1, _s_ct_n, _s_bomb, _stiers(_unc_rem), _stiers(_s_ct_alive)
            )
        else:
            _unc_rem = _s_ct_alive - {_unc_victim}
            _unc_virt_p = t_win_probability(
                _s_t_n, _s_ct_n - 1, _s_bomb, _stiers(_s_t_alive), _stiers(_unc_rem)
            )
        _unc_virtual_swing = abs(_unc_virt_p - _unc_base_p)
        if _unc_virtual_swing < 1e-6:
            continue

        _unc_pool = CREDIT_UNCONVERTED_DMG * _unc_virtual_swing
        _unc_victim_deduction = 0.0
        for _unc_attacker, _unc_dmg in _unc_attacker_map.items():
            if player_sides.get(_unc_attacker) == _unc_v_side:
                continue
            _unc_credit = _unc_pool * (_unc_dmg / _unc_total_dmg)
            player_swings[_unc_attacker] = player_swings.get(_unc_attacker, 0.0) + _unc_credit
            _unc_victim_deduction += _unc_credit

        if _unc_victim_deduction > 1e-9:
            player_swings[_unc_victim] = player_swings.get(_unc_victim, 0.0) - _unc_victim_deduction

    # ── Step 7: Award remaining probability gap at round end ─────────────────
    # ALL members of the winning team share the credit equally; ALL members of the
    # losing team absorb the penalty equally.  No "save" exemption — equipment
    # savings carry into the next round's economy and are already rewarded there.
    # bomb_defused: defuser receives CREDIT_DEFUSE_BONUS weight among winners.
    if round_winner == "t":
        remaining_swing = max(0.0, 1.0 - final_prob_t)
    else:
        remaining_swing = max(0.0, final_prob_t)

    all_winners = [p for p, s in player_sides.items() if s == round_winner]
    all_losers  = [p for p, s in player_sides.items() if s != round_winner]

    round_end_credits: dict[str, float] = {}

    if remaining_swing > 1e-6:
        # Winners: bomb_defused credits all 5 CTs by proximity to the bomb (dead or alive);
        # all other endings split equally among all winners.
        if round_reason == "bomb_defused":
            _def_weights = _ct_defuse_weights(bomb_defuse_tick or round_end_tick)
            _def_total_w = sum(_def_weights.values())
            if _def_total_w > 0:
                for _p, _w in _def_weights.items():
                    _share = _w / _def_total_w * remaining_swing
                    player_swings[_p] = player_swings.get(_p, 0.0) + _share
                    round_end_credits[_p] = _share
            elif all_winners:
                _share = remaining_swing / len(all_winners)
                for _p in all_winners:
                    player_swings[_p] = player_swings.get(_p, 0.0) + _share
                    round_end_credits[_p] = _share
        elif all_winners:
            share = remaining_swing / len(all_winners)
            for p in all_winners:
                player_swings[p] = player_swings.get(p, 0.0) + share
                round_end_credits[p] = share

        # ALL losers absorb the penalty equally
        if all_losers:
            unit_loss = remaining_swing / len(all_losers)
            for p in all_losers:
                player_swings[p] = player_swings.get(p, 0.0) - unit_loss
                round_end_credits[p] = round_end_credits.get(p, 0.0) - unit_loss

    # ── Step 8: Emit round-end NonKillSwingEvent (probability → 0 or 1) ──────
    winner_prob = 1.0 if round_winner == "t" else 0.0
    non_kill_events.append(NonKillSwingEvent(
        event_type=round_reason,
        tick=round_end_tick,
        player=bomb_defuser if round_reason == "bomb_defused" else None,
        site=bomb_site_label if round_reason in ("bomb_defused", "bomb_exploded") else None,
        prob_t_before=round(final_prob_t, 4),
        prob_t_after=winner_prob,
        raw_swing_t=round(winner_prob - final_prob_t, 4),
        credits={k: round(v, 4) for k, v in round_end_credits.items()} if round_reason == "bomb_defused" else {},
    ))

    return RoundSwingData(
        round_num=round_num,
        initial_prob_t=round(initial_prob_t, 4),
        events=events,
        non_kill_events=non_kill_events,
        player_swings={k: round(v, 4) for k, v in player_swings.items()},
        winner=round_winner,
        final_prob_t=round(final_prob_t, 4),
        round_reason=round_reason,
    )


def _distribute_plant_credits(
    plant_swing: float,
    t_weights: dict[str, float],
    ct_all: list[str],
) -> dict[str, float]:
    """Distribute bomb-plant swing credit (zero-sum).

    T side: all 5 Ts credited proportionally by time-survival × proximity weight.
            Players who died early or far from the site contribute less.
    CT side: all 5 CTs absorb an equal negative share — none stopped the plant.
    """
    credits: dict[str, float] = {}
    if abs(plant_swing) < 1e-6:
        return credits

    # ── T side: proportional to pre-computed weights ──────────────────────────
    total_w = sum(t_weights.values())
    if total_w > 0:
        for p, w in t_weights.items():
            credits[p] = w / total_w * plant_swing
    elif t_weights:
        share = plant_swing / len(t_weights)
        for p in t_weights:
            credits[p] = share

    # ── CT side: equal penalty ────────────────────────────────────────────────
    if ct_all:
        ct_loss = -plant_swing / len(ct_all)
        for p in ct_all:
            credits[p] = credits.get(p, 0.0) + ct_loss

    return credits


def _add_credit(
    credits: dict[str, float],
    player: str,
    amount: float,
    player_sides: dict[str, str],
) -> None:
    """Add swing credit to a player (positive = helped their team)."""
    if not player or player == "?":
        return
    credits[player] = credits.get(player, 0.0) + amount


def _add_breakdown(
    breakdown: dict[str, dict[str, float]],
    player: str,
    component: str,
    amount: float,
) -> None:
    """Add a labeled component amount to a player's credit breakdown."""
    if not player or player == "?":
        return
    if player not in breakdown:
        breakdown[player] = {}
    breakdown[player][component] = breakdown[player].get(component, 0.0) + amount


# ─── Multi-round aggregation ─────────────────────────────────────────────────

def calculate_all_rounds_swing(demo_info) -> list[RoundSwingData]:  # type: ignore[type-arg]
    """Calculate Round Swing for every round in a demo.

    Args:
        demo_info: DemoInfo from parser.py

    Returns:
        List of RoundSwingData, one per round.
    """
    from .config import TICK_RATE as _TR   # noqa: F401

    results: list[RoundSwingData] = []

    for rinfo in demo_info.rounds:
        rn = rinfo.round_num

        # Round timing
        rrow = (
            demo_info._rounds_df
            .filter(pl.col("round_num") == rn)
            .row(0, named=True)
        )
        freeze_end_tick  = int(rrow.get("freeze_end", 0) or 0)
        round_start_tick = int(rrow.get("start", 0) or 0)
        round_end_tick   = int(rrow.get("end", freeze_end_tick + 100_000) or freeze_end_tick + 100_000)

        # Filter DataFrames to this round
        round_kills_df = demo_info._kills_df.filter(pl.col("round_num") == rn)
        round_ticks_df = demo_info._ticks_df.filter(pl.col("round_num") == rn)

        # Filter damage events by tick range
        if not demo_info._damage_df.is_empty() and "tick" in demo_info._damage_df.columns:
            round_damage_df = demo_info._damage_df.filter(
                (pl.col("tick") >= round_start_tick) &
                (pl.col("tick") <= round_end_tick)
            )
        else:
            round_damage_df = pl.DataFrame()

        # Bomb plant tick and planter for this round
        bomb_plant_tick: int | None = None
        bomb_planter: str | None = None
        if not demo_info._bomb_planted_df.is_empty() and "tick" in demo_info._bomb_planted_df.columns:
            planted = demo_info._bomb_planted_df.filter(
                (pl.col("tick") >= round_start_tick) &
                (pl.col("tick") <= round_end_tick)
            ).sort("tick")
            if len(planted) > 0:
                bomb_plant_tick = int(planted["tick"][0])
                if "user_name" in planted.columns:
                    bomb_planter = str(planted["user_name"][0] or "") or None

        # Bomb defuser for this round
        bomb_defuser: str | None = None
        bomb_defuse_tick: int | None = None
        if not demo_info._bomb_defused_df.is_empty() and "tick" in demo_info._bomb_defused_df.columns:
            defused = demo_info._bomb_defused_df.filter(
                (pl.col("tick") >= round_start_tick) &
                (pl.col("tick") <= round_end_tick)
            ).sort("tick")
            if len(defused) > 0:
                bomb_defuse_tick = int(defused["tick"][0])
                if "user_name" in defused.columns:
                    bomb_defuser = str(defused["user_name"][0] or "") or None

        # Round end reason and bomb site
        round_reason = str(rrow.get("reason", "unknown") or "unknown")
        raw_site = str(rrow.get("bomb_site", "") or "")
        if "bombsite_a" in raw_site.lower():
            bomb_site_label: str | None = "A"
        elif "bombsite_b" in raw_site.lower():
            bomb_site_label = "B"
        else:
            bomb_site_label = None

        try:
            swing_data = calculate_round_swing(
                round_num=rn,
                kills_df=round_kills_df,
                ticks_df=round_ticks_df,
                damage_df=round_damage_df,
                round_winner=rinfo.winner,
                freeze_end_tick=freeze_end_tick,
                round_start_tick=round_start_tick,
                round_end_tick=round_end_tick,
                bomb_plant_tick=bomb_plant_tick,
                round_reason=round_reason,
                bomb_planter=bomb_planter,
                bomb_defuser=bomb_defuser,
                bomb_site_label=bomb_site_label,
                bomb_defuse_tick=bomb_defuse_tick,
            )
            results.append(swing_data)
        except Exception:
            # If a round fails (e.g., missing data), skip it
            results.append(RoundSwingData(
                round_num=rn,
                initial_prob_t=0.5,
                events=[],
                non_kill_events=[],
                player_swings={},
                winner=rinfo.winner,
                final_prob_t=1.0 if rinfo.winner == "t" else 0.0,
                round_reason=round_reason,
            ))

    return results
