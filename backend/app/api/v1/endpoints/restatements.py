"""Public log of every assessment AquaLens has restated after a science change."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Response
from sqlmodel import Session, func, select

from app.core.database import get_session
from app.core.owner import require_owner
from app.models.restatement import Restatement
from app.models.session import MonitoringSession
from app.schemas.restatement import RestatementRead

router = APIRouter(prefix="/restatements", tags=["restatements"])


@router.get("", response_model=list[RestatementRead])
def list_restatements(
    response: Response,
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_session),
    owner_hash: str = Depends(require_owner),
) -> list[RestatementRead]:
    """Newest first. The caller sees what changed on their own assessments.

    ``X-Total-Count`` is the number of those restatements.
    """
    owned = (
        select(Restatement)
        .join(MonitoringSession, MonitoringSession.id == Restatement.session_id)
        .where(MonitoringSession.owner_key_hash == owner_hash)
    )
    response.headers["X-Total-Count"] = str(
        db.exec(select(func.count()).select_from(owned.subquery())).one()
    )
    rows = db.exec(owned.order_by(Restatement.created_at.desc()).offset(offset).limit(limit)).all()
    return [RestatementRead.model_validate(r) for r in rows]
