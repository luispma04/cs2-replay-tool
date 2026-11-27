"""
routes/assets.py — Static asset endpoints (radar images, weapon icons).
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from ..config import resolve_radar_image
from ..utils.weapon_icons import ensure_icon

router = APIRouter()


@router.get("/map/{map_name}/radar.png")
def get_radar_image(map_name: str):
    """Return the radar PNG for a given map."""
    try:
        path = resolve_radar_image(map_name)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return FileResponse(path, media_type="image/png")


@router.get("/weapon/{weapon_name}.png")
def get_weapon_icon(weapon_name: str):
    """Return the weapon icon PNG, downloading if needed."""
    path = ensure_icon(weapon_name)
    if path is None:
        raise HTTPException(status_code=404, detail=f"Icon not found: {weapon_name}")
    return FileResponse(path, media_type="image/png")
