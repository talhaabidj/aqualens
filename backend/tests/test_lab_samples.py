"""A utility's own lab samples beside the satellite series: upload, list, delete, match-ups."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from app.core.database import get_engine
from app.core.owner import owner_key_hash
from app.models.session import MonitoringSession, SessionStatus
from app.services import lab_samples
from tests.conftest import TEST_OWNER_KEY


def _lake(client: TestClient, sample_polygon) -> str:
    return client.post(
        "/api/v1/water-bodies", json={"name": "Lab Lake", "geometry": sample_polygon}
    ).json()["id"]


def _look(
    db: Session, wb_id: str, when: datetime, chla: float | None, status=SessionStatus.COMPLETE
) -> MonitoringSession:
    sess = MonitoringSession(
        water_body_id=UUID(wb_id),
        start_date=when.date() - timedelta(days=30),
        end_date=when.date(),
        max_cloud_cover=30,
        status=status,
        scene_id=f"S2_{uuid4().hex[:6]}",
        scene_capture_date=when,
        quality={"level": "high", "chla_ug_l": chla} if chla is not None else {"level": "high"},
        owner_key_hash=owner_key_hash(TEST_OWNER_KEY),
    )
    db.add(sess)
    db.commit()
    db.refresh(sess)
    return sess


def test_upload_json_and_csv_list_newest_first_and_delete(client: TestClient, sample_polygon):
    wb = _lake(client, sample_polygon)
    r = client.post(
        f"/api/v1/water-bodies/{wb}/lab-samples",
        json={"samples": [{"sampled_at": "2026-10-20", "chla_ug_l": 19.5, "station": "Intake"}]},
    )
    assert r.status_code == 201 and r.json() == {"added": 1, "skipped": 0, "total": 1}
    csv = "sample_date,value,station\n2026-10-21T08:00:00Z,8.0,Intake\n2026-09-10,30,Jetty\n"
    r = client.post(f"/api/v1/water-bodies/{wb}/lab-samples", json={"csv": csv})
    assert r.status_code == 201 and r.json() == {"added": 2, "skipped": 0, "total": 3}
    # The same file again, and a row repeated within one upload, add nothing.
    again = client.post(
        f"/api/v1/water-bodies/{wb}/lab-samples", json={"csv": csv + "2026-09-10,30,jetty\n"}
    )
    assert again.status_code == 201 and again.json() == {"added": 0, "skipped": 3, "total": 3}
    # The same instant written with another offset is the same sample.
    same = client.post(
        f"/api/v1/water-bodies/{wb}/lab-samples",
        json={"csv": "sampled_at,chla_ug_l,station\n2026-10-21T10:00:00+02:00,8.0,Intake\n"},
    )
    assert same.json() == {"added": 0, "skipped": 1, "total": 3}
    rows = client.get(f"/api/v1/water-bodies/{wb}/lab-samples").json()
    assert [x["chla_ug_l"] for x in rows] == [8.0, 19.5, 30.0]  # newest first
    gone = client.delete(f"/api/v1/water-bodies/{wb}/lab-samples/{rows[0]['id']}")
    assert gone.status_code == 204
    assert len(client.get(f"/api/v1/water-bodies/{wb}/lab-samples").json()) == 2
    assert client.delete(f"/api/v1/water-bodies/{wb}/lab-samples/{uuid4()}").status_code == 404


@pytest.mark.parametrize(
    "body, message",
    [
        ({"samples": [{"sampled_at": "2099-01-01", "chla_ug_l": 1}]}, "in the future"),
        ({"samples": [{"sampled_at": "2026-10-01", "chla_ug_l": -1}]}, "between 0 and 5000"),
        ({"samples": [{"sampled_at": "yesterday", "chla_ug_l": 1}]}, "must be a date"),
        ({"csv": "foo,bar\n1,2\n"}, "chla_ug_l is required"),
        ({"csv": ""}, "no header row"),
        ({}, "send samples or csv"),
    ],
)
def test_a_bad_row_refuses_the_whole_upload_with_its_reason(
    client: TestClient, sample_polygon, body, message
):
    wb = _lake(client, sample_polygon)
    r = client.post(f"/api/v1/water-bodies/{wb}/lab-samples", json=body)
    assert r.status_code == 422 and message in r.json()["detail"]
    assert client.get(f"/api/v1/water-bodies/{wb}/lab-samples").json() == []


def test_match_ups_pair_each_sample_with_the_nearest_look_within_a_day(
    client: TestClient, sample_polygon
):
    wb = _lake(client, sample_polygon)
    day = datetime(2026, 10, 21, 5, 0, tzinfo=UTC)
    with Session(get_engine()) as db:
        _look(db, wb, day, 19.0)  # within a day of the first two samples
        _look(db, wb, day - timedelta(days=10), 3.0)  # near nothing
        _look(db, wb, day + timedelta(days=5), None)  # no estimate: never paired
        _look(db, wb, day + timedelta(days=5), 40.0, status=SessionStatus.FAILED)
    client.post(
        f"/api/v1/water-bodies/{wb}/lab-samples",
        json={
            "samples": [
                {"sampled_at": "2026-10-21", "chla_ug_l": 15.0},  # same band as 19: alert level 1
                {"sampled_at": "2026-10-22T04:00:00Z", "chla_ug_l": 30.0},  # level 2 vs level 1
                {"sampled_at": "2026-10-26", "chla_ug_l": 50.0},  # no look within a day
            ]
        },
    )
    m = client.get(f"/api/v1/water-bodies/{wb}/lab-match").json()
    assert (m["samples"], m["paired"], m["same_band"], m["same_band_share"]) == (3, 2, 1, 0.5)
    assert m["median_difference_ug_l"] == pytest.approx(-3.5)  # (19-15, 19-30) -> median -3.5
    first, second, third = m["pairs"]
    assert first["satellite"] == 19.0 and first["same_band"] is True and first["days_apart"] < 1
    assert second["lab_band"] == "alert level 2" and second["satellite_band"] == "alert level 1"
    assert third["satellite"] is None and third["same_band"] is None


def test_the_who_bands_and_csv_aliases():
    assert lab_samples.who_band(5) == "below alert level 1"
    assert lab_samples.who_band(12) == "alert level 1"
    assert lab_samples.who_band(24) == "alert level 2"
    rows = lab_samples.parse_csv("﻿Date,Chlorophyll_a\n2026-01-02,7\n")
    assert rows[0]["chla_ug_l"] == 7.0 and rows[0]["sampled_at"].tzinfo is not None
    with pytest.raises(lab_samples.LabSampleError, match="at most 500"):
        lab_samples.parse_rows([{"sampled_at": "2026-01-01", "chla_ug_l": 1}] * 501)
