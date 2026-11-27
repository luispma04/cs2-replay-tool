"""
cache.py — Transparent Parquet cache for parsed CS2 demos.

Parsing a .dem file with awpy takes 20–60 s. This module wraps load_demo()
so the DataFrames are stored as Parquet after the first parse and reloaded
in < 1 s on every subsequent call — no re-parsing needed.

Cache location: <project_root>/demo_cache/<stem>_<12-char-key>/
Cache key: SHA-256 of (file_size + mtime_ns) — fast and invalidates on modification.

Public API:
    load_demo_cached(path)  — drop-in replacement for load_demo()
    is_cached(path)         — check without loading
    clear_cache(path)       — delete one demo's cache
    cache_info()            — list all cached demos with sizes
    DEMO_CACHE_DIR          — Path to the cache root (override via CS2_DEMO_CACHE env var)
"""

from __future__ import annotations

import hashlib
import json
import os
import pathlib

import polars as pl

from .config import get_map_meta
from .parser import DemoInfo, RoundInfo, load_demo

# ── Cache root ─────────────────────────────────────────────────────────────────
_PROJECT_ROOT = pathlib.Path(__file__).parent.parent
DEMO_CACHE_DIR = pathlib.Path(
    os.environ.get("CS2_DEMO_CACHE", str(_PROJECT_ROOT / "demo_cache"))
)

# ── DataFrame names → DemoInfo field names ─────────────────────────────────────
_DF_FIELDS: dict[str, str] = {
    "ticks":        "_ticks_df",
    "kills":        "_kills_df",
    "rounds":       "_rounds_df",
    "grenades":     "_grenades_df",
    "smokes":       "_smokes_df",
    "infernos":     "_infernos_df",
    "blinds":       "_blinds_df",
    "purchases":    "_purchases_df",
    "bomb_dropped": "_bomb_dropped_df",
    "bomb_pickup":  "_bomb_pickup_df",
    "bomb_planted": "_bomb_planted_df",
    "bomb_defused": "_bomb_defused_df",
    "damage":       "_damage_df",
}


# ── Cache key helpers ──────────────────────────────────────────────────────────

def _cache_key(demo_path: str) -> str:
    """12-char key based on file size + mtime_ns (no full content hash needed)."""
    stat = os.stat(demo_path)
    raw = f"{stat.st_size}_{stat.st_mtime_ns}"
    return hashlib.sha256(raw.encode()).hexdigest()[:12]


def _cache_dir(demo_path: str) -> pathlib.Path:
    stem = pathlib.Path(demo_path).stem
    key = _cache_key(demo_path)
    return DEMO_CACHE_DIR / f"{stem}_{key}"


# ── Public API ─────────────────────────────────────────────────────────────────

def is_cached(demo_path: str) -> bool:
    """Return True if a valid Parquet cache exists for this demo."""
    return (_cache_dir(demo_path) / "meta.json").exists()


def load_demo_cached(demo_path: str) -> DemoInfo:
    """Load a demo, using Parquet cache if available.

    Drop-in replacement for load_demo(): same signature, same return type.
    First call parses the .dem and writes the cache (~30–60 s).
    Subsequent calls load from Parquet (< 1 s).
    """
    if is_cached(demo_path):
        return _load_from_cache(demo_path)
    return _parse_and_cache(demo_path)


def clear_cache(demo_path: str) -> None:
    """Delete the cached Parquet files for a specific demo."""
    import shutil
    d = _cache_dir(demo_path)
    if d.exists():
        shutil.rmtree(d)


def cache_info() -> list[dict]:
    """Return metadata for all demos currently in the cache (for a management UI)."""
    if not DEMO_CACHE_DIR.exists():
        return []
    result = []
    for d in sorted(DEMO_CACHE_DIR.iterdir()):
        meta_file = d / "meta.json"
        if not meta_file.exists():
            continue
        meta = json.loads(meta_file.read_text())
        size_bytes = sum(
            (d / f"{name}.parquet").stat().st_size
            for name in _DF_FIELDS
            if (d / f"{name}.parquet").exists()
        )
        result.append({
            "cache_dir": d.name,
            "map_name":  meta["map_name"],
            "rounds":    len(meta["rounds"]),
            "size_mb":   round(size_bytes / 1_048_576, 1),
        })
    return result


# ── Internal helpers ───────────────────────────────────────────────────────────

def _parse_and_cache(demo_path: str) -> DemoInfo:
    """Parse the .dem file, write Parquet cache, return DemoInfo."""
    demo_info = load_demo(demo_path)
    cache_dir = _cache_dir(demo_path)
    cache_dir.mkdir(parents=True, exist_ok=True)

    for df_name, field_name in _DF_FIELDS.items():
        df: pl.DataFrame = getattr(demo_info, field_name)
        out = cache_dir / f"{df_name}.parquet"
        if df is not None and not df.is_empty():
            df.write_parquet(str(out))
        else:
            pl.DataFrame().write_parquet(str(out))

    meta = {
        "map_name": demo_info.map_name,
        "rounds": [
            {
                "round_num": r.round_num,
                "winner":    r.winner,
                "reason":    r.reason,
                "bomb_site": r.bomb_site,
            }
            for r in demo_info.rounds
        ],
    }
    (cache_dir / "meta.json").write_text(json.dumps(meta, indent=2))

    return demo_info


def _load_from_cache(demo_path: str) -> DemoInfo:
    """Reconstruct a DemoInfo entirely from cached Parquet + meta.json."""
    cache_dir = _cache_dir(demo_path)
    meta = json.loads((cache_dir / "meta.json").read_text())

    map_name: str = meta["map_name"]
    map_meta = get_map_meta(map_name)
    rounds = [
        RoundInfo(
            round_num=r["round_num"],
            winner=r["winner"],
            reason=r["reason"],
            bomb_site=r["bomb_site"],
        )
        for r in meta["rounds"]
    ]

    dfs: dict[str, pl.DataFrame] = {}
    for df_name in _DF_FIELDS:
        p = cache_dir / f"{df_name}.parquet"
        dfs[df_name] = pl.read_parquet(str(p)) if p.exists() else pl.DataFrame()

    return DemoInfo(
        map_name=map_name,
        map_meta=map_meta,
        rounds=rounds,
        _ticks_df=dfs["ticks"],
        _kills_df=dfs["kills"],
        _rounds_df=dfs["rounds"],
        _grenades_df=dfs["grenades"],
        _smokes_df=dfs["smokes"],
        _infernos_df=dfs["infernos"],
        _blinds_df=dfs["blinds"],
        _purchases_df=dfs["purchases"],
        _bomb_dropped_df=dfs["bomb_dropped"],
        _bomb_pickup_df=dfs["bomb_pickup"],
        _bomb_planted_df=dfs["bomb_planted"],
        _bomb_defused_df=dfs["bomb_defused"],
        _damage_df=dfs["damage"],
    )
