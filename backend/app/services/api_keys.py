"""Issue, verify and revoke organisation API keys.

A key is ``aql_`` plus 32 URL-safe random bytes (``secrets``). Only its SHA-256 hash is stored, so
a database leak does not leak usable keys; lookups compare hashes in constant time via the unique
index. ``last_used_at`` is updated at most once a minute per key to keep reads cheap. O(1) per call.
"""

from __future__ import annotations

import hashlib
import secrets
from datetime import UTC, datetime, timedelta

from sqlmodel import Session, select

from app.models.api_key import ApiKey

PREFIX = "aql_"
TOUCH_EVERY = timedelta(minutes=1)


def hash_key(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def issue(db: Session, organisation: str, assessments_per_hour: int = 60) -> tuple[ApiKey, str]:
    """Create a key; return the stored row and the plaintext key (shown once, never stored)."""
    key = PREFIX + secrets.token_urlsafe(32)
    row = ApiKey(
        organisation=organisation.strip(),
        key_prefix=key[:12],
        key_hash=hash_key(key),
        assessments_per_hour=assessments_per_hour,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row, key


def verify(db: Session, key: str, now: datetime | None = None) -> ApiKey | None:
    """The active key row for ``key``, or None for an unknown or revoked key."""
    if not key.startswith(PREFIX):
        return None
    row = db.exec(select(ApiKey).where(ApiKey.key_hash == hash_key(key))).one_or_none()
    if row is None or row.revoked_at is not None:
        return None
    now = now or datetime.now(UTC)
    last = row.last_used_at
    if last is None or now - (last if last.tzinfo else last.replace(tzinfo=UTC)) >= TOUCH_EVERY:
        row.last_used_at = now
        db.add(row)
        db.commit()
    return row


def revoke(db: Session, key_id: object) -> ApiKey | None:
    row = db.get(ApiKey, key_id)
    if row is not None and row.revoked_at is None:
        row.revoked_at = datetime.now(UTC)
        db.add(row)
        db.commit()
        db.refresh(row)
    return row
