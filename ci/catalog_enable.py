"""Enable AquaLens flows in this project and wire their triggers.

GitLab's catalog-sync CI component publishes the agent/flow YAML to the AI Catalog and records the
item ids in ``.ai-catalog-mapping.json``. Enabling a flow at the top-level group needs a group
Maintainer, which hackathon participants are not, but a project member can enable an item directly
in the project. GitLab creates the flow's service account and trigger only when the trigger types
are passed in the *create* call, so this script:

1. reads the mapping and ``flows/triggers.toml``. In CI the mapping comes from the default branch:
   catalog-sync commits the new item ids there after the tag, so the tag's own copy is out of date;
2. for each flow, looks up the project's consumer of that item and its trigger;
3. creates it with the wanted trigger types if missing (or recreates it if it has no trigger);
4. updates the trigger in place when its event types or conditions differ, which keeps the flow's
   service account (and every past note and ledger entry that names it);
5. pins it to the version catalog-sync just released.

Conditions (``conditions`` in ``triggers.toml``) become the trigger's filter: GitLab accepts
``action`` and ``status.name`` for a work_item trigger and ``action`` for a merge_request trigger.
The consumer-create call takes only mention, assign and assign_reviewer, so other event types and
any filter are set with a trigger update right after the create.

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


# Event types the consumer-create call accepts; the others are added by a trigger update.
CREATE_TYPES = {"mention", "assign", "assign_reviewer"}
# The fields GitLab lets a trigger filter on, per event type.
CONDITION_FIELDS = {"work_item": {"action", "status.name"}, "merge_request": {"action"}}
# The action values GitLab accepts in those filters ("ready" is its own trigger type).
CONDITION_ACTIONS = {
    "work_item": {"created", "status_changed"},
    "merge_request": {"approved", "created", "merged"},
}


@dataclass(frozen=True, slots=True)
class Action:
    kind: str  # create | recreate | update | pin
    file: str
    item_id: str
    version: str | None
    triggers: tuple[str, ...]
    filter: dict[str, Any] | None = None


def trigger_filter(cfg: dict[str, Any]) -> dict[str, Any]:
    """The GitLab filter JSON for a triggers.toml entry's ``conditions`` ({} when there are none)."""
    return {
        event: {
            "match": "all",
            "rules": [
                {"field": name, "operator": "in", "value": list(values)}
                for name, values in fields.items()
            ],
        }
        for event, fields in sorted(cfg.get("conditions", {}).items())
    }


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
    for file, cfg in triggers.items():
        for event in set(cfg.get("triggers", [])) & set(CONDITION_FIELDS):
            if not cfg.get("conditions", {}).get(event):
                raise ValueError(f"{file}: a {event} trigger needs conditions")
        for event, fields in cfg.get("conditions", {}).items():
            if event not in cfg.get("triggers", []):
                raise ValueError(
                    f"{file}: conditions for {event}, which is not one of its triggers"
                )
            if bad := set(fields) - CONDITION_FIELDS.get(event, set()):
                raise ValueError(f"{file}: GitLab cannot filter {event} on {sorted(bad)}")
            if bad := set(fields.get("action", [])) - CONDITION_ACTIONS.get(event, set()):
                raise ValueError(f"{file}: GitLab has no {event} action {sorted(bad)}")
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
        want_filter = trigger_filter(cfg)
        version = (entry.get("latest_sync") or {}).get("catalog_version")
        item = entry["catalog_id"]
        current = existing.get(item)
        if current is None:
            actions.append(Action("create", file, item, version, want, want_filter))
            continue
        trigger = current.get("flowTrigger") or {}
        have_ids = sorted(trigger.get("eventTypes") or [])
        want_ids = sorted(EVENT_TYPE_IDS[t] for t in want)
        if not trigger:
            kind = "recreate"
        elif have_ids == want_ids and (trigger.get("filter") or {}) == want_filter:
            kind = "pin"
        else:
            kind = "update"
        actions.append(Action(kind, file, item, version, want, want_filter))
    for path, entry in sorted(mapping.get("agents", {}).items()):
        item = entry["catalog_id"]
        version = (entry.get("latest_sync") or {}).get("catalog_version")
        kind = "create" if existing.get(item) is None else "pin"
        actions.append(Action(kind, Path(path).name, item, version, ()))
    return actions


Q_CONSUMER = """query($id: AiCatalogItemID!, $p: ProjectID!) {
  aiCatalogItem(id: $id) { configurationForProject(projectId: $p) {
    id flowTrigger { id eventTypes filter } } } }"""
M_CREATE = """mutation($i: AiCatalogItemConsumerCreateInput!) {
  aiCatalogItemConsumerCreate(input: $i) { errors itemConsumer { id flowTrigger { id user { username } } } } }"""
M_TRIGGER = """mutation($i: AiFlowTriggerUpdateInput!) {
  aiFlowTriggerUpdate(input: $i) { errors aiFlowTrigger { id eventTypes filter } } }"""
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
                create["triggerTypes"] = [t for t in a.triggers if t in CREATE_TYPES]
            res = gql(M_CREATE, {"i": create})
            data = _check(res["aiCatalogItemConsumerCreate"])
            trigger = (data.get("itemConsumer") or {}).get("flowTrigger") or {}
            account = (trigger.get("user") or {}).get("username")
            log.append(f"{a.kind}: {a.file} triggers={list(a.triggers)} service_account={account}")
            if a.triggers and (set(a.triggers) - CREATE_TYPES or a.filter):
                _update_trigger(gql, trigger["id"], a)
                log.append(f"trigger: {a.file} conditions={a.filter or {}}")
        elif a.kind == "update":
            trigger_id = existing[a.item_id]["flowTrigger"]["id"]  # type: ignore[index]
            _update_trigger(gql, trigger_id, a)
            log.append(f"update: {a.file} triggers={list(a.triggers)} conditions={a.filter or {}}")
        if a.kind in {"update", "pin"} and a.version:
            _check(gql(M_PIN, {"id": existing[a.item_id]["id"], "v": a.version})["aiCatalogItemConsumerUpdate"])  # type: ignore[index]
            log.append(f"pin: {a.file} -> {a.version}")
    return log


def _update_trigger(gql: Gql, trigger_id: str, a: Action) -> None:
    """Sets the trigger's event types and filter in place (its service account stays)."""
    update = {
        "id": trigger_id,
        "eventTypes": sorted(EVENT_TYPE_IDS[t] for t in a.triggers),
        "filter": a.filter or {},
    }
    _check(gql(M_TRIGGER, {"i": update})["aiFlowTriggerUpdate"])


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
