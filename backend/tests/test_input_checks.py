"""Requests that must be refused before any work starts, and what a failed assessment says.

Found by the full-product QA on 2026-10-18: a continent-sized outline was accepted and read imagery
for minutes, self-crossing and zero-area outlines were stored, a window in 2030 was accepted, and a
request refused for its dates still created its water body.
"""

from __future__ import annotations

from datetime import date, timedelta
from types import SimpleNamespace

from app.services.pipeline import failure_message
from app.services.satellite.base import NoClearViewError, SceneNotFoundError
from app.utils.scene_image import scene_image


def _square(w: float, s: float, e: float, n: float) -> dict[str, object]:
    return {"type": "Polygon", "coordinates": [[[w, s], [e, s], [e, n], [w, n], [w, s]]]}


def _new(geometry: dict[str, object], **extra: object) -> dict[str, object]:
    return {"new_water_body": {"name": "Check", "geometry": geometry}, **extra}


def test_outlines_that_cannot_be_assessed_are_refused(client) -> None:
    continent = client.post("/api/v1/sessions", json=_new(_square(-100, 20, -60, 50)))
    assert continent.status_code == 422
    assert "the limit is 2,500 km²" in continent.text
    crossing = {"type": "Polygon", "coordinates": [[[0, 0], [1, 1], [1, 0], [0, 1], [0, 0]]]}
    assert (
        "crosses itself"
        in client.post("/api/v1/water-bodies", json={"name": "x", "geometry": crossing}).text
    )
    flat = _square(9.2, 45.95, 9.2, 45.95)
    assert (
        "almost no area"
        in client.post("/api/v1/water-bodies", json={"name": "x", "geometry": flat}).text
    )


def test_a_refused_window_creates_nothing(client, sample_polygon) -> None:
    future = date.today() + timedelta(days=30)
    for extra in (
        {"start_date": future.isoformat(), "end_date": (future + timedelta(days=5)).isoformat()},
        {"start_date": "2026-10-10", "end_date": "2026-01-01"},
        {"start_date": "2024-01-01", "end_date": "2025-06-01"},
    ):
        assert (
            client.post("/api/v1/sessions", json=_new(sample_polygon, **extra)).status_code == 422
        )
    assert client.get("/api/v1/water-bodies").json() == []


def test_a_failed_assessment_says_what_to_try_in_plain_words() -> None:
    sess = SimpleNamespace(
        start_date=date(2026, 9, 1), end_date=date(2026, 9, 30), max_cloud_cover=20.0
    )
    assert failure_message(SceneNotFoundError("no scene"), sess) == (
        "No Sentinel-2 image of this water between 01 Sep 2026 and 30 Sep 2026 had cloud under 20 %. "
        "Try a longer window or allow more cloud."
    )
    assert "cloud, shadow or haze" in failure_message(NoClearViewError("x"), sess)
    assert "did not answer in time" in failure_message(
        TimeoutError("read"), sess, "Fetching imagery"
    )
    # A local failure (a full disk, a permission error) or a network error after the imagery step is
    # not the archive's fault.
    for exc, stage in (
        (PermissionError("reports"), "Fetching imagery"),
        (OSError(28, "No space left on device"), "Generating report"),
        (ConnectionError("smtp"), "Generating report"),
    ):
        assert "on our side" in failure_message(exc, sess, stage)
    other = failure_message(KeyError("band"), sess)
    assert "KeyError" not in other and "on our side" in other


def test_release_ledger_answers_to_its_tag(client) -> None:
    tagged = client.get("/api/v1/verified/releases/v1.1.0")
    assert tagged.status_code == 200 and tagged.json()["version"] == "1.1.0"


def test_planner_weights_cannot_turn_the_ranking_upside_down(client) -> None:
    body = {"weights": {"00000000-0000-0000-0000-000000000001": -5}}
    assert client.post("/api/v1/planner", json=body).status_code == 422


def test_scene_picture_frames_the_water_in_three_by_two() -> None:
    geometry = _square(73.10, 33.69, 73.14, 33.72)
    image = scene_image("S2B_MSIL2A_20261012T055719_R091_T43SCT_20261012T090000", geometry)
    assert image is not None
    minx, miny, maxx, maxy = image.bbox
    assert minx < 73.10 and maxx > 73.14 and miny < 33.69 and maxy > 33.72  # the water, with margin
    assert "/item/bbox/" in image.url and "assets=visual" in image.url
    assert scene_image("SAMPLE-SCENE-1", geometry) is None  # only real Sentinel-2 items render
    assert scene_image(None, geometry) is None


def test_a_pdf_that_cannot_be_written_does_not_fail_the_assessment(
    db_engine, sample_polygon, monkeypatch
) -> None:
    from sqlmodel import Session

    from app.core.database import get_engine
    from app.models.session import MonitoringSession, SessionStatus
    from app.services import pipeline
    from tests.test_pipeline import _seed_session, _seed_water_body

    def no_disk(*_args: object, **_kwargs: object) -> None:
        raise PermissionError("[Errno 13] Permission denied: '/app/data/reports/x.pdf'")

    monkeypatch.setattr(pipeline, "generate_and_store_report", no_disk)
    with Session(get_engine()) as db:
        session_id = _seed_session(db, _seed_water_body(db, sample_polygon)).id
    pipeline.run_full(session_id)
    with Session(get_engine()) as db:
        sess = db.get(MonitoringSession, session_id)
        assert sess is not None
        assert sess.status == SessionStatus.COMPLETE
        assert sess.status_message == "Assessment ready; the PDF could not be written"
