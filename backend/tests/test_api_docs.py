"""docs/api_contract.md lists every API route, so the published contract cannot drift silently."""

from __future__ import annotations

import re
from pathlib import Path

from app.main import create_app

DOC = Path(__file__).resolve().parents[2] / "docs" / "api_contract.md"


def test_every_route_is_in_the_endpoint_index():
    doc = DOC.read_text(encoding="utf-8")
    index = doc[doc.index("## Endpoint index") : doc.index("## Health")]
    missing = []
    for route in create_app().routes:
        path = getattr(route, "path", "")
        if not path.startswith("/api/v1/"):
            continue
        short = re.sub(r"\{[a-z_]*id\}", "{id}", path.removeprefix("/api/v1"))
        last = "/" + short.rsplit("/", 1)[-1]
        if f"`{short}`" not in index and last not in index:
            missing.append(path)
    assert not missing, f"document these routes in docs/api_contract.md: {missing}"
