"""A look with too little clear water has no score: no API, report or planner row publishes one."""

from __future__ import annotations

from sqlmodel import Session

from app.core.database import get_engine
from app.services import planner
from app.services.report_generator import render_report_html
from tests.test_pipeline import _seed_water_body
from tests.test_planner import NOW, _assessment

INSUFFICIENT = {"level": "insufficient", "reasons": ["only 12 clear water pixels"]}


def _unscored(db, wb, days_ago=0, created_offset=0):
    sess = _assessment(db, wb, 70.0, days_ago, created_offset)
    sess.quality = INSUFFICIENT
    db.add(sess)
    db.commit()
    return sess


def test_the_api_publishes_no_level_or_score_for_an_unscored_look(client, sample_polygon):
    with Session(get_engine()) as db:
        wb = _seed_water_body(db, sample_polygon)
        sess_id = str(_unscored(db, wb).id)
    [item] = [s for s in client.get("/api/v1/sessions").json() if s["id"] == sess_id]
    assert (item["risk_level"], item["risk_score"], item["confidence"]) == (
        None,
        None,
        "insufficient",
    )
    detail = client.get(f"/api/v1/sessions/{sess_id}").json()
    assert detail["risk"] is None and detail["quality"]["level"] == "insufficient"
    summary = detail["citizen_summary"]  # the plain-language "not enough clear water" summary
    assert summary is not None and "clear water" in summary["headline"].lower()


def test_the_report_says_there_is_no_score(db_engine, sample_polygon):
    with Session(get_engine()) as db:
        wb = _seed_water_body(db, sample_polygon)
        sess = _unscored(db, wb)
        from sqlmodel import select

        from app.models.risk_assessment import RiskAssessment

        risk = db.exec(select(RiskAssessment).where(RiskAssessment.session_id == sess.id)).one()
        html = render_report_html(session=sess, water_body=wb, indices=[], evidence=[], risk=risk)
    assert "Not enough clear water to score" in html
    assert "only 12 clear water pixels" in html
    assert "/100<" not in html and 'class="risk-pill' not in html


def test_the_planner_gives_an_unscored_look_no_score_and_ignores_it_in_the_spread(
    db_engine, sample_polygon
):
    with Session(get_engine()) as db:
        wb = _seed_water_body(db, sample_polygon)
        for i, score in enumerate([20.0, 60.0, 40.0]):
            _assessment(db, wb, score, 0, created_offset=i)
        _unscored(db, wb, created_offset=3)  # the latest look saw too little clear water
        [row] = planner.plan(db, now=NOW)["priorities"]
    assert row["score"] is None and row["level"] == "insufficient"
    assert row["p_other_band"] == round(planner.P_NO_ANSWER, 3)
    assert row["sigma"] == 20.0  # from the three scored looks, not the unscored one
    assert row["reason"].startswith("The satellite saw too little clear water")
