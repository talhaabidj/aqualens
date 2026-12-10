"""Sampling-priority planner: value-of-information ranking of where to sample first."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from sqlmodel import Session

from app.core.database import get_engine
from app.core.owner import owner_key_hash
from app.models.risk_assessment import RiskAssessment, RiskLevel, Urgency
from app.models.session import MonitoringSession, SessionStatus
from app.services import planner
from tests.conftest import TEST_OWNER_KEY
from tests.test_pipeline import _seed_water_body

NOW = datetime(2026, 10, 14, tzinfo=UTC)


@pytest.mark.parametrize(
    ("score", "sigma", "expected"),
    [
        (33.0, 8.0, 0.5),  # on a threshold: a coin flip
        (49.5, 8.0, 0.039),  # mid-band: both edges ~2 sigma away
        (5.0, 8.0, 0.0002),  # deep in the open-ended low band
        (95.0, 8.0, 0.0001),  # deep in the open-ended high band
    ],
)
def test_probability_of_another_band(score, sigma, expected):
    assert planner.p_other_band(score, sigma) == pytest.approx(expected, abs=0.002)


def test_uncertainty_grows_with_staleness_and_spread():
    assert planner.sigma_for([], 0) == planner.SIGMA_DEFAULT
    assert planner.sigma_for([], 30) == pytest.approx(
        (planner.SIGMA_DEFAULT**2 + (planner.DRIFT_PER_DAY * 30) ** 2) ** 0.5
    )
    assert planner.sigma_for([50, 50, 50], 0) == planner.SIGMA_MIN  # stable history, fresh look
    assert planner.sigma_for([20, 40, 60], 0) == pytest.approx(20.0)


def test_a_wide_confidence_interval_widens_sigma_but_a_narrow_one_never_narrows_it():
    wide = (20.0, 20.0 + 2 * planner.Z90 * 40.0)  # 90 % interval implying sigma = 40
    assert planner.sigma_for([], 0, wide) == pytest.approx(40.0)
    assert planner.sigma_for([], 0, (30.0, 31.0)) == planner.SIGMA_DEFAULT


def test_no_answer_reason_says_a_sample_is_the_only_answer():
    text = planner.no_answer_reason(3, drinking_water=True)
    assert "too little clear water" in text and "3 days ago" in text and "weight 2" in text


def test_reason_names_the_nearest_threshold_and_the_age():
    assert planner.reason(31.0, 12) == (
        "Score 31 is 2 points below the medium-risk threshold (33); last satellite look 12 days ago."
    )
    assert planner.reason(67.0, 0).endswith(
        "1 point above the high-risk threshold (66); seen by satellite today."
    )


def _assessment(db, wb, score, days_ago, created_offset=0):
    sess = MonitoringSession(
        water_body_id=wb.id,
        start_date=(NOW - timedelta(days=days_ago + 10)).date(),
        end_date=(NOW - timedelta(days=days_ago)).date(),
        status=SessionStatus.COMPLETE,
        scene_capture_date=NOW - timedelta(days=days_ago),
        created_at=NOW - timedelta(days=days_ago) + timedelta(minutes=created_offset),
        owner_key_hash=owner_key_hash(TEST_OWNER_KEY),
    )
    db.add(sess)
    db.commit()
    level = RiskLevel.LOW if score < 33 else RiskLevel.MEDIUM if score < 66 else RiskLevel.HIGH
    db.add(RiskAssessment(session_id=sess.id, score=score / 100, level=level, urgency=Urgency.ROUTINE,
                          recommendation="r", reasoning="w", limitations="l"))  # fmt: skip
    db.commit()
    return sess


def test_plan_ranks_by_value_of_information_and_weights(db_engine, sample_polygon):
    with Session(get_engine()) as db:
        near_edge = _seed_water_body(db, sample_polygon)
        clear_low = _seed_water_body(db, sample_polygon)
        stale_mid = _seed_water_body(db, sample_polygon)
        _assessment(db, near_edge, 31.0, 0)
        _assessment(db, clear_low, 8.0, 0)
        _assessment(db, stale_mid, 50.0, 120)
        result = planner.plan(db, now=NOW)
        names = [p["water_body_id"] for p in result["priorities"]]
        # 120 days without a look (sigma ~42) outweighs sitting 2 points under a threshold today.
        assert names == [str(stale_mid.id), str(near_edge.id), str(clear_low.id)]
        assert result["water_bodies_considered"] == 3 and "note" in result["assumptions"]

        weighted = planner.plan(db, weights={clear_low.id: 1000.0}, now=NOW)
        assert weighted["priorities"][0]["water_body_id"] == str(clear_low.id)


def test_plan_uses_the_latest_assessment_and_the_spread_of_history(db_engine, sample_polygon):
    with Session(get_engine()) as db:
        wb = _seed_water_body(db, sample_polygon)
        for i, score in enumerate([20.0, 60.0, 40.0]):
            latest = _assessment(db, wb, score, 0, created_offset=i)
        [row] = planner.plan(db, now=NOW)["priorities"]
    assert row["session_id"] == str(latest.id) and row["score"] == 40.0
    assert row["sigma"] == 20.0


def test_endpoints(client, sample_polygon):
    with Session(get_engine()) as db:
        wb = _seed_water_body(db, sample_polygon)
        _assessment(db, wb, 34.0, 3)
        wb_id = str(wb.id)
    body = client.get("/api/v1/planner?limit=5").json()
    assert (
        body["priorities"][0]["level"] == "medium" and 0 < body["priorities"][0]["p_other_band"] < 1
    )
    posted = client.post("/api/v1/planner", json={"weights": {wb_id: 2.0}, "limit": 5}).json()
    assert posted["priorities"][0]["weight"] == 2.0


def test_drinking_water_sources_weigh_double_unless_overridden(db_engine, sample_polygon):
    with Session(get_engine()) as db:
        tap = _seed_water_body(db, sample_polygon)
        tap.drinking_water_source = True
        db.add(tap)
        db.commit()
        other = _seed_water_body(db, sample_polygon)
        _assessment(db, tap, 25.0, 0)  # further from the threshold than `other` ...
        _assessment(db, other, 29.0, 0)
        plan = planner.plan(db, now=NOW)
        first, second = plan["priorities"]
        # ... but a band error at a drinking-water source counts twice.
        assert first["water_body_id"] == str(tap.id) and first["weight"] == 2.0
        assert first["drinking_water_source"] and not second["drinking_water_source"]
        assert first["reason"].endswith("drinking-water source, weight 2.")
        assert plan["assumptions"]["drinking_water_weight"] == planner.DRINKING_WATER_WEIGHT
        assert planner.plan(db, weights={tap.id: 1.0}, now=NOW)["priorities"][0]["weight"] == 1.0


def test_an_outline_on_land_is_not_a_place_to_sample(db_engine, sample_polygon):
    """No clear water because of cloud is worth a sample; an outline drawn on land is not."""
    from app.models.session import AOIType

    with Session(get_engine()) as db:
        cloudy_lake = _seed_water_body(db, sample_polygon)
        land_square = _seed_water_body(db, sample_polygon)
        for wb, aoi in ((cloudy_lake, AOIType.WATER), (land_square, AOIType.LAND)):
            sess = _assessment(db, wb, 40.0, 3)
            sess.quality = {"level": "insufficient"}
            sess.aoi_type = aoi
            db.add(sess)
        db.commit()
        ids = [p["water_body_id"] for p in planner.plan(db, now=NOW)["priorities"]]
        assert ids == [str(cloudy_lake.id)]


def test_a_mostly_land_outline_with_clear_water_is_a_place_to_sample(db_engine, sample_polygon):
    """Only an outline's water is scored: a wide box around a lake was measured, so it counts."""
    from app.models.session import AOIType

    with Session(get_engine()) as db:
        wide_box = _seed_water_body(db, sample_polygon)
        sess = _assessment(db, wide_box, 40.0, 3)
        sess.quality = {"level": "high"}
        sess.aoi_type = AOIType.LAND
        db.add(sess)
        db.commit()
        ids = [p["water_body_id"] for p in planner.plan(db, now=NOW)["priorities"]]
        assert ids == [str(wide_box.id)]
