"""The forecast endpoint: persistence with its reliability beside it, never a model."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlmodel import Session

from app.core.database import get_engine
from app.models.session import SessionStatus
from app.services import forecast as svc
from tests.test_lab_samples import _lake, _look


def test_no_look_gives_an_honest_empty_forecast(client: TestClient, sample_polygon):
    wb = _lake(client, sample_polygon)
    r = client.get(f"/api/v1/water-bodies/{wb}/forecast")
    assert r.status_code == 200
    body = r.json()
    assert body["latest"] is None and body["statement"].startswith("No forecast")
    assert body["own"] == {"pairs": 0, "hits": 0, "rate": None}
    assert body["window_days"] == [3, 14]


def test_forecast_carries_the_last_look_forward_and_checks_it_on_own_samples(
    client: TestClient, sample_polygon
):
    wb = _lake(client, sample_polygon)
    now = datetime(2026, 10, 20, 10, tzinfo=UTC)
    with Session(get_engine()) as db:
        _look(db, wb, now - timedelta(days=40), 30.0)  # level 2, 10 days before the first sample
        _look(db, wb, now - timedelta(days=20), 5.0)  # below, 6 days before the second sample
        _look(db, wb, now - timedelta(days=1), 15.0)  # the latest, level 1
        _look(db, wb, now, 40.0, status=SessionStatus.PENDING)  # not complete: ignored
    client.post(
        f"/api/v1/water-bodies/{wb}/lab-samples",
        json={
            "samples": [
                {"sampled_at": (now - timedelta(days=30)).date().isoformat(), "chla_ug_l": 26},
                {"sampled_at": (now - timedelta(days=14)).date().isoformat(), "chla_ug_l": 13},
                {"sampled_at": (now - timedelta(days=18)).date().isoformat(), "chla_ug_l": 2},
            ]
        },
    )
    body = client.get(f"/api/v1/water-bodies/{wb}/forecast").json()
    assert body["latest"]["chla_ug_l"] == 15.0 and body["latest"]["band"] == "alert level 1"
    assert body["statement"].startswith(
        "If nothing changes, the next sample is most likely at WHO alert level 1 (about 15 µg/L"
    )
    # Sample 1 (26, level 2) 10 days after the level-2 look: hit. Sample 2 (13, level 1) 6 days
    # after the 5 µg/L look: miss. Sample 3 (2) is 2 days after that look: outside the window.
    assert body["own"] == {"pairs": 2, "hits": 1, "rate": 0.5}
    assert "right 1 of 2 times against your own samples" in body["statement"]
    if body["check"]:
        assert "NOAA's Lake Erie survey" in body["statement"]
        assert body["check"]["persistence"]["rate"] < body["check"]["lab_persistence"]["rate"]


def test_statement_without_a_check_states_only_the_guess():
    assert svc.statement(None, None, {"pairs": 0, "hits": 0, "rate": None}).startswith(
        "No forecast"
    )


def test_the_estimate_is_never_rounded_across_a_who_line():
    assert svc.chla_text(11.5) == "11.5"
    assert svc.chla_text(11.96) == "11.9"  # not "12" beside "below the WHO alert levels"
    assert svc.chla_text(12.0) == "12"
    assert svc.chla_text(15.04) == "15"
    assert svc.chla_text(23.99) == "23.9"
