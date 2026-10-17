"""Liveness probe, and the science's health in production."""

from __future__ import annotations

import threading
import time
from typing import Any

from fastapi import APIRouter, Depends, Response
from sqlmodel import Session

from app.core.database import get_session
from app.services import model_health, science_health

router = APIRouter()

CACHE_S = 60.0
_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}
_CACHE_LOCK = threading.Lock()


@router.get("/health", tags=["system"])
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/health/science", tags=["system"])
def science(response: Response, db: Session = Depends(get_session)) -> dict[str, Any]:
    """Confidence levels of the assessments of the last 7 days against the 7 before; ``degraded``
    when insufficient looks (too little clear water to score) jump. The daily production check
    fails on ``degraded``."""
    response.headers["Cache-Control"] = "no-store"
    # Public, so repeated calls within a minute reuse one answer instead of querying again.
    with _CACHE_LOCK:
        cached = _CACHE.get("science")
        if cached and cached[0] > time.monotonic():
            return cached[1]
        result = science_health.summary(db)
        _CACHE["science"] = (time.monotonic() + CACHE_S, result)
        return result


MODELS_CACHE_S = 3600.0


@router.get("/health/models", tags=["system"])
def models(response: Response) -> dict[str, Any]:
    """Whether the Gemini models AquaLens is configured with are still served (``retired`` when one
    is gone). Asked at most once an hour; the daily production check fails on ``retired``."""
    response.headers["Cache-Control"] = "no-store"
    with _CACHE_LOCK:
        cached = _CACHE.get("models")
        if cached and cached[0] > time.monotonic():
            return cached[1]
        result = model_health.check()
        _CACHE["models"] = (time.monotonic() + MODELS_CACHE_S, result)
        return result
