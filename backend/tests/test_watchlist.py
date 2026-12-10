"""Watch a water body: Web Push protocol pieces, when alerts fire, and the endpoints."""

from __future__ import annotations

import base64
import json
from collections.abc import Iterator

import http_ece
import httpx
import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature
from sqlmodel import Session, select

from app.core import config as config_module
from app.core.database import get_engine
from app.models.risk_assessment import RiskAssessment, RiskLevel
from app.models.session import SessionStatus
from app.models.watch import WatchSubscription
from app.services import watchlist, webpush
from app.services.pipeline import run_full
from tests.test_pipeline import _seed_session, _seed_water_body


def _pem(key: ec.EllipticCurvePrivateKey) -> str:
    return key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    ).decode()


@pytest.fixture()
def vapid(monkeypatch) -> Iterator[ec.EllipticCurvePrivateKey]:
    key = ec.generate_private_key(ec.SECP256R1())
    monkeypatch.setenv("AQUALENS_VAPID_PRIVATE_KEY", _pem(key))
    config_module.get_settings.cache_clear()
    yield key
    config_module.get_settings.cache_clear()


def _browser() -> tuple[ec.EllipticCurvePrivateKey, bytes, webpush.Subscription]:
    ua = ec.generate_private_key(ec.SECP256R1())
    auth = b"0123456789abcdef"
    pub = ua.public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
    )
    sub = webpush.Subscription(
        "https://push.example.com/send/abc", webpush.b64url(pub), webpush.b64url(auth)
    )
    return ua, auth, sub


def test_vapid_header_is_a_valid_es256_jwt_for_the_push_origin(vapid):
    header = webpush.vapid_authorization(
        "https://push.example.com/send/abc", vapid, "mailto:ops@example.org"
    )
    token, k = header.removeprefix("vapid t=").split(", k=")
    head, body, sig = token.split(".")
    claims = json.loads(webpush.unb64url(body))
    assert claims["aud"] == "https://push.example.com" and claims["sub"] == "mailto:ops@example.org"
    raw = webpush.unb64url(sig)
    der = encode_dss_signature(int.from_bytes(raw[:32], "big"), int.from_bytes(raw[32:], "big"))
    vapid.public_key().verify(
        der, f"{head}.{body}".encode(), ec.ECDSA(hashes.SHA256())
    )  # raises if bad
    assert k == webpush.public_key_b64(vapid) and len(webpush.unb64url(k)) == 65


def test_payload_decrypts_with_the_browsers_keys():
    ua, auth, sub = _browser()
    body = webpush.encrypt(b'{"title":"hi"}', sub)
    assert (
        http_ece.decrypt(body, private_key=ua, auth_secret=auth, version="aes128gcm")
        == b'{"title":"hi"}'
    )


def test_send_posts_an_encrypted_push_with_vapid(vapid):
    _, _, sub = _browser()
    seen: list[httpx.Request] = []
    transport = httpx.MockTransport(lambda req: seen.append(req) or httpx.Response(201))
    with httpx.Client(transport=transport) as client:
        assert webpush.send(sub, {"title": "x"}, client) == 201
    req = seen[0]
    assert str(req.url) == sub.endpoint and req.headers["content-encoding"] == "aes128gcm"
    assert req.headers["authorization"].startswith("vapid t=") and req.headers["ttl"] == "86400"


def test_no_key_means_no_alerts(sample_polygon, db_engine, monkeypatch):
    monkeypatch.delenv("AQUALENS_VAPID_PRIVATE_KEY", raising=False)
    config_module.get_settings.cache_clear()
    assert webpush.server_key() is None


class _Sent(list):
    """Messages the fake push service received; ``status`` is what it answers."""

    status = 201


@pytest.fixture()
def sent(monkeypatch) -> _Sent:
    calls = _Sent()

    def fake_send(sub, message, client):
        calls.append((sub.endpoint, message))
        return calls.status

    monkeypatch.setattr(webpush, "send", fake_send)
    return calls


def _watched_lake(sample_polygon):
    _, _, sub = _browser()
    with Session(get_engine()) as db:
        wb = _seed_water_body(db, sample_polygon)
        watchlist.subscribe(db, wb.id, sub)
        return wb.id, sub


def _assess(wb_id):
    with Session(get_engine()) as db:
        from app.models.water_body import WaterBody

        session_id = _seed_session(db, db.get(WaterBody, wb_id)).id
    run_full(session_id)
    return session_id


def test_alert_on_first_assessment_and_level_change_only(vapid, sent, db_engine, sample_polygon):
    wb_id, sub = _watched_lake(sample_polygon)
    first = _assess(wb_id)
    assert len(sent) == 1
    endpoint, message = sent[0]
    assert (
        endpoint == sub.endpoint
        and "risk" in message["title"]
        and message["url"].endswith(str(first))
    )

    _assess(wb_id)  # same scene, same level: nothing new to say
    assert len(sent) == 1

    with Session(get_engine()) as db:
        row = db.exec(select(WatchSubscription)).one()
        row.last_level = "high" if row.last_level != "high" else "low"
        db.add(row)
        db.commit()
    _assess(wb_id)
    assert len(sent) == 2


def test_gone_subscriptions_are_removed(vapid, sent, db_engine, sample_polygon):
    wb_id, _ = _watched_lake(sample_polygon)
    sent.status = 410
    _assess(wb_id)
    with Session(get_engine()) as db:
        assert db.exec(select(WatchSubscription)).all() == []


def test_restatement_alerts_only_for_the_latest_assessment(vapid, sent, db_engine, sample_polygon):
    wb_id, _ = _watched_lake(sample_polygon)
    older, latest = _assess(wb_id), _assess(wb_id)
    sent.clear()
    with Session(get_engine()) as db:
        from app.models.session import MonitoringSession

        for sid in (older, latest):
            sess = db.get(MonitoringSession, sid)
            assert sess.status == SessionStatus.COMPLETE
            level = (
                db.exec(select(RiskAssessment).where(RiskAssessment.session_id == sid)).one().level
            )
            new = RiskLevel.HIGH.value if level != RiskLevel.HIGH else RiskLevel.LOW.value
            watchlist.notify_restatement(db, sess, level.value, new)
    assert (
        len(sent) == 1
        and sent[0][1]["url"].endswith(str(latest))
        and "restated" in sent[0][1]["title"]
    )


def test_endpoints(client, vapid, sample_polygon):
    config = client.get("/api/v1/watch/config").json()
    assert config["enabled"] is True and config["public_key"] == webpush.public_key_b64(vapid)
    with Session(get_engine()) as db:
        wb_id = _seed_water_body(db, sample_polygon).id
    _, _, sub = _browser()
    body = {"endpoint": sub.endpoint, "keys": {"p256dh": sub.p256dh, "auth": sub.auth}}
    assert client.post(f"/api/v1/water-bodies/{wb_id}/watch", json=body).status_code == 201
    assert (
        client.post(f"/api/v1/water-bodies/{wb_id}/watch", json=body).status_code == 201
    )  # idempotent
    bad = {**body, "endpoint": "http://insecure.example.com/x"}
    assert client.post(f"/api/v1/water-bodies/{wb_id}/watch", json=bad).status_code == 422
    with Session(get_engine()) as db:
        assert len(db.exec(select(WatchSubscription)).all()) == 1
    assert (
        client.post(
            f"/api/v1/water-bodies/{wb_id}/unwatch", json={"endpoint": sub.endpoint}
        ).status_code
        == 204
    )
    with Session(get_engine()) as db:
        assert db.exec(select(WatchSubscription)).all() == []


def test_watch_is_unavailable_without_a_key(client, sample_polygon, monkeypatch):
    monkeypatch.delenv("AQUALENS_VAPID_PRIVATE_KEY", raising=False)
    config_module.get_settings.cache_clear()
    assert client.get("/api/v1/watch/config").json() == {
        "enabled": False,
        "public_key": None,
        "email_enabled": False,
    }
    with Session(get_engine()) as db:
        wb_id = _seed_water_body(db, sample_polygon).id
    _, _, sub = _browser()
    body = {"endpoint": sub.endpoint, "keys": {"p256dh": sub.p256dh, "auth": sub.auth}}
    assert client.post(f"/api/v1/water-bodies/{wb_id}/watch", json=body).status_code == 503


def test_b64url_round_trip():
    data = bytes(range(40))
    assert webpush.unb64url(webpush.b64url(data)) == data
    assert "=" not in webpush.b64url(data) and base64.urlsafe_b64decode(webpush.b64url(data) + "==")


def test_drinking_water_alerts_say_so_and_stay_on_screen(vapid, sent, db_engine, sample_polygon):
    wb_id, _ = _watched_lake(sample_polygon)
    with Session(get_engine()) as db:
        from app.models.water_body import WaterBody

        wb = db.get(WaterBody, wb_id)
        wb.drinking_water_source = True
        db.add(wb)
        db.commit()
    _assess(wb_id)
    [(_, message)] = sent
    assert message["title"].startswith("Drinking-water source · ") and message["requireInteraction"]
