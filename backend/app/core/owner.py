"""Browser owner key for session and water-body access.

The UI keeps a random key in local storage and sends it as
``X-Owner-Key``. The database stores only the SHA-256 hash. A request
without that header, or with a different key, cannot read or change
another browser's reports, photos, or places.
"""

from __future__ import annotations

import hashlib
import hmac
from uuid import UUID

from fastapi import Header, HTTPException
from sqlmodel import Session

from app.models.session import MonitoringSession
from app.models.water_body import WaterBody

OWNER_HEADER = "X-Owner-Key"
_MIN_KEY_LENGTH = 16
_MAX_KEY_LENGTH = 200


def owner_key_hash(raw_key: str) -> str:
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


def require_owner(x_owner_key: str | None = Header(default=None, alias=OWNER_HEADER)) -> str:
    """Return the stored hash for a well-formed owner key, or 401."""
    if x_owner_key is None:
        raise HTTPException(status_code=401, detail="Owner key required")
    key = x_owner_key.strip()
    if len(key) < _MIN_KEY_LENGTH or len(key) > _MAX_KEY_LENGTH:
        raise HTTPException(status_code=401, detail="Owner key required")
    return owner_key_hash(key)


def same_owner(stored_hash: str | None, owner_hash: str) -> bool:
    if stored_hash is None:
        return False
    return hmac.compare_digest(stored_hash, owner_hash)


def load_owned_session(db: Session, session_id: UUID, owner_hash: str) -> MonitoringSession:
    sess = db.get(MonitoringSession, session_id)
    if sess is None or not same_owner(sess.owner_key_hash, owner_hash):
        raise HTTPException(status_code=404, detail="Session not found")
    return sess


def load_owned_water_body(db: Session, water_body_id: UUID, owner_hash: str) -> WaterBody:
    wb = db.get(WaterBody, water_body_id)
    if wb is None or not same_owner(wb.owner_key_hash, owner_hash):
        raise HTTPException(status_code=404, detail="Water body not found")
    return wb
