"""Who can move a public score with a field observation (a public deployment has an operator key)."""

from __future__ import annotations

import time
from io import BytesIO

import pytest
from PIL import Image
from sqlmodel import Session

from app.core import config as config_module
from app.core import guard
from app.core.database import get_engine
from app.services import api_keys

OPERATOR = "op-key-for-tests"
ALARM = {
    "water_color": "red",
    "odor": "rotten",
    "algae_present": "true",
    "dead_fish_count": "500",
    "complaints_count": "50",
}


@pytest.fixture()
def public(monkeypatch):
    """A deployment with an operator key, as on Cloud Run."""
    monkeypatch.setenv("AQUALENS_ADMIN_TOKEN", OPERATOR)
    config_module.get_settings.cache_clear()
    guard.ASSESSMENTS.clear()
    yield
    config_module.get_settings.cache_clear()
    guard.ASSESSMENTS.clear()


def _complete_session(client, polygon) -> str:
    sid = client.post(
        "/api/v1/sessions",
        json={"new_water_body": {"name": "Trust Lake", "geometry": polygon}},
    ).json()["id"]
    for _ in range(40):
        if client.get(f"/api/v1/sessions/{sid}").json()["status"] == "complete":
            return sid
        time.sleep(0.1)
    raise AssertionError("session did not complete")


def _rescored(client, sid: str) -> bool:
    """Whether the observations were scored in (the status after a re-score), once it settles."""
    time.sleep(0.3)
    for _ in range(40):
        detail = client.get(f"/api/v1/sessions/{sid}").json()
        if detail["status"] == "complete":
            return detail["status_message"] == "Updated report ready"
        time.sleep(0.1)
    raise AssertionError("session did not settle")


def _bearer() -> dict[str, str]:
    return {"Authorization": f"Bearer {OPERATOR}"}


def test_an_anonymous_observation_is_kept_but_does_not_move_the_score(
    client, sample_polygon, public
):
    sid = _complete_session(client, sample_polygon)
    for _ in range(4):
        posted = client.post(f"/api/v1/sessions/{sid}/evidence", data=ALARM)
        assert posted.status_code == 201
        assert posted.json()["verified"] is False
    assert not _rescored(client, sid)
    listed = client.get(f"/api/v1/sessions/{sid}/evidence").json()
    assert len(listed) == 4 and not any(e["verified"] for e in listed)


def test_the_operator_key_or_an_organisation_key_counts_at_once(client, sample_polygon, public):
    sid = _complete_session(client, sample_polygon)
    posted = client.post(f"/api/v1/sessions/{sid}/evidence", data=ALARM, headers=_bearer())
    assert posted.json()["verified"] is True
    assert _rescored(client, sid)

    with Session(get_engine()) as db:
        _row, secret = api_keys.issue(db, "Lake Utility")
    by_key = client.post(
        f"/api/v1/sessions/{sid}/evidence", data=ALARM, headers={"X-API-Key": secret}
    )
    assert by_key.json()["verified"] is True


def test_the_operator_confirms_an_observation_and_the_score_follows(client, sample_polygon, public):
    sid = _complete_session(client, sample_polygon)
    evidence_id = client.post(f"/api/v1/sessions/{sid}/evidence", data=ALARM).json()["id"]
    assert not _rescored(client, sid)

    url = f"/api/v1/sessions/{sid}/evidence/{evidence_id}/confirm"
    assert client.post(url).status_code == 403
    confirmed = client.post(url, headers=_bearer())
    assert confirmed.status_code == 200 and confirmed.json()["verified"] is True
    assert _rescored(client, sid)


def test_the_operator_removes_an_observation_and_its_photo(client, sample_polygon, public):
    from app.core.config import get_settings

    sid = _complete_session(client, sample_polygon)
    buf = BytesIO()
    Image.new("RGB", (32, 32), (10, 90, 120)).save(buf, format="JPEG")
    posted = client.post(
        f"/api/v1/sessions/{sid}/evidence",
        data=ALARM,
        files={"photo": ("p.jpg", buf.getvalue(), "image/jpeg")},
        headers=_bearer(),
    ).json()
    stored = get_settings().upload_dir / posted["photo_url"].removeprefix("/uploads/")
    assert stored.is_file()
    assert _rescored(client, sid)

    url = f"/api/v1/sessions/{sid}/evidence/{posted['id']}"
    assert client.delete(url).status_code == 403
    assert client.delete(url, headers=_bearer()).status_code == 204
    assert not stored.exists()
    assert client.get(f"/api/v1/sessions/{sid}/evidence").json() == []
    assert client.delete(url, headers=_bearer()).status_code == 404


def test_an_observation_of_another_session_is_not_found(client, sample_polygon, public):
    sid = _complete_session(client, sample_polygon)
    other = _complete_session(client, sample_polygon)
    evidence_id = client.post(f"/api/v1/sessions/{sid}/evidence", data=ALARM).json()["id"]
    url = f"/api/v1/sessions/{other}/evidence/{evidence_id}/confirm"
    assert client.post(url, headers=_bearer()).status_code == 404


def test_without_an_operator_key_every_observation_counts(client, sample_polygon):
    sid = _complete_session(client, sample_polygon)  # a local or private deployment
    assert client.post(f"/api/v1/sessions/{sid}/evidence", data=ALARM).json()["verified"] is True
