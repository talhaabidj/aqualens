"""Watch a water body: a browser alert when its risk level changes (product plan §5.11).

An alert goes to each subscription whose last announced level differs from the new one, when

- an assessment of the water body completes, or
- a science fix restates the water body's latest assessment to a different level.

Alerts never fail an assessment: errors are logged. Subscriptions the push service reports as gone
(404/410) are deleted. Without a VAPID key (``AQUALENS_VAPID_PRIVATE_KEY``) nothing is sent.

Time complexity O(S) HTTPS requests for S subscriptions of the water body.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

import httpx
from sqlmodel import Session, select

from app.core.config import get_settings
from app.core.logging import get_logger
from app.models.risk_assessment import RiskAssessment
from app.models.session import MonitoringSession, SessionStatus
from app.models.watch import WatchSubscription
from app.models.water_body import WaterBody
from app.services import webpush

LOGGER = get_logger(__name__)
LEVEL_WORDS = {"low": "low", "medium": "medium", "high": "high"}


def _title(water_body: WaterBody, text: str) -> str:
    prefix = "Drinking-water source · " if water_body.drinking_water_source else ""
    return f"{prefix}{water_body.name}: {text}"


def _message(water_body: WaterBody, title: str, body: str, session_id: UUID) -> dict[str, Any]:
    """A drinking-water source's alert stays on screen until someone dismisses it."""
    return {
        "title": _title(water_body, title),
        "body": body,
        "url": f"{_site_url()}/sessions/{session_id}",
        "tag": f"aqualens-{water_body.id}",
        "requireInteraction": bool(water_body.drinking_water_source),
    }


def subscribe(db: Session, water_body_id: UUID, sub: webpush.Subscription) -> WatchSubscription:
    row = db.exec(
        select(WatchSubscription).where(
            WatchSubscription.water_body_id == water_body_id,
            WatchSubscription.endpoint == sub.endpoint,
        )
    ).first() or WatchSubscription(
        water_body_id=water_body_id, endpoint=sub.endpoint, p256dh="", auth=""
    )
    row.p256dh, row.auth = sub.p256dh, sub.auth
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def unsubscribe(db: Session, water_body_id: UUID, endpoint: str) -> bool:
    row = db.exec(
        select(WatchSubscription).where(
            WatchSubscription.water_body_id == water_body_id, WatchSubscription.endpoint == endpoint
        )
    ).first()
    if row is None:
        return False
    db.delete(row)
    db.commit()
    return True


def _site_url() -> str:
    origins = get_settings().cors_origins_list
    return origins[0] if origins else ""


def _announce(
    db: Session,
    water_body: WaterBody,
    level: str,
    message: dict[str, Any],
    client: httpx.Client | None,
) -> int:
    """Send ``message`` to subscriptions of the water body not yet told about ``level``."""
    if webpush.server_key() is None:
        return 0
    subs = db.exec(
        select(WatchSubscription).where(WatchSubscription.water_body_id == water_body.id)
    ).all()
    pending = [s for s in subs if s.last_level != level]
    if not pending:
        return 0
    own_client = client is None
    client = client or httpx.Client()
    sent = 0
    try:
        for sub in pending:
            try:
                status = webpush.send(
                    webpush.Subscription(sub.endpoint, sub.p256dh, sub.auth), message, client
                )
            except httpx.HTTPError as exc:
                LOGGER.warning("Push to %s failed (%s)", sub.endpoint[:40], exc)
                continue
            if status in webpush.GONE:
                db.delete(sub)
            elif 200 <= status < 300:
                sub.last_level = level
                db.add(sub)
                sent += 1
            else:
                LOGGER.warning("Push service answered %s for %s", status, sub.endpoint[:40])
        db.commit()
    finally:
        if own_client:
            client.close()
    return sent


def _too_little_water(sess: MonitoringSession) -> bool:
    """True when confidence found too little clear water to score: never alert on that."""
    return bool(sess.quality and sess.quality.get("level") == "insufficient")


def notify_assessment(
    db: Session, sess: MonitoringSession, client: httpx.Client | None = None
) -> int:
    """After an assessment completes. Never raises."""
    try:
        risk = db.exec(select(RiskAssessment).where(RiskAssessment.session_id == sess.id)).first()
        water_body = db.get(WaterBody, sess.water_body_id)
        if risk is None or water_body is None or _too_little_water(sess):
            return 0
        level = risk.level.value
        message = _message(
            water_body,
            f"{LEVEL_WORDS[level]} risk",
            f"New satellite assessment: score {risk.score * 100:.0f}/100. Advisory only; tap for details.",
            sess.id,
        )
        return _announce(db, water_body, level, message, client)
    except Exception as exc:  # an alert must never fail an assessment
        LOGGER.warning("Watch alerts for session %s failed (%s)", sess.id, exc)
        return 0


def notify_restatement(
    db: Session,
    sess: MonitoringSession,
    old_level: str,
    new_level: str,
    client: httpx.Client | None = None,
) -> int:
    """After a restatement changes a level; only for the water body's latest assessment. Never raises."""
    try:
        if old_level == new_level or _too_little_water(sess):
            return 0
        latest = db.exec(
            select(MonitoringSession)
            .where(
                MonitoringSession.water_body_id == sess.water_body_id,
                MonitoringSession.status == SessionStatus.COMPLETE,
            )
            .order_by(MonitoringSession.created_at.desc())
        ).first()
        water_body = db.get(WaterBody, sess.water_body_id)
        if latest is None or latest.id != sess.id or water_body is None:
            return 0
        message = _message(
            water_body,
            f"restated to {LEVEL_WORDS[new_level]} risk",
            f"A science fix changed the latest assessment from {old_level} to {new_level}. Tap for why.",
            sess.id,
        )
        return _announce(db, water_body, new_level, message, client)
    except Exception as exc:  # an alert must never fail a restatement
        LOGGER.warning("Restatement alerts for session %s failed (%s)", sess.id, exc)
        return 0
