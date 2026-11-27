"""
win_probability.py — Round win probability model for Round Swing calculation.

Parametric model fitted to the HLTV Rating 3.0 base table
("Round Swing in action — How win probability is affected by the number
of Ts and CTs alive. Full v full buys, all maps.")

Instead of a lookup table + additive economy modifier, we use a single
logistic-regression formula with power-law features:

    logit(P_T) = α + β_t × t_eff^k_t − β_ct × ct_eff^k_ct

Each alive player contributes an "effectiveness" value based on their
equipment tier (RIFLE = 1.0 baseline).  The sum of these values forms
the team's "effective alive count".  At full buys the effective count
equals the alive count, reproducing the HLTV table within ~2 pp.

Economy is therefore integrated directly: a STARTER-tier player counts
as 0.58 of a full-buy player, which lowers the team's effective count
and shifts probability exactly as losing a player would.

Bomb-plant modifier is applied as a logit shift that scales with the
number of alive players (more players → more complex retake → bigger
T advantage).  CT win probability is always computed as 1 − P(T win).
"""

from __future__ import annotations

import math
from .economy import EcoTier

# ─── Parametric Model Parameters ─────────────────────────────────────────────
#
# Fitted via least-squares to the 25-entry HLTV base table (full buys,
# integer alive counts 1–5 on each side).
#
# Model form:  logit(P_T) = α + β_t × t_eff^k_t − β_ct × ct_eff^k_ct
#
# Fit quality: RMSE ≈ 1.0 pp, max error ≈ 1.9 pp.

_ALPHA   = -2.330098
_BETA_T  =  7.296331
_BETA_CT =  4.766728
_K_T     =  0.317894
_K_CT    =  0.451105

# ─── Tier Effectiveness (per-player combat contribution) ─────────────────────
#
# Each alive player contributes to their team's "effective alive count"
# based on their equipment tier.  RIFLE = 1.00 (baseline).
#
# Calibration targets (5 v 5 eco-side vs full buy):
#   STARTER  → ~12 %  (full eco, no armor)
#   UPGRADED → ~23 %  (armor + pistol force)
#   SMG      → ~32 %  (SMG + armor force buy)
#   WEAK_RIFLE → ~42 %  (Galil / FAMAS buy)
#   SNIPER   → ~54 %  (AWP advantage over rifles)

_TIER_EFFECTIVENESS: dict[EcoTier, float] = {
    EcoTier.SNIPER:     1.04,   # AWP (~$4750)
    EcoTier.RIFLE:      1.00,   # AK-47 / M4A4 (~$2700–$3100)
    EcoTier.WEAK_RIFLE: 0.92,   # Galil AR / FAMAS (~$1800–$2050)
    EcoTier.SMG:        0.82,   # MP9 / MAC-10 (~$1050–$1700) + armor
    EcoTier.UPGRADED:   0.72,   # Deagle / Five-SeveN + armor
    EcoTier.STARTER:    0.58,   # Glock / USP-S, no armor
}


def _effective_count(tiers: list[EcoTier]) -> float:
    """Sum of combat-effectiveness values for alive players on one team."""
    return sum(_TIER_EFFECTIVENESS[t] for t in tiers)


# ─── HLTV Reference Table (documentation / validation only) ──────────────────
#
# Source: HLTV Rating 3.0, "Round Swing in action"
# Full v full buys, all maps.   Key: (t_alive, ct_alive) → T win %
#
# NOT used at runtime — kept so that the parametric model can be verified.

_HLTV_REFERENCE: dict[tuple[int, int], float] = {
    (5, 5): 0.488, (5, 4): 0.702, (5, 3): 0.890, (5, 2): 0.981, (5, 1): 0.999,
    (4, 5): 0.315, (4, 4): 0.525, (4, 3): 0.769, (4, 2): 0.942, (4, 1): 0.996,
    (3, 5): 0.143, (3, 4): 0.300, (3, 3): 0.546, (3, 2): 0.819, (3, 1): 0.974,
    (2, 5): 0.032, (2, 4): 0.099, (2, 3): 0.258, (2, 2): 0.547, (2, 1): 0.870,
    (1, 5): 0.002, (1, 4): 0.009, (1, 3): 0.045, (1, 2): 0.189, (1, 1): 0.551,
}

# ─── Bomb-Plant Modifier ─────────────────────────────────────────────────────
#
# When bomb is planted, T side gains advantage (CTs must retake the site
# and defuse within ~40 s, while Ts hold defensive angles).
#
# The advantage scales with the total number of alive players:
#   logit_bomb = β_bomb × (t_alive + ct_alive)
#
# More players alive → more complex retake coordination for CTs → bigger
# T advantage.  In a 1v1 clutch the bomb matters less.
#
# Calibration (β_bomb = 0.10, against pro match data):
#   5v5 planted → 72.9 %  (research: 70–75 %)
#   3v5 planted → 26.2 %  (research: 30–40 %)
#   1v1 planted → 59.9 %  (research: ~60 %)
#   1v5 planted →  1.4 %  (research: 1–5 %)
#
# Compare old constant shift = 1.4: 5v5 → 80 %, 1v1 → 83 % (unrealistic).

_BOMB_SHIFT_PER_PLAYER = 0.10

# ─── Internal Helpers ─────────────────────────────────────────────────────────


def _logit(p: float) -> float:
    p = max(0.001, min(0.999, p))
    return math.log(p / (1.0 - p))


def _sigmoid(x: float) -> float:
    x = max(-30.0, min(30.0, x))
    return 1.0 / (1.0 + math.exp(-x))


def _base_t_win_logit(t_eff: float, ct_eff: float) -> float:
    """Compute base T-win log-odds from effective alive counts.

    Uses the parametric power-law model.  At full buys (RIFLE tier)
    t_eff equals the integer alive count, reproducing the HLTV table.
    """
    if t_eff <= 0.0:
        return -30.0   # P ≈ 0
    if ct_eff <= 0.0:
        return  30.0   # P ≈ 1

    return _ALPHA + _BETA_T * (t_eff ** _K_T) - _BETA_CT * (ct_eff ** _K_CT)


# ─── Public API ──────────────────────────────────────────────────────────────

def t_win_probability(
    t_alive: int,
    ct_alive: int,
    bomb_planted: bool = False,
    t_tiers: list[EcoTier] | None = None,
    ct_tiers: list[EcoTier] | None = None,
) -> float:
    """Compute T side win probability for the current round state.

    Args:
        t_alive:      Number of Ts still alive (0–5).
        ct_alive:     Number of CTs still alive (0–5).
        bomb_planted: Whether the bomb is currently planted.
        t_tiers:      Equipment tiers of alive T players.  When provided,
                      the effective alive count is the sum of per-tier
                      effectiveness values.  When *None*, assumes full
                      buy (RIFLE tier for every alive player).
        ct_tiers:     Equipment tiers of alive CT players.

    Returns:
        T win probability in [0.0, 1.0].
    """
    # Edge cases ── deterministic when one side has 0 alive
    if t_alive <= 0:
        return 0.0
    if ct_alive <= 0:
        return 1.0

    # Effective alive counts from tiers (or assume full buy)
    t_eff  = _effective_count(t_tiers)  if t_tiers  else float(t_alive)
    ct_eff = _effective_count(ct_tiers) if ct_tiers else float(ct_alive)

    # Base logit from parametric model
    logit_p = _base_t_win_logit(t_eff, ct_eff)

    # Bomb modifier — scales with total alive players (retake complexity)
    if bomb_planted:
        logit_p += _BOMB_SHIFT_PER_PLAYER * (t_alive + ct_alive)

    return _sigmoid(logit_p)


def ct_win_probability(
    t_alive: int,
    ct_alive: int,
    bomb_planted: bool = False,
    t_tiers: list[EcoTier] | None = None,
    ct_tiers: list[EcoTier] | None = None,
) -> float:
    """Compute CT side win probability (= 1 − T win probability)."""
    return 1.0 - t_win_probability(
        t_alive, ct_alive, bomb_planted, t_tiers, ct_tiers
    )
