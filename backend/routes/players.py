"""
routes/players.py — Player data, statistics, and player-view endpoints.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from ..parser import extract_player_rounds, extract_player_stats, extract_round
from ..models import AggregatedPlayerDataModel, PlayerStatsModel, RoundDataModel
from ..serializers import serialize_player_rounds, serialize_player_stats, serialize_round
from .. import state

router = APIRouter()


@router.get("/{player_name}/rounds", response_model=AggregatedPlayerDataModel)
def get_player_rounds(
    player_name: str,
    side: str = Query("ct", pattern="^(ct|t)$"),
    decimation: int = Query(2, ge=1, le=16),
    demo_index: int = Query(0, ge=0),
):
    """Return aggregated position data for a player on one side."""
    demo = state.get_demo(demo_index)
    if demo is None:
        raise HTTPException(status_code=404, detail="No demo loaded")

    data = extract_player_rounds(demo, player_name, side, decimation=decimation)
    return serialize_player_rounds(data)


@router.get("/{player_name}/stats", response_model=PlayerStatsModel)
def get_player_stats(player_name: str, demo_index: int = Query(0, ge=0)):
    """Return statistics (untraded deaths, heatmaps, first contacts) for a player."""
    demo = state.get_demo(demo_index)
    if demo is None:
        raise HTTPException(status_code=404, detail="No demo loaded")

    stats = extract_player_stats(demo, player_name)
    return serialize_player_stats(stats)


# ─── Player View endpoint ────────────────────────────────────────────────────

class PlayerViewRoundData(BaseModel):
    demo_index: int
    round_num: int
    round_data: RoundDataModel


class PlayerViewResponse(BaseModel):
    player_name: str
    map_name: str
    rounds: list[PlayerViewRoundData]


@router.get("/{player_name}/view", response_model=PlayerViewResponse)
def get_player_view(
    player_name: str,
    decimation: int = Query(4, ge=1, le=16),
):
    """Return full RoundData for every round the player participated in,
    across ALL loaded demos.  Used by the Player View overlay mode.

    Higher default decimation (4) since many rounds are rendered at once.
    """
    import polars as pl

    all_demos = state.get_all_demos()
    if not all_demos:
        raise HTTPException(status_code=404, detail="No demos loaded")

    map_name = state.get_map_name()
    result_rounds: list[PlayerViewRoundData] = []

    for demo_idx, (demo, _path) in enumerate(all_demos):
        # Find rounds where this player has any ticks
        player_ticks = demo._ticks_df.filter(pl.col("name") == player_name)
        if len(player_ticks) == 0:
            continue

        player_rounds = player_ticks["round_num"].unique().sort().to_list()

        for rn in player_rounds:
            try:
                rd = extract_round(demo, rn, decimation=decimation)
                result_rounds.append(PlayerViewRoundData(
                    demo_index=demo_idx,
                    round_num=rn,
                    round_data=serialize_round(rd),
                ))
            except (ValueError, Exception):
                continue  # skip broken rounds

    if not result_rounds:
        raise HTTPException(
            status_code=404,
            detail=f"Player '{player_name}' not found in any loaded demo",
        )

    return PlayerViewResponse(
        player_name=player_name,
        map_name=map_name or "",
        rounds=result_rounds,
    )
