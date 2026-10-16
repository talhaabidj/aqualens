"""API v1 router aggregating every endpoint module."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.v1.endpoints import (
    api_keys,
    drivers,
    evidence,
    exports,
    health,
    mcp,
    planner,
    report,
    restatements,
    sessions,
    surface_water,
    verified,
    watch,
    water_bodies,
)

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(health.router)
api_router.include_router(water_bodies.router)
api_router.include_router(sessions.router)
api_router.include_router(evidence.router)
api_router.include_router(report.router)
api_router.include_router(restatements.router)
api_router.include_router(surface_water.router)
api_router.include_router(drivers.router)
api_router.include_router(verified.router)
api_router.include_router(exports.router)
api_router.include_router(watch.router)
api_router.include_router(planner.router)
api_router.include_router(mcp.router)
api_router.include_router(api_keys.router)
