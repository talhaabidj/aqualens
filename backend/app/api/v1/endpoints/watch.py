"""Watch a water body for risk-level changes: browser push or email (app.services.watchlist)."""

from __future__ import annotations

from html import escape
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field, field_validator
from sqlmodel import Session

from app.core.config import get_settings
from app.core.database import get_session
from app.core.guard import SlidingWindow, client_address
from app.core.owner import load_owned_water_body, require_owner
from app.models.water_body import WaterBody
from app.services import watchlist, webpush

EMAIL_SIGNUPS = SlidingWindow()

router = APIRouter(tags=["watchlist"])


class PushKeys(BaseModel):
    p256dh: str = Field(min_length=20, max_length=200)
    auth: str = Field(min_length=8, max_length=100)


class ThresholdIn(BaseModel):
    """A line of the watcher's own: alert when the score (0-100) or the chlorophyll estimate
    (µg/L; WHO alert level 1 is 12, level 2 is 24) crosses it, in either direction."""

    metric: Literal["score", "chla"]
    value: float = Field(ge=0, le=1000)

    def pair(self) -> tuple[str, float]:
        if self.metric == "score" and self.value > 100:
            raise ValueError("a score line is between 0 and 100")
        return (self.metric, float(self.value))


class PushSubscriptionIn(BaseModel):
    """The browser's PushSubscription.toJSON()."""

    endpoint: str = Field(max_length=1000)
    keys: PushKeys
    threshold: ThresholdIn | None = None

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
    threshold: ThresholdIn | None = None


@router.get("/watch/config", response_model=WatchConfig)
def watch_config() -> WatchConfig:
    """Whether alerts are available, and the key browsers subscribe with."""
    key = webpush.server_key()
    return WatchConfig(
        enabled=key is not None,
        public_key=webpush.public_key_b64(key) if key else None,
        email_enabled=watchlist.email_enabled(),
    )


def _water_body(db: Session, water_body_id: UUID, owner_hash: str) -> WaterBody:
    return load_owned_water_body(db, water_body_id, owner_hash)


@router.post("/water-bodies/{water_body_id}/watch", status_code=status.HTTP_201_CREATED)
def watch(
    water_body_id: UUID,
    body: PushSubscriptionIn,
    db: Session = Depends(get_session),
    owner_hash: str = Depends(require_owner),
) -> dict:
    if webpush.server_key() is None:
        raise HTTPException(status_code=503, detail="Alerts are not configured on this server")
    _water_body(db, water_body_id, owner_hash)
    watchlist.subscribe(
        db,
        water_body_id,
        webpush.Subscription(body.endpoint, body.keys.p256dh, body.keys.auth),
        _threshold(body.threshold),
    )
    return {"watching": True}


def _threshold(threshold: ThresholdIn | None) -> tuple[str, float] | None:
    if threshold is None:
        return None
    try:
        return threshold.pair()
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None


@router.post("/water-bodies/{water_body_id}/unwatch", status_code=status.HTTP_204_NO_CONTENT)
def unwatch(
    water_body_id: UUID,
    body: UnwatchIn,
    db: Session = Depends(get_session),
    owner_hash: str = Depends(require_owner),
) -> Response:
    _water_body(db, water_body_id, owner_hash)
    watchlist.unsubscribe(db, water_body_id, body.endpoint)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/water-bodies/{water_body_id}/watch-email", status_code=status.HTTP_202_ACCEPTED)
def watch_by_email(
    water_body_id: UUID,
    body: EmailWatchIn,
    request: Request,
    db: Session = Depends(get_session),
    owner_hash: str = Depends(require_owner),
) -> dict:
    """Start an email sign-up; the address gets one confirmation email. The answer is the same
    whether or not the address already watches, so this cannot reveal who watches what."""
    if not watchlist.email_enabled():
        raise HTTPException(
            status_code=503, detail="Email alerts are not configured on this server"
        )
    address = watchlist.normalise_email(body.email)
    if address is None:
        raise HTTPException(status_code=422, detail="That does not look like an email address")
    threshold = _threshold(body.threshold)  # a bad line is refused whatever the limits say
    settings = get_settings()
    who = client_address(
        request, settings.aqualens_trusted_proxy_hops, settings.aqualens_client_ip_header
    )
    if EMAIL_SIGNUPS.hit(f"ip:{who}", settings.aqualens_email_watch_per_ip_per_hour):
        raise HTTPException(status_code=429, detail="Too many sign-ups from here; try again later")
    water_body = _water_body(db, water_body_id, owner_hash)
    # One inbox gets at most a few confirmation emails an hour, from however many clients. Over
    # that, nothing is sent but the answer is the same, so it reveals nothing about the address.
    if not EMAIL_SIGNUPS.hit(f"to:{address}", settings.aqualens_email_watch_per_address_per_hour):
        watchlist.request_email_watch(db, water_body, body.email, threshold)
    return {"status": "check_your_inbox"}


PAGE_STYLE = (
    ":root{color-scheme:light dark;--bg:#f7fbfc;--card:#fff;--ink:#0f172a;--muted:#5b6b7f;"
    "--line:#dbe4ea;--primary:#0f766e;--on-primary:#fff}"
    "@media (prefers-color-scheme:dark){:root{--bg:#0b0e14;--card:#121821;--ink:#e6edf3;"
    "--muted:#9aa7b4;--line:#243040;--primary:#2dd4bf;--on-primary:#04201c}}"
    "*{box-sizing:border-box}body{margin:0;min-height:100vh;display:grid;place-items:center;"
    "background:var(--bg);color:var(--ink);font:16px/1.55 system-ui,-apple-system,'Segoe UI',sans-serif;"
    "padding:1.5rem}main{width:100%;max-width:30rem;background:var(--card);border:1px solid var(--line);"
    "border-radius:1.25rem;padding:2rem;box-shadow:0 10px 30px rgba(15,23,42,.08)}"
    ".brand{display:flex;align-items:center;gap:.5rem;font-weight:600;color:var(--primary);"
    "text-decoration:none;margin-bottom:1.5rem}h1{font-size:1.45rem;line-height:1.25;margin:0 0 .5rem}"
    "p{color:var(--muted);margin:0 0 1.25rem}button{font:inherit;font-weight:600;border:0;"
    "border-radius:.75rem;padding:.7rem 1.2rem;background:var(--primary);color:var(--on-primary);"
    "cursor:pointer}button:focus-visible,a:focus-visible{outline:3px solid var(--primary);"
    "outline-offset:3px}.foot{margin:1.5rem 0 0;font-size:.85rem}.foot a{color:var(--primary)}"
)
DROP = (
    '<svg width="22" height="22" viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" '
    'd="M12 2.5c-3.4 4.3-6.5 8-6.5 11.6a6.5 6.5 0 0 0 13 0C18.5 10.5 15.4 6.8 12 2.5Z"/></svg>'
)


def _page(title: str, text: str, form_action: str | None = None, button: str = "") -> HTMLResponse:
    """A small page in the product's look; a button posts the action, because mail scanners
    follow GET links."""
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
        f"<title>{escape(title)} · AquaLens</title><style>{PAGE_STYLE}</style>"
        f'<body><main><a class=brand href="{escape(site)}">{DROP}AquaLens</a>'
        f"<h1>{escape(title)}</h1><p>{escape(text)}</p>{form}"
        f'<p class=foot>Satellite screening of lakes and reservoirs · <a href="{escape(site)}">'
        "Open AquaLens</a></p></main></body></html>"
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


@router.get("/watch/email/manage", response_class=HTMLResponse)
def manage_email_watches(
    watch: UUID, sig: str = "", db: Session = Depends(get_session)
) -> HTMLResponse:
    """Every lake this address watches, each with its stop link; reached from the link in any
    of its emails. The credential is one watch's unsubscribe signature, so a wrong link shows
    nothing about anyone."""
    row = watchlist.by_signature(db, watch, sig)
    if row is None:
        return _page("Link not valid", "This link is old or wrong. Use the link in a newer email.")
    rows = watchlist.watches_of(db, row)
    if not rows:
        return _page(
            "No email alerts",
            "This address is not watching any lake yet. Open a lake in AquaLens and choose "
            "Email me.",
        )
    items = "".join(
        f"<li><span>{escape(_name(db, r.water_body_id))}"
        f"<small> · since {r.confirmed_at:%d %b %Y}</small></span>"
        f'<a href="{escape(watchlist._unsubscribe_url(r))}">Stop</a></li>'
        for r in rows
        if r.confirmed_at
    )
    return _list_page(
        "Lakes you watch by email",
        f"{len(rows)} {'lake sends' if len(rows) == 1 else 'lakes send'} this address an email when "
        "the satellite risk level changes. Stop any of them here.",
        items,
    )


def _list_page(title: str, text: str, items_html: str) -> HTMLResponse:
    site = watchlist._site_url() or "/"
    return HTMLResponse(
        "<!doctype html><html lang=en><meta charset=utf-8>"
        '<meta name=viewport content="width=device-width,initial-scale=1">'
        f"<title>{escape(title)} · AquaLens</title><style>{PAGE_STYLE}"
        "ul{list-style:none;margin:0 0 1rem;padding:0}li{display:flex;justify-content:space-between;"
        "gap:1rem;align-items:center;padding:.6rem 0;border-top:1px solid var(--line)}"
        "li small{color:var(--muted)}li a{color:var(--primary);font-weight:600}</style>"
        f'<body><main><a class=brand href="{escape(site)}">{DROP}AquaLens</a>'
        f"<h1>{escape(title)}</h1><p>{escape(text)}</p><ul>{items_html}</ul>"
        f'<p class=foot>Satellite screening of lakes and reservoirs · <a href="{escape(site)}">'
        "Open AquaLens</a></p></main></body></html>"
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
