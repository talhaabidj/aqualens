"""Sampling-priority planner (app.services.planner): where to sample first."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlmodel import Session

from app.core.database import get_session
from app.core.owner import require_owner
from app.services import planner

router = APIRouter(prefix="/planner", tags=["planner"])


class PlanRequest(BaseModel):
    """Optional weights per water body, e.g. 3 for a drinking-water source; default 1."""

    # Non-negative: a negative weight would turn the ranking upside down for that water body.
    weights: dict[UUID, Annotated[float, Field(ge=0, le=100)]] = Field(default_factory=dict)
    limit: int = Field(default=10, ge=1, le=100)


@router.get("")
def plan_get(
    limit: int = Query(10, ge=1, le=100),
    db: Session = Depends(get_session),
    owner_hash: str = Depends(require_owner),
) -> dict:
    """Water bodies ranked by how likely a lab sample is to change their risk band."""
    return planner.plan(db, limit=limit, owner_hash=owner_hash)


@router.post("")
def plan_post(
    body: PlanRequest,
    db: Session = Depends(get_session),
    owner_hash: str = Depends(require_owner),
) -> dict:
    """The same ranking with per-water-body weights."""
    return planner.plan(db, weights=body.weights, limit=body.limit, owner_hash=owner_hash)
