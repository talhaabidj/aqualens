"""OpenTelemetry traces and metrics, exported over OTLP/HTTP when a collector is configured.

Off unless ``OTEL_EXPORTER_OTLP_ENDPOINT`` is set (GitLab Observability, or any OTLP collector).
Then every HTTP request becomes a span with its route and status, each assessment stage a child
span, and these metrics are exported every 60 s:

- ``http.server.request.duration`` (s, histogram) by route, method and status;
- ``aqualens.assessments`` (counter) by confidence level and risk level: the science's health
  signal. A rising share of ``insufficient`` means the provider's scenes stopped giving a clear
  view (cloud season, a format change), not that the water changed;
- ``aqualens.assessment.duration`` (s, histogram) by outcome.

Standard ``OTEL_*`` variables configure the exporter (headers, timeouts, ``OTEL_SERVICE_NAME``).
Without a collector the OpenTelemetry API is a no-op, so calls cost nothing.
"""

from __future__ import annotations

import os
import time
from collections.abc import Awaitable, Callable, Mapping

from fastapi import FastAPI, Request, Response
from opentelemetry import metrics, trace

from app import __version__

tracer = trace.get_tracer("aqualens")
meter = metrics.get_meter("aqualens")

REQUEST_DURATION = meter.create_histogram(
    "http.server.request.duration", unit="s", description="HTTP request duration"
)
ASSESSMENTS = meter.create_counter(
    "aqualens.assessments", unit="{assessment}", description="Completed assessments"
)
ASSESSMENT_DURATION = meter.create_histogram(
    "aqualens.assessment.duration", unit="s", description="Assessment wall time"
)

_configured = False


def resource_attributes(env: Mapping[str, str]) -> dict[str, str]:
    """Resource attributes GitLab Observability uses to link telemetry to the project and commit.

    ``service.version`` is the deployed commit (``AQUALENS_REVISION``) when known, so a trace or error
    points at the exact code; ``gitlab.project.id`` links it to the project for GitLab Duo.
    """
    attributes = {
        "service.name": env.get("OTEL_SERVICE_NAME", "aqualens-api"),
        "service.version": env.get("AQUALENS_REVISION") or __version__,
        "aqualens.version": __version__,
        "deployment.environment.name": env.get("AQUALENS_ENVIRONMENT", "development"),
    }
    if project_id := env.get("GITLAB_PROJECT_ID"):
        attributes["gitlab.project.id"] = project_id
    if project_name := env.get("GITLAB_PROJECT_NAME"):
        attributes["gitlab.project.name"] = project_name
    return attributes


def configure(app: FastAPI) -> bool:
    """Install the OTLP exporters and the request middleware; True when telemetry is on."""
    global _configured
    if _configured or not os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT"):
        return False
    from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.sdk.metrics import MeterProvider
    from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    resource = Resource.create(resource_attributes(os.environ))
    provider = TracerProvider(resource=resource)
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
    trace.set_tracer_provider(provider)
    reader = PeriodicExportingMetricReader(OTLPMetricExporter(), export_interval_millis=60_000)
    metrics.set_meter_provider(MeterProvider(resource=resource, metric_readers=[reader]))
    instrument(app)
    _configured = True
    return True


def instrument(app: FastAPI) -> None:
    """A span and a duration measurement for every request (route template, not the raw path)."""

    @app.middleware("http")
    async def _telemetry(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        start = time.perf_counter()
        with tracer.start_as_current_span(f"{request.method} http") as span:
            response = await call_next(request)
            route = getattr(request.scope.get("route"), "path", "unmatched")
            span.update_name(f"{request.method} {route}")
            span.set_attribute("http.request.method", request.method)
            span.set_attribute("http.route", route)
            span.set_attribute("http.response.status_code", response.status_code)
            REQUEST_DURATION.record(
                time.perf_counter() - start,
                {
                    "http.route": route,
                    "http.request.method": request.method,
                    "http.response.status_code": response.status_code,
                },
            )
            return response


def record_assessment(
    confidence: str | None, level: str | None, seconds: float, outcome: str
) -> None:
    """One finished assessment, for the science health metrics."""
    if outcome == "complete":
        ASSESSMENTS.add(1, {"confidence": confidence or "unknown", "level": level or "none"})
    ASSESSMENT_DURATION.record(seconds, {"outcome": outcome})
