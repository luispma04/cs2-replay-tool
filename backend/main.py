"""
main.py — FastAPI application entry point.

Run with:  uvicorn backend.main:app --reload
From the project root (cs2/ folder).
"""

from __future__ import annotations

import sys
import pathlib

# Ensure backend package is importable when running from project root
_BACKEND_DIR = pathlib.Path(__file__).resolve().parent
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .routes.demo import router as demo_router
from .routes.rounds import router as rounds_router
from .routes.players import router as players_router
from .routes.assets import router as assets_router
from .routes.stats import router as stats_router

app = FastAPI(
    title="CS2 Replay Tool API",
    version="2.0.0",
    description="Backend API for CS2 demo replay and analysis",
)

# Allow frontend dev server (Vite on :5173) and Electron
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(demo_router, prefix="/api/demo", tags=["demo"])
app.include_router(rounds_router, prefix="/api/rounds", tags=["rounds"])
app.include_router(players_router, prefix="/api/players", tags=["players"])
app.include_router(assets_router, prefix="/api/assets", tags=["assets"])
app.include_router(stats_router, prefix="/api/stats", tags=["stats"])


@app.get("/api/health")
def health_check():
    return {"status": "ok"}
