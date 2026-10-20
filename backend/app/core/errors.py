"""Validation errors as the API answers them.

FastAPI's default 422 body echoes every rejected input back. That breaks in two ways: a value JSON
cannot hold (NaN, infinity) makes the error response itself fail with a 500, and a 5 MB field comes
straight back to the caller. The answer here names the field, the rule and a readable message,
never the value.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


def public_errors(errors: Sequence[Any]) -> list[dict[str, Any]]:
    """Each error's location, type and message, without the input or the internal context."""
    return [
        {
            "type": str(e.get("type", "value_error")),
            "loc": [str(part) for part in e.get("loc", ())],
            "msg": str(e.get("msg", "Invalid value")).removeprefix("Value error, "),
        }
        for e in errors
    ]


async def validation_error_handler(_request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)
    return JSONResponse(status_code=422, content={"detail": public_errors(exc.errors())})
