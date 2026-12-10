"""OpenTelemetry: off without a collector; with one, request spans, assessment spans and the
science health metric (assessments by confidence) are recorded. In-memory exporters only."""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from opentelemetry import metrics, trace
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import InMemoryMetricReader
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from app.core import telemetry

SPANS = InMemorySpanExporter()
READER = InMemoryMetricReader()


@pytest.fixture(scope="module", autouse=True)
def _providers():
    """Install in-memory providers once (OpenTelemetry allows one global provider per process)."""
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(SPANS))
    trace.set_tracer_provider(provider)
    metrics.set_meter_provider(MeterProvider(metric_readers=[READER]))
    yield


def _points(name: str) -> list:
    data = READER.get_metrics_data()
    return [
        point
        for rm in (data.resource_metrics if data else [])
        for sm in rm.scope_metrics
        for metric in sm.metrics
        if metric.name == name
        for point in metric.data.data_points
    ]


def test_without_a_collector_nothing_is_configured(monkeypatch):
    monkeypatch.delenv("OTEL_EXPORTER_OTLP_ENDPOINT", raising=False)
    assert telemetry.configure(FastAPI()) is False


def test_resource_links_telemetry_to_the_gitlab_project_and_commit():
    env = {
        "AQUALENS_REVISION": "4e191f1abc",
        "AQUALENS_ENVIRONMENT": "production",
        "GITLAB_PROJECT_ID": "87574631",
        "GITLAB_PROJECT_NAME": "aqualens",
    }
    attributes = telemetry.resource_attributes(env)
    assert attributes["service.name"] == "aqualens-api"
    assert attributes["service.version"] == "4e191f1abc"
    assert attributes["deployment.environment.name"] == "production"
    assert attributes["gitlab.project.id"] == "87574631"
    assert attributes["gitlab.project.name"] == "aqualens"
    local = telemetry.resource_attributes({})
    assert local["service.version"] == local["aqualens.version"]
    assert local["deployment.environment.name"] == "development"
    assert "gitlab.project.id" not in local


def test_requests_become_spans_named_by_route_with_a_duration():
    SPANS.clear()
    app = FastAPI()

    @app.get("/water-bodies/{wb}")
    def one(wb: str) -> dict:
        return {"wb": wb}

    telemetry.instrument(app)
    assert TestClient(app).get("/water-bodies/rawal").status_code == 200
    span = next(s for s in SPANS.get_finished_spans() if s.name.startswith("GET"))
    assert span.name == "GET /water-bodies/{wb}"  # the route template, not the raw path
    assert span.attributes["http.response.status_code"] == 200
    routes = {p.attributes["http.route"] for p in _points("http.server.request.duration")}
    assert "/water-bodies/{wb}" in routes


def test_an_assessment_records_stage_spans_and_the_confidence_metric(db_engine, sample_polygon):
    from sqlmodel import Session

    from app.core.database import get_engine
    from app.services.pipeline import run_full
    from tests.test_pipeline import _seed_session, _seed_water_body

    SPANS.clear()
    with Session(get_engine()) as db:
        session_id = _seed_session(db, _seed_water_body(db, sample_polygon)).id
    run_full(session_id)
    names = {s.name for s in SPANS.get_finished_spans()}
    assert {"assessment", "assessment.imagery", "assessment.indices",
            "assessment.score_and_explain", "assessment.report"} <= names  # fmt: skip
    counted = _points("aqualens.assessments")
    assert counted and all("confidence" in p.attributes for p in counted)
    durations = _points("aqualens.assessment.duration")
    assert any(p.attributes["outcome"] == "complete" for p in durations)
