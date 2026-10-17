"""Are the Gemini models AquaLens is configured with still served? (Upstream Watch for models.)

Google retires model versions on a schedule (``text-embedding-004`` was retired while AquaLens ran
in production). A retired model makes the narratives and the agent memory fall back to their
deterministic paths without anyone noticing, so the daily production check (deploy/gcp/verify.sh)
asks Gemini for each configured model and fails when one is gone.

``check`` returns one row per model: ``available`` True (served), False (404: retired or not enabled
for this key) or None (any other error: unknown, not alarming). ``status`` is ``retired`` when a model
is gone, ``ok`` when all are served, ``unknown`` otherwise, ``not_checked`` with the fake model or no
key. One small metadata request per model; the API caches the answer for an hour.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from app.core.config import Settings, get_settings


def _code(exc: BaseException) -> int | None:
    code = getattr(exc, "code", None)
    return code if isinstance(code, int) else None


def check(settings: Settings | None = None, client: Any | None = None) -> dict[str, Any]:
    settings = settings or get_settings()
    names = sorted(
        {settings.gemini_model, settings.gemini_model_lite, settings.gemini_embedding_model}
    )
    if settings.aqualens_fake_gemini or not settings.gemini_api_keys:
        reason = "fake model" if settings.aqualens_fake_gemini else "no API key"
        return {
            "status": "not_checked",
            "reason": reason,
            "models": [{"name": n, "available": None} for n in names],
        }
    if client is None:  # pragma: no cover - network
        from app.services.gemini_client import make_client

        client = make_client(settings.gemini_api_keys[0])
    get: Callable[..., Any] = client.models.get
    rows = []
    for name in names:
        try:
            get(model=name)
            rows.append({"name": name, "available": True})
        except Exception as exc:  # the SDK raises its APIError with an HTTP code
            code = _code(exc)
            rows.append({"name": name, "available": False if code == 404 else None, "code": code})
    if any(r["available"] is False for r in rows):
        status = "retired"
    elif all(r["available"] for r in rows):
        status = "ok"
    else:
        status = "unknown"
    return {"status": status, "models": rows}
