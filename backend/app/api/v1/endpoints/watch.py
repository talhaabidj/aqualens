"""Watch a water body for risk-level changes with a browser push alert (app.services.watchlist)."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field, field_validator
from sqlmodel import Session

from app.core.database import get_session
from app.models.water_body import WaterBody
from app.services import watchlist, webpush

router = APIRouter(tags=["watchlist"])


class PushKeys(BaseModel):
    p256dh: str = Field(min_length=20, max_length=200)
    auth: str = Field(min_length=8, max_length=100)


class PushSubscriptionIn(BaseModel):
    """The browser's PushSubscription.toJSON()."""

    endpoint: str = Field(max_length=1000)
    keys: PushKeys

    @field_validator("endpoint")
    @classmethod
    def https_only(cls, value: str) -> str:
        if not value.startswith("https://"):
            raise ValueError("push endpoints are https URLs")
        return value


class UnwatchIn(BaseModel):
    endpoint: str = Field(max_length=1000)


class WatchConfig(BaseModel):
    enabled: bool
    public_key: str | None


@router.get("/watch/config", response_model=WatchConfig)
def watch_config() -> WatchConfig:
    """Whether alerts are available, and the key browsers subscribe with."""
    key = webpush.server_key()
    return WatchConfig(
        enabled=key is not None, public_key=webpush.public_key_b64(key) if key else None
    )


def _water_body(db: Session, water_body_id: UUID) -> WaterBody:
    wb = db.get(WaterBody, water_body_id)
    if wb is None:
        raise HTTPException(status_code=404, detail="Water body not found")
    return wb


@router.post("/water-bodies/{water_body_id}/watch", status_code=status.HTTP_201_CREATED)
def watch(
    water_body_id: UUID, body: PushSubscriptionIn, db: Session = Depends(get_session)
) -> dict:
    if webpush.server_key() is None:
        raise HTTPException(status_code=503, detail="Alerts are not configured on this server")
    _water_body(db, water_body_id)
    watchlist.subscribe(
        db, water_body_id, webpush.Subscription(body.endpoint, body.keys.p256dh, body.keys.auth)
    )
    return {"watching": True}


@router.post("/water-bodies/{water_body_id}/unwatch", status_code=status.HTTP_204_NO_CONTENT)
def unwatch(water_body_id: UUID, body: UnwatchIn, db: Session = Depends(get_session)) -> Response:
    _water_body(db, water_body_id)
    watchlist.unsubscribe(db, water_body_id, body.endpoint)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
