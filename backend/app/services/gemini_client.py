"""Shared Gemini client construction and failure classification.

Every Gemini call in AquaLens builds its client here so a single request timeout applies: a model
under heavy load can otherwise hold a connection for minutes. ``is_model_unavailable`` tells the
agent runtime when to move on to the next model in its fallback chain rather than fail the agent.
"""

from __future__ import annotations

from typing import Any

import httpx

from app.core.config import get_settings

# google-genai APIError codes that mean "this model cannot serve the request right now":
# 404 (model retired or not enabled for the key), 429 handled separately via key rollover,
# and the 5xx family (overloaded, internal error, gateway timeouts).
_UNAVAILABLE_CODES = frozenset({404, 500, 502, 503, 504})


def make_client(api_key: str) -> Any:
    from google import genai

    timeout_ms = int(get_settings().gemini_request_timeout_s * 1000)
    return genai.Client(api_key=api_key, http_options={"timeout": timeout_ms})


def is_model_unavailable(exc: BaseException) -> bool:
    """True for failures specific to the model (or its quota), not to the request itself."""
    for err in _chain(exc):
        if isinstance(err, TimeoutError | httpx.TimeoutException):
            return True
        code = getattr(err, "code", None)
        if isinstance(code, int) and code in _UNAVAILABLE_CODES:
            return True
        if isinstance(err, RuntimeError) and "Gemini keys hit quota" in str(err):
            return True
    return False


def _chain(exc: BaseException) -> list[BaseException]:
    seen: list[BaseException] = []
    current: BaseException | None = exc
    while current is not None and current not in seen:
        seen.append(current)
        current = current.__cause__ or current.__context__
    return seen
