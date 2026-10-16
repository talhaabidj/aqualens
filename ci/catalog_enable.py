"""Enable AquaLens flows in this project and wire their triggers.

GitLab's catalog-sync CI component publishes the agent/flow YAML to the AI Catalog and records the
item ids in ``.ai-catalog-mapping.json``. Enabling a flow at the top-level group needs a group
Maintainer, which hackathon participants are not, but a project member can enable an item directly
in the project. GitLab creates the flow's service account and trigger only when the trigger types
are passed in the *create* call, so this script:

1. reads the mapping and ``flows/triggers.toml``. In CI the mapping comes from the default branch:
   catalog-sync commits the new item ids there after the tag, so the tag's own copy is out of date;
2. for each flow, looks up the project's consumer of that item;
3. creates it with the wanted trigger types if missing, or recreates it if its trigger types differ;
4. otherwise pins it to the version catalog-sync just released.

Agents (``agents/``) have no triggers: people pick them in Duo Chat. Every published agent is
enabled in the project if missing and pinned otherwise.

Usage:  python ci/catalog_enable.py [--plan] [--project-id ID]
Auth:   GITLAB_TOKEN (CI) or the local ``glab`` login (see ci/gitlab_gql.py).
``--plan`` prints the actions without calling the API (used by the unit tests).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tomllib
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gitlab_gql import Gql, default_transport  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
MAPPING = ROOT / ".ai-catalog-mapping.json"
TRIGGERS = ROOT / "flows" / "triggers.toml"

# Ai::FlowTrigger event type ids as returned by the GraphQL API.
EVENT_TYPE_IDS = {
    "mention": 0,
    "assign": 1,
    "assign_reviewer": 2,
    "pipeline_hooks": 3,
    "merge_request_ready": 4,
    "merge_request_code_conflict": 5,
    "merge_request": 6,
    "work_item": 7,
    "commit_to_default_branch": 8,
    "scheduled": 9,
}


@dataclass(frozen=True, slots=True)
class Action:
    kind: str  # create | recreate | pin
    file: str
    item_id: str
    version: str | None
    triggers: tuple[str, ...]


def load_plan_inputs(
    mapping_path: Path = MAPPING, triggers_path: Path = TRIGGERS
) -> tuple[dict, dict]:
    mapping = json.loads(mapping_path.read_text()) if mapping_path.exists() else {"flows": {}}
    triggers = tomllib.loads(triggers_path.read_text()).get("flows", {})
    unknown = {
        t for cfg in triggers.values() for t in cfg.get("triggers", [])
    } - EVENT_TYPE_IDS.keys()
    if unknown:
        raise ValueError(f"unknown trigger types in {triggers_path.name}: {sorted(unknown)}")
    return mapping, triggers


def mapping_from_branch(env: dict[str, str], opener=urllib.request.urlopen) -> dict | None:
    """The mapping on the default branch (where catalog-sync commits it), or None outside CI."""
    api, project = env.get("CI_API_V4_URL"), env.get("CI_PROJECT_ID")
    branch, token = env.get("CI_DEFAULT_BRANCH"), env.get("GITLAB_TOKEN")
    if not (api and project and branch and token):
        return None
    path = urllib.parse.quote(MAPPING.name, safe="")
    url = f"{api}/projects/{project}/repository/files/{path}/raw?ref={urllib.parse.quote(branch)}"
    request = urllib.request.Request(url, headers={"PRIVATE-TOKEN": token})
    with opener(request, timeout=30) as response:
        data: dict = json.loads(response.read())
    return data


def plan(mapping: dict, triggers: dict, existing: dict[str, dict[str, Any] | None]) -> list[Action]:
    """Decide what to do for each published flow.

    ``existing`` maps catalog item id -> current project consumer (``None`` when missing),
    shaped like the GraphQL ``configurationForProject`` result.
    """
    actions: list[Action] = []
    for path, entry in sorted(mapping.get("flows", {}).items()):
        file = Path(path).name
        cfg = triggers.get(file)
        if cfg is None:
            continue  # published but intentionally not enabled here
        want = tuple(sorted(cfg.get("triggers", [])))
        version = (entry.get("latest_sync") or {}).get("catalog_version")
        item = entry["catalog_id"]
        current = existing.get(item)
        if current is None:
            actions.append(Action("create", file, item, version, want))
            continue
        trigger = current.get("flowTrigger") or {}
        have_ids = sorted(trigger.get("eventTypes") or [])
        want_ids = sorted(EVENT_TYPE_IDS[t] for t in want)
        kind = "pin" if (trigger and have_ids == want_ids) else "recreate"
        actions.append(Action(kind, file, item, version, want))
    for path, entry in sorted(mapping.get("agents", {}).items()):
        item = entry["catalog_id"]
        version = (entry.get("latest_sync") or {}).get("catalog_version")
        kind = "create" if existing.get(item) is None else "pin"
        actions.append(Action(kind, Path(path).name, item, version, ()))
    return actions


Q_CONSUMER = """query($id: AiCatalogItemID!, $p: ProjectID!) {
  aiCatalogItem(id: $id) { configurationForProject(projectId: $p) { id flowTrigger { id eventTypes } } } }"""
M_CREATE = """mutation($i: AiCatalogItemConsumerCreateInput!) {
  aiCatalogItemConsumerCreate(input: $i) { errors itemConsumer { id flowTrigger { id user { username } } } } }"""
M_DELETE = """mutation($id: AiCatalogItemConsumerID!) { aiCatalogItemConsumerDelete(input: {id: $id}) { errors } }"""
# pinnedVersion is typed AiCatalogPinnedVersion (n.n.n) since GitLab 19.0; pinnedVersionPrefix
# (String) is deprecated and now rejects a String variable.
M_PIN = """mutation($id: AiCatalogItemConsumerID!, $v: AiCatalogPinnedVersion!) {
  aiCatalogItemConsumerUpdate(input: {id: $id, pinnedVersion: $v}) { errors } }"""


def apply(
    actions: list[Action], project_id: str, gql: Gql, existing: dict[str, dict | None]
) -> list[str]:
    pid = f"gid://gitlab/Project/{project_id}"
    log = []
    for a in actions:
        if a.kind == "recreate":
            cid = existing[a.item_id]["id"]  # type: ignore[index]
            _check(gql(M_DELETE, {"id": cid})["aiCatalogItemConsumerDelete"])
        if a.kind in {"create", "recreate"}:
            create = {"itemId": a.item_id, "target": {"projectId": pid}}
            if a.triggers:  # agents are enabled without triggers
                create["triggerTypes"] = list(a.triggers)
            res = gql(M_CREATE, {"i": create})
            data = _check(res["aiCatalogItemConsumerCreate"])
            account = (
                ((data.get("itemConsumer") or {}).get("flowTrigger") or {})
                .get("user", {})
                .get("username")
            )
            log.append(f"{a.kind}: {a.file} triggers={list(a.triggers)} service_account={account}")
        elif a.version:
            _check(gql(M_PIN, {"id": existing[a.item_id]["id"], "v": a.version})["aiCatalogItemConsumerUpdate"])  # type: ignore[index]
            log.append(f"pin: {a.file} -> {a.version}")
    return log


def _check(result: dict[str, Any]) -> dict[str, Any]:
    if result.get("errors"):
        raise RuntimeError(f"GitLab returned errors: {result['errors']}")
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", action="store_true", help="print actions, call nothing")
    parser.add_argument("--project-id", help="defaults to CI_PROJECT_ID")
    args = parser.parse_args(argv)
    mapping, triggers = load_plan_inputs()
    if not args.plan and (fresh := mapping_from_branch(dict(os.environ))) is not None:
        mapping = fresh
    if args.plan:
        for a in plan(mapping, triggers, {}):
            print(a)
        return 0
    project_id = args.project_id or os.environ["CI_PROJECT_ID"]
    gql = default_transport()
    existing = {}
    for entry in [*mapping.get("flows", {}).values(), *mapping.get("agents", {}).values()]:
        data = gql(
            Q_CONSUMER, {"id": entry["catalog_id"], "p": f"gid://gitlab/Project/{project_id}"}
        )
        existing[entry["catalog_id"]] = (data.get("aiCatalogItem") or {}).get(
            "configurationForProject"
        )
    for line in apply(plan(mapping, triggers, existing), project_id, gql, existing):
        print(line)
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
