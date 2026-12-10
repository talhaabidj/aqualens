"""Field evidence endpoints."""

from __future__ import annotations

import json
from uuid import UUID

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    HTTPException,
    Request,
    Response,
    UploadFile,
    status,
)
from pydantic import ValidationError
from sqlmodel import Session, select

from app.core.database import get_session
from app.core.errors import public_errors
from app.core.owner import load_owned_session, require_owner
from app.core.guard import limit_assessments, require_operator, trusted_submitter
from app.core.tasks import InProcessJobRunner
from app.models.evidence import FieldEvidence, Odor, WaterColor
from app.schemas.evidence import EvidenceCreate, EvidenceRead
from app.services.evidence_handler import delete_photo, save_photo
from app.services.pipeline import rescore_with_new_evidence

router = APIRouter(prefix="/sessions/{session_id}/evidence", tags=["evidence"])


def _parse_payload(payload_json: str | None, fields: dict[str, str | None]) -> EvidenceCreate:
    """Accept either a JSON blob or discrete form fields."""
    if payload_json:
        try:
            data = json.loads(payload_json)
        except json.JSONDecodeError as exc:
            raise HTTPException(status_code=422, detail=f"Invalid JSON: {exc}") from exc
    else:
        data = {k: v for k, v in fields.items() if v is not None and v != ""}
    try:
        return EvidenceCreate.model_validate(data)
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=public_errors(exc.errors())) from exc


@router.post(
    "",
    response_model=EvidenceRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(limit_assessments)],
)
async def submit_evidence(
    session_id: UUID,
    request: Request,
    background: BackgroundTasks,
    db: Session = Depends(get_session),
    owner_hash: str = Depends(require_owner),
    payload: str | None = Form(default=None),
    water_color: WaterColor | None = Form(default=None),
    odor: Odor | None = Form(default=None),
    algae_present: bool = Form(default=False),
    dead_fish_count: int = Form(default=0),
    rainfall_mm: float = Form(default=0.0),
    complaints_count: int = Form(default=0),
    notes: str | None = Form(default=None),
    latitude: float | None = Form(default=None),
    longitude: float | None = Form(default=None),
    reporter_name: str | None = Form(default=None),
    photo: UploadFile | None = File(default=None),
) -> FieldEvidence:
    load_owned_session(db, session_id, owner_hash)

    parsed = _parse_payload(
        payload,
        {
            "water_color": water_color.value if water_color else None,
            "odor": odor.value if odor else None,
            "algae_present": str(algae_present).lower(),
            "dead_fish_count": str(dead_fish_count),
            "rainfall_mm": str(rainfall_mm),
            "complaints_count": str(complaints_count),
            "notes": notes,
            "latitude": str(latitude) if latitude is not None else None,
            "longitude": str(longitude) if longitude is not None else None,
            "reporter_name": reporter_name,
        },
    )

    photo_url: str | None = None
    if photo is not None:
        try:
            photo_url = save_photo(str(session_id), photo)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    record = FieldEvidence(
        session_id=session_id,
        water_color=parsed.water_color,
        odor=parsed.odor,
        algae_present=parsed.algae_present,
        dead_fish_count=parsed.dead_fish_count,
        rainfall_mm=parsed.rainfall_mm,
        complaints_count=parsed.complaints_count,
        notes=parsed.notes,
        latitude=parsed.latitude,
        longitude=parsed.longitude,
        reporter_name=parsed.reporter_name,
        photo_url=photo_url,
        verified=trusted_submitter(request, db),
    )
    db.add(record)
    db.commit()
    db.refresh(record)

    # Anyone may report what they saw, but only a verified observation moves a public score:
    # otherwise a few anonymous posts could raise any lake to high risk.
    if record.verified:
        InProcessJobRunner(background).enqueue(rescore_with_new_evidence, session_id)

    return record


@router.get("", response_model=list[EvidenceRead])
def list_evidence(
    session_id: UUID,
    db: Session = Depends(get_session),
    owner_hash: str = Depends(require_owner),
) -> list[FieldEvidence]:
    load_owned_session(db, session_id, owner_hash)
    rows = list(
        db.exec(
            select(FieldEvidence)
            .where(FieldEvidence.session_id == session_id)
            .order_by(FieldEvidence.created_at.desc())
        )
    )
    return rows


def _evidence(db: Session, session_id: UUID, evidence_id: UUID) -> FieldEvidence:
    record = db.get(FieldEvidence, evidence_id)
    if record is None or record.session_id != session_id:
        raise HTTPException(status_code=404, detail="Observation not found")
    return record


@router.post(
    "/{evidence_id}/confirm",
    response_model=EvidenceRead,
    dependencies=[Depends(require_operator)],
)
def confirm_evidence(
    session_id: UUID,
    evidence_id: UUID,
    background: BackgroundTasks,
    db: Session = Depends(get_session),
    owner_hash: str = Depends(require_owner),
) -> FieldEvidence:
    """The operator vouches for an observation: from now on it counts, and the score is redone."""
    load_owned_session(db, session_id, owner_hash)
    record = _evidence(db, session_id, evidence_id)
    if not record.verified:
        record.verified = True
        db.add(record)
        db.commit()
        db.refresh(record)
        InProcessJobRunner(background).enqueue(rescore_with_new_evidence, session_id)
    return record


@router.delete(
    "/{evidence_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    dependencies=[Depends(require_operator)],
)
def delete_evidence(
    session_id: UUID,
    evidence_id: UUID,
    background: BackgroundTasks,
    db: Session = Depends(get_session),
    owner_hash: str = Depends(require_owner),
) -> Response:
    """The operator removes an observation (spam, a mistake); the score is redone if it counted."""
    load_owned_session(db, session_id, owner_hash)
    record = _evidence(db, session_id, evidence_id)
    counted, photo = record.verified, record.photo_url
    db.delete(record)
    db.commit()
    if photo:
        delete_photo(photo)
    if counted:
        InProcessJobRunner(background).enqueue(rescore_with_new_evidence, session_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
