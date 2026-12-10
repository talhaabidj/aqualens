"""Watch a water body: an alert when its risk level changes (product plan §5.11).

Two channels: a browser push alert, and email for people who cannot or will not use push (a
utility's locked-down desktop, a shared inbox). An alert goes to each watcher whose last announced
level differs from the new one, when

- an assessment of the water body completes, or
- a science fix restates the water body's latest assessment to a different level.

Alerts never fail an assessment: errors are logged. Push subscriptions the push service reports as
gone (404/410) are deleted. Push needs a VAPID key (``AQUALENS_VAPID_PRIVATE_KEY``); email needs
SMTP (``AQUALENS_SMTP_HOST``). Each channel works without the other.

Email is double opt-in: signing up sends one confirmation email, and nothing else is sent until
its link is followed. Only the token's SHA-256 is stored, with the address and nothing else. Every
email carries a one-click unsubscribe link (RFC 8058) signed with that hash, so it stays valid for
as long as the address is watching and cannot be made from public information. A repeated sign-up within
``EMAIL_RESEND_AFTER`` sends nothing, so the form cannot be used to flood an inbox.

Time complexity O(S) sends for S watchers of the water body.
"""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import httpx
from sqlalchemy import or_
from sqlmodel import Session, select

from app.core.config import get_settings
from app.core.logging import get_logger
from app.models.email_watch import EmailWatch
from app.models.risk_assessment import RiskAssessment
from app.models.session import MonitoringSession, SessionStatus
from app.models.watch import WatchSubscription
from app.models.water_body import WaterBody
from app.services import mailer, webpush

LOGGER = get_logger(__name__)
LEVEL_WORDS = {"low": "low", "medium": "medium", "high": "high"}
EMAIL_RESEND_AFTER = timedelta(minutes=10)
# One plain address: no list separators or quoting (",", ";", "<", '"', ...), which smtplib would
# read as extra recipients on the relay.
EMAIL_PATTERN = re.compile(
    r"^[^@\s,;:<>()\[\]\\\"]{1,64}@[^@\s,;:<>()\[\]\\\"]{1,189}\.[^@\s.,;:<>()\[\]\\\"]{2,63}$"
)
ADVISORY = (
    "AquaLens is satellite screening, not a laboratory result: it does not certify that water is "
    "safe or detect toxins. Use it to decide where to sample."
)


def _title(water_body: WaterBody, text: str) -> str:
    prefix = "Drinking-water source · " if water_body.drinking_water_source else ""
    return f"{prefix}{water_body.name}: {text}"


def _message(
    water_body: WaterBody, title: str, body: str, session_id: UUID, action: str
) -> dict[str, Any]:
    """A drinking-water source's alert stays on screen until someone dismisses it. ``action``
    ends the push text ("Tap for details."); emails carry the link instead."""
    return {
        "title": _title(water_body, title),
        "body": f"{body} {action}",
        "email_body": body,
        "url": f"{_site_url()}/sessions/{session_id}",
        "tag": f"aqualens-{water_body.id}",
        "requireInteraction": bool(water_body.drinking_water_source),
    }


def subscribe(
    db: Session,
    water_body_id: UUID,
    sub: webpush.Subscription,
    threshold: tuple[str, float] | None = None,
) -> WatchSubscription:
    row = db.exec(
        select(WatchSubscription).where(
            WatchSubscription.water_body_id == water_body_id,
            WatchSubscription.endpoint == sub.endpoint,
        )
    ).first() or WatchSubscription(
        water_body_id=water_body_id, endpoint=sub.endpoint, p256dh="", auth=""
    )
    row.p256dh, row.auth = sub.p256dh, sub.auth
    # A sign-up states the whole wish: a line, or none. Nothing is left over from an earlier one.
    _set_threshold(row, threshold)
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


def normalise_email(address: str) -> str | None:
    """The address lower-cased and trimmed, or None when it is not a plausible email address."""
    email = address.strip().lower()
    return email if len(email) <= 254 and EMAIL_PATTERN.match(email) else None


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def unsubscribe_signature(row: EmailWatch) -> str:
    return hashlib.sha256(f"unsubscribe:{row.id}:{row.token_hash}".encode()).hexdigest()


def _confirm_url(row: EmailWatch, token: str) -> str:
    return f"{row.api_base.rstrip('/')}/watch/email/confirm?token={token}"


def _unsubscribe_url(row: EmailWatch) -> str:
    return (f"{row.api_base.rstrip('/')}/watch/email/unsubscribe"
            f"?watch={row.id}&sig={unsubscribe_signature(row)}")  # fmt: skip


def manage_url(row: EmailWatch) -> str:
    """The page listing every lake this address watches, each with its stop link. The credential
    is the same signature as the row's one-click unsubscribe, so a link in one email is enough."""
    return (f"{row.api_base.rstrip('/')}/watch/email/manage"
            f"?watch={row.id}&sig={unsubscribe_signature(row)}")  # fmt: skip


def watches_of(db: Session, row: EmailWatch) -> list[EmailWatch]:
    """Every confirmed watch of the same address, oldest first."""
    return list(
        db.exec(
            select(EmailWatch)
            .where(
                EmailWatch.email == row.email,
                EmailWatch.confirmed_at.is_not(None),  # type: ignore[union-attr]
            )
            .order_by(EmailWatch.created_at)
        ).all()
    )


def by_signature(db: Session, watch_id: UUID, signature: str) -> EmailWatch | None:
    """The watch a signed link names, or None when the link is wrong."""
    return _by_signature(db, watch_id, signature)


def email_enabled() -> bool:
    """Email alerts need an SMTP relay and the public API URL their links point to.

    The links are never built from the sign-up request: its Host header is the client's to choose.
    """
    return mailer.configured() and bool(get_settings().aqualens_public_api_url)


def public_api_base() -> str:
    """The configured public API URL with the /api/v1 prefix, whichever form the setting uses."""
    public = (get_settings().aqualens_public_api_url or "").rstrip("/").removesuffix("/api/v1")
    if not public:
        raise RuntimeError("AQUALENS_PUBLIC_API_URL is not set")
    return f"{public}/api/v1"


def request_email_watch(
    db: Session, water_body: WaterBody, address: str, threshold: tuple[str, float] | None = None
) -> str:
    """Start (or repeat) an email sign-up. Returns "sent", "already_watching" or "recently_sent".

    A sign-up states the whole wish: a line of the watcher's own, or none. A new token is issued
    for every confirmation email, so only the newest link works. A confirmed watcher who asks for
    a different wish gets a confirmation email for the change, and the change is applied only
    when that link is followed: knowing an address lets no one alter its alerts. While an earlier
    email is recent nothing is sent and no wish is taken, so a link always means what its email
    said.
    """
    email = normalise_email(address)
    if email is None:
        raise ValueError("not an email address")
    row = db.exec(
        select(EmailWatch).where(
            EmailWatch.water_body_id == water_body.id, EmailWatch.email == email
        )
    ).first()
    now = datetime.now(UTC)
    change = row is not None and row.confirmed_at is not None
    if change and (row.threshold_metric, row.threshold_value) == (
        threshold[0] if threshold else None,
        threshold[1] if threshold else None,
    ):
        return "already_watching"
    sent_at = row.confirmation_sent_at if row else None
    if sent_at is not None and now - _aware(sent_at) < EMAIL_RESEND_AFTER:
        return "recently_sent"
    token = secrets.token_urlsafe(32)
    base = public_api_base()
    if row is None:
        row = EmailWatch(water_body_id=water_body.id, email=email, token_hash="", api_base=base)
    row.confirmation_sent_at = now
    if change:
        # The watcher's own token stays, so the stop links in every email already sent keep
        # working whoever asked for this; only the link made for the change can apply it.
        row.pending_token_hash = _token_hash(token)
        row.pending_threshold = {
            "metric": threshold[0] if threshold else None,
            "value": threshold[1] if threshold else None,
        }
    else:
        row.token_hash, row.api_base = _token_hash(token), base
        _set_threshold(row, threshold)
    db.add(row)
    db.commit()
    db.refresh(row)
    confirm, unsubscribe = _confirm_url(row, token), _unsubscribe_url(row)
    if change:
        wish = describe_threshold(threshold)
        msg = mailer.build(
            email,
            f"Confirm a change to your alerts for {water_body.name}",
            f"Someone (hopefully you) asked AquaLens to change the alerts this address gets for "
            f"{water_body.name}: {wish}.\n\nConfirm the change: {confirm}\n\nIf it was not you, "
            f"ignore this email: your alerts stay as they are.\n\nEvery lake this address "
            f"watches: {manage_url(row)}\n\n{ADVISORY}\n",
            unsubscribe,
        )
    else:
        msg = mailer.build(
            email,
            f"Confirm alerts for {water_body.name}",
            f"Someone (hopefully you) asked AquaLens to email this address when the satellite risk "
            f"level of {water_body.name} changes"
            + (f", and {describe_threshold(threshold)}" if threshold else "")
            + f".\n\nConfirm: {confirm}\n\nIf it was not you, "
            f"ignore this email: nothing else will be sent.\n\nEvery lake this address watches: "
            f"{manage_url(row)}\n\n{ADVISORY}\n",
            unsubscribe,
        )
    mailer.send(msg)
    return "sent"


def _set_threshold(
    row: EmailWatch | WatchSubscription, threshold: tuple[str, float] | None
) -> None:
    """The row's line becomes ``threshold`` (or none); the crossing state starts afresh."""
    row.threshold_metric = threshold[0] if threshold else None
    row.threshold_value = threshold[1] if threshold else None
    row.threshold_above = None


def describe_threshold(threshold: tuple[str, float] | None) -> str:
    if threshold is None:
        return "no line of your own, only the level-change alerts"
    metric, value = threshold
    if metric == "chla":
        return f"an email when the chlorophyll estimate crosses {value:g} µg/L"
    return f"an email when the risk score crosses {value:g}"


def _aware(when: datetime) -> datetime:
    return when if when.tzinfo else when.replace(tzinfo=UTC)


def _by_token(db: Session, token: str) -> EmailWatch | None:
    if not token or len(token) > 100:
        return None
    digest = _token_hash(token)
    return db.exec(
        select(EmailWatch).where(
            or_(EmailWatch.token_hash == digest, EmailWatch.pending_token_hash == digest)
        )
    ).first()


def _by_signature(db: Session, watch_id: UUID, signature: str) -> EmailWatch | None:
    row = db.get(EmailWatch, watch_id)
    if row is None or not hmac.compare_digest(unsubscribe_signature(row), signature or ""):
        return None
    return row


def confirm_email_watch(db: Session, token: str) -> EmailWatch | None:
    """Follow the confirmation link: the address starts receiving alerts, or a confirmed
    watcher's pending wish is applied. None if the link is unknown."""
    row = _by_token(db, token)
    if row is None:
        return None
    changed = False
    if row.pending_token_hash is not None and row.pending_token_hash == _token_hash(token):
        # A confirmed watcher's new wish, confirmed from the link made for it (used once).
        wish = row.pending_threshold or {}
        metric = wish.get("metric")
        _set_threshold(row, (str(metric), float(wish["value"])) if metric else None)
        row.pending_threshold = None
        row.pending_token_hash = None
        changed = True
    if row.confirmed_at is None:
        row.confirmed_at = datetime.now(UTC)
        changed = True
    if changed:
        db.add(row)
        db.commit()
        db.refresh(row)
    return row


def unsubscribe_email_watch(db: Session, watch_id: UUID, signature: str) -> EmailWatch | None:
    """One-click unsubscribe: the address and its token are deleted. None if the link is wrong."""
    row = _by_signature(db, watch_id, signature)
    if row is not None:
        db.delete(row)
        db.commit()
    return row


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
    """Send ``message`` to the water body's watchers not yet told about ``level``, on every
    configured channel. Returns how many were reached."""
    return _announce_push(db, water_body, level, message, client) + _announce_email(
        db, water_body, level, message
    )


def _announce_email(db: Session, water_body: WaterBody, level: str, message: dict[str, Any]) -> int:
    """Email confirmed watchers. Each email carries a fresh one-click unsubscribe link."""
    if not mailer.configured():
        return 0
    rows = db.exec(
        select(EmailWatch).where(
            EmailWatch.water_body_id == water_body.id, EmailWatch.confirmed_at.is_not(None)  # type: ignore[union-attr]
        )
    ).all()
    sent = 0
    for row in rows:
        if row.last_level == level:
            continue
        unsubscribe = _unsubscribe_url(row)
        msg = mailer.build(
            row.email,
            message["title"],
            f"{message['email_body']}\n\nDetails: {message['url']}\n\n{ADVISORY}\n\n"
            f"Every lake you watch: {manage_url(row)}\nStop these emails: {unsubscribe}\n",
            unsubscribe,
        )
        if mailer.send(msg):
            row.last_level = level
            sent += 1
        db.add(row)
    db.commit()
    return sent


def _announce_push(
    db: Session,
    water_body: WaterBody,
    level: str,
    message: dict[str, Any],
    client: httpx.Client | None,
) -> int:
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
            f"New satellite assessment: score {risk.score * 100:.0f}/100. Advisory only.",
            sess.id,
            "Tap for details.",
        )
        sent = _announce(db, water_body, level, message, client)
        return sent + _announce_thresholds(db, water_body, sess, risk, client)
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
            f"A science fix changed the latest assessment from {old_level} to {new_level}.",
            sess.id,
            "Tap for why.",
        )
        return _announce(db, water_body, new_level, message, client)
    except Exception as exc:  # an alert must never fail a restatement
        LOGGER.warning("Restatement alerts for session %s failed (%s)", sess.id, exc)
        return 0


# ------------------------------------------------------------------------------ thresholds

THRESHOLD_METRICS: dict[str, tuple[str, str]] = {
    # metric -> (what it is called in an alert, unit)
    "score": ("risk score", ""),
    "chla": ("chlorophyll estimate", " µg/L"),
}


def threshold_metric_value(
    sess: MonitoringSession, risk: RiskAssessment, metric: str
) -> float | None:
    """The value a watcher's line is compared with: the score out of 100, or the estimated
    chlorophyll-a (µg/L) when the look has one."""
    if metric == "score":
        return float(risk.score) * 100.0
    if metric == "chla":
        value = (sess.quality or {}).get("chla_ug_l")
        return float(value) if value is not None else None
    return None


def threshold_message(
    water_body: WaterBody, metric: str, value: float, line: float, above: bool, session_id: UUID
) -> dict[str, Any]:
    what, unit = THRESHOLD_METRICS[metric]
    side = "above" if above else "back below"
    return _message(
        water_body,
        f"{what} {side} your line",
        f"{what[0].upper()}{what[1:]} {value:.0f}{unit} is {side} your line of {line:g}{unit}. Advisory only.",
        session_id,
        "Tap for details.",
    )


def _announce_thresholds(
    db: Session,
    water_body: WaterBody,
    sess: MonitoringSession,
    risk: RiskAssessment,
    client: httpx.Client | None,
) -> int:
    """Tell each watcher with a line of their own when this look crosses it, in either direction,
    once per crossing. The first look after the line was set is announced only if it is above."""
    emails = list(
        db.exec(
            select(EmailWatch).where(
                EmailWatch.water_body_id == water_body.id,
                EmailWatch.confirmed_at.is_not(None),  # type: ignore[union-attr]
                EmailWatch.threshold_metric.is_not(None),  # type: ignore[union-attr]
            )
        ).all()
    )
    pushes = list(
        db.exec(
            select(WatchSubscription).where(
                WatchSubscription.water_body_id == water_body.id,
                WatchSubscription.threshold_metric.is_not(None),  # type: ignore[union-attr]
            )
        ).all()
    )
    if not emails and not pushes:
        return 0
    sent = 0
    own_client = client is None and bool(pushes) and webpush.server_key() is not None
    client = client or (httpx.Client() if own_client else None)
    try:
        for row in [*emails, *pushes]:
            metric, line = row.threshold_metric or "", row.threshold_value
            value = threshold_metric_value(sess, risk, metric) if line is not None else None
            if value is None or line is None:
                continue
            above = value >= line
            if row.threshold_above is None and not above:
                row.threshold_above = False  # nothing to say below the line
                db.add(row)
                continue
            if row.threshold_above == above:
                continue
            message = threshold_message(water_body, metric, value, line, above, sess.id)
            delivered = False
            if isinstance(row, EmailWatch):
                if mailer.configured():
                    unsubscribe = _unsubscribe_url(row)
                    msg = mailer.build(
                        row.email,
                        message["title"],
                        f"{message['email_body']}\n\nDetails: {message['url']}\n\n{ADVISORY}\n\n"
                        f"Every lake you watch: {manage_url(row)}\nStop these emails: {unsubscribe}\n",
                        unsubscribe,
                    )
                    delivered = bool(mailer.send(msg))
            elif client is not None and webpush.server_key() is not None:
                try:
                    status = webpush.send(
                        webpush.Subscription(row.endpoint, row.p256dh, row.auth), message, client
                    )
                except httpx.HTTPError as exc:
                    LOGGER.warning("Push to %s failed (%s)", row.endpoint[:40], exc)
                    continue
                if status in webpush.GONE:
                    db.delete(row)
                    continue
                delivered = 200 <= status < 300
            if delivered:
                row.threshold_above = above
                db.add(row)
                sent += 1
        db.commit()
    finally:
        if own_client and client is not None:
            client.close()
    return sent
