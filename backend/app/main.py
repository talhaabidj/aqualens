"""FastAPI entry point for AquaLens."""

from __future__ import annotations

import os
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app import __version__
from app.api.v1.endpoints.uploads import router as uploads_router
from app.api.v1.router import api_router
from app.core import telemetry
from app.core.config import get_settings
from app.core.errors import validation_error_handler
from app.core.guard import check_public_deployment
from app.core.logging import configure_logging, get_logger


@asynccontextmanager
async def lifespan(_app: FastAPI):
    configure_logging()
    settings = get_settings()
    check_public_deployment(settings.aqualens_admin_token, os.environ)
    get_logger("app").info(
        "AquaLens %s starting · sample-provider=%s fake-gemini=%s",
        __version__,
        settings.aqualens_use_sample_provider,
        settings.aqualens_fake_gemini,
    )
    # /verified re-runs the science on the bundled scenes and lab samples (about 10 s of CPU,
    # once per process): start it now so the first visitor does not wait for it.
    if settings.aqualens_warm_verified:
        from app.services.verification import snapshots

        threading.Thread(target=snapshots, name="verified-warm-up", daemon=True).start()
    stop = threading.Event()
    if settings.aqualens_sweep_interrupted:
        from app.services.run_liveness import start_sweeper

        start_sweeper(stop)
    yield
    stop.set()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="AquaLens",
        description="AquaLens public REST API: which water to sample first, from Sentinel-2.",
        version=__version__,
        docs_url="/docs",
        redoc_url=None,
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["*"],
        # List endpoints say how many rows there are in all, so a client can page past the first.
        expose_headers=["X-Total-Count"],
        allow_credentials=False,
    )

    app.add_exception_handler(RequestValidationError, validation_error_handler)

    @app.middleware("http")
    async def security_headers(request: Request, call_next) -> Response:  # type: ignore[no-untyped-def]
        response: Response = await call_next(request)
        # JSON, PDFs and uploaded photos are never to be sniffed as HTML or framed by another site.
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        return response

    app.include_router(api_router)
    app.include_router(uploads_router)
    telemetry.configure(
        app
    )  # OTLP traces and metrics, only when OTEL_EXPORTER_OTLP_ENDPOINT is set

    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    # Bloom maps are drawn with an img tag. Field photos are not on this mount.
    bloom_dir = settings.upload_dir / "bloom"
    bloom_dir.mkdir(parents=True, exist_ok=True)
    app.mount("/uploads/bloom", StaticFiles(directory=str(bloom_dir)), name="bloom")

    return app


app = create_app()
