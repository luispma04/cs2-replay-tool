"""
rating.py — Composite Rating calculation (inspired by HLTV Rating 3.0).

Six sub-ratings, each normalised against pre-calibrated global baselines:

  1. Kill Rating        raw KPR ÷ BASE_KPR                           weight 0.25
  2. Damage Rating      eco_adr ÷ BASE_ADR       (eco scale ≈ raw)    weight 0.15
  3. Survival Rating    raw survival ÷ BASE_SURVIVAL                 weight 0.15
  4. KAST Rating        eco_kast_score ÷ BASE_KAST (eco scale ≈ raw) weight 0.08
  5. Multi-Kill Rating  raw k² score ÷ BASE_MK_RATING                weight 0.04
  6. Round Swing Rating 1 + (swing − match_avg) / (match_std × scale) weight 0.33

Eco adjustment is applied only to Damage and KAST because their eco-weighted
average matches the raw pro average (eco_adr ≈ ADR, eco_kast ≈ KAST).
Survival and multikill eco variants are on a different unit scale from the raw
baselines, so raw numerators are used there to avoid systematic under-rating.
Baselines are fixed known pro averages — 1.0 = average CS2 pro.
Swing is inherently zero-sum within a match so it scales against match std.
"""

from __future__ import annotations

from .statistics import PlayerScoreboardStats

# Sub-rating weights — must sum to 1.0
WEIGHTS = {
    "kill":       0.25,
    "damage":     0.23,
    "survival":   0.15,
    "kast":       0.08,
    "multikill":  0.04,
    "swing":      0.25,
}

# ─── Global baseline constants ──────────────────────────────────────────────────────────
# These are known/tunable raw pro-level benchmarks.  A player at exactly the
# baseline in all categories receives a composite rating of ~1.0.

BASE_KPR      = 0.65   # raw kills per round (~0.65 is the accepted pro average)
BASE_ADR      = 71.0   # raw average damage per round in professional CS2
BASE_SURVIVAL = 0.40   # raw survival rate (~40 % of rounds survived)
BASE_KAST     = 0.73   # raw KAST %  (~73 % is the accepted pro average)
BASE_MK_RATING = 1.05  # k²-weighted multi-kill score per round (1k=1, 2k=4, … includes 1k)

# Swing scaling: swing sub-rating = 1 + (player_swing − match_avg) / (match_std × scale).
# Swing remains match-relative (zero-sum by construction).
# With scale=3: ±3σ player spans [0, 2].
_SWING_SIGMA_SCALE = 3.0


def calculate_rating(
    stats: PlayerScoreboardStats,
    match_averages: dict,
) -> float:
    """Compute the composite rating for one player.

    Each sub-rating for kills/damage/survival/KAST/multikill uses a fixed
    global baseline so that 1.0 = average CS2 pro regardless of match context.
    Swing uses per-match avg/std since it is zero-sum within a match.

    Args:
        stats:           Player's computed statistics.
        match_averages:  Dict from _compute_match_averages() — only the swing
                         fields (avg_round_swing, avg_swing_std) are used here.

    Returns:
        Rating float — 1.0 is average CS2 pro, > 1.0 is above average.
    """
    if stats.rounds_played == 0:
        return 0.0

    # ── Kill sub-rating ───────────────────────────────────────────────────────
    # Raw KPR — eco_kill_points_per_round is on a different unit scale
    kill_rating = (stats.kills / stats.rounds_played) / BASE_KPR

    # ── Damage sub-rating (eco-adjusted; eco_adr ≈ raw ADR in scale) ───────────
    damage_rating = stats.eco_adr / BASE_ADR

    # ── Survival sub-rating ────────────────────────────────────────────
    # Raw — eco_survival_rate averages ~0.23 but BASE_SURVIVAL=0.42 (different scale)
    survival_rate = 1.0 - stats.deaths / stats.rounds_played
    survival_rating = survival_rate / BASE_SURVIVAL

    # ── KAST sub-rating (eco-adjusted; eco_kast_score ≈ raw KAST in scale) ─────
    kast_rating = stats.eco_kast_score / BASE_KAST

    # ── Multi-kill sub-rating ───────────────────────────────────────────
    # Raw k² score — eco_multikill_rating averages ~0.44 but BASE_MK_RATING=1.20
    multikill_rating = stats.multi_kill_rating / BASE_MK_RATING

    # ── Round Swing sub-rating ─────────────────────────────────────────────────────
    # Swing is zero-sum per match, so avg_round_swing is near 0.  Scale by match std
    # so that a player at +1σ gets sub-rating = 1 + 1/SWING_SIGMA_SCALE.
    avg_swing   = match_averages.get("avg_round_swing", 0.0)
    swing_std   = match_averages.get("avg_swing_std", 1.0)
    swing_rating = 1.0 + (stats.round_swing - avg_swing) / (swing_std * _SWING_SIGMA_SCALE)

    # ── Composite ─────────────────────────────────────────────────────────────
    # Clamp each sub-rating to [0.0, 3.0] before weighting
    def _clamp(x: float) -> float:
        return max(0.0, min(3.0, x))

    composite = (
        WEIGHTS["kill"]      * _clamp(kill_rating)      +
        WEIGHTS["damage"]    * _clamp(damage_rating)    +
        WEIGHTS["survival"]  * _clamp(survival_rating)  +
        WEIGHTS["kast"]      * _clamp(kast_rating)      +
        WEIGHTS["multikill"] * _clamp(multikill_rating) +
        WEIGHTS["swing"]     * _clamp(swing_rating)
    )

    return round(composite, 3)


def sub_ratings(
    stats: PlayerScoreboardStats,
    match_averages: dict,
) -> dict[str, float]:
    """Return the individual sub-ratings for debugging / detailed display.

    Returns:
        Dict with keys: kill, damage, survival, kast, multikill, swing, composite.
    """
    if stats.rounds_played == 0:
        return {k: 0.0 for k in [*WEIGHTS.keys(), "composite"]}

    avg_swing = match_averages.get("avg_round_swing", 0.0)
    swing_std = match_averages.get("avg_swing_std", 1.0)

    kill_rating      = (stats.kills / stats.rounds_played) / BASE_KPR
    damage_rating    = stats.eco_adr / BASE_ADR
    survival_rating  = (1.0 - stats.deaths / stats.rounds_played) / BASE_SURVIVAL
    kast_rating      = stats.eco_kast_score / BASE_KAST
    multikill_rating = stats.multi_kill_rating / BASE_MK_RATING
    swing_rating     = 1.0 + (stats.round_swing - avg_swing) / (swing_std * _SWING_SIGMA_SCALE)

    def _c(x: float) -> float:
        return round(max(0.0, min(3.0, x)), 3)

    result = {
        "kill":      _c(kill_rating),
        "damage":    _c(damage_rating),
        "survival":  _c(survival_rating),
        "kast":      _c(kast_rating),
        "multikill": _c(multikill_rating),
        "swing":     _c(swing_rating),
    }
    result["composite"] = round(calculate_rating(stats, match_averages), 3)
    return result
