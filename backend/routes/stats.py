"""
routes/stats.py — Statistics endpoints.

GET /api/stats/scoreboard        — Full match scoreboard for all players
GET /api/stats/swing             — Round Swing data for all rounds
GET /api/stats/swing/{round_num} — Round Swing data for a specific round
"""

from __future__ import annotations

from functools import lru_cache
from typing import Any

from fastapi import APIRouter, HTTPException, Query

from ..models import ScoreboardModel, PlayerScoreboardStatsModel, RoundSwingDataModel, NonKillSwingEventModel, PlayerRoundRecordModel
from ..statistics import calculate_scoreboard, PlayerScoreboardStats, PlayerRoundRecord
from ..round_swing import calculate_all_rounds_swing, RoundSwingData, KillSwingEvent, NonKillSwingEvent
from .. import state

router = APIRouter()


# ─── Serialization helpers ────────────────────────────────────────────────────

def _serialize_record(rec: PlayerRoundRecord) -> PlayerRoundRecordModel:
    return PlayerRoundRecordModel(
        round_num=rec.round_num,
        side=rec.side,
        kills=rec.kills,
        headshots=rec.headshots,
        assists=rec.assists,
        deaths=rec.deaths,
        damage=rec.damage,
        survived=rec.survived,
        traded=rec.traded,
        kast=rec.kast,
        eco_kill_points=round(rec.eco_kill_points, 4),
        multi_kill=rec.multi_kill,
    )


def _serialize_player(ps: PlayerScoreboardStats) -> PlayerScoreboardStatsModel:
    return PlayerScoreboardStatsModel(
        player_name=ps.player_name,
        team_side=ps.team_side,
        rounds_played=ps.rounds_played,
        kills=ps.kills,
        headshots=ps.headshots,
        assists=ps.assists,
        deaths=ps.deaths,
        adr=ps.adr,
        kast=round(ps.kast, 4),
        hs_pct=round(ps.hs_pct, 3),
        kd=ps.kd,
        eco_kill_points_per_round=round(ps.eco_kill_points_per_round, 4),
        doubles=ps.doubles,
        triples=ps.triples,
        quads=ps.quads,
        aces=ps.aces,
        multi_kill_rating=round(ps.multi_kill_rating, 4),
        round_swing=round(ps.round_swing, 3),
        rating=ps.rating,
        kast_rounds=ps.kast_rounds,
        per_round=[_serialize_record(r) for r in ps.per_round],
    )


def _serialize_swing_event(ev: KillSwingEvent) -> dict:
    return dict(
        tick=ev.tick,
        kill_index=ev.kill_index,
        attacker=ev.attacker,
        attacker_side=ev.attacker_side,
        victim=ev.victim,
        victim_side=ev.victim_side,
        weapon=ev.weapon,
        t_alive_before=ev.t_alive_before,
        ct_alive_before=ev.ct_alive_before,
        t_alive_after=ev.t_alive_after,
        ct_alive_after=ev.ct_alive_after,
        prob_t_before=ev.prob_t_before,
        prob_t_after=ev.prob_t_after,
        raw_swing_t=ev.raw_swing_t,
        credits=ev.credits,
        credit_breakdown=ev.credit_breakdown,
    )


def _serialize_non_kill_event(ev: NonKillSwingEvent) -> NonKillSwingEventModel:
    return NonKillSwingEventModel(
        event_type=ev.event_type,
        tick=ev.tick,
        player=ev.player,
        site=ev.site,
        prob_t_before=ev.prob_t_before,
        prob_t_after=ev.prob_t_after,
        raw_swing_t=ev.raw_swing_t,
        credits=ev.credits,
    )


def _serialize_swing_data(rsd: RoundSwingData) -> RoundSwingDataModel:
    return RoundSwingDataModel(
        round_num=rsd.round_num,
        initial_prob_t=rsd.initial_prob_t,
        events=[_serialize_swing_event(ev) for ev in rsd.events],  # type: ignore[arg-type]
        non_kill_events=[_serialize_non_kill_event(ev) for ev in rsd.non_kill_events],
        player_swings=rsd.player_swings,
        winner=rsd.winner,
        final_prob_t=rsd.final_prob_t,
        round_reason=rsd.round_reason,
    )


# ─── Caching layer ────────────────────────────────────────────────────────────
# Swing and scoreboard calculations are expensive; cache per demo state.
# Cache is invalidated when a new demo is loaded (state.demo_count changes).

_cache_key: tuple = ()
_cached_swing: list[RoundSwingData] | None = None
_cached_scoreboard: list[PlayerScoreboardStats] | None = None


def _get_or_compute(demo_index: int) -> tuple[list[PlayerScoreboardStats], list[RoundSwingData]]:
    global _cache_key, _cached_swing, _cached_scoreboard

    demo = state.get_demo(demo_index)
    if demo is None:
        raise HTTPException(status_code=404, detail="No demo loaded at that index")

    # Use (demo_count, demo_index, id(demo)) as cache key
    key = (state.demo_count(), demo_index, id(demo))
    if key != _cache_key or _cached_swing is None or _cached_scoreboard is None:
        swing = calculate_all_rounds_swing(demo)
        scoreboard = calculate_scoreboard(demo, swing)
        _cache_key = key
        _cached_swing = swing
        _cached_scoreboard = scoreboard

    return _cached_scoreboard, _cached_swing


# ─── Endpoints ────────────────────────────────────────────────────────────────

@router.get("/scoreboard", response_model=ScoreboardModel)
def get_scoreboard(demo_index: int = Query(0, ge=0)):
    """Return full match scoreboard for all players.

    Includes K/A/D/ADR/KAST/HS%/Round Swing/Rating for each player,
    sorted by rating descending.
    """
    scoreboard, _ = _get_or_compute(demo_index)
    return ScoreboardModel(players=[_serialize_player(p) for p in scoreboard])


@router.get("/swing", response_model=list[RoundSwingDataModel])
def get_all_swing(demo_index: int = Query(0, ge=0)):
    """Return Round Swing data for every round in the demo.

    Each entry shows the win-probability timeline within the round,
    per-kill swing events, and per-player swing credits.
    """
    _, swing = _get_or_compute(demo_index)
    return [_serialize_swing_data(rsd) for rsd in swing]


@router.get("/swing/{round_num}", response_model=RoundSwingDataModel)
def get_round_swing(round_num: int, demo_index: int = Query(0, ge=0)):
    """Return Round Swing data for a specific round."""
    _, swing = _get_or_compute(demo_index)
    for rsd in swing:
        if rsd.round_num == round_num:
            return _serialize_swing_data(rsd)
    raise HTTPException(status_code=404, detail=f"Round {round_num} not found in swing data")
