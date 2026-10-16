"""Watch a water body for risk-level changes: browser push or email (app.services.watchlist)."""

from __future__ import annotations

from html import escape
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field, field_validator
from sqlmodel import Session

from app.core.config import get_settings
from app.core.database import get_session
from app.core.guard import SlidingWindow, client_address
from app.models.water_body import WaterBody
from app.services import mailer, watchlist, webpush

EMAIL_SIGNUPS = SlidingWindow()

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
    email_enabled: bool = False


class EmailWatchIn(BaseModel):
    email: str = Field(max_length=254)


@router.get("/watch/config", response_model=WatchConfig)
def watch_config() -> WatchConfig:
    """Whether alerts are available, and the key browsers subscribe with."""
    key = webpush.server_key()
    return WatchConfig(
        enabled=key is not None,
        public_key=webpush.public_key_b64(key) if key else None,
        email_enabled=mailer.configured(),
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


@router.post("/water-bodies/{water_body_id}/watch-email", status_code=status.HTTP_202_ACCEPTED)
def watch_by_email(
    water_body_id: UUID, body: EmailWatchIn, request: Request, db: Session = Depends(get_session)
) -> dict:
    """Start an email sign-up; the address gets one confirmation email. The answer is the same
    whether or not the address already watches, so this cannot reveal who watches what."""
    if not mailer.configured():
        raise HTTPException(
            status_code=503, detail="Email alerts are not configured on this server"
        )
    if watchlist.normalise_email(body.email) is None:
        raise HTTPException(status_code=422, detail="That does not look like an email address")
    settings = get_settings()
    who = client_address(request, settings.aqualens_trusted_proxy_hops)
    if EMAIL_SIGNUPS.hit(f"ip:{who}", settings.aqualens_email_watch_per_ip_per_hour):
        raise HTTPException(status_code=429, detail="Too many sign-ups from here; try again later")
    water_body = _water_body(db, water_body_id)
    api_base = str(request.base_url).rstrip("/") + "/api/v1"
    watchlist.request_email_watch(db, water_body, body.email, api_base)
    return {"status": "check_your_inbox"}


def _page(title: str, text: str, form_action: str | None = None, button: str = "") -> HTMLResponse:
    """A minimal page; a button posts the action, because mail scanners follow GET links."""
    site = watchlist._site_url() or "/"
    form = (
        f'<form method="post" action="{escape(form_action)}"><button type="submit">'
        f"{escape(button)}</button></form>"
        if form_action
        else ""
    )
    return HTMLResponse(
        "<!doctype html><html lang=en><meta charset=utf-8>"
        '<meta name=viewport content="width=device-width,initial-scale=1">'
        f"<title>{escape(title)} · AquaLens</title>"
        '<body style="font:16px/1.5 system-ui,sans-serif;max-width:36rem;margin:3rem auto;padding:0 1rem">'
        f"<h1 style=font-size:1.4rem>{escape(title)}</h1><p>{escape(text)}</p>{form}"
        f'<p><a href="{escape(site)}">AquaLens</a></p></body></html>'
    )


def _same_url(request: Request) -> str:
    """This page's own path and query, relative, so a proxy's internal host never leaks in."""
    return f"{request.url.path}?{request.url.query}"


def _name(db: Session, water_body_id: UUID) -> str:
    wb = db.get(WaterBody, water_body_id)
    return wb.name if wb else "this water body"


@router.get("/watch/email/confirm", response_class=HTMLResponse)
def confirm_email_page(request: Request, token: str = "") -> HTMLResponse:
    return _page(
        "Confirm email alerts",
        "Confirm that this address should get an email when the satellite risk level changes.",
        _same_url(request),
        "Confirm",
    )


@router.post("/watch/email/confirm", response_class=HTMLResponse)
def confirm_email(token: str = "", db: Session = Depends(get_session)) -> HTMLResponse:
    row = watchlist.confirm_email_watch(db, token)
    if row is None:
        return _page("Link not valid", "This confirmation link is old or wrong. Sign up again.")
    return _page(
        f"Watching {_name(db, row.water_body_id)}",
        "You will get an email when its satellite risk level changes. Every email has a link to stop.",
    )


@router.get("/watch/email/unsubscribe", response_class=HTMLResponse)
def unsubscribe_page(request: Request, watch: UUID, sig: str = "") -> HTMLResponse:
    return _page(
        "Stop email alerts", "Stop the alerts for this address.", _same_url(request), "Stop"
    )


@router.post("/watch/email/unsubscribe", response_class=HTMLResponse)
def unsubscribe_email(
    watch: UUID, sig: str = "", db: Session = Depends(get_session)
) -> HTMLResponse:
    """The page's button and RFC 8058 one-click unsubscribe both post here."""
    row = watchlist.unsubscribe_email_watch(db, watch, sig)
    if row is None:
        return _page("Already stopped", "This address is not receiving alerts from this link.")
    return _page(
        "Alerts stopped",
        f"This address will get no more emails about {_name(db, row.water_body_id)}.",
    )
