"""
utils/coordinate_transform.py — World coordinate ↔ radar pixel conversion.

Formula sourced from awpy's plot/utils.py (credit: PureSkill.gg):
    pixel_x = (world_x - pos_x) / scale
    pixel_y = (pos_y - world_y) / scale   ← Y-axis inverted (radar Y grows down)
"""

import numpy as np

from ..config import MapMeta


def world_to_radar(x: float, y: float, map_meta: MapMeta) -> tuple[float, float]:
    """Convert a single CS2 world coordinate pair to radar pixel coordinates.

    Args:
        x: World X coordinate.
        y: World Y coordinate.
        map_meta: Map metadata dict with pos_x, pos_y, scale.

    Returns:
        (pixel_x, pixel_y) tuple aligned with the radar PNG image.
    """
    pixel_x = (x - map_meta["pos_x"]) / map_meta["scale"]
    pixel_y = (map_meta["pos_y"] - y) / map_meta["scale"]
    return pixel_x, pixel_y


def world_to_radar_batch(
    xs: np.ndarray,
    ys: np.ndarray,
    map_meta: MapMeta,
) -> tuple[np.ndarray, np.ndarray]:
    """Vectorised version of world_to_radar for multiple players at once.

    Args:
        xs: Array of world X coordinates.
        ys: Array of world Y coordinates.
        map_meta: Map metadata dict with pos_x, pos_y, scale.

    Returns:
        (pixel_xs, pixel_ys) numpy arrays.
    """
    pixel_xs = (xs - map_meta["pos_x"]) / map_meta["scale"]
    pixel_ys = (map_meta["pos_y"] - ys) / map_meta["scale"]
    return pixel_xs, pixel_ys
