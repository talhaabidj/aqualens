"""FastAPI entry point for AquaLens."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.api.v1.endpoints.uploads import router as uploads_router
from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.logging import configure_logging, get_logger


@asynccontextmanager
async def lifespan(_app: FastAPI):
    configure_logging()
    settings = get_settings()
    get_logger("app").info(
        "AquaLens %s starting · sample-provider=%s fake-gemini=%s",
        __version__,
        settings.aqualens_use_sample_provider,
        settings.aqualens_fake_gemini,
    )
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="AquaLens",
        description="Autonomous freshwater monitoring agent — public REST API.",
        version=__version__,
        docs_url="/docs",
        redoc_url=None,
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["*"],
        allow_credentials=False,
    )

    app.include_router(api_router)
    app.include_router(uploads_router)

    settings.upload_dir.mkdir(parents=True, exist_ok=True)

    return app


app = create_app()
