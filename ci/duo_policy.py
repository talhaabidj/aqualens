"""What the Duo Agent Platform is allowed to do in AquaLens, checked from the repository.

- No flow or agent can merge, approve, label, delete, push to the default branch or run commands;
  every agent in ``agents/`` is read-only. Tools are allowlisted: an agent may use only the reviewed
  read tools, a flow only those and the reviewed write tools; any other tool fails until reviewed.
- Every flow is enabled in ``flows/triggers.toml`` and every trigger is a human action (GitLab fires
  flow triggers only for human users): a mention, an assignment, a review request, a merge request
  a person marks ready, approves or merges, or an issue a person moves to a status.
- Assisted: no flow can change the repository before a person's go-ahead. A tool that creates
  anything other than a note must sit behind an approval point: a ``HumanInputComponent`` approval
  on every path to it (whose ``sends_response_to`` names a component that already ran), or the
  go-ahead protocol (started only by a mention or an assignment, a GO-AHEAD CHECK in its prompt, and a
  proposal flow that ends by asking for that go-ahead). Flows that only post notes say they are advisory.
- Every CI job that releases, deploys or commits (a ``release:`` or ``environment:`` keyword, AI
  Catalog publishing, the re-baseline commit) runs only when a person starts it (``when: manual``).
- Every flow agent reads AGENTS.md and the project skills (``skills/``) as optional inputs.
- README.md and ``docs/duo_platform.md`` carry the go-ahead table: all nine stages, a link each.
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
README = ROOT / "README.md"
CI_FILE = ROOT / ".gitlab-ci.yml"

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
HUMAN_TRIGGERS = {
    "mention", "assign", "assign_reviewer", "merge_request_ready", "merge_request", "work_item",
}  # fmt: skip
# Triggers that fire on every action of their kind unless conditions narrow them.
FILTERED_TRIGGERS = {"merge_request", "work_item"}
# The go-aheads that may start a flow that changes the repository: a comment or an assignment,
# both of which its GO-AHEAD CHECK can find after the proposal it applies.
ACTING_TRIGGERS = {"mention", "assign"}
AGENT_CONFIG_KEYS = {"network_policy", "cache"}

NOTE_TOOLS = {"create_issue_note", "create_merge_request_note"}
GO_AHEAD_CHECK = "GO-AHEAD CHECK"
ADVISORY = "Advisory: no action taken."
# Context GitLab passes to custom flows only when they ask for it: AGENTS.md and the project skills.
CONTEXT_INPUTS = {"context:inputs.user_rule", "context:inputs.workspace_agent_skills"}
# The lifecycle stages the hackathon names; each needs a row (and a link) in the go-ahead table.
STAGES = (
    "plan",
    "create",
    "verify",
    "secure",
    "package",
    "release",
    "configure",
    "monitor",
    "govern",
)
STAGE_TABLE_HEAD = "| Stage | Agent or CI proposes | Your go-ahead | Evidence |"
# Jobs that publish or commit without a release/environment keyword: AI Catalog publishing and the
# governed re-baseline commit.
MANUAL_JOBS = {"catalog-sync", "catalog-enable", "earth-truth-rebaseline"}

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


def is_acting(tool: str) -> bool:
    """A write that changes the repository or the project, not just a note."""
    return is_write(tool) and tool not in NOTE_TOOLS


def service_account(doc: dict[str, Any]) -> str:
    """The username GitLab gives a flow's service account in this group."""
    slug = doc["name"].lower().replace("·", " ").split()
    return "ai-" + "-".join(slug) + "-gitlab-ai-hackathon"


def _prompts(doc: dict[str, Any]) -> dict[str, str]:
    return {
        p["prompt_id"]: p.get("prompt_template", {}).get("system", "")
        for p in doc["definition"].get("prompts", [])
    }


def _edges(definition: dict[str, Any]) -> dict[str, list[str]]:
    edges: dict[str, list[str]] = {}
    for router in definition.get("routers", []):
        targets = [router["to"]] if "to" in router else list(router["condition"]["routes"].values())
        edges.setdefault(router["from"], []).extend(targets)
    return edges


def unapproved_actions(doc: dict[str, Any]) -> list[str]:
    """Components with acting tools reachable from the entry point without an approval on the way."""
    definition = doc["definition"]
    components = {c["name"]: c for c in definition.get("components", [])}
    edges = _edges(definition)
    found: list[str] = []
    seen: set[str] = set()
    stack = [definition["flow"]["entry_point"]]
    while stack:
        name = stack.pop()
        if name in seen or name not in components:
            continue
        seen.add(name)
        component = components[name]
        is_approval = component["type"] == "HumanInputComponent" and (
            component.get("interaction_type", "approval") == "approval"
        )
        if is_approval:
            continue  # everything after an approval step waits for the person
        if any(is_acting(t) for t in component.get("toolset", [])):
            found.append(name)
        stack.extend(edges.get(name, []))
    return found


def misrouted_approvals(doc: dict[str, Any]) -> list[str]:
    """Approval steps whose answer goes to a component that has not run yet (gitlab#602355)."""
    definition = doc["definition"]
    edges = _edges(definition)
    out = []
    for c in definition.get("components", []):
        if c["type"] != "HumanInputComponent":
            continue
        before: set[str] = set()
        stack = [definition["flow"]["entry_point"]]
        while stack:
            name = stack.pop()
            if name == c["name"] or name in before:
                continue
            before.add(name)
            stack.extend(edges.get(name, []))
        if c.get("sends_response_to") not in before:
            out.append(c["name"])
    return out


def forbidden(tools: list[str]) -> list[str]:
    return [t for t in tools if any(part in t for part in FORBIDDEN_PARTS)]


def load_flows() -> dict[str, dict[str, Any]]:
    return {p.name: yaml.safe_load(p.read_text()) for p in sorted(FLOWS.glob("*.yml"))}


TRIGGER_WORDS = {
    "mention": "mention",
    "assign": "assignment",
    "assign_reviewer": "review request",
    "merge_request_ready": "MR marked ready",
}


def started_by(entry: dict[str, Any]) -> str:
    """The triggers of a triggers.toml entry in words, conditions included."""
    words = []
    for trigger in entry.get("triggers", []):
        cond = entry.get("conditions", {}).get(trigger, {})
        if trigger == "work_item" and (statuses := cond.get("status.name")):
            words.append(f"issue moved to {' or '.join(statuses)}")
        elif trigger == "merge_request" and (actions := cond.get("action")):
            words.append(" or ".join(f"MR {a.replace('ready', 'marked ready')}" for a in actions))
        else:
            words.append(TRIGGER_WORDS.get(trigger, trigger.replace("_", " ")))
    return ", ".join(words)


def table(flows: dict[str, dict[str, Any]], triggers: dict[str, Any]) -> str:
    """The flow table of docs/duo_platform.md, one row per flow sorted by name."""
    rows = []
    for file, doc in sorted(flows.items(), key=lambda kv: kv[1]["name"]):
        tools = flow_tools(doc)
        name = doc["name"].removeprefix("AquaLens · ")
        started = started_by(triggers["flows"].get(file, {})) or "not enabled"
        reads = ", ".join(f"`{t}`" for t in tools if not is_write(t))
        writes = ", ".join(f"`{t}`" for t in tools if is_write(t))
        rows.append(f"| {name} | {started} | {reads} | {writes} |")
    return "\n".join([TABLE_HEAD, *rows])


def assisted_problems(flows: dict[str, dict[str, Any]], triggers: dict[str, Any]) -> list[str]:
    """Where a flow could act before a person's go-ahead, or does not say it is advisory."""
    out: list[str] = []
    asked_for = {f: "\n".join(_prompts(d).values()) for f, d in flows.items()}
    for file, doc in flows.items():
        for c in doc["definition"].get("components", []):
            if c["type"] != "AgentComponent":
                continue
            given = {
                i["from"] for i in c.get("inputs", []) if isinstance(i, dict) and i.get("optional")
            }
            if missing := sorted(CONTEXT_INPUTS - given):
                out.append(f"{file}: {c['name']} does not read {', '.join(missing)} (optional)")
        for name in misrouted_approvals(doc):
            out.append(
                f"{file}: approval step {name} sends its answer to a component that has not run"
            )
        acting = unapproved_actions(doc)
        if not acting:
            prompts = "\n".join(_prompts(doc).values())
            if any(is_write(t) for t in flow_tools(doc)) and (
                ADVISORY not in prompts or "Advisory" not in doc.get("description", "")
            ):
                out.append(f"{file}: a flow that only posts notes must say it is advisory")
            continue
        started = set(triggers["flows"].get(file, {}).get("triggers", []))
        account = service_account(doc)
        proposal = [
            f for f, text in asked_for.items() if f != file and f"@{account} go-ahead" in text
        ]
        missing = []
        if not started or not started <= ACTING_TRIGGERS:
            missing.append("started only by a mention or an assignment")
        if not all(GO_AHEAD_CHECK in _prompts(doc).get(c, "") for c in _prompt_ids(doc, acting)):
            missing.append(f"a {GO_AHEAD_CHECK} in the prompt")
        if not proposal:
            missing.append(f"a proposal flow that asks for '@{account} go-ahead'")
        if missing:
            out.append(
                f"{file}: {', '.join(acting)} can act before a go-ahead (needs {'; '.join(missing)})"
            )
    return out


def _prompt_ids(doc: dict[str, Any], names: list[str]) -> list[str]:
    components = {c["name"]: c for c in doc["definition"].get("components", [])}
    return [components[n].get("prompt_id", "") for n in names]


class _CILoader(yaml.SafeLoader):
    """Reads .gitlab-ci.yml, keeping `!reference [job, key]` as a lookup to resolve later."""


_CILoader.add_constructor(
    "!reference", lambda loader, node: {"!reference": loader.construct_sequence(node)}
)


def _ci_jobs() -> dict[str, Any]:
    docs = list(yaml.load_all(CI_FILE.read_text(), Loader=_CILoader))  # a SafeLoader subclass
    return docs[-1]


def _resolve(jobs: dict[str, Any], name: str) -> dict[str, Any]:
    job = jobs.get(name) or {}
    merged: dict[str, Any] = {}
    parents = job.get("extends", [])
    for parent in [parents] if isinstance(parents, str) else parents:
        merged.update(_resolve(jobs, parent))
    merged.update(job)
    rules = merged.get("rules")
    if isinstance(rules, dict) and "!reference" in rules:
        ref_job, key = rules["!reference"]
        merged["rules"] = _resolve(jobs, ref_job).get(key)
    return merged


def unmanual_release_jobs() -> list[str]:
    """CI jobs that release or deploy and could start without a person pressing play."""
    jobs = _ci_jobs()
    out = []
    for name, job in jobs.items():
        if not isinstance(job, dict) or name.startswith("."):
            continue
        resolved = _resolve(jobs, name)
        if not ("release" in resolved or "environment" in resolved or name in MANUAL_JOBS):
            continue
        rules = resolved.get("rules")
        if rules is None:
            ok = resolved.get("when") == "manual"
        else:
            ok = all(r.get("when") in ("manual", "never") for r in rules)
        if not ok:
            out.append(name)
    return out


def stage_table_problems(path: Path) -> list[str]:
    """The go-ahead table: one row per lifecycle stage, each with at least one link."""
    text = path.read_text()
    if STAGE_TABLE_HEAD not in text:
        return [f"{path.name}: no go-ahead table ('{STAGE_TABLE_HEAD}')"]
    rows = text.split(STAGE_TABLE_HEAD, 1)[1].splitlines()[2:]
    table: dict[str, str] = {}
    for row in rows:
        if not row.startswith("|"):
            break
        stage = row.split("|")[1].strip().strip("*").lower()
        table[stage] = row
    out = [f"{path.name}: go-ahead table has no {s} row" for s in STAGES if s not in table]
    out += [
        f"{path.name}: {s} row has no link" for s in STAGES if s in table and "](" not in table[s]
    ]
    return out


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
        else:
            conditions = entry.get("conditions", {})
            for event in sorted(set(started) & FILTERED_TRIGGERS):
                if not conditions.get(event):
                    out.append(
                        f"{file}: a {event} trigger needs conditions (it would fire on every action)"
                    )
    out += assisted_problems(flows, triggers)
    out += [
        f".gitlab-ci.yml: {job} releases or deploys without when: manual"
        for job in unmanual_release_jobs()
    ]
    out += stage_table_problems(README) + stage_table_problems(DOC)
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
