"""
batch.py — Parse multiple CS2 demos and aggregate player statistics.

Usage:
    from backend.batch import parse_demos, aggregate_player_stats

    results = parse_demos(["a.dem", "b.dem", "c.dem"])
    leaderboard = aggregate_player_stats(results)

Each demo is loaded via the Parquet cache (backend/cache.py), so only the
first parse of each .dem is slow; all subsequent calls are < 1 s.

parse_demos() processes demos sequentially with an optional progress callback
so the caller (e.g. FastAPI) can stream progress to the UI.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from .cache import load_demo_cached, is_cached
from .round_swing import calculate_all_rounds_swing
from .statistics import PlayerScoreboardStats, calculate_scoreboard


# ── Result types ───────────────────────────────────────────────────────────────

@dataclass
class MatchResult:
    """Statistics for one fully parsed demo."""
    demo_path: str
    map_name: str
    players: list[PlayerScoreboardStats]
    error: str | None = None   # set if parsing/scoring failed


@dataclass
class AggregatedPlayerProfile:
    """Lifetime statistics for a player across multiple matches."""
    player_name: str
    matches: int = 0
    total_rounds: int = 0
    total_kills: int = 0
    total_deaths: int = 0
    total_assists: int = 0
    # Weighted averages (weight = rounds_played per match)
    avg_rating:   float = 0.0
    avg_kpr:      float = 0.0   # kills / round
    avg_adr:      float = 0.0
    avg_kast:     float = 0.0
    avg_survival: float = 0.0   # 1 - deaths/rounds
    # Extremes
    best_rating:  float = 0.0
    worst_rating: float = 9999.0
    # Per-match history (for sparklines / detailed views)
    match_ratings: list[float] = field(default_factory=list)


# ── Public API ─────────────────────────────────────────────────────────────────

def parse_demos(
    demo_paths: list[str],
    progress_cb: Callable[[int, int, str], None] | None = None,
) -> list[MatchResult]:
    """Parse (or load from cache) a list of demos and compute scoreboard stats.

    Args:
        demo_paths:  Paths to .dem files.
        progress_cb: Optional callback(current_index, total, demo_path).
                     Called before each demo and once more when all are done.

    Returns:
        List of MatchResult in the same order as demo_paths.
        Demos that fail are included with error set and players=[].
    """
    results: list[MatchResult] = []
    total = len(demo_paths)

    for i, path in enumerate(demo_paths):
        if progress_cb:
            progress_cb(i, total, path)
        try:
            demo_info  = load_demo_cached(path)
            swing_data = calculate_all_rounds_swing(demo_info)
            players    = calculate_scoreboard(demo_info, swing_data)
            results.append(MatchResult(
                demo_path=path,
                map_name=demo_info.map_name,
                players=players,
            ))
        except Exception as exc:
            results.append(MatchResult(
                demo_path=path,
                map_name="unknown",
                players=[],
                error=f"{type(exc).__name__}: {exc}",
            ))

    if progress_cb:
        progress_cb(total, total, "done")

    return results


def aggregate_player_stats(
    results: list[MatchResult],
    min_rounds: int = 0,
) -> dict[str, AggregatedPlayerProfile]:
    """Aggregate per-match scoreboard stats into per-player lifetime profiles.

    Args:
        results:    Output from parse_demos().
        min_rounds: Minimum total rounds played to be included in the output.

    Returns:
        Dict player_name → AggregatedPlayerProfile, sorted by avg_rating desc.
    """
    profiles: dict[str, AggregatedPlayerProfile] = {}

    for match in results:
        if match.error:
            continue
        for p in match.players:
            if p.rounds_played == 0:
                continue

            if p.player_name not in profiles:
                profiles[p.player_name] = AggregatedPlayerProfile(player_name=p.player_name)

            pr = profiles[p.player_name]
            w  = p.rounds_played
            prev_total = pr.total_rounds

            def _wavg(old: float, new: float) -> float:
                return (old * prev_total + new * w) / (prev_total + w)

            pr.avg_rating   = _wavg(pr.avg_rating,   p.rating)
            pr.avg_kpr      = _wavg(pr.avg_kpr,      p.kills / p.rounds_played)
            pr.avg_adr      = _wavg(pr.avg_adr,      p.adr)
            pr.avg_kast     = _wavg(pr.avg_kast,     p.kast)
            pr.avg_survival = _wavg(pr.avg_survival, 1.0 - p.deaths / p.rounds_played)

            pr.matches       += 1
            pr.total_kills   += p.kills
            pr.total_deaths  += p.deaths
            pr.total_assists += p.assists
            pr.total_rounds  += w
            pr.best_rating    = max(pr.best_rating,  p.rating)
            pr.worst_rating   = min(pr.worst_rating, p.rating)
            pr.match_ratings.append(p.rating)

    filtered = {
        name: pr for name, pr in profiles.items()
        if pr.total_rounds >= min_rounds
    }
    return dict(sorted(filtered.items(), key=lambda x: -x[1].avg_rating))


def demo_cache_status(demo_paths: list[str]) -> list[dict]:
    """Return cache status for a list of demo paths (for a pre-import UI).

    Returns list of {path, cached: bool} so the frontend can show which
    demos will need to be parsed vs loaded instantly.
    """
    return [{"path": p, "cached": is_cached(p)} for p in demo_paths]
