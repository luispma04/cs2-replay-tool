"""
utils/weapon_icons.py — Auto-download and cache CS2 weapon icons for the kill feed.

Icons are sourced from ByMykel/counter-strike-image-tracker on GitHub.
Downloaded PNGs are cached in assets/weapons/ so only the first run fetches them.
"""

from __future__ import annotations

import pathlib
import urllib.request
from typing import Optional

# Directory where weapon icons are stored
ICONS_DIR = pathlib.Path(__file__).parent.parent / "assets" / "weapons"

# Base URL for weapon icons
_BASE_URL = (
    "https://raw.githubusercontent.com/ByMykel/counter-strike-image-tracker"
    "/main/static/panorama/images/econ/weapons/base_weapons"
)

# Mapping from awpy weapon name → image filename (without extension)
# These are the most common weapons in competitive CS2
WEAPON_ICON_MAP: dict[str, str] = {
    # Pistols
    "glock":            "weapon_glock18",
    "usp_silencer":     "weapon_usp_silencer",
    "p250":             "weapon_p250",
    "cz75a":            "weapon_cz75a",
    "tec9":             "weapon_tec9",
    "fiveseven":        "weapon_fiveseven",
    "deagle":           "weapon_deagle",
    "revolver":         "weapon_revolver",
    "elite":            "weapon_elite",
    "p2000":            "weapon_hkp2000",
    # SMGs
    "mac10":            "weapon_mac10",
    "mp9":              "weapon_mp9",
    "mp5sd":            "weapon_mp5sd",
    "ump45":            "weapon_ump45",
    "p90":              "weapon_p90",
    "bizon":            "weapon_bizon",
    "mp7":              "weapon_mp7",
    # Rifles
    "ak47":             "weapon_ak47",
    "m4a1":             "weapon_m4a1_s",
    "m4a1_silencer":    "weapon_m4a1_s",
    "m4a4":             "weapon_m4a4",
    "sg556":            "weapon_sg556",
    "aug":              "weapon_aug",
    "galil":            "weapon_galil",
    "galilar":          "weapon_galil",
    "famas":            "weapon_famas",
    "ssg08":            "weapon_ssg08",
    "awp":              "weapon_awp",
    "g3sg1":            "weapon_g3sg1",
    "scar20":           "weapon_scar20",
    # Shotguns
    "nova":             "weapon_nova",
    "sawedoff":         "weapon_sawedoff",
    "xm1014":           "weapon_xm1014",
    "mag7":             "weapon_mag7",
    # Machine guns
    "m249":             "weapon_m249",
    "negev":            "weapon_negev",
    # Grenades
    "hegrenade":        "weapon_hegrenade",
    "flashbang":        "weapon_flashbang",
    "smokegrenade":     "weapon_smokegrenade",
    "molotov":          "weapon_molotov",
    "incgrenade":       "weapon_incgrenade",
    "decoy":            "weapon_decoy",
    # Melee
    "knife":            "weapon_knife",
    "knife_t":          "weapon_knife",
}


def ensure_icon(weapon_name: str) -> Optional[pathlib.Path]:
    """Return local path to weapon icon PNG, downloading if necessary.

    Args:
        weapon_name: awpy weapon name e.g. "ak47", "usp_silencer"

    Returns:
        Path to the PNG file, or None if unavailable.
    """
    icon_name = WEAPON_ICON_MAP.get(weapon_name.lower())
    if icon_name is None:
        # Fallback: try with the weapon name directly
        icon_name = f"weapon_{weapon_name.lower()}"

    local_path = ICONS_DIR / f"{icon_name}.png"

    if local_path.exists():
        return local_path

    # Try to download
    ICONS_DIR.mkdir(parents=True, exist_ok=True)
    url = f"{_BASE_URL}/{icon_name}.png"
    try:
        urllib.request.urlretrieve(url, local_path)
        return local_path
    except Exception:
        return None


def preload_icons(weapons: list[str]) -> None:
    """Pre-download icons for a list of weapon names (background prefetch).

    Args:
        weapons: List of awpy weapon names to preload.
    """
    for w in set(weapons):
        ensure_icon(w)
