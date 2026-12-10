"""Smoke test for PDF rendering."""

from __future__ import annotations

from datetime import UTC, datetime

from app.models.evidence import FieldEvidence, Odor, WaterColor
from app.models.risk_assessment import RiskAssessment, RiskLevel, Urgency
from app.models.session import MonitoringSession, SessionStatus
from app.models.spectral_index import IndexName, SpectralIndex
from app.models.water_body import WaterBody
from app.services.report_generator import render_report_html, render_report_pdf


def _fixtures():
    wb = WaterBody(
        name="Renderer Lake",
        description="Used by the PDF smoke test",
        geometry={
            "type": "Polygon",
            "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 1], [0, 0]]],
        },
        centroid={"type": "Point", "coordinates": [0.5, 0.5]},
        area_km2=8.3,
        source="test",
    )
    sess = MonitoringSession(
        water_body_id=wb.id,
        start_date=datetime.now(UTC).date(),
        end_date=datetime.now(UTC).date(),
        max_cloud_cover=25.0,
        status=SessionStatus.COMPLETE,
        scene_id="S2A-TEST",
        scene_capture_date=datetime.now(UTC),
        scene_cloud_cover=12.4,
        scene_provider="aqualens-sample",
    )
    indices = [
        SpectralIndex(
            session_id=sess.id,
            name=name,
            value=0.21,
            min_value=-0.1,
            max_value=0.5,
            stddev=0.05,
            interpretation="elevated chlorophyll",
            bands=["B05", "B04"],
            sample_count=120,
        )
        for name in IndexName
    ]
    risk = RiskAssessment(
        session_id=sess.id,
        score=0.61,
        level=RiskLevel.MEDIUM,
        urgency=Urgency.ELEVATED,
        recommendation="Send a sampling team within seven days.",
        reasoning="NDCI and NDTI are both elevated; field evidence reinforces a bloom-onset hypothesis.",
        limitations="Advisory only — confirm with laboratory testing.",
        contributors={"ndci": 0.18, "ndti": 0.12},
    )
    evidence = [
        FieldEvidence(
            session_id=sess.id,
            water_color=WaterColor.GREEN,
            odor=Odor.MUSTY,
            algae_present=True,
            dead_fish_count=2,
            rainfall_mm=4.5,
            complaints_count=1,
            notes="Visible scum along the north shore at 09:30.",
        )
    ]
    return wb, sess, indices, evidence, risk


def test_render_html_contains_risk_level():
    wb, sess, indices, evidence, risk = _fixtures()
    html = render_report_html(
        session=sess, water_body=wb, indices=indices, evidence=evidence, risk=risk
    )
    assert "MEDIUM" in html
    assert "Send a sampling team" in html
    assert "Sentinel-2" in html


def test_render_pdf_returns_pdf_bytes():
    wb, sess, indices, evidence, risk = _fixtures()
    html = render_report_html(
        session=sess, water_body=wb, indices=indices, evidence=evidence, risk=risk
    )
    pdf = render_report_pdf(html)
    assert pdf.startswith(b"%PDF")
    assert len(pdf) > 5_000


def test_a_low_look_with_a_large_patch_at_the_alert_level_adds_a_line_and_keeps_the_level():
    wb, sess, indices, evidence, risk = _fixtures()
    risk.level = RiskLevel.LOW
    sess.bloom = {"pixels": 1000, "share_above_12": 0.3847, "share_above_24": 0.0}
    html = render_report_html(
        session=sess, water_body=wb, indices=indices, evidence=evidence, risk=risk
    )
    assert "Patches of this water reach the WHO alert level (38 % of the water scored)" in html
    assert '<span class="risk-pill low">LOW</span>' in html  # the level is kept
    # The summary says so too, instead of "No warning signs today".
    assert "Low overall, with algae patches" in html
    assert "No warning signs today" not in html
    sess.bloom = {"pixels": 1000, "share_above_12": 0.05, "share_above_24": 0.0}
    html = render_report_html(
        session=sess, water_body=wb, indices=indices, evidence=evidence, risk=risk
    )
    assert "of this water reach" not in html
    assert "No warning signs today" in html


def test_medium_and_high_looks_get_no_patch_line():
    # Their level already says the water is at the alert level; "patches" would understate it.
    wb, sess, indices, evidence, risk = _fixtures()
    sess.bloom = {"pixels": 1000, "share_above_12": 1.0, "share_above_24": 0.4}
    for level in (RiskLevel.MEDIUM, RiskLevel.HIGH):
        risk.level = level
        html = render_report_html(
            session=sess, water_body=wb, indices=indices, evidence=evidence, risk=risk
        )
        assert "of this water reach" not in html


def test_the_patch_line_says_most_from_half_the_water_and_rounds_half_up():
    from app.services import bloom

    assert "Patches of this water reach the WHO alert level (39 %" in (
        bloom.patch_warning(0.385, "low") or ""
    )
    assert "(10 % of the water scored)" in (bloom.patch_warning(0.1, "low") or "")
    assert bloom.patch_warning(0.0999, "low") is None
    assert "Most of this water reaches the WHO alert level (50 %" in (
        bloom.patch_warning(0.495, "low") or ""
    )
    assert "Patches of this water reach the WHO alert level (49 %" in (
        bloom.patch_warning(0.494, "low") or ""
    )
    assert bloom.patch_warning(0.9, "medium") is None
    assert bloom.patch_warning(0.9, None) is None


def test_no_patch_line_where_the_report_gives_no_verdict():
    wb, sess, indices, evidence, risk = _fixtures()
    risk.level = RiskLevel.LOW
    sess.bloom = {"pixels": 1000, "share_above_12": 0.5, "share_above_24": 0.2}
    sess.quality = {"level": "insufficient"}
    html = render_report_html(
        session=sess, water_body=wb, indices=indices, evidence=evidence, risk=risk
    )
    assert "of this water reach" not in html


def test_the_report_names_its_science_version_chlorophyll_and_confidence():
    wb, sess, indices, evidence, risk = _fixtures()
    risk.science_version = "1.1.0"
    sess.quality = {"level": "high", "chla_ug_l": 11.99, "reasons": []}
    sess.scene_capture_date = datetime(2026, 10, 24, 5, 59, 19, 24000, tzinfo=UTC)
    html = render_report_html(
        session=sess, water_body=wb, indices=indices, evidence=evidence, risk=risk
    )
    assert "science v1.1.0" in html
    # Rounded down, so 11.99 does not read "12" beside "below the WHO alert levels".
    assert "≈ 11.9 µg/L" in html and "below the WHO alert levels" in html
    assert "<strong>Confidence</strong> high" in html
    assert "<td>2026-10-24 05:59 UTC</td>" in html
    # The glossary describes the 1.1.0 water test and score, not the May ones.
    assert "from green and near-infrared light" in html
    assert "near-infrared and short-wave infrared light" not in html
    assert "combining the indices and any field evidence" not in html


def test_no_chlorophyll_or_confidence_line_without_a_verdict():
    wb, sess, indices, evidence, risk = _fixtures()
    sess.quality = {"level": "insufficient", "chla_ug_l": 30.0, "reasons": ["too little water"]}
    html = render_report_html(
        session=sess, water_body=wb, indices=indices, evidence=evidence, risk=risk
    )
    assert "µg/L,\n" not in html and "<strong>Chlorophyll-a</strong> ≈" not in html
    assert "<strong>Confidence</strong>" not in html


def test_the_coordinator_row_is_printed_once(db_engine):
    from sqlmodel import Session

    from app.models.agent_trace import AgentTrace
    from app.services.report_generator import _summarise_agent_trace

    wb, sess, _indices, _evidence, risk = _fixtures()
    with Session(db_engine) as db:
        db.add(wb)
        db.add(sess)
        trace = AgentTrace(
            session_id=sess.id,
            coordinator_plan={"plan": ["scout", "analyst"], "rationale": "fresh water body"},
            agent_runs=[
                {"agent": "coordinator", "outputs": {"plan": ["scout", "analyst"]}},
                {"agent": "scout", "outputs": {}},
            ],
            total_tokens_in=10,
            total_tokens_out=5,
            total_latency_ms=100,
            gemini_model="gemini-test",
        )
        db.add(trace)
        db.commit()
        risk.agent_trace_id = trace.id
    summary = _summarise_agent_trace(risk)
    assert summary is not None
    labels = [step["label"] for step in summary["steps"]]  # type: ignore[index]
    assert labels.count("Coordinator") == 1 and "Scout" in labels


def test_the_score_guide_says_when_the_assessment_was_scored_with_other_rules():
    from app.science.version import SCIENCE_VERSION

    wb, sess, indices, evidence, risk = _fixtures()
    risk.science_version = SCIENCE_VERSION
    html = render_report_html(
        session=sess, water_body=wb, indices=indices, evidence=evidence, risk=risk
    )
    assert "The level follows the chlorophyll-a estimate" in html
    risk.science_version = "1.0.0"
    html = render_report_html(
        session=sess, water_body=wb, indices=indices, evidence=evidence, risk=risk
    )
    assert "The level follows the chlorophyll-a estimate" not in html
    assert f"This guide describes science v{SCIENCE_VERSION}" in html
    assert "science v1.0.0, whose rules differ" in html
    assert "213 lab samples" not in html  # no fixed lab figures that can go stale
