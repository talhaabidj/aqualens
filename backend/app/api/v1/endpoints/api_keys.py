"""Organisation API keys: issue, list, revoke. Operator only, and off without an operator key
(``require_configured_operator``): a key lifts the anonymous rate limits."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlmodel import Session, select

from app.core.database import get_session
from app.core.guard import require_configured_operator
from app.models.api_key import ApiKey
from app.schemas.api_key import ApiKeyCreate, ApiKeyIssued, ApiKeyRead
from app.services import api_keys

router = APIRouter(
    prefix="/api-keys", tags=["api-keys"], dependencies=[Depends(require_configured_operator)]
)


@router.post("", response_model=ApiKeyIssued, status_code=status.HTTP_201_CREATED)
def issue_key(body: ApiKeyCreate, db: Session = Depends(get_session)) -> ApiKeyIssued:
    """Issue a key for an organisation. The key is in this response only; store it now."""
    row, key = api_keys.issue(db, body.organisation, body.assessments_per_hour)
    return ApiKeyIssued(**ApiKeyRead.model_validate(row).model_dump(), key=key)


@router.get("", response_model=list[ApiKeyRead])
def list_keys(db: Session = Depends(get_session)) -> list[ApiKeyRead]:
    rows = db.exec(select(ApiKey).order_by(ApiKey.created_at.desc())).all()
    return [ApiKeyRead.model_validate(r) for r in rows]


@router.delete("/{key_id}", response_model=ApiKeyRead)
def revoke_key(key_id: UUID, db: Session = Depends(get_session)) -> ApiKeyRead:
    row = api_keys.revoke(db, key_id)
    if row is None:
        raise HTTPException(status_code=404, detail="API key not found")
    return ApiKeyRead.model_validate(row)
