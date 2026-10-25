"""Per-assessment footprint receipt: estimator, trace accounting, pipeline integration."""

from __future__ import annotations

from dataclasses import asdict
from datetime import UTC, datetime, timedelta

import pytest
from sqlmodel import Session, select

from app.core.database import get_engine
from app.green import coefficients as c
from app.green.digest import footprint_digest
from app.green.footprint import LlmUsage, Measurement, estimate
from app.green.record import llm_usage
from app.models.agent_trace import AgentTrace
from app.models.footprint import AssessmentFootprint
from app.services.pipeline import run_full
from tests.test_pipeline import _seed_session, _seed_water_body

AGENTIC = Measurement(
    cpu_seconds=6.0,
    wall_seconds=57.0,
    llm=(
        LlmUsage("gemini-2.5-flash", 3, 6000, 600),
        LlmUsage("gemini-3.5-flash-lite", 7, 36500, 1100),
    ),
)


def test_receipt_is_reproducible_and_ordered():
    a = estimate(AGENTIC, "us-west1", "session-1")
    b = estimate(AGENTIC, "us-west1", "session-1")
    assert a.as_dict() == b.as_dict()
    for iv in (a.co2e_g, a.energy_wh, a.water_ml):
        assert 0 < iv.p5 < iv.median < iv.p95
    assert a.llm_calls == 10 and a.llm_tokens == 44200


def test_llm_calls_dominate_and_scale():
    with_llm = estimate(AGENTIC, "us-west1", "s")
    no_llm = estimate(Measurement(cpu_seconds=6.0, wall_seconds=57.0), "us-west1", "s")
    assert with_llm.llm_co2e_g > 10 * with_llm.compute_co2e_g
    assert no_llm.co2e_g.median < with_llm.co2e_g.median / 10
    assert no_llm.llm_calls == 0 and no_llm.llm_tokens == 0


def test_the_imagery_bytes_are_charged_and_a_window_is_far_below_a_tile():
    """A 1.3 km square decodes about 138 KB (median of the 20 reference cuts); the seven files of one
    scene are 1,291.9 MB (S2B 2026-10-21 T43SCT, sizes read from the provider)."""
    cached = estimate(Measurement(cpu_seconds=1.0, wall_seconds=10.0), "us-west1", "s")
    window = estimate(
        Measurement(
            cpu_seconds=1.0,
            wall_seconds=10.0,
            provider_bytes=138_000 + 7 * c.COG_HEADER_BYTES,
        ),
        "us-west1",
        "s",
    )
    tile = estimate(
        Measurement(cpu_seconds=1.0, wall_seconds=10.0, provider_bytes=1_291_900_000),
        "us-west1",
        "s",
    )
    assert cached.transfer_co2e_g == 0 and cached.provider_bytes == 0
    # About 10-30 mg: the SWDM per-GB figures are top-down averages, so a quarter of a megabyte
    # already shows; the whole tile would be grams.
    assert 0.005 < window.transfer_co2e_g < 0.05
    assert tile.transfer_co2e_g > 4_000 * window.transfer_co2e_g
    assert (
        tile.co2e_g.median > cached.co2e_g.median
        and window.energy_wh.median > cached.energy_wh.median
    )
    assert c.TRANSFER_KWH_PER_GB.source in window.sources
    assert window.as_dict()["provider_bytes"] == 138_000 + 7 * c.COG_HEADER_BYTES


def test_cleaner_grid_lowers_compute_emissions():
    paris = estimate(AGENTIC, "europe-west9", "s")
    virginia = estimate(AGENTIC, "us-east1", "s")
    assert paris.compute_co2e_g < virginia.compute_co2e_g / 20  # 16 vs 579 g/kWh


def test_unknown_region_and_sources():
    with pytest.raises(ValueError):
        estimate(AGENTIC, "mars-1", "s")
    receipt = estimate(AGENTIC, "us-west1", "s")
    assert c.GRID_SOURCE in receipt.sources and len(receipt.sources) >= 6


def test_unknown_tokens_are_not_invented():
    r = estimate(
        Measurement(1.0, 5.0, llm=(LlmUsage("gemini-2.5-flash", 1, None, None),)),
        "us-west1",
        "s",
    )
    assert r.llm_calls == 1 and r.llm_tokens is None


def test_llm_usage_reads_models_calls_and_legacy_traces(db_engine, sample_polygon):
    with Session(get_engine()) as db:
        sess = _seed_session(db, _seed_water_body(db, sample_polygon))
        db.add(
            AgentTrace(
                session_id=sess.id,
                coordinator_plan={},
                agent_runs=[
                    {
                        "agent": "coordinator",
                        "model": "gemini-2.5-flash",
                        "llm_calls": 1,
                        "tokens_in": 800,
                        "tokens_out": 300,
                    },
                    {
                        "agent": "historian",
                        "model": "gemini-3.5-flash-lite",
                        "llm_calls": 5,
                        "tokens_in": 30000,
                        "tokens_out": 700,
                    },
                    {
                        "agent": "reporter",
                        "tokens_in": 2700,
                        "tokens_out": 380,
                    },  # legacy record
                    {"agent": "scout", "tokens_in": 0, "tokens_out": 0},
                ],
                total_tokens_in=33500,
                total_tokens_out=1380,
                total_latency_ms=1,
                gemini_model="gemini-2.5-flash",
            )
        )
        db.commit()
        usage = {u.model: u for u in llm_usage(db, sess)}
    assert usage["gemini-3.5-flash-lite"].calls == 5
    assert (
        usage["gemini-2.5-flash"].calls == 2
    )  # coordinator + legacy reporter (falls back to trace model)
    assert usage["gemini-2.5-flash"].tokens_in == 3500


def test_pipeline_stores_a_receipt(db_engine, sample_polygon):
    with Session(get_engine()) as db:
        sess = _seed_session(db, _seed_water_body(db, sample_polygon))
        session_id = sess.id
    run_full(session_id)
    with Session(get_engine()) as db:
        row = db.exec(
            select(AssessmentFootprint).where(AssessmentFootprint.session_id == session_id)
        ).one()
    assert row.co2e_g > 0 and row.region == "us-west1"
    assert row.receipt["wall_seconds"] > 0 and row.receipt["method_version"] == c.METHOD_VERSION


def test_session_detail_exposes_the_receipt(client, sample_polygon):
    with Session(get_engine()) as db:
        sess = _seed_session(db, _seed_water_body(db, sample_polygon))
        session_id = sess.id
    run_full(session_id)
    body = client.get(f"/api/v1/sessions/{session_id}").json()
    fp = body["footprint"]
    assert fp["co2e_g"]["p5"] <= fp["co2e_g"]["median"] <= fp["co2e_g"]["p95"]
    assert fp["region"] == "us-west1" and fp["sources"]


def test_verified_digest_is_null_without_receipts(client):
    assert client.get("/api/v1/verified").json()["footprint"] is None


def test_verified_digest_aggregates_receipts(client, sample_polygon):
    heavy = estimate(AGENTIC, "us-west1", "heavy")
    lean = estimate(
        Measurement(3.0, 60.0, llm=(LlmUsage("gemini-2.5-flash", 5, 13000, 1300),)),
        "us-west1",
        "lean",
    )
    t0 = datetime(2026, 10, 1, tzinfo=UTC)
    with Session(get_engine()) as db:
        wb = _seed_water_body(db, sample_polygon)
        for i, receipt in enumerate([heavy, heavy, lean]):
            sess = _seed_session(db, wb)
            db.add(
                AssessmentFootprint(
                    session_id=sess.id,
                    co2e_g=receipt.co2e_g.median,
                    energy_wh=receipt.energy_wh.median,
                    water_ml=receipt.water_ml.median,
                    region=receipt.region,
                    method_version=receipt.method_version,
                    receipt=asdict(receipt),
                    created_at=t0 + timedelta(days=i),
                )
            )
        db.commit()

        windowed = footprint_digest(db, recent=2)
    assert windowed["assessments"] == 3 and windowed["window"] == 2
    assert windowed["total_co2e_g"] == pytest.approx(2 * heavy.co2e_g.median + lean.co2e_g.median)
    # The window holds the two newest receipts, oldest first.
    assert [p["co2e_g"] for p in windowed["recent"]] == [
        heavy.co2e_g.median,
        lean.co2e_g.median,
    ]
    assert windowed["median_llm_tokens"] == (heavy.llm_tokens + lean.llm_tokens) // 2

    body = client.get("/api/v1/verified").json()["footprint"]
    assert body["assessments"] == 3 and len(body["recent"]) == 3
    assert body["p10_co2e_g"] <= body["median_co2e_g"] == heavy.co2e_g.median <= body["p90_co2e_g"]
    assert 0.9 < body["llm_share"] < 1.0 and body["region"] == "us-west1"
