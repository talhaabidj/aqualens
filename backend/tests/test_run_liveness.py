"""Interrupted assessments: heartbeat, sweep, and runs whose session disappears."""

from __future__ import annotations

import time
from datetime import date, timedelta
from uuid import UUID

import pytest
from sqlalchemy.orm.exc import StaleDataError
from sqlmodel import Session

from app.core.database import get_engine
from app.core.owner import owner_key_hash
from app.models.base import utcnow
from app.models.session import MonitoringSession, SessionStatus
from app.models.water_body import WaterBody
from app.services import pipeline, run_liveness
from app.utils.geo import area_km2, centroid_geojson
from tests.conftest import TEST_OWNER_KEY


def _seed(sample_polygon: dict, status: SessionStatus, age_s: float) -> UUID:
    with Session(get_engine()) as db:
        wb = WaterBody(
            name="Liveness Lake",
            geometry=sample_polygon,
            centroid=centroid_geojson(sample_polygon),
            area_km2=area_km2(sample_polygon),
            source="test",
            owner_key_hash=owner_key_hash(TEST_OWNER_KEY),
        )
        db.add(wb)
        db.commit()
        sess = MonitoringSession(
            water_body_id=wb.id,
            start_date=date.today() - timedelta(days=14),
            end_date=date.today(),
            status=status,
            updated_at=utcnow() - timedelta(seconds=age_s),
            owner_key_hash=owner_key_hash(TEST_OWNER_KEY),
        )
        db.add(sess)
        db.commit()
        return sess.id


def _get(session_id: UUID) -> MonitoringSession | None:
    with Session(get_engine()) as db:
        return db.get(MonitoringSession, session_id)


def test_sweep_fails_only_running_assessments_without_a_heartbeat(db_engine, sample_polygon):
    stale = run_liveness.STALE_AFTER_S + 60
    stale_processing = _seed(sample_polygon, SessionStatus.PROCESSING, stale)
    stale_pending = _seed(sample_polygon, SessionStatus.PENDING, stale)
    fresh = _seed(sample_polygon, SessionStatus.PROCESSING, 10)
    finished = _seed(sample_polygon, SessionStatus.COMPLETE, stale)

    assert run_liveness.sweep() == 2
    for session_id in (stale_processing, stale_pending):
        row = _get(session_id)
        assert row.status is SessionStatus.FAILED
        assert row.status_message == run_liveness.INTERRUPTED_MESSAGE
    assert _get(fresh).status is SessionStatus.PROCESSING
    assert _get(finished).status is SessionStatus.COMPLETE
    assert run_liveness.sweep() == 0  # idempotent: several instances may sweep at once


def test_heartbeat_keeps_a_long_run_alive(db_engine, sample_polygon):
    session_id = _seed(sample_polygon, SessionStatus.PROCESSING, run_liveness.STALE_AFTER_S + 60)
    with run_liveness.heartbeat(session_id, every=0.05):
        time.sleep(0.3)
    assert run_liveness.sweep() == 0
    assert _get(session_id).status is SessionStatus.PROCESSING


def test_heartbeat_never_revives_a_finished_run(db_engine, sample_polygon):
    session_id = _seed(sample_polygon, SessionStatus.FAILED, 3600)
    before = _get(session_id).updated_at
    run_liveness.touch(session_id)
    assert _get(session_id).updated_at == before


def test_status_changes_are_heartbeats(db_engine, sample_polygon):
    session_id = _seed(sample_polygon, SessionStatus.PENDING, run_liveness.STALE_AFTER_S + 60)
    with Session(get_engine()) as db:
        sess = db.get(MonitoringSession, session_id)
        pipeline._set_status(db, sess, SessionStatus.PROCESSING, "Computing indices")
    assert run_liveness.sweep() == 0


def test_a_run_whose_session_was_deleted_stops_quietly(db_engine, sample_polygon, monkeypatch):
    session_id = _seed(sample_polygon, SessionStatus.PENDING, 0)
    with Session(get_engine()) as db:
        db.delete(db.get(MonitoringSession, session_id))
        db.commit()
    pipeline.run_full(session_id)  # deleted before it started: no exception
    pipeline.rescore_with_new_evidence(session_id)


def test_a_session_deleted_mid_run_is_not_marked_failed(db_engine, sample_polygon, monkeypatch):
    session_id = _seed(sample_polygon, SessionStatus.PENDING, 0)

    def delete_then_fail(*_args, **_kwargs):
        with Session(get_engine()) as db:
            db.delete(db.get(MonitoringSession, session_id))
            db.commit()
        raise StaleDataError("UPDATE expected to update 1 row(s); 0 were matched.")

    monkeypatch.setattr(pipeline, "retrieve_imagery", delete_then_fail)
    pipeline.run_full(session_id)
    assert _get(session_id) is None


def test_a_failed_rescore_keeps_the_previous_result(db_engine, sample_polygon, monkeypatch):
    session_id = _seed(sample_polygon, SessionStatus.PENDING, 0)
    pipeline.run_full(session_id)
    assert _get(session_id).status is SessionStatus.COMPLETE

    def boom(*_args, **_kwargs):
        raise RuntimeError("model unavailable")

    monkeypatch.setattr(pipeline, "score_and_explain", boom)
    pipeline.rescore_with_new_evidence(session_id)
    row = _get(session_id)
    assert row.status is SessionStatus.COMPLETE
    assert row.status_message == pipeline.RESCORE_FAILED


def test_an_interrupted_run_can_be_removed(client, sample_polygon):
    session_id = _seed(sample_polygon, SessionStatus.PROCESSING, run_liveness.STALE_AFTER_S + 60)
    assert client.delete(f"/api/v1/sessions/{session_id}").status_code == 409  # still running
    run_liveness.sweep()
    detail = client.get(f"/api/v1/sessions/{session_id}").json()
    assert detail["status"] == "failed"
    assert "interrupted" in detail["status_message"]
    assert client.delete(f"/api/v1/sessions/{session_id}").status_code == 204


@pytest.mark.parametrize("stop_after", [0.2])
def test_the_sweeper_runs_at_start_and_stops(db_engine, sample_polygon, stop_after):
    import threading

    session_id = _seed(sample_polygon, SessionStatus.PROCESSING, run_liveness.STALE_AFTER_S + 60)
    stop = threading.Event()
    thread = run_liveness.start_sweeper(stop, every=0.05)
    time.sleep(stop_after)
    stop.set()
    thread.join(timeout=2)
    assert not thread.is_alive()
    assert _get(session_id).status is SessionStatus.FAILED


def test_a_rescore_whose_pdf_fails_keeps_the_new_score_and_says_so(
    db_engine, sample_polygon, monkeypatch
):
    session_id = _seed(sample_polygon, SessionStatus.PENDING, 0)
    pipeline.run_full(session_id)

    def boom(*_args, **_kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(pipeline, "generate_and_store_report", boom)
    pipeline.rescore_with_new_evidence(session_id)
    row = _get(session_id)
    assert row.status is SessionStatus.COMPLETE
    assert row.status_message == pipeline.RESCORED_NO_PDF
    assert row.status_message != pipeline.RESCORE_FAILED
