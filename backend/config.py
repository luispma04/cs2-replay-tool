"""
config.py — Map registry, rendering constants, and path resolution.
"""

import json
import pathlib
from typing import TypedDict


# ─── Map Metadata ────────────────────────────────────────────────────────────
# Values sourced from CS2 VDF overview files (via awpy map-data.json).
# pos_x / pos_y = upper-left world coordinate of the radar image.
# scale = world units per radar pixel.

class MapMeta(TypedDict):
    pos_x: float
    pos_y: float
    scale: float


_MAPS_DIR = pathlib.Path(__file__).parent / "maps"
_MAP_DATA_FILE = _MAPS_DIR / "map-data.json"


def _load_map_data() -> dict[str, MapMeta]:
    """Load map metadata from map-data.json, extracting only pos_x/pos_y/scale."""
    with _MAP_DATA_FILE.open() as f:
        raw: dict[str, dict] = json.load(f)
    return {
        name: MapMeta(pos_x=entry["pos_x"], pos_y=entry["pos_y"], scale=entry["scale"])
        for name, entry in raw.items()
    }


MAP_DATA: dict[str, MapMeta] = _load_map_data()


# ─── Rendering Constants ──────────────────────────────────────────────────────

CT_COLOR      = "#5B9BD5"   # Blue
T_COLOR       = "#E84040"   # Red-orange
DEAD_COLOR    = "#888888"   # Grey for dead players
CT_BORDER     = "#2a5fa8"
T_BORDER      = "#a82a2a"

ALIVE_ALPHA   = 1.0
DEAD_ALPHA    = 0.30

PLAYER_SIZE        = 80     # scatter marker area (pts²)
PLAYER_EDGE_WIDTH  = 1.5
NAME_FONT_SIZE     = 5.5
INFO_FONT_SIZE     = 8

PLAY_INTERVAL_MS   = 16     # 1 tick per 15.6ms = 64 ticks/sec (real game speed)
TICKS_PER_FRAME    = 1      # Advance N ticks per play step (increase for >1× speed)
TICK_RATE          = 64     # CS2 FACEIT tick rate (Hz)


# ─── Radar Image Path Resolution ─────────────────────────────────────────────

# awpy downloads radar images to ~/.awpy/maps/
_AWPY_MAPS_DIR = pathlib.Path.home() / ".awpy" / "maps"
# Fallback: local assets/ directory next to this file
_ASSETS_DIR = pathlib.Path(__file__).parent / "assets"


def resolve_radar_image(map_name: str) -> pathlib.Path:
    """Return the path to the radar PNG for the given map.

    Search order:
      1. ~/.awpy/maps/       (awpy default download location)
      2. backend/maps/       (bundled PNGs in the repo)
      3. backend/assets/     (legacy fallback)

    Args:
        map_name: Map name e.g. "de_inferno"

    Returns:
        Path to the radar PNG.

    Raises:
        FileNotFoundError: If the image is not found in any location.
    """
    filename = f"{map_name}.png"

    for directory in [_AWPY_MAPS_DIR, _MAPS_DIR, _ASSETS_DIR]:
        candidate = directory / filename
        if candidate.exists():
            return candidate

    raise FileNotFoundError(
        f"Radar image for '{map_name}' not found.\n"
        f"  Looked in: {_AWPY_MAPS_DIR}\n"
        f"             {_MAPS_DIR}\n"
        f"             {_ASSETS_DIR}\n"
        f"  Run 'awpy get maps' to download all radar images."
    )


def get_map_meta(map_name: str) -> MapMeta:
    """Return coordinate metadata for the given map.

    Args:
        map_name: Map name e.g. "de_inferno"

    Returns:
        MapMeta dict with pos_x, pos_y, scale.

    Raises:
        KeyError: If the map is not in the registry.
    """
    if map_name not in MAP_DATA:
        supported = ", ".join(sorted(MAP_DATA.keys()))
        raise KeyError(
            f"Map '{map_name}' is not in the registry.\n"
            f"Supported maps: {supported}"
        )
    return MAP_DATA[map_name]
