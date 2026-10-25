"""Email alerts: double opt-in, signed one-click unsubscribe, alerts only to confirmed addresses,
no inbox flooding, nothing leaked about who watches what. A fake SMTP sender records messages."""

from __future__ import annotations

import html
import re
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlparse

import pytest
from sqlmodel import Session, select

from app.api.v1.endpoints import watch as watch_endpoints
from app.core import config as config_module
from app.core.database import get_engine
from app.models.email_watch import EmailWatch
from app.models.watch import WatchSubscription
from app.services import mailer, watchlist
from tests.test_pipeline import _seed_water_body
from tests.test_watchlist import _assess


@pytest.fixture()
def smtp(monkeypatch) -> Iterator[list]:
    """SMTP configured, with every message captured instead of sent."""
    monkeypatch.setenv("AQUALENS_SMTP_HOST", "smtp.example.org")
    monkeypatch.setenv("AQUALENS_PUBLIC_API_URL", "https://api.example.org")
    config_module.get_settings.cache_clear()
    watch_endpoints.EMAIL_SIGNUPS.clear()
    outbox: list = []
    monkeypatch.setattr(mailer, "send", lambda msg: outbox.append(msg) or True)
    yield outbox
    config_module.get_settings.cache_clear()


def _lake(sample_polygon):
    with Session(get_engine()) as db:
        return _seed_water_body(db, sample_polygon).id


def _link(msg, kind: str) -> str:
    return next(u for u in re.findall(r"https?://\S+", msg.get_content()) if f"/{kind}?" in u)


def _path(url: str) -> str:
    u = urlparse(url)
    return f"{u.path}?{u.query}"


def test_sign_up_sends_one_confirmation_and_nothing_until_confirmed(
    client, smtp, db_engine, sample_polygon
):
    wb_id = _lake(sample_polygon)
    r = client.post(
        f"/api/v1/water-bodies/{wb_id}/watch-email", json={"email": " Ops@Utility.ORG "}
    )
    assert r.status_code == 202 and r.json() == {"status": "check_your_inbox"}
    assert len(smtp) == 1 and smtp[0]["To"] == "ops@utility.org"
    assert "Confirm" in smtp[0]["Subject"] and smtp[0]["List-Unsubscribe-Post"]

    _assess(wb_id)  # unconfirmed: no alert
    assert len(smtp) == 1

    confirm = _path(_link(smtp[0], "confirm"))
    page = client.get(confirm)  # a mail scanner fetching the link changes nothing
    assert page.status_code == 200 and '<form method="post"' in page.text
    with Session(get_engine()) as db:
        assert db.exec(select(EmailWatch)).one().confirmed_at is None
    assert "Watching" in client.post(confirm).text

    _assess(wb_id)
    alert = smtp[-1]
    assert len(smtp) == 2 and "risk" in alert["Subject"]
    assert "not a laboratory result" in alert.get_content()
    assert "Tap for" not in alert.get_content()  # push wording stays out of email
    _assess(wb_id)  # same level again: nothing new to say
    assert len(smtp) == 2


def test_one_click_unsubscribe_from_any_email_and_forged_links_fail(
    client, smtp, db_engine, sample_polygon
):
    wb_id = _lake(sample_polygon)
    client.post(f"/api/v1/water-bodies/{wb_id}/watch-email", json={"email": "a@b.org"})
    client.post(_path(_link(smtp[0], "confirm")))
    _assess(wb_id)
    unsubscribe = smtp[-1]["List-Unsubscribe"].strip("<>")
    assert unsubscribe == smtp[0]["List-Unsubscribe"].strip("<>")  # same link in every email
    assert unsubscribe in smtp[-1].get_content()  # and written out in the alert

    query = parse_qs(urlparse(unsubscribe).query)
    forged = f"/api/v1/watch/email/unsubscribe?watch={query['watch'][0]}&sig={'0' * 64}"
    assert "Already stopped" in client.post(forged).text
    assert "Alerts stopped" in client.post(_path(unsubscribe)).text  # RFC 8058 one-click POST
    with Session(get_engine()) as db:
        assert db.exec(select(EmailWatch)).all() == []


def test_repeated_sign_ups_do_not_flood_an_inbox_or_reveal_watchers(
    client, smtp, db_engine, sample_polygon
):
    wb_id = _lake(sample_polygon)
    url = f"/api/v1/water-bodies/{wb_id}/watch-email"
    first, again = (client.post(url, json={"email": "x@y.org"}) for _ in range(2))
    assert first.json() == again.json() and len(smtp) == 1  # resend blocked for 10 minutes
    client.post(_path(_link(smtp[0], "confirm")))
    assert client.post(url, json={"email": "x@y.org"}).json() == first.json()  # same answer
    assert len(smtp) == 1


def test_bad_input_disabled_server_and_rate_limit(
    client, smtp, db_engine, sample_polygon, monkeypatch
):
    wb_id = _lake(sample_polygon)
    url = f"/api/v1/water-bodies/{wb_id}/watch-email"
    assert client.post(url, json={"email": "not-an-address"}).status_code == 422
    monkeypatch.setenv("AQUALENS_EMAIL_WATCH_PER_IP_PER_HOUR", "1")
    config_module.get_settings.cache_clear()
    assert client.post(url, json={"email": "one@b.org"}).status_code == 202
    assert client.post(url, json={"email": "two@b.org"}).status_code == 429
    assert client.get("/api/v1/watch/config").json()["email_enabled"] is True
    monkeypatch.delenv("AQUALENS_SMTP_HOST")
    config_module.get_settings.cache_clear()
    assert client.post(url, json={"email": "three@b.org"}).status_code == 503
    assert client.get("/api/v1/watch/config").json()["email_enabled"] is False


def test_an_old_confirmation_link_stops_working_after_a_new_one(smtp, db_engine, sample_polygon):
    from datetime import UTC, datetime, timedelta

    from app.models.water_body import WaterBody

    with Session(get_engine()) as db:
        wb = db.get(WaterBody, _lake(sample_polygon))
        watchlist.request_email_watch(db, wb, "c@d.org")
        row = db.exec(select(EmailWatch)).one()
        row.confirmation_sent_at = datetime.now(UTC) - timedelta(hours=1)
        db.add(row)
        db.commit()
        watchlist.request_email_watch(db, wb, "c@d.org")
        old, new = (parse_qs(urlparse(_link(m, "confirm")).query)["token"][0] for m in smtp)
        assert watchlist.confirm_email_watch(db, old) is None
        assert watchlist.confirm_email_watch(db, new) is not None


def test_mailer_builds_one_click_headers_and_reports_failure(monkeypatch):
    long_url = (
        "https://api.example.org/api/v1/watch/email/unsubscribe?watch="
        + "a" * 36
        + "&sig="
        + "f" * 64
    )
    msg = mailer.build("a@b.org", "s", "t", long_url)
    raw = msg.as_bytes()
    # A plain <URL> on one line: an encoded word (=?utf-8?q?...) would break one-click unsubscribe.
    assert f"List-Unsubscribe: <{long_url}>\r\n".encode() in raw and b"=?utf-8?" not in raw
    assert msg["List-Unsubscribe-Post"] == "List-Unsubscribe=One-Click"
    monkeypatch.setenv("AQUALENS_SMTP_HOST", "127.0.0.1")
    monkeypatch.setenv("AQUALENS_SMTP_PORT", "9")  # nothing listens: the send fails, quietly
    config_module.get_settings.cache_clear()
    try:
        assert mailer.send(msg) is False
    finally:
        config_module.get_settings.cache_clear()


def test_links_use_the_configured_url_never_the_request_host(
    client, smtp, db_engine, sample_polygon, monkeypatch
):
    wb_id = _lake(sample_polygon)
    client.post(
        f"/api/v1/water-bodies/{wb_id}/watch-email",
        json={"email": "ops@utility.org"},
        headers={"Host": "attacker.example"},
    )
    link = _link(smtp[-1], "confirm")
    assert link.startswith("https://api.example.org/api/v1/watch/email/confirm?")
    # the setting may also carry the prefix already
    monkeypatch.setenv("AQUALENS_PUBLIC_API_URL", "https://api.example.org/api/v1/")
    config_module.get_settings.cache_clear()
    assert watchlist.public_api_base() == "https://api.example.org/api/v1"


def test_email_alerts_are_off_without_the_public_api_url(client, smtp, sample_polygon, monkeypatch):
    monkeypatch.delenv("AQUALENS_PUBLIC_API_URL")
    config_module.get_settings.cache_clear()
    wb_id = _lake(sample_polygon)
    response = client.post(
        f"/api/v1/water-bodies/{wb_id}/watch-email", json={"email": "ops@utility.org"}
    )
    assert response.status_code == 503 and smtp == []
    assert client.get("/api/v1/watch/config").json()["email_enabled"] is False


@pytest.mark.parametrize(
    "address", ["root,victim@example.org", "a;b@example.org", "<a@example.org>", '"a"@example.org']
)
def test_address_lists_and_quoting_are_refused(address):
    assert watchlist.normalise_email(address) is None


def test_one_inbox_gets_few_confirmations_however_many_lakes_name_it(
    client, smtp, db_engine, sample_polygon, monkeypatch
):
    monkeypatch.setenv("AQUALENS_EMAIL_WATCH_PER_ADDRESS_PER_HOUR", "3")
    config_module.get_settings.cache_clear()
    answers = [
        client.post(
            f"/api/v1/water-bodies/{_lake(sample_polygon)}/watch-email",
            json={"email": "Target@Y.org"},
        )
        for _ in range(4)
    ]
    assert {a.status_code for a in answers} == {202}
    assert len({str(a.json()) for a in answers}) == 1  # the same answer: nothing revealed
    assert len(smtp) == 3


def test_a_watcher_s_own_line_is_announced_once_per_crossing(
    client, smtp, db_engine, sample_polygon, monkeypatch
):
    wb_id = _lake(sample_polygon)
    r = client.post(
        f"/api/v1/water-bodies/{wb_id}/watch-email",
        json={"email": "ops@utility.org", "threshold": {"metric": "chla", "value": 12}},
    )
    assert r.status_code == 202
    client.post(_path(_link(smtp[-1], "confirm")))
    readings = iter([19.0, 19.0, 5.0, 5.0, 30.0])
    monkeypatch.setattr(
        watchlist, "threshold_metric_value", lambda sess, risk, metric: next(readings)
    )
    _assess(wb_id)  # the level-change alert for the first look, and the line crossed: above
    bodies = [m.get_content() for m in smtp]
    assert sum("above your line of 12 µg/L" in b for b in bodies) == 1
    assert any("Chlorophyll estimate 19 µg/L is above" in b for b in bodies)
    n = len(smtp)
    _assess(wb_id)  # still above: nothing new
    assert len(smtp) == n
    _assess(wb_id)  # back below: once
    assert "back below your line of 12 µg/L" in smtp[-1].get_content()
    n = len(smtp)
    _assess(wb_id)  # still below: nothing
    assert len(smtp) == n
    _assess(wb_id)  # above again
    assert "above your line" in smtp[-1].get_content()


def test_a_confirmed_watcher_s_new_wish_waits_for_its_own_link(
    client, smtp, db_engine, sample_polygon
):
    """Knowing an address must not let anyone change its alerts: the change is applied only when
    the new confirmation link, sent to that address, is followed."""
    from app.models.email_watch import EmailWatch

    wb_id = _lake(sample_polygon)
    url = f"/api/v1/water-bodies/{wb_id}/watch-email"
    client.post(
        url, json={"email": "ops@utility.org", "threshold": {"metric": "chla", "value": 12}}
    )
    assert "crosses 12 µg/L" in smtp[-1].get_content()
    client.post(_path(_link(smtp[-1], "confirm")))
    with Session(get_engine()) as db:
        row = db.exec(select(EmailWatch)).one()
        assert (row.threshold_value, row.pending_threshold) == (12.0, None)
        row.confirmation_sent_at = datetime.now(UTC) - timedelta(hours=2)  # past the resend wait
        db.add(row)
        db.commit()
    # The same wish again: nothing to confirm, nothing sent.
    n = len(smtp)
    client.post(
        url, json={"email": "ops@utility.org", "threshold": {"metric": "chla", "value": 12}}
    )
    assert len(smtp) == n
    # A new line: the row keeps 12 until the link in the change email is followed, and the stop
    # links already sent keep working, since the watcher's own token is not touched.
    first = smtp[0]
    client.post(
        url, json={"email": "ops@utility.org", "threshold": {"metric": "chla", "value": 24}}
    )
    change = smtp[-1]
    assert "change" in change["Subject"].lower() and "crosses 24 µg/L" in change.get_content()
    assert change["List-Unsubscribe"] == first["List-Unsubscribe"]
    with Session(get_engine()) as db:
        row = db.exec(select(EmailWatch)).one()
        assert row.threshold_value == 12.0 and row.pending_threshold == {
            "metric": "chla",
            "value": 24.0,
        }
        assert row.pending_token_hash is not None
    # A wish stated while that email is recent is not taken, and nothing is sent: the link means
    # what its email said. (The inbox's hourly allowance is cleared so the rule itself is hit.)
    watch_endpoints.EMAIL_SIGNUPS.clear()
    n = len(smtp)
    client.post(url, json={"email": "ops@utility.org"})
    assert len(smtp) == n
    with Session(get_engine()) as db:
        row = db.exec(select(EmailWatch)).one()
        assert row.pending_threshold == {"metric": "chla", "value": 24.0}
    client.post(_path(_link(change, "confirm")))
    with Session(get_engine()) as db:
        row = db.exec(select(EmailWatch)).one()
        assert (row.threshold_value, row.pending_threshold, row.pending_token_hash) == (
            24.0,
            None,
            None,
        )
        row.confirmation_sent_at = datetime.now(UTC) - timedelta(hours=2)
        db.add(row)
        db.commit()
    # The change link is used once.
    assert "not valid" in client.post(_path(_link(change, "confirm"))).text.lower()
    # No line at all is a wish too, and clears the line once confirmed.
    watch_endpoints.EMAIL_SIGNUPS.clear()  # the inbox's hourly allowance, not what is under test
    client.post(url, json={"email": "ops@utility.org"})
    assert "no line of your own" in smtp[-1].get_content()
    client.post(_path(_link(smtp[-1], "confirm")))
    with Session(get_engine()) as db:
        row = db.exec(select(EmailWatch)).one()
        assert (row.threshold_metric, row.threshold_value, row.pending_threshold) == (
            None,
            None,
            None,
        )


def test_a_line_is_validated_and_stored_on_a_push_watch(
    client, db_engine, sample_polygon, monkeypatch
):
    from app.services import webpush

    monkeypatch.setattr(webpush, "server_key", lambda: object())
    wb_id = _lake(sample_polygon)
    sub = {"endpoint": "https://push.example.org/x", "keys": {"p256dh": "k" * 24, "auth": "a" * 12}}
    bad = client.post(
        f"/api/v1/water-bodies/{wb_id}/watch",
        json={**sub, "threshold": {"metric": "score", "value": 140}},
    )
    assert bad.status_code == 422
    ok = client.post(
        f"/api/v1/water-bodies/{wb_id}/watch",
        json={**sub, "threshold": {"metric": "score", "value": 66}},
    )
    assert ok.status_code == 201
    with Session(get_engine()) as db:
        row = db.exec(select(WatchSubscription)).one()
        assert (row.threshold_metric, row.threshold_value, row.threshold_above) == (
            "score",
            66.0,
            None,
        )
    # A sign-up states the whole wish: one without a line clears the line.
    assert client.post(f"/api/v1/water-bodies/{wb_id}/watch", json=sub).status_code == 201
    with Session(get_engine()) as db:
        row = db.exec(select(WatchSubscription)).one()
        assert (row.threshold_metric, row.threshold_value) == (None, None)


def test_the_manage_page_lists_every_lake_the_address_watches_and_nothing_for_a_wrong_link(
    client, smtp, db_engine, sample_polygon
):
    first, second = _lake(sample_polygon), _lake(sample_polygon)
    for wb_id in (first, second):
        client.post(f"/api/v1/water-bodies/{wb_id}/watch-email", json={"email": "ops@utility.org"})
        client.post(_path(_link(smtp[-1], "confirm")))
    manage = _path(_link(smtp[-1], "manage"))
    assert "Every lake this address watches" in smtp[-1].get_content()
    page = client.get(manage)
    assert page.status_code == 200
    assert "2 lakes send this address an email" in page.text
    assert page.text.count("/watch/email/unsubscribe?watch=") == 2
    # A wrong signature shows nothing about anyone.
    assert "Link not valid" in client.get(manage[:-4] + "0000").text
    # Stopping one lake from the page leaves one; the alert mail still carries the manage link.
    stops = re.findall(r'href="([^"]*/watch/email/unsubscribe\?[^"]*)"', page.text)
    client.post(_path(html.unescape(stops[-1])))  # the second lake's watch
    _assess(first)
    assert "Every lake you watch" in smtp[-1].get_content()
    assert "1 lake sends this address" in client.get(_path(_link(smtp[-1], "manage"))).text
