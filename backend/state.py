"""
state.py — In-memory session state for loaded demos.

Stores multiple parsed DemoInfo objects (same map only) so routes
can access them without re-parsing.
In a single-user desktop app, one global session is fine.
"""

from __future__ import annotations

from typing import Optional
from .parser import DemoInfo


# ─── Multi-demo state ────────────────────────────────────────────────────────
# Each entry is (DemoInfo, file_path).  All must share the same map.

_demos: list[tuple[DemoInfo, str]] = []


def get_demo(index: int = 0) -> Optional[DemoInfo]:
    """Return a single demo by index (default = first loaded)."""
    if 0 <= index < len(_demos):
        return _demos[index][0]
    return None


def get_demo_path(index: int = 0) -> Optional[str]:
    if 0 <= index < len(_demos):
        return _demos[index][1]
    return None


def get_all_demos() -> list[tuple[DemoInfo, str]]:
    """Return all loaded (DemoInfo, path) pairs."""
    return list(_demos)


def demo_count() -> int:
    return len(_demos)


def get_map_name() -> Optional[str]:
    """Return the shared map name, or None if no demos loaded."""
    return _demos[0][0].map_name if _demos else None


def add_demo(demo: DemoInfo, path: str) -> int:
    """Add a demo.  Returns its index.

    Raises ValueError if the demo's map doesn't match already-loaded demos.
    """
    if _demos:
        existing_map = _demos[0][0].map_name
        if demo.map_name != existing_map:
            raise ValueError(
                f"Map mismatch: loaded demos are on '{existing_map}', "
                f"but new demo is on '{demo.map_name}'"
            )
    _demos.append((demo, path))
    return len(_demos) - 1


def remove_demo(index: int) -> None:
    """Remove a demo by index."""
    if 0 <= index < len(_demos):
        _demos.pop(index)


# ── Legacy single-demo helpers (keep backwards compat for round view) ────

def set_demo(demo: DemoInfo, path: str) -> None:
    """Replace all demos with a single one (legacy compat)."""
    _demos.clear()
    _demos.append((demo, path))


def clear_demo() -> None:
    _demos.clear()
