"""Liveness probe, and the science's health in production."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Response
from sqlmodel import Session

from app.core.database import get_session
from app.services import science_health

router = APIRouter()


@router.get("/health", tags=["system"])
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/health/science", tags=["system"])
def science(response: Response, db: Session = Depends(get_session)) -> dict[str, Any]:
    """Confidence levels of the assessments of the last 7 days against the 7 before; ``degraded``
    when insufficient looks (too little clear water to score) jump. The daily production check
    fails on ``degraded``."""
    response.headers["Cache-Control"] = "no-store"
    return science_health.summary(db)
