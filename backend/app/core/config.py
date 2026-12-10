"""Application configuration loaded from environment variables."""

from __future__ import annotations

import logging
from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]
LOGGER = logging.getLogger(__name__)

# Model ids Google has retired (they now return 404). A deployment whose environment still names
# one is upgraded to the replacement with a warning, instead of failing or degrading silently.
RETIRED_MODELS: dict[str, str] = {
    "text-embedding-004": "gemini-embedding-2",
    "text-embedding-005": "gemini-embedding-2",
    "embedding-001": "gemini-embedding-2",
    "gemini-1.5-flash": "gemini-2.5-flash",
    "gemini-1.5-pro": "gemini-2.5-flash",
    "gemini-2.0-flash": "gemini-2.5-flash",
    "gemini-2.0-flash-lite": "gemini-3.5-flash-lite",
}
ROOT_ENV_FILE = REPO_ROOT / ".env"


class Settings(BaseSettings):
    """Settings for the AquaLens backend.

    All values are loaded from environment variables. See
    ``/.env.example`` at the repository root for the canonical list.
    """

    model_config = SettingsConfigDict(
        env_file=str(ROOT_ENV_FILE),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    database_url: str = Field(
        default="sqlite:///./aqualens.db",
        description="SQLAlchemy connection URL.",
    )

    cors_allow_origins: str = Field(
        default="http://localhost:3000",
        description="Comma-separated list of origins allowed to call the API.",
    )

    google_api_key: str | None = Field(default=None)
    google_api_key_fallbacks: str | None = Field(
        default=None,
        description=(
            "Comma-separated Gemini keys tried, in order, only when the main key is out of quota "
            "(each cools down like the main key). Unset: one key."
        ),
    )
    # Two settings remain (reasoning agents, light agents; app.services.agent.gemini_runtime.model_for)
    # so a deployment can split them again. Measured on the free tier in Oct 2026:
    # gemini-3.5-flash-lite answered in ~0.8 s; gemini-3.5/3.8-flash returned 503 under load.
    # Since 21 Oct 2026 every agent uses gemini-3.5-flash-lite. On the free tier AI Studio showed
    # gemini-2.5-flash at 5 requests a minute and 20 a day (one agent run makes 4-8 calls) against
    # 15 a minute and 500 a day for gemini-3.5-flash-lite; with one model there is one quota to
    # budget (AQUALENS_GEMINI_CALLS_PER_DAY). A model that fails falls back to the standard
    # explanation, never to a model with a separate quota.
    gemini_model: str = Field(default="gemini-3.5-flash-lite")
    gemini_model_lite: str = Field(default="gemini-3.5-flash-lite")
    gemini_fallback_models: str = Field(
        default="gemini-3.5-flash-lite",
        description=(
            "Comma-separated models tried in order when an agent's model is overloaded, "
            "retired, timing out or out of quota on every key."
        ),
    )
    gemini_request_timeout_s: float = Field(default=60.0, ge=5.0, le=600.0)

    @property
    def gemini_fallback_list(self) -> list[str]:
        return [m.strip() for m in self.gemini_fallback_models.split(",") if m.strip()]

    gemini_quota_retry_passes: int = Field(
        default=2,
        ge=1,
        le=5,
        description=(
            "How many full passes the agent runtime should make across configured "
            "Gemini API keys when quota errors occur. Pass #1 is immediate; later "
            "passes wait for a cooldown window before retrying."
        ),
    )
    gemini_quota_cooldown_seconds: float = Field(
        default=8.0,
        ge=0.0,
        le=120.0,
        description=(
            "Cooldown window (seconds) applied to quota-exhausted Gemini keys "
            "before they are retried."
        ),
    )

    @property
    def gemini_api_keys(self) -> list[str]:
        """The main Gemini key, then any fallback keys, for the runtime's retry loop.

        The main key is always tried first; a fallback is used only while the keys before it are
        cooling down after a quota error. When every key is out of quota the assessment completes
        with the standard explanation.
        """
        keys = [self.google_api_key] if self.google_api_key else []
        for key in (self.google_api_key_fallbacks or "").split(","):
            if key.strip() and key.strip() not in keys:
                keys.append(key.strip())
        return keys

    pc_stac_url: str = Field(
        default="https://planetarycomputer.microsoft.com/api/stac/v1",
        description="Microsoft Planetary Computer STAC API root.",
    )

    default_lookback_days: int = Field(default=30, ge=1, le=365)
    max_cloud_cover: float = Field(default=30.0, ge=0.0, le=100.0)

    upload_dir: Path = Field(default=Path("data/uploads"))
    report_dir: Path = Field(default=Path("data/reports"))

    # CI / test overrides.
    aqualens_use_sample_provider: bool = Field(default=False)
    aqualens_fake_gemini: bool = Field(default=False)
    # Compute /verified's Earth Truth and lab checks in the background when the API starts, so the
    # first visitor does not wait (off in the tests: a thread outliving its test reads patched state).
    aqualens_warm_verified: bool = Field(default=True)
    # Name outlines picked on the map from OpenStreetMap (app.services.place_names); always off
    # with the sample provider, so the offline demo, the tests and CI never call Nominatim.
    aqualens_place_names: bool = Field(default=True)
    # Mark assessments whose process stopped mid-run as interrupted (app.services.run_liveness);
    # off in the tests, which call the sweep directly.
    aqualens_sweep_interrupted: bool = Field(default=True)

    # Multi-agent layer toggle. When True (the default in production),
    # session reasoning runs through the Coordinator → Scout / Historian /
    # Analyst / Reporter agent graph. When False, the pipeline falls
    # back to the single-call ``services/reasoning.py`` path. CI/test jobs
    # may run either mode depending on the suite (unit/API/e2e).
    aqualens_agentic_mode: bool = Field(default=True)
    aqualens_grid_region: str = Field(
        default="us-west1",
        description=(
            "Cloud region whose location-based grid intensity is used for the per-assessment "
            "footprint receipt (app.green.coefficients.GRID_G_PER_KWH)."
        ),
    )
    aqualens_vapid_private_key: str | None = Field(
        default=None,
        description=(
            "P-256 private key (PEM) that signs Web Push alerts for watched water bodies "
            "(app.services.webpush). Unset disables alerts."
        ),
    )
    aqualens_vapid_subject: str = Field(
        default="mailto:aqualens@users.noreply.gitlab.com",
        description="VAPID contact (mailto: or https:) that push services may use to reach the operator.",
    )
    aqualens_smtp_host: str | None = Field(
        default=None,
        description=(
            "SMTP server for email alerts on watched water bodies (app.services.mailer). Unset "
            "disables email alerts; browser push works independently."
        ),
    )
    aqualens_smtp_port: int = Field(default=587, description="SMTP port (587 with STARTTLS).")
    aqualens_smtp_user: str | None = Field(default=None, description="SMTP user, if required.")
    aqualens_smtp_password: str | None = Field(default=None, description="SMTP password.")
    aqualens_smtp_starttls: bool = Field(default=True, description="Upgrade with STARTTLS.")
    aqualens_mail_from: str = Field(
        default="AquaLens <alerts@aqualens.invalid>",
        description="From address of alert and confirmation emails.",
    )
    aqualens_public_api_url: str | None = Field(
        default=None,
        description=(
            "Public base URL of this API (for example https://api.example.org), used for the "
            "confirm and unsubscribe links in emails. Required for email alerts: links are never "
            "built from the sign-up request, whose Host header the client controls."
        ),
    )
    aqualens_email_watch_per_ip_per_hour: int = Field(
        default=10,
        description="Email-alert sign-ups each client may start per hour (each sends one email).",
    )
    aqualens_email_watch_per_address_per_hour: int = Field(
        default=3,
        ge=1,
        description="Confirmation emails one address may receive per hour, from all clients together.",
    )
    aqualens_gemini_calls_per_day: int = Field(
        default=0,
        ge=0,
        description=(
            "Gemini calls a quota day (from midnight Pacific time, when Google resets daily "
            "limits) that assessments started without the operator key or an "
            "organisation API key may use; past it they get the full science with the standard "
            "explanation and no model call. 0 = no limit. Set it below the key's daily quota so "
            "the operator's own runs keep a share."
        ),
    )
    aqualens_water_bodies_per_ip_per_hour: int = Field(
        default=30,
        ge=0,
        description="Water bodies one client may create per hour without an API key (0 = no limit).",
    )
    aqualens_admin_token: str | None = Field(
        default=None,
        description=(
            "Operator key for actions that delete or edit shared records (deleting or renaming water "
            "bodies, the drinking-water flag). Sent as `Authorization: Bearer <key>`. Unset (local "
            "development) leaves those actions open; a public deployment must set it."
        ),
    )
    aqualens_assessments_per_ip_per_hour: int = Field(
        default=6,
        ge=0,
        description="New assessments one client may start per hour (0 = no limit). Each costs model calls.",
    )
    aqualens_assessments_per_hour: int = Field(
        default=60,
        ge=0,
        description="New assessments the whole service may start per hour (0 = no limit); protects the model quota.",
    )
    aqualens_live_reads_per_ip_per_hour: int = Field(
        default=10,
        ge=0,
        description="New (uncached) 12-month views one client may start per hour (0 = no limit). Each reads a year of imagery.",
    )
    aqualens_live_reads_per_hour: int = Field(
        default=60,
        ge=0,
        description="New (uncached) 12-month views the whole service may start per hour (0 = no limit).",
    )
    aqualens_trusted_proxy_hops: int = Field(
        default=0,
        ge=0,
        le=5,
        description=(
            "Proxies in front of the API that append to X-Forwarded-For. The client address is taken "
            "that many entries from the right; 0 uses the socket peer. Confirm the count after deploying "
            "by sending a request with a forged X-Forwarded-For and checking which address is limited."
        ),
    )
    aqualens_client_ip_header: str | None = Field(
        default=None,
        description=(
            "A header the edge in front of the API sets to the client address and overwrites when a "
            "client sends it (cf-connecting-ip behind Cloudflare, as on Render). When present it is "
            "used instead of X-Forwarded-For; unset uses AQUALENS_TRUSTED_PROXY_HOPS."
        ),
    )
    aqualens_llm_cache_ttl_hours: int = Field(
        default=168,
        ge=0,
        description=(
            "How long a cached model response may be reused for an identical request "
            "(app.services.agent.response_cache). 0 disables the cache."
        ),
    )
    aqualens_agent_step_delay_ms: int = Field(
        default=0,
        ge=0,
        le=5000,
        description=(
            "Optional UI pacing delay inserted between agent stages in the "
            "orchestrator. Set >0 to make stage transitions visibly sequential."
        ),
    )

    # Gemini embeddings model used by ``semantic_recall_notes`` to find
    # historian memories related to the current session.
    gemini_embedding_model: str = Field(default="gemini-embedding-2")

    @field_validator("gemini_model", "gemini_model_lite", "gemini_embedding_model", mode="after")
    @classmethod
    def _replace_retired_model(cls, value: str) -> str:
        replacement = RETIRED_MODELS.get(value.removeprefix("models/"))
        if replacement is None:
            return value
        LOGGER.warning("Gemini model %r is retired; using %r instead", value, replacement)
        return replacement

    @field_validator("upload_dir", "report_dir", mode="before")
    @classmethod
    def _coerce_path(cls, value: object) -> Path:
        return Path(value) if not isinstance(value, Path) else value

    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_allow_origins.split(",") if origin.strip()]

    def ensure_dirs(self) -> None:
        """Create local directories used for uploads and reports."""
        self.upload_dir.mkdir(parents=True, exist_ok=True)
        self.report_dir.mkdir(parents=True, exist_ok=True)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    settings = Settings()
    settings.ensure_dirs()
    return settings
