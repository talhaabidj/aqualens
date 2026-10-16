"""What the Duo Agent Platform is allowed to do in AquaLens, checked from the repository.

- No flow or agent can merge, approve, label, delete, push to the default branch or run commands;
  every agent in ``agents/`` is read-only. Tools are allowlisted: an agent may use only the reviewed
  read tools, a flow only those and the reviewed write tools; any other tool fails until reviewed.
- Every flow is enabled in ``flows/triggers.toml`` and every trigger is a human action.
- ``.gitlab/duo/agent-config.yml`` keeps the flow sandbox closed: GitLab's default image (with the
  sandbox runtime), no setup script, no extra network domains, no Unix sockets.
- The flow table in ``docs/duo_platform.md`` is generated here (``python ci/duo_policy.py table``)
  and must match the flow files.

Usage: python ci/duo_policy.py [check|table]
"""

from __future__ import annotations

import sys
import tomllib
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
FLOWS = ROOT / "flows"
TRIGGERS = FLOWS / "triggers.toml"
AGENTS = ROOT / "agents"
AGENT_CONFIG = ROOT / ".gitlab" / "duo" / "agent-config.yml"
DOC = ROOT / "docs" / "duo_platform.md"

# Tools that would let an agent act in place of the person who must approve: merge, approve,
# relabel (science-signoff), delete, push to the default branch, or run code on the runner.
FORBIDDEN_PARTS = ("merge_merge_request", "approve", "label", "delete", "run_command",
                   "run_git_command", "update_merge_request", "push")  # fmt: skip
WRITE_PREFIXES = ("create_", "update_", "edit_")
# Reviewed tools. Anything not listed fails the check until someone reviews it and adds it here.
READ_TOOLS = {
    "get_repository_file", "get_repository_files", "list_repository_tree", "gitlab_blob_search",
    "get_issue", "list_issue_notes", "get_merge_request", "list_merge_request_diffs",
    "list_all_merge_request_notes", "list_commits", "get_commit_diff", "gitlab_api_get",
    "get_job_logs",
}  # fmt: skip
WRITE_TOOLS = {
    "create_issue_note", "create_merge_request_note", "create_branch", "create_commit",
    "create_merge_request",
}  # fmt: skip
HUMAN_TRIGGERS = {"mention", "assign", "assign_reviewer", "merge_request_ready"}
AGENT_CONFIG_KEYS = {"network_policy", "cache"}

TABLE_HEAD = "| Flow | Started by | Reads | Writes |\n|---|---|---|---|"


def flow_tools(doc: dict[str, Any]) -> list[str]:
    """Every tool any component of a flow can call, in file order, without repeats."""
    seen: list[str] = []
    for component in doc["definition"].get("components", []):
        for tool in component.get("toolset", []):
            if tool not in seen:
                seen.append(tool)
    return seen


def is_write(tool: str) -> bool:
    return tool.startswith(WRITE_PREFIXES)


def forbidden(tools: list[str]) -> list[str]:
    return [t for t in tools if any(part in t for part in FORBIDDEN_PARTS)]


def load_flows() -> dict[str, dict[str, Any]]:
    return {p.name: yaml.safe_load(p.read_text()) for p in sorted(FLOWS.glob("*.yml"))}


def table(flows: dict[str, dict[str, Any]], triggers: dict[str, Any]) -> str:
    """The flow table of docs/duo_platform.md, one row per flow sorted by name."""
    rows = []
    for file, doc in sorted(flows.items(), key=lambda kv: kv[1]["name"]):
        tools = flow_tools(doc)
        name = doc["name"].removeprefix("AquaLens · ")
        started = ", ".join(triggers["flows"].get(file, {}).get("triggers", [])) or "not enabled"
        reads = ", ".join(f"`{t}`" for t in tools if not is_write(t))
        writes = ", ".join(f"`{t}`" for t in tools if is_write(t))
        rows.append(f"| {name} | {started} | {reads} | {writes} |")
    return "\n".join([TABLE_HEAD, *rows])


def problems() -> list[str]:
    """Every way the repository breaks the policy above; empty when it holds."""
    out: list[str] = []
    flows = load_flows()
    triggers = tomllib.loads(TRIGGERS.read_text())
    for file, doc in flows.items():
        if bad := forbidden(flow_tools(doc)):
            out.append(f"{file}: forbidden tools {bad}")
        if unreviewed := [t for t in flow_tools(doc) if t not in READ_TOOLS | WRITE_TOOLS]:
            out.append(f"{file}: unreviewed tools {unreviewed}")
        entry = triggers["flows"].get(file)
        started = entry.get("triggers") if isinstance(entry, dict) else None
        if entry is None:
            out.append(f"{file}: not enabled in flows/triggers.toml")
        elif not isinstance(started, list) or not started:
            out.append(f"{file}: flows/triggers.toml entry has no triggers list")
        elif not set(started) <= HUMAN_TRIGGERS:
            out.append(f"{file}: non-human triggers {sorted(set(started) - HUMAN_TRIGGERS)}")
    for file in triggers["flows"]:
        if file not in flows:
            out.append(f"flows/triggers.toml: {file} has no flow file")

    for agent in sorted(AGENTS.glob("*.yml")):
        agent_tools = (yaml.safe_load(agent.read_text()) or {}).get("tools") or []
        if writes := [t for t in agent_tools if t not in READ_TOOLS]:
            out.append(f"agents/{agent.name}: not read-only or unreviewed {writes}")

    config = yaml.safe_load(AGENT_CONFIG.read_text()) or {}
    if not isinstance(config, dict):
        config = {}
        out.append("agent-config.yml: must be a mapping")
    if extra := set(config) - AGENT_CONFIG_KEYS:
        out.append(f"agent-config.yml: keys not allowed here {sorted(extra)}")
    network = config.get("network_policy") or {}
    if network.get("allowed_domains") or network.get("include_recommended_allowed"):
        out.append("agent-config.yml: flows must reach only GitLab and the Duo service")
    if network.get("allow_all_unix_sockets"):
        out.append("agent-config.yml: Unix sockets must stay closed")

    if table(flows, triggers) not in DOC.read_text():
        out.append("docs/duo_platform.md: flow table is stale; run python ci/duo_policy.py table")
    return out


def main(argv: list[str] | None = None) -> int:
    command = (argv if argv is not None else sys.argv[1:] or ["check"])[0]
    if command == "table":
        print(table(load_flows(), tomllib.loads(TRIGGERS.read_text())))
        return 0
    found = problems()
    for p in found:
        print(f"  ✗ {p}", file=sys.stderr)
    print(f"duo policy: {len(found)} problem(s)")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
