"""Publish the flows in ``flows/`` to the GitLab AI Catalog.

Creates each flow the first time and updates it when its YAML changes (each update is a new,
released catalog version). Item ids are recorded in ``.ai-catalog-mapping.json`` using the same
format as GitLab's ``components/ai-catalog/catalog-sync`` component, so either tool can keep the
catalog in sync.

Usage: python ci/catalog_publish.py [--project-id ID] [--plan]
Auth:  GITLAB_TOKEN (CI) or the local ``glab`` login (see ci/gitlab_gql.py).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gitlab_gql import Gql, default_transport  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
FLOWS = ROOT / "flows"
MAPPING = ROOT / ".ai-catalog-mapping.json"

M_CREATE = """mutation($input: AiCatalogFlowCreateInput!) {
  aiCatalogFlowCreate(input: $input) { errors item { id latestVersion { versionName } } } }"""
M_UPDATE = """mutation($input: AiCatalogFlowUpdateInput!) {
  aiCatalogFlowUpdate(input: $input) { errors item { id latestVersion { versionName } } } }"""


def file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]


def load_flow(path: Path) -> dict[str, Any]:
    doc = yaml.safe_load(path.read_text())
    for key in ("name", "description", "definition"):
        if key not in doc:
            raise ValueError(f"{path.name}: missing {key!r}")
    return doc


def plan(flows_dir: Path, mapping: dict[str, Any]) -> list[tuple[str, Path]]:
    """[(action, path)] with action in create | update | unchanged."""
    out = []
    for path in sorted(flows_dir.glob("*.yml")):
        key = f"flows/{path.name}"
        entry = mapping.get("flows", {}).get(key)
        if entry is None:
            out.append(("create", path))
        elif (entry.get("latest_sync") or {}).get("definition_hash") != file_hash(path):
            out.append(("update", path))
        else:
            out.append(("unchanged", path))
    return out


def publish(
    path: Path, action: str, project_id: str, gql: Gql, mapping: dict[str, Any], tag: str
) -> str:
    flow = load_flow(path)
    definition = yaml.safe_dump(flow["definition"], sort_keys=False, width=10_000)
    base = {
        "name": flow["name"],
        "description": flow["description"],
        "public": bool(flow.get("public", True)),
        "release": True,
        "definition": definition,
    }
    key = f"flows/{path.name}"
    if action == "create":
        data = gql(M_CREATE, {"input": {"projectId": f"gid://gitlab/Project/{project_id}", **base}})
        result = data["aiCatalogFlowCreate"]
    else:
        data = gql(M_UPDATE, {"input": {"id": mapping["flows"][key]["catalog_id"], **base}})
        result = data["aiCatalogFlowUpdate"]
    if result.get("errors"):
        raise RuntimeError(f"{path.name}: {result['errors']}")
    item = result["item"]
    now = datetime.now(UTC).isoformat(timespec="seconds")
    existing = mapping.setdefault("flows", {}).get(key, {})
    mapping["flows"][key] = {
        "catalog_id": item["id"],
        "name": flow["name"],
        "created_at": existing.get("created_at", now),
        "item_consumers": existing.get("item_consumers", {}),
        "latest_sync": {
            "git_tag": tag,
            "catalog_version": item["latestVersion"]["versionName"],
            "synced_at": now,
            "definition_hash": file_hash(path),
        },
    }
    return f"{action}: {path.name} -> {item['id']} v{item['latestVersion']['versionName']}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--project-id", default=os.environ.get("CI_PROJECT_ID"))
    parser.add_argument("--tag", default=os.environ.get("CI_COMMIT_TAG", "manual"))
    parser.add_argument("--plan", action="store_true")
    args = parser.parse_args(argv)
    mapping = (
        json.loads(MAPPING.read_text())
        if MAPPING.exists()
        else {"schema_version": "1.0", "agents": {}, "flows": {}}
    )
    actions = plan(FLOWS, mapping)
    if args.plan:
        for action, path in actions:
            print(action, path.name)
        return 0
    if not args.project_id:
        parser.error("--project-id or CI_PROJECT_ID is required")
    gql = default_transport()
    for action, path in actions:
        if action != "unchanged":
            print(publish(path, action, args.project_id, gql, mapping, args.tag))
    MAPPING.write_text(json.dumps(mapping, indent=2) + "\n")
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
