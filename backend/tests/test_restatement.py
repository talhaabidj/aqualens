"""Restatement engine tests (SQLite, synthetic scene, no network)."""

from __future__ import annotations

from datetime import date
from uuid import UUID

import numpy as np
import pytest
from affine import Affine
from rasterio.crs import CRS
from rasterio.warp import transform_geom
from sqlalchemy import update
from sqlmodel import select

from app.core.owner import owner_key_hash
from app.models.restatement import Restatement
from app.models.risk_assessment import RiskAssessment, RiskLevel, Urgency
from app.models.session import MonitoringSession, SessionStatus
from app.models.water_body import WaterBody
from app.science import version as science_version
from app.science.scene import ALL_BANDS, Grid, SceneCut
from app.services import restatement
from tests.conftest import TEST_OWNER_KEY

UTM17 = CRS.from_epsg(32617)
X0, Y0, SIZE = 566_000.0, 4_639_000.0, 40


def _geometry() -> dict:
    ring = [
        [X0, Y0],
        [X0 + SIZE * 10, Y0],
        [X0 + SIZE * 10, Y0 - SIZE * 10],
        [X0, Y0 - SIZE * 10],
        [X0, Y0],
    ]
    return transform_geom(UTM17, "EPSG:4326", {"type": "Polygon", "coordinates": [ring]})


def _cut(scene_id: str, geometry: dict) -> SceneCut:
    water = {"B02": 300, "B03": 400, "B04": 250, "B05": 220, "B08": 80, "B11": 50}
    dn, grids = {}, {}
    for band in ALL_BANDS:
        res = 20.0 if band in {"B05", "B11", "SCL"} else 10.0
        n = SIZE // 2 if res == 20.0 else SIZE
        dn[band] = np.full((n, n), 6 if band == "SCL" else water[band], dtype=np.uint16)
        grids[band] = Grid(shape=(n, n), transform=Affine(res, 0, X0, 0, -res, Y0), crs=UTM17)
    return SceneCut(
        item_id=scene_id,
        properties={"s2:processing_baseline": "03.00"},
        geometry=geometry,
        dn=dn,
        grids=grids,
    )


def _seed(
    db, *, score: float, level: RiskLevel, version: str = "1.0.0", scene_id: str | None = "S2_TEST"
) -> MonitoringSession:
    owned = owner_key_hash(TEST_OWNER_KEY)
    wb = WaterBody(
        name="Test lake", geometry=_geometry(), source="user_drawn", owner_key_hash=owned
    )
    db.add(wb)
    db.commit()
    sess = MonitoringSession(
        water_body_id=wb.id,
        start_date=date(2026, 9, 1),
        end_date=date(2026, 9, 30),
        status=SessionStatus.COMPLETE,
        scene_id=scene_id,
        owner_key_hash=owned,
    )
    db.add(sess)
    db.commit()
    db.add(
        RiskAssessment(
            session_id=sess.id,
            score=score,
            level=level,
            urgency=Urgency.ROUTINE,
            recommendation="old",
            reasoning=f"old score {score}",
            limitations="old",
            contributors={},
            science_version=version,
        )
    )
    db.commit()
    return sess


@pytest.fixture()
def newer_science(monkeypatch):
    """Pretend the public science moved to 1.1.0 (a governed bump)."""
    monkeypatch.setattr(science_version, "SCIENCE_VERSION", "1.1.0")


def test_restates_changed_scores_and_records_old_values(db_session, newer_science):
    sess = _seed(db_session, score=0.90, level=RiskLevel.HIGH)
    _outcomes, summary = restatement.run(db_session, load_cut=_cut, reason="BOA offset applied")
    assert summary["restated"] == 1 and summary["level_changes"]
    row = db_session.exec(select(Restatement)).one()
    assert row.session_id == sess.id and row.old_score == pytest.approx(0.90)
    assert row.old_level == "high" and row.new_level != "high"
    assert row.from_version == "1.0.0" and row.to_version == "1.1.0"
    risk = db_session.exec(select(RiskAssessment)).one()
    assert risk.science_version == "1.1.0"
    assert "0.9" not in risk.reasoning, "restated narrative must not quote the superseded score"
    assert "restated on science 1.1.0" in risk.limitations


def test_dry_run_writes_nothing(db_session, newer_science):
    _seed(db_session, score=0.90, level=RiskLevel.HIGH)
    _, summary = restatement.run(db_session, load_cut=_cut, reason="x", dry_run=True)
    assert summary["restated"] == 1 and summary["dry_run"]
    assert len(db_session.exec(select(Restatement)).all()) == 0
    assert db_session.exec(select(RiskAssessment)).one().science_version == "1.0.0"


def test_unchanged_scores_are_upgraded_without_a_restatement(db_session, newer_science):
    sess = _seed(db_session, score=0.0, level=RiskLevel.LOW)
    new = restatement.score_risk(
        restatement.compute_all(
            restatement.bandstack_from_cut(_cut("S2_TEST", _geometry()))
        ).aggregates
    )
    db_session.exec(
        update(RiskAssessment).where(RiskAssessment.session_id == sess.id).values(score=new.score)
    )
    db_session.commit()
    _, summary = restatement.run(db_session, load_cut=_cut, reason="x")
    assert summary["unchanged"] == 1 and summary["restated"] == 0
    assert db_session.exec(select(RiskAssessment)).one().science_version == "1.1.0"


def test_current_version_and_missing_scene_are_skipped(db_session, newer_science):
    _seed(db_session, score=0.5, level=RiskLevel.MEDIUM, version="1.1.0")
    _seed(db_session, score=0.5, level=RiskLevel.MEDIUM, scene_id=None)
    _, summary = restatement.run(db_session, load_cut=_cut, reason="x")
    assert summary["skipped"] == 2 and summary["restated"] == 0


def test_a_failing_scene_does_not_stop_the_run(db_session, newer_science):
    _seed(db_session, score=0.9, level=RiskLevel.HIGH)

    def broken(scene_id, geometry):
        raise RuntimeError("STAC unavailable")

    outcomes, summary = restatement.run(db_session, load_cut=broken, reason="x")
    assert summary["skipped"] == 1 and "STAC unavailable" in outcomes[0].detail


def test_markdown_summarises_level_transitions(db_session, newer_science):
    _seed(db_session, score=0.90, level=RiskLevel.HIGH)
    outcomes, summary = restatement.run(db_session, load_cut=_cut, reason="x")
    md = restatement.markdown(outcomes, summary)
    assert "Restatement to science 1.1.0" in md and "high →" in md


def test_api_exposes_restatements_publicly(client, db_engine, newer_science):
    from sqlmodel import Session

    with Session(db_engine) as db:
        sess = _seed(db, score=0.90, level=RiskLevel.HIGH)
        restatement.run(
            db, load_cut=_cut, reason="BOA offset applied", release_url="https://example.test/r"
        )
        sid = str(sess.id)
    listing = client.get("/api/v1/restatements").json()
    assert len(listing) == 1 and listing[0]["old_level"] == "high"
    detail = client.get(f"/api/v1/sessions/{sid}").json()
    assert detail["risk"]["science_version"] == "1.1.0"
    assert detail["restatements"][0]["reason"] == "BOA offset applied"
    # The list carries the newest restatement, so a chart or a row can say the result moved.
    item = next(i for i in client.get("/api/v1/sessions").json() if i["id"] == sid)
    assert item["restated"]["from_version"] == "1.0.0"
    assert item["restated"]["to_version"] == "1.1.0"
    assert item["restated"]["old_level"] == "high" and item["restated"]["old_score"] == 0.9
    assert item["restated"]["new_level"] == item["risk_level"]
    # An unscored look publishes no level, so no restatement of one either.
    with Session(db_engine) as db:
        row = db.get(MonitoringSession, UUID(sid))
        assert row is not None
        row.quality = {**(row.quality or {}), "level": "insufficient"}
        db.add(row)
        db.commit()
    item = next(i for i in client.get("/api/v1/sessions").json() if i["id"] == sid)
    assert item["risk_level"] is None and item["restated"] is None


def test_a_restatement_drops_the_agents_summary_and_marks_their_trace(
    client, db_engine, newer_science
):
    """The Reporter wrote for the old numbers; the trace stays as the record, marked superseded."""
    from sqlmodel import Session

    from app.models.agent_trace import AgentTrace

    with Session(db_engine) as db:
        sess = _seed(db, score=0.90, level=RiskLevel.HIGH)
        risk = db.exec(select(RiskAssessment)).one()
        risk.field_brief = {"tone": "avoid", "headline": "Avoid contact: 90 out of 100"}
        db.add(risk)
        db.add(
            AgentTrace(
                session_id=sess.id,
                coordinator_plan={"plan": ["analyst", "reporter"]},
                agent_runs=[{"agent": "reporter", "outputs": {"headline": "Avoid contact"}}],
                total_tokens_in=10,
                total_tokens_out=5,
                total_latency_ms=100,
                gemini_model="gemini-test",
            )
        )
        db.commit()
        restatement.run(db, load_cut=_cut, reason="BOA offset applied")
        sid = str(sess.id)
        assert db.exec(select(RiskAssessment)).one().field_brief is None

    trace = client.get(f"/api/v1/sessions/{sid}/trace").json()
    assert trace["agent_runs"][0]["outputs"]["headline"] == "Avoid contact"  # never rewritten
    superseded = trace["superseded"]
    assert superseded["old_level"] == "high" and superseded["new_level"] != "high"
    assert superseded["old_score"] == 90.0 and superseded["to_version"] == "1.1.0"
    summary = client.get(f"/api/v1/sessions/{sid}").json()["citizen_summary"]
    assert "90 out of 100" not in str(summary)


def test_an_unrestated_trace_is_not_marked(client, db_engine):
    from sqlmodel import Session

    from app.models.agent_trace import AgentTrace

    with Session(db_engine) as db:
        sess = _seed(
            db, score=0.40, level=RiskLevel.MEDIUM, version=science_version.SCIENCE_VERSION
        )
        db.add(
            AgentTrace(
                session_id=sess.id,
                coordinator_plan={},
                agent_runs=[],
                total_tokens_in=0,
                total_tokens_out=0,
                total_latency_ms=0,
                gemini_model="gemini-test",
            )
        )
        db.commit()
        sid = str(sess.id)
    assert client.get(f"/api/v1/sessions/{sid}/trace").json()["superseded"] is None


def test_a_trace_restated_twice_names_the_first_and_the_latest_result(client, db_engine):
    """1.0.0 -> 1.1.0 -> 1.2.0: the agents wrote about the 1.0.0 result; the 1.2.0 one is current."""
    from datetime import timedelta

    from sqlmodel import Session

    from app.models.agent_trace import AgentTrace
    from app.models.base import utcnow

    with Session(db_engine) as db:
        sess = _seed(db, score=0.31, level=RiskLevel.LOW, version="1.2.0")
        written = utcnow() - timedelta(days=10)
        db.add(
            AgentTrace(
                session_id=sess.id,
                coordinator_plan={},
                agent_runs=[],
                total_tokens_in=0,
                total_tokens_out=0,
                total_latency_ms=0,
                gemini_model="gemini-test",
                created_at=written,
                updated_at=written,
            )
        )
        for days_ago, (fv, tv, o, n, ol, nl) in (
            (5, ("1.0.0", "1.1.0", 0.31, 0.54, "low", "medium")),
            (1, ("1.1.0", "1.2.0", 0.54, 0.71, "medium", "high")),
        ):
            db.add(
                Restatement(
                    session_id=sess.id,
                    from_version=fv,
                    to_version=tv,
                    old_score=o,
                    new_score=n,
                    old_level=ol,
                    new_level=nl,
                    reason="test",
                    scene_id="S2_TEST",
                    created_at=utcnow() - timedelta(days=days_ago),
                )
            )
        db.commit()
        sid = str(sess.id)
    s = client.get(f"/api/v1/sessions/{sid}/trace").json()["superseded"]
    assert (s["from_version"], s["old_level"], s["old_score"]) == ("1.0.0", "low", 31.0)
    assert (s["to_version"], s["new_level"], s["new_score"]) == ("1.2.0", "high", 71.0)


def test_a_trace_the_agents_rewrote_after_a_restatement_is_current(client, db_engine):
    from datetime import timedelta

    from sqlmodel import Session

    from app.models.agent_trace import AgentTrace
    from app.models.base import utcnow
    from app.models.session import MonitoringSession
    from app.services import pipeline

    with Session(db_engine) as db:
        sess = _seed(db, score=0.54, level=RiskLevel.MEDIUM, version="1.1.0")
        old = utcnow() - timedelta(days=10)
        db.add(
            AgentTrace(
                session_id=sess.id,
                coordinator_plan={},
                agent_runs=[],
                total_tokens_in=0,
                total_tokens_out=0,
                total_latency_ms=0,
                gemini_model="gemini-test",
                created_at=old,
                updated_at=old,
            )
        )
        db.add(
            Restatement(
                session_id=sess.id,
                from_version="1.0.0",
                to_version="1.1.0",
                old_score=0.31,
                new_score=0.54,
                old_level="low",
                new_level="medium",
                reason="test",
                scene_id="S2_TEST",
                created_at=utcnow() - timedelta(days=5),
            )
        )
        db.commit()
        # the agents explain the assessment again (new evidence): the same row is rewritten
        pipeline._upsert_agent_trace_row(
            db,
            db.get(MonitoringSession, sess.id),
            {"agent_runs": [], "gemini_model": "gemini-test"},
            None,
        )
        sid = str(sess.id)
    assert client.get(f"/api/v1/sessions/{sid}/trace").json()["superseded"] is None
