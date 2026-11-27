"""
economy.py — Equipment tier classification and eco-adjustment for Rating 3.0.

Implements the exact duel win-rate table from HLTV Rating 3.0 article.

Equipment brackets are based on (armor_cost + most_expensive_weapon_cost):
  SNIPER       $4700+
  RIFLE        $3550–$4700
  WEAK_RIFLE   $2700–$3550
  SMG          $1700–$2700
  UPGRADED     $1000–$1700
  STARTER      $0–$1000

Eco-adjusted kill points formula (calibrated against article examples):
  eco_kill_points = (1 - attacker_win_rate) / ECO_NORMALIZER
  where ECO_NORMALIZER ≈ 0.47 (average difficulty of a CS2 duel)

  Article reference points:
    - rifle vs rifle (48% T win rate) → ~1.10 kill points:  (1-0.48)/0.47 = 1.106 ✓
    - rifle vs starter (74.8% T win rate) → ~0.54 kill points: (1-0.748)/0.47 = 0.536 ✓
"""

from __future__ import annotations

from enum import Enum

# ─── Equipment Tiers ─────────────────────────────────────────────────────────

class EcoTier(str, Enum):
    SNIPER     = "sniper"       # $4700+   (AWP, SCAR-20, G3SG1)
    RIFLE      = "rifle"        # $3550–$4700  (AK-47+kit, M4A4, M4A1-S)
    WEAK_RIFLE = "weak_rifle"   # $2700–$3550  (AK+vest, FAMAS, Galil, AUG, SG553)
    SMG        = "smg"          # $1700–$2700  (MAC-10, MP9, UMP-45, P90, shotguns)
    UPGRADED   = "upgraded"     # $1000–$1700  (Deagle, Five-SeveN, Tec-9, P250, SSG08)
    STARTER    = "starter"      # $0–$1000     (Glock, USP-S, P2000, CZ75)


# ─── Weapon Costs (CS2 buy menu prices) ──────────────────────────────────────

WEAPON_COSTS: dict[str, int] = {
    # Snipers
    "AWP": 4750,
    "SCAR-20": 5000,
    "G3SG1": 5000,
    "SSG 08": 1700,
    # Primary rifles
    "AK-47": 2700,
    "M4A4": 3100,
    "M4A1-S": 2900,
    # Secondary / weaker rifles
    "FAMAS": 2050,
    "Galil AR": 1800,
    "AUG": 3300,
    "SG 553": 3000,
    # SMGs
    "MAC-10": 1050,
    "MP9": 1250,
    "UMP-45": 1200,
    "P90": 2350,
    "MP5-SD": 1500,
    "MP7": 1500,
    "PP-Bizon": 1400,
    # Shotguns / LMGs
    "XM1014": 2000,
    "Nova": 1050,
    "MAG-7": 1550,
    "Sawed-Off": 1100,
    "M249": 5200,
    "Negev": 1700,
    # Upgraded pistols
    "Desert Eagle": 700,
    "Five-SeveN": 500,
    "Tec-9": 500,
    "P250": 300,
    "Dual Berettas": 300,
    "R8 Revolver": 600,
    "CZ75-Auto": 500,
    # Starter pistols (free / side-default)
    "Glock-18": 0,
    "USP-S": 0,
    "P2000": 0,
    # Knife / grenade / taser (treat as starter)
    "knife": 0,
    "knife_t": 0,
    "Zeus x27": 200,
    "Bayonet": 0,
    "Butterfly Knife": 0,
    "Karambit": 0,
    "M9 Bayonet": 0,
    "Flip Knife": 0,
    "Gut Knife": 0,
    "Huntsman Knife": 0,
    "Shadow Daggers": 0,
    "Bowie Knife": 0,
    "Stilleto Knife": 0,
    "Talon Knife": 0,
    "Ursus Knife": 0,
    "Navaja Knife": 0,
    "Paracord Knife": 0,
    "Survival Knife": 0,
    "Nomad Knife": 0,
    "Skeleton Knife": 0,
    "Classic Knife": 0,
    "Kukri Knife": 0,
}


def get_weapon_cost(weapon_name: str) -> int:
    """Return the buy-menu cost of a weapon. Defaults to 0 for unknowns."""
    return WEAPON_COSTS.get(weapon_name, 0)


def get_armor_cost(armor: int, helmet: bool) -> int:
    """Return the cost of armor equipment.

    armor > 0 and helmet = True  → Vest + Helmet = $1000
    armor > 0 and helmet = False → Vest only = $650
    armor = 0                    → No armor = $0
    """
    if armor > 0:
        return 1000 if helmet else 650
    return 0


def get_eco_tier(weapon_name: str, armor: int, helmet: bool) -> EcoTier:
    """Classify a player's equipment into one of the 6 economy tiers.

    Bracket = armor_cost + weapon_cost (as defined by HLTV Rating 3.0).
    """
    weapon_cost = get_weapon_cost(weapon_name)
    armor_cost = get_armor_cost(armor, helmet)
    total = weapon_cost + armor_cost

    if total >= 4700:
        return EcoTier.SNIPER
    elif total >= 3550:
        return EcoTier.RIFLE
    elif total >= 2700:
        return EcoTier.WEAK_RIFLE
    elif total >= 1700:
        return EcoTier.SMG
    elif total >= 1000:
        return EcoTier.UPGRADED
    else:
        return EcoTier.STARTER


# ─── Duel Win-Rate Table (T Win%) ─────────────────────────────────────────────
#
# Source: HLTV Rating 3.0 article, "Eco-adjustment is based on duel win-rate"
# "Duel win-rate on T side across all maps in CS2"
# Rows = T SIDE equipment tier, Columns = CT SIDE equipment tier
#
#                   CT:SNIPER  CT:RIFLE  CT:WEAK_RIFLE  CT:SMG   CT:UPGRADED  CT:STARTER
DUEL_WIN_RATES_T: dict[tuple[EcoTier, EcoTier], float] = {
    (EcoTier.SNIPER,     EcoTier.SNIPER):     0.5,
    (EcoTier.SNIPER,     EcoTier.RIFLE):      0.55,
    (EcoTier.SNIPER,     EcoTier.WEAK_RIFLE): 0.578,
    (EcoTier.SNIPER,     EcoTier.SMG):        0.609,
    (EcoTier.SNIPER,     EcoTier.UPGRADED):   0.663,
    (EcoTier.SNIPER,     EcoTier.STARTER):    0.740,

    (EcoTier.RIFLE,      EcoTier.SNIPER):     0.396,
    (EcoTier.RIFLE,      EcoTier.RIFLE):      0.480,
    (EcoTier.RIFLE,      EcoTier.WEAK_RIFLE): 0.511,
    (EcoTier.RIFLE,      EcoTier.SMG):        0.562,
    (EcoTier.RIFLE,      EcoTier.UPGRADED):   0.613,
    (EcoTier.RIFLE,      EcoTier.STARTER):    0.748,

    (EcoTier.WEAK_RIFLE, EcoTier.SNIPER):     0.349,
    (EcoTier.WEAK_RIFLE, EcoTier.RIFLE):      0.438,
    (EcoTier.WEAK_RIFLE, EcoTier.WEAK_RIFLE): 0.484,
    (EcoTier.WEAK_RIFLE, EcoTier.SMG):        0.539,
    (EcoTier.WEAK_RIFLE, EcoTier.UPGRADED):   0.590,
    (EcoTier.WEAK_RIFLE, EcoTier.STARTER):    0.761,

    (EcoTier.SMG,        EcoTier.SNIPER):     0.333,
    (EcoTier.SMG,        EcoTier.RIFLE):      0.388,
    (EcoTier.SMG,        EcoTier.WEAK_RIFLE): 0.419,
    (EcoTier.SMG,        EcoTier.SMG):        0.482,
    (EcoTier.SMG,        EcoTier.UPGRADED):   0.557,
    (EcoTier.SMG,        EcoTier.STARTER):    0.740,

    (EcoTier.UPGRADED,   EcoTier.SNIPER):     0.303,
    (EcoTier.UPGRADED,   EcoTier.RIFLE):      0.351,
    (EcoTier.UPGRADED,   EcoTier.WEAK_RIFLE): 0.384,
    (EcoTier.UPGRADED,   EcoTier.SMG):        0.412,
    (EcoTier.UPGRADED,   EcoTier.UPGRADED):   0.480,
    (EcoTier.UPGRADED,   EcoTier.STARTER):    0.650,

    (EcoTier.STARTER,    EcoTier.SNIPER):     0.224,
    (EcoTier.STARTER,    EcoTier.RIFLE):      0.205,
    (EcoTier.STARTER,    EcoTier.WEAK_RIFLE): 0.217,
    (EcoTier.STARTER,    EcoTier.SMG):        0.200,
    (EcoTier.STARTER,    EcoTier.UPGRADED):   0.266,
    (EcoTier.STARTER,    EcoTier.STARTER):    0.486,
}

# CT Win% = 1 - T Win% (the table is symmetric from CT's perspective)
DUEL_WIN_RATES_CT: dict[tuple[EcoTier, EcoTier], float] = {
    (ct_tier, t_tier): 1.0 - t_win
    for (t_tier, ct_tier), t_win in DUEL_WIN_RATES_T.items()
}


def get_attacker_win_rate(
    attacker_side: str,
    attacker_tier: EcoTier,
    victim_tier: EcoTier,
) -> float:
    """Return the statistical win rate for an attacker against a victim.

    attacker_side: "t" or "ct"
    Returns the probability [0,1] that the attacker wins the duel.
    """
    if attacker_side == "t":
        return DUEL_WIN_RATES_T.get((attacker_tier, victim_tier), 0.50)
    else:
        return DUEL_WIN_RATES_CT.get((attacker_tier, victim_tier), 0.50)


# ─── Eco-Adjusted Kill Points ─────────────────────────────────────────────────
#
# Formula:  eco_points = (1 - attacker_win_rate) / ECO_NORMALIZER
#
# ECO_NORMALIZER is calibrated so that:
#   - rifle vs rifle (T side, 48% win rate) → 1.10 kill points
#     (1 - 0.480) / 0.4727 = 0.520 / 0.4727 = 1.100  ✓
#   - T rifle kills CT starter (74.8% win rate) → 0.54 kill points
#     (1 - 0.748) / 0.4727 = 0.252 / 0.4727 = 0.533  ✓
#
ECO_NORMALIZER = 0.4727


def eco_adjusted_kill_points(
    attacker_side: str,
    attacker_tier: EcoTier,
    victim_tier: EcoTier,
) -> float:
    """Return eco-adjusted kill point value for a single kill.

    Higher value = harder duel (attacker had lower statistical win rate).
    Normal full-buy rifle duel ≈ 1.00. Easy eco frag ≈ 0.50.
    """
    win_rate = get_attacker_win_rate(attacker_side, attacker_tier, victim_tier)
    return (1.0 - win_rate) / ECO_NORMALIZER
