"""Public evidence that the running science is correct: Earth Truth, restatements, footprint,
sources."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Response
from sqlalchemy import func
from sqlmodel import Session, select

from app.core.database import get_session
from app.green.digest import footprint_digest
from app.models.restatement import Restatement
from app.schemas.restatement import RestatementRead
from app.schemas.verified import VerifiedRead
from app.services import verification

router = APIRouter(prefix="/verified", tags=["verification"])


@router.get("", response_model=VerifiedRead)
def verified(response: Response, db: Session = Depends(get_session)) -> VerifiedRead:
    """Earth Truth result of *this* build on real reference scenes, the restatement log and
    the measured footprint of the assessments this service has run."""
    total = db.exec(select(func.count()).select_from(Restatement)).one()
    latest = db.exec(select(Restatement).order_by(Restatement.created_at.desc()).limit(5)).all()
    # Deterministic per build; a short shared cache keeps the restatement count fresh.
    response.headers["Cache-Control"] = "public, max-age=300"
    return VerifiedRead.model_validate(
        {
            "build": verification.build_info(),
            "earth_truth": verification.earth_truth_snapshot(),
            "restatements": {
                "total": total,
                "latest": [RestatementRead.model_validate(r) for r in latest],
            },
            "footprint": footprint_digest(db),
            "lab_truth": verification.lab_truth_snapshot(),
            "sources": list(verification.DATA_SOURCES),
        }
    )
