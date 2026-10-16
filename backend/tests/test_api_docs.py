"""docs/api_contract.md lists every API route, so the published contract cannot drift silently."""

from __future__ import annotations

import re
from pathlib import Path

from app.main import create_app

DOC = Path(__file__).resolve().parents[2] / "docs" / "api_contract.md"


def test_every_route_is_in_the_endpoint_index():
    doc = DOC.read_text(encoding="utf-8")
    index = doc[doc.index("## Endpoint index") : doc.index("## Health")]
    # The OpenAPI schema lists every route, however routers are included (FastAPI 0.143 no
    # longer flattens included routers into app.routes).
    paths = [p for p in create_app().openapi()["paths"] if p.startswith("/api/v1/")]
    assert len(paths) > 20, paths  # the check must see the API, or it proves nothing
    missing = []
    for path in paths:
        short = re.sub(r"\{[a-z_]*id\}", "{id}", path.removeprefix("/api/v1"))
        last = "/" + short.rsplit("/", 1)[-1]
        # the full path (a query string may follow it), or its last segment in a "· `/x`" list
        if f"`{short}" not in index and f"`{last}`" not in index:
            missing.append(path)
    assert not missing, f"document these routes in docs/api_contract.md: {missing}"
