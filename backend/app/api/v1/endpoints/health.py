"""Liveness probe, and the science's health in production."""

from __future__ import annotations

import threading
import time
from typing import Any

from fastapi import APIRouter, Depends, Response
from sqlmodel import Session

from app.core.database import get_session
from app.services import ai_budget, model_health, science_health

router = APIRouter()

CACHE_S = 60.0
AI_BUDGET_CACHE_S = 15.0
_now = time.monotonic  # patched in tests
_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}
_CACHE_LOCK = threading.Lock()


@router.get("/health", tags=["system"])
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/health/ai-budget", tags=["system"])
def ai_budget_status(response: Response, db: Session = Depends(get_session)) -> dict[str, Any]:
    """Whether a new public assessment gets the AI explanation today (the daily Gemini budget for
    runs without the operator key or an API key). Counts only, nothing about who ran what."""
    response.headers["Cache-Control"] = "no-store"
    # Public: repeated calls within a few seconds reuse one count instead of reading the receipts.
    with _CACHE_LOCK:
        cached = _CACHE.get("ai-budget")
        if cached and cached[0] > _now():
            return cached[1]
        result = ai_budget.status(db)
        _CACHE["ai-budget"] = (_now() + AI_BUDGET_CACHE_S, result)
        return result


@router.get("/health/science", tags=["system"])
def science(response: Response, db: Session = Depends(get_session)) -> dict[str, Any]:
    """Confidence levels of the assessments of the last 7 days against the 7 before; ``degraded``
    when insufficient looks (too little clear water to score) jump. The daily production check
    fails on ``degraded``."""
    response.headers["Cache-Control"] = "no-store"
    # Public, so repeated calls within a minute reuse one answer instead of querying again.
    return cached_science(db)


def cached_science(db: Session) -> dict[str, Any]:
    """``science_health.summary`` reused for a minute (also shown on /verified)."""
    with _CACHE_LOCK:
        cached = _CACHE.get("science")
        if cached and cached[0] > _now():
            return cached[1]
        result = science_health.summary(db)
        _CACHE["science"] = (_now() + CACHE_S, result)
        return result


MODELS_CACHE_S = 3600.0
MODELS_RETRY_S = 300.0  # "unknown" or "not_checked": ask again sooner
_MODELS_LOCK = threading.Lock()


@router.get("/health/models", tags=["system"])
def models(response: Response) -> dict[str, Any]:
    """Whether the Gemini models AquaLens is configured with are still served (``retired`` when one
    is gone). Asked at most once an hour; the daily production check fails on ``retired``."""
    response.headers["Cache-Control"] = "no-store"
    # Its own lock: a slow Gemini answer never holds up /health/science. One caller checks while
    # others wait for that answer; an "unknown" answer is kept only briefly.
    return cached_models()


def cached_models() -> dict[str, Any]:
    """``model_health.check`` reused for an hour (also shown on /verified)."""
    with _MODELS_LOCK:
        cached = _CACHE.get("models")
        if cached and cached[0] > _now():
            return cached[1]
        result = model_health.check()
        ttl = MODELS_CACHE_S if result["status"] in ("ok", "retired") else MODELS_RETRY_S
        _CACHE["models"] = (_now() + ttl, result)
        return result
