"""``/api/v1/mcp``: AquaLens's read-only MCP endpoint (Streamable HTTP, stateless JSON).

Protocol and tools: :mod:`app.services.mcp_server`. POST carries one JSON-RPC message (or, for
2025-03-26 clients, a batch). There is no server-to-client stream, so GET and DELETE answer 405.
A browser ``Origin`` outside the configured CORS origins is refused (DNS-rebinding protection,
required by the transport); clients without an Origin (IDEs, CLIs, agents) are served.
"""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Depends, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from sqlmodel import Session

from app.core.config import get_settings
from app.core.database import get_session
from app.core.owner import require_owner
from app.services import mcp_server

router = APIRouter(prefix="/mcp", tags=["mcp"])

# Largest JSON-RPC batch served in one request; a client needs a handful at most.
MAX_BATCH = 20


@router.post("")
async def mcp_post(
    request: Request,
    db: Session = Depends(get_session),
    owner_hash: str = Depends(require_owner),
) -> Response:
    origin = request.headers.get("origin")
    if origin and origin not in get_settings().cors_origins_list:
        return JSONResponse({"error": "origin not allowed"}, status_code=403)
    try:
        payload: Any = json.loads(await request.body())
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JSONResponse(  # Streamable HTTP: a body that is not JSON-RPC is a 400
            mcp_server._error(None, mcp_server.PARSE_ERROR, "invalid JSON"), status_code=400
        )
    # The tools run database queries, so they run in a worker thread, never on the event loop.
    if isinstance(payload, list):
        if len(payload) > MAX_BATCH:
            message = f"a batch may hold at most {MAX_BATCH} messages"
            return JSONResponse(mcp_server._error(None, mcp_server.INVALID_REQUEST, message))
        handled = [
            await run_in_threadpool(mcp_server.handle, m, db, owner_hash) for m in payload
        ]
        answers = [a for a in handled if a is not None]
        return JSONResponse(answers) if answers else Response(status_code=202)
    answer = await run_in_threadpool(mcp_server.handle, payload, db, owner_hash)
    return JSONResponse(answer) if answer is not None else Response(status_code=202)


@router.get("")
@router.delete("")
def mcp_no_stream() -> Response:
    return Response(status_code=405, headers={"Allow": "POST"})
