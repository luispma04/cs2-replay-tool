"""
routes/rounds.py — Round data endpoints.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from ..parser import extract_round
from ..models import RoundDataModel
from ..serializers import serialize_round
from .. import state

router = APIRouter()


@router.get("/{round_num}", response_model=RoundDataModel)
def get_round(
    round_num: int,
    decimation: int = Query(2, ge=1, le=16),
    demo_index: int = Query(0, ge=0),
):
    """Return full round data (frames, kills, grenades, etc.).

    demo_index selects which loaded demo to pull the round from (default 0).
    """
    demo = state.get_demo(demo_index)
    if demo is None:
        raise HTTPException(status_code=404, detail="No demo loaded at that index")

    try:
        rd = extract_round(demo, round_num, decimation=decimation)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    return serialize_round(rd)
