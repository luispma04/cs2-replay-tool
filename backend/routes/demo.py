"""
routes/demo.py — Demo loading endpoints (multi-demo support).
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ..parser import DemoInfo
from ..cache import load_demo_cached, is_cached, clear_cache, cache_info
from ..batch import parse_demos, aggregate_player_stats, demo_cache_status, AggregatedPlayerProfile
from ..models import DemoInfoModel
from ..serializers import serialize_demo_info
from .. import state

router = APIRouter()


class LoadDemoRequest(BaseModel):
    path: str


class LoadDemoResponse(BaseModel):
    demo: DemoInfoModel
    demo_index: int
    from_cache: bool


class AllDemosResponse(BaseModel):
    demos: list[DemoInfoModel]
    map_name: str | None


# ── Batch request/response models ─────────────────────────────────────────────

class BatchImportRequest(BaseModel):
    paths: list[str]
    min_rounds: int = 0          # filter players with fewer total rounds


class BatchMatchResult(BaseModel):
    demo_path: str
    map_name: str
    player_count: int
    error: str | None


class BatchImportResponse(BaseModel):
    results: list[BatchMatchResult]
    leaderboard: list[dict]      # AggregatedPlayerProfile as dicts


class CacheStatusRequest(BaseModel):
    paths: list[str]


# ── Helpers ───────────────────────────────────────────────────────────────────

def _demo_to_model(demo_info: DemoInfo) -> DemoInfoModel:
    players: list[str] = (
        demo_info._ticks_df["name"]
        .unique()
        .sort()
        .to_list()
    )
    return serialize_demo_info(demo_info, players)


# ── Single demo endpoints ─────────────────────────────────────────────────────

@router.post("/load", response_model=LoadDemoResponse)
def load_demo_endpoint(req: LoadDemoRequest):
    """Parse a .dem file and add it to the session (uses Parquet cache).

    If demos are already loaded, the new demo must be from the same map.
    Returns from_cache=True when the result came from the Parquet cache.
    """
    cached_before = is_cached(req.path)
    try:
        demo_info = load_demo_cached(req.path)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except KeyError as e:
        raise HTTPException(status_code=400, detail=f"Unsupported map: {e}")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    try:
        idx = state.add_demo(demo_info, req.path)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    return LoadDemoResponse(
        demo=_demo_to_model(demo_info),
        demo_index=idx,
        from_cache=cached_before,
    )


@router.get("/info", response_model=AllDemosResponse)
def get_all_demos_info():
    """Return info about all currently loaded demos."""
    demos_data = state.get_all_demos()
    if not demos_data:
        raise HTTPException(status_code=404, detail="No demos loaded")

    models = [_demo_to_model(d) for d, _ in demos_data]
    return AllDemosResponse(
        demos=models,
        map_name=state.get_map_name(),
    )


@router.delete("/clear")
def clear_demos():
    """Remove all loaded demos."""
    state.clear_demo()
    return {"status": "ok"}


@router.delete("/{demo_index}")
def remove_demo(demo_index: int):
    """Remove a specific demo by index."""
    if demo_index < 0 or demo_index >= state.demo_count():
        raise HTTPException(status_code=404, detail="Demo index out of range")
    state.remove_demo(demo_index)
    return {"status": "ok"}


# ── Batch import endpoints ────────────────────────────────────────────────────

@router.post("/batch/import", response_model=BatchImportResponse)
def batch_import(req: BatchImportRequest):
    """Parse multiple demos and return per-player lifetime leaderboard.

    Demos already in the Parquet cache load in < 1 s each.
    New demos are parsed and automatically cached for future calls.
    """
    match_results = parse_demos(req.paths)
    leaderboard = aggregate_player_stats(match_results, min_rounds=req.min_rounds)

    return BatchImportResponse(
        results=[
            BatchMatchResult(
                demo_path=r.demo_path,
                map_name=r.map_name,
                player_count=len(r.players),
                error=r.error,
            )
            for r in match_results
        ],
        leaderboard=[
            {
                "player_name":  pr.player_name,
                "matches":      pr.matches,
                "total_rounds": pr.total_rounds,
                "total_kills":  pr.total_kills,
                "total_deaths": pr.total_deaths,
                "total_assists":pr.total_assists,
                "avg_rating":   round(pr.avg_rating,   3),
                "avg_kpr":      round(pr.avg_kpr,      3),
                "avg_adr":      round(pr.avg_adr,      1),
                "avg_kast":     round(pr.avg_kast,     4),
                "avg_survival": round(pr.avg_survival, 4),
                "best_rating":  round(pr.best_rating,  3),
                "worst_rating": round(pr.worst_rating, 3),
                "match_ratings": pr.match_ratings,
            }
            for pr in leaderboard.values()
        ],
    )


@router.post("/batch/cache-status")
def batch_cache_status(req: CacheStatusRequest):
    """Check which demos are already cached (instant vs needs parsing)."""
    return demo_cache_status(req.paths)


# ── Cache management endpoints ────────────────────────────────────────────────

@router.get("/cache/info")
def get_cache_info():
    """List all demos in the Parquet cache with sizes."""
    return {"entries": cache_info()}


@router.delete("/cache/demo")
def delete_demo_cache(req: LoadDemoRequest):
    """Delete the Parquet cache for a specific demo path."""
    try:
        clear_cache(req.path)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    return {"status": "ok"}
