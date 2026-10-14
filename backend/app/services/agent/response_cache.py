"""Reuse a model response for an identical request (green plan M5).

A request is identical when its model, system instruction, user message and response schema are
byte-for-byte the same; the key is their SHA-256, so any prompt, model or input change misses.
Entries expire after ``aqualens_llm_cache_ttl_hours`` (0 disables the cache).

Only single-shot structured calls whose inputs genuinely repeat should use it. Today that is the
Coordinator, whose plan depends on the water body and on whether it has history or field evidence.
The other agents read earlier agents' model output or a growing history, so their requests never
repeat; identical whole assessments are already handled by explanation reuse
(app.services.explanation_cache), which skips every call at once.

The cache never fails an assessment: any storage error is logged and the call goes to the model.

Time complexity O(L) to hash a request of length L; lookups are one indexed query.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlmodel import Session, select

from app.core.config import get_settings
from app.core.logging import get_logger
from app.models.llm_cache import LlmResponseCache

LOGGER = get_logger(__name__)


def request_key(*, model: str, system: str, user: str, schema: str) -> str:
    h = hashlib.sha256()
    for part in (model, system, user, schema):
        h.update(part.encode())
        h.update(b"\x00")  # separator: ("ab", "c") and ("a", "bc") must not collide
    return h.hexdigest()


@dataclass(frozen=True, slots=True)
class Hit:
    response: dict[str, Any]
    model: str
    tokens_in: int
    tokens_out: int
    hits: int
    cached_at: datetime


def _aware(t: datetime) -> datetime:
    return t if t.tzinfo else t.replace(tzinfo=UTC)


def lookup(db: Session, key: str) -> Hit | None:
    """The stored response for ``key`` if it is still fresh; counts the hit."""
    if get_settings().aqualens_llm_cache_ttl_hours <= 0:
        return None
    try:
        row = db.exec(select(LlmResponseCache).where(LlmResponseCache.key == key)).first()
        if row is None or _aware(row.expires_at) <= datetime.now(UTC):
            return None
        row.hits += 1
        db.add(row)
        db.commit()
        return Hit(row.response, row.model, row.tokens_in, row.tokens_out, row.hits, row.created_at)
    except Exception as exc:  # pragma: no cover - storage failure must not fail an assessment
        LOGGER.warning("response cache lookup failed (%s); calling the model", exc)
        db.rollback()
        return None


def store(
    db: Session,
    key: str,
    *,
    agent: str,
    model: str,
    response: dict[str, Any],
    tokens_in: int,
    tokens_out: int,
) -> None:
    """Insert or refresh the entry for ``key``."""
    ttl = get_settings().aqualens_llm_cache_ttl_hours
    if ttl <= 0:
        return
    try:
        row = db.exec(select(LlmResponseCache).where(LlmResponseCache.key == key)).first()
        row = row or LlmResponseCache(key=key, agent=agent, model=model, response={})
        row.model = model
        row.response = response
        row.tokens_in, row.tokens_out = tokens_in, tokens_out
        row.expires_at = datetime.now(UTC) + timedelta(hours=ttl)
        db.add(row)
        db.commit()
    except Exception as exc:  # pragma: no cover - see lookup
        LOGGER.warning("response cache store failed (%s)", exc)
        db.rollback()
