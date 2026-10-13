"""Minimal GitLab GraphQL transport shared by the catalog scripts.

Two transports with one signature ``gql(query, variables) -> data``:

- ``token_transport`` for CI (token from a masked CI/CD variable, stdlib HTTP);
- ``glab_transport`` for a maintainer's machine: delegates to ``glab api graphql``, so the
  personal credential stays inside the GitLab CLI and never passes through this process.
"""

from __future__ import annotations

import json
import os
import subprocess
import urllib.request
from collections.abc import Callable
from typing import Any

Gql = Callable[[str, dict[str, Any]], dict[str, Any]]


def _data(payload: dict[str, Any]) -> dict[str, Any]:
    if payload.get("errors"):
        raise RuntimeError(json.dumps(payload["errors"])[:800])
    return payload["data"]


def token_transport(api_v4: str, token: str) -> Gql:  # pragma: no cover - network
    endpoint = api_v4.removesuffix("/api/v4").rstrip("/") + "/api/graphql"

    def gql(query: str, variables: dict[str, Any]) -> dict[str, Any]:
        body = json.dumps({"query": query, "variables": variables}).encode()
        req = urllib.request.Request(
            endpoint,
            data=body,
            method="POST",
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=60) as resp:
            return _data(json.loads(resp.read()))

    return gql


def glab_transport() -> Gql:  # pragma: no cover - needs glab
    def gql(query: str, variables: dict[str, Any]) -> dict[str, Any]:
        out = subprocess.run(
            ["glab", "api", "graphql", "--input", "-", "-H", "Content-Type: application/json"],
            input=json.dumps({"query": query, "variables": variables}),
            capture_output=True,
            text=True,
            check=False,
        )
        if out.returncode != 0 and not out.stdout:
            raise RuntimeError(out.stderr.strip()[:800])
        return _data(json.loads(out.stdout))

    return gql


def default_transport() -> Gql:  # pragma: no cover
    """CI token when ``GITLAB_TOKEN`` is set, otherwise the local ``glab`` login."""
    token = os.environ.get("GITLAB_TOKEN")
    if token:
        return token_transport(os.environ.get("CI_API_V4_URL", "https://gitlab.com/api/v4"), token)
    return glab_transport()
