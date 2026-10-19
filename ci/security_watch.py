"""Security Watch: the open Critical and High findings on the default branch, as one evidence issue.

GitLab's vulnerability report holds every finding of the scanners (dependency, container, SAST,
secret detection) on the default branch. Security Watch reads that report, groups what is still
open by where it comes from (a lockfile, an image, a source file), and keeps one issue labelled
``security`` up to date with it. When it files the issue it starts Security Triage (advisory: it
only posts a note) through the flows API, the way Upstream Watch starts Upstream Analyst. The
decisions stay with a person: assigning the issue to Science Fix Proposal to have a fix written, or
merging a decision for a finding that cannot be exploited here into ``ci/security-decisions.toml``.

Why a file and not a dismissal: this project's roles cannot dismiss findings in the vulnerability
report (``admin_vulnerability`` is not granted). A decision in a reviewed file is public, versioned
and merged by a person, like ``ci/licence-exceptions.toml``; the scanners keep reporting everything.

It only reads, and writes that one issue: its description, a note when new findings appear or when
none remain, and nothing else. The report reflects the last finished pipeline on the default branch.

    python ci/security_watch.py [--dry-run]        # GITLAB_TOKEN in CI, else the local glab login
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import tomllib
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from decision_brief import Api, Project, glab_api, token_api  # noqa: E402
from gitlab_gql import Gql, default_transport  # noqa: E402

LABEL = "security"
TITLE = "Security Watch: Critical and High findings on main wait for a decision"
TRIAGE = "AquaLens · Security Triage"
SEVERITIES = ("CRITICAL", "HIGH")
MARK = "security-watch ids:"  # hidden in the description: which findings it already reported
ROWS_PER_SOURCE = 12
DECISIONS = Path(__file__).resolve().parent / "security-decisions.toml"
KINDS = {"false positive", "used in tests", "not applicable", "accepted risk"}

QUERY = """
query($path: ID!, $after: String) {
  project(fullPath: $path) {
    vulnerabilities(severity: [CRITICAL, HIGH], state: [DETECTED, CONFIRMED], first: 100,
                    after: $after) {
      pageInfo { hasNextPage endCursor }
      nodes {
        id title severity reportType webUrl resolvedOnDefaultBranch solution
        identifiers { externalType externalId }
        location {
          ... on VulnerabilityLocationDependencyScanning {
            file dependency { package { name } version }
          }
          ... on VulnerabilityLocationContainerScanning {
            image dependency { package { name } version }
          }
          ... on VulnerabilityLocationSast { file startLine }
          ... on VulnerabilityLocationSecretDetection { file startLine }
        }
      }
    }
  }
}
"""

SCANNERS = {
    "DEPENDENCY_SCANNING": "dependency",
    "CONTAINER_SCANNING": "container",
    "SAST": "SAST",
    "SECRET_DETECTION": "secret detection",
}


@dataclass(frozen=True)
class Finding:
    id: int
    title: str
    severity: str
    scanner: str
    source: str  # the lockfile, image or file it was found in
    what: str  # package@version, or file:line
    fix_known: bool
    url: str


@dataclass
class Source:
    name: str
    scanner: str
    findings: list[Finding] = field(default_factory=list)

    @property
    def counts(self) -> Counter[str]:
        return Counter(f.severity for f in self.findings)


def _image(image: str) -> str:
    """A container image without its registry path: ``api:6939b2c0d090``."""
    name = image.rsplit("/", 1)[-1]
    repo, _, tag = name.partition(":")
    return f"{repo}:{tag[:12]}" if tag else repo


def finding(node: dict[str, Any]) -> Finding | None:
    """One open finding from a vulnerability node; None when it is gone from the default branch."""
    if node.get("resolvedOnDefaultBranch"):
        return None
    loc = node.get("location") or {}
    dep = loc.get("dependency") or {}
    package = (dep.get("package") or {}).get("name")
    scanner = SCANNERS.get(node.get("reportType") or "", node.get("reportType") or "?")
    file = loc.get("file") or "(no location)"
    if loc.get("image"):
        source = _image(loc["image"])
    elif package:
        source = file  # the lockfile
    else:
        source = "source files"  # SAST and secret detection: one group per scanner, file:line rows
    if package:
        what = f"{package}@{dep.get('version')}"
    elif loc.get("startLine"):
        what = f"{file}:{loc['startLine']}"
    else:
        what = file
    solution = (node.get("solution") or "").strip()
    return Finding(
        id=int(str(node["id"]).rsplit("/", 1)[-1]),
        title=node.get("title") or "",
        severity=node["severity"].title(),
        scanner=scanner,
        source=source,
        what=what,
        fix_known=bool(solution) and not solution.lower().startswith("unfortunately"),
        url=node.get("webUrl") or "",
    )


def read_findings(gql: Gql, path: str) -> list[Finding]:  # pragma: no cover - network
    out: list[Finding] = []
    after: str | None = None
    while True:
        page = gql(QUERY, {"path": path, "after": after})["project"]["vulnerabilities"]
        out += [f for n in page["nodes"] if (f := finding(n))]
        if not page["pageInfo"]["hasNextPage"]:
            return out
        after = page["pageInfo"]["endCursor"]


def group(findings: Iterable[Finding]) -> list[Source]:
    """Findings by where they come from, the source with most Critical, then High, first."""
    by: dict[tuple[str, str], Source] = {}
    for f in findings:
        by.setdefault((f.source, f.scanner), Source(f.source, f.scanner)).findings.append(f)
    for s in by.values():
        s.findings.sort(key=lambda f: (f.severity != "Critical", f.what, f.id))
    return sorted(
        by.values(), key=lambda s: (-s.counts["Critical"], -s.counts["High"], s.name, s.scanner)
    )


def fingerprint(findings: Iterable[Finding]) -> str:
    ids = sorted(f.id for f in findings)
    return hashlib.sha256(",".join(map(str, ids)).encode()).hexdigest()[:12]


def reported_ids(description: str) -> set[int]:
    """The finding ids an earlier run wrote into the issue description."""
    m = re.search(rf"<!-- {re.escape(MARK)} ([\d,]*) -->", description or "")
    return {int(x) for x in m.group(1).split(",") if x} if m else set()


def _cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


@dataclass(frozen=True)
class Decision:
    kind: str
    reason: str
    decided: str


def load_decisions(text: str) -> dict[int, Decision]:
    """Finding id → the person's decision, from ``ci/security-decisions.toml``.

    Each ``[[decision]]`` names its finding ``ids``, a ``kind`` (false positive, used in tests, not
    applicable, accepted risk), the ``reason`` and where it was ``decided``. Raises ValueError on an
    entry a reviewer could not check.
    """
    out: dict[int, Decision] = {}
    for i, entry in enumerate(tomllib.loads(text).get("decision", []), 1):
        kind, reason, decided = (
            str(entry.get(k) or "").strip() for k in ("kind", "reason", "decided")
        )
        ids = entry.get("ids")
        # A list of integers only: a string would iterate its digits and hide unrelated findings.
        well_formed = (
            isinstance(ids, list)
            and bool(ids)
            and all(isinstance(x, int) and not isinstance(x, bool) for x in ids)
        )
        if kind not in KINDS or not reason or not decided or not well_formed:
            raise ValueError(
                f"decision {i}: needs ids, a kind in {sorted(KINDS)}, a reason and decided"
            )
        for fid in ids:
            out[int(fid)] = Decision(kind, reason, decided)
    return out


def body(
    findings: list[Finding],
    commit: str,
    at: str,
    decided: list[tuple[Finding, Decision]] | None = None,
) -> str:
    """The issue description: a summary table by source, the findings of each source, and the
    findings a person decided."""
    decided = decided or []
    sources = group(findings)
    total = Counter(f.severity for f in findings)
    lines = [
        f"Security Watch read GitLab's vulnerability report for the default branch "
        f"(head `{commit[:8]}`, read `{at}`; the report reflects its last finished pipeline): "
        f"**{total['Critical']} Critical and {total['High']} High findings are open**, "
        f"from {len(sources)} sources."
        + (f" {len(decided)} more are decided (below)." if decided else ""),
        "",
        "Security Triage (advisory) reads this issue and posts what each source is and what to do"
        " about it. The decisions are yours: **assign this issue to**"
        " `@ai-aqualens-science-fix-proposal-gitlab-ai-hackathon` to have the proposed fix written"
        " as an exact diff (then to `@ai-aqualens-science-fix-gitlab-ai-hackathon` to have it"
        " committed in a draft merge request). For a finding Security Triage shows cannot be"
        " exploited here, the same flows write a decision into `ci/security-decisions.toml`, and"
        " your merge is the decision (this project's roles cannot dismiss findings in the"
        " vulnerability report).",
        "",
        "| Source | Scanner | Critical | High | Fix known |",
        "|---|---|---|---|---|",
    ]
    for s in sources:
        fixable = sum(f.fix_known for f in s.findings)
        lines.append(
            f"| `{_cell(s.name)}` | {s.scanner} | {s.counts['Critical']} | {s.counts['High']} "
            f"| {fixable} of {len(s.findings)} |"
        )
    for s in sources:
        lines += ["", f"#### `{_cell(s.name)}` ({s.scanner})", "", "| Severity | Where | Finding |"]
        lines.append("|---|---|---|")
        for f in s.findings[:ROWS_PER_SOURCE]:
            lines.append(f"| {f.severity} | `{_cell(f.what)}` | [{_cell(f.title)}]({f.url}) |")
        if len(s.findings) > ROWS_PER_SOURCE:
            lines.append(f"| | | and {len(s.findings) - ROWS_PER_SOURCE} more in the report |")
    if decided:
        lines += [
            "",
            f"#### Decided ({len(decided)})",
            "",
            "| Severity | Where | Finding | Decision |",
        ]
        lines.append("|---|---|---|---|")
        for f, d in sorted(decided, key=lambda fd: (fd[0].severity != "Critical", fd[0].what)):
            lines.append(
                f"| {f.severity} | `{_cell(f.what)}` | [{_cell(f.title)}]({f.url}) "
                f"| {d.kind}: {_cell(d.reason)} ({_cell(d.decided)}) |"
            )
    ids = ",".join(str(i) for i in sorted(f.id for f in findings))
    lines += ["", f"Fingerprint: `{fingerprint(findings)}`", f"<!-- {MARK} {ids} -->"]
    return "\n".join(lines) + "\n"


@dataclass
class Plan:
    """What one run does to the issue: nothing, create it, or update it (with an optional note)."""

    action: str  # "none", "create", "update"
    note: str | None = None


def plan(findings: list[Finding], open_issue: dict[str, Any] | None) -> Plan:
    """Decide from the open findings and the open Security Watch issue (if any).

    - findings and no issue: create it (and start Security Triage);
    - an issue and the same findings: nothing;
    - an issue and other findings: update the description; a note lists findings that are new;
    - an issue and no findings: a note says none remain (once); a person closes the issue.
    """
    if open_issue is None:
        return Plan("create") if findings else Plan("none")
    before = reported_ids(open_issue.get("description") or "")
    now = {f.id for f in findings}
    if now == before:
        return Plan("none")
    if not findings:
        return Plan("update", "No Critical or High finding is open on the default branch any more.")
    new = [f for f in findings if f.id not in before]
    if not new:
        return Plan("update")
    rows = "\n".join(f"- {f.severity}: `{f.what}` ({f.scanner}), [{f.title}]({f.url})" for f in new)
    return Plan("update", f"New findings since the last check:\n\n{rows}")


def triage_consumer(nodes: list[dict[str, Any]]) -> int | None:
    for node in nodes:
        if (node.get("item") or {}).get("name") == TRIAGE:
            return int(str(node["id"]).rsplit("/", 1)[-1])
    return None


def start_triage(gql: Gql, api: Api, pid: str, iid: int) -> str:  # pragma: no cover - network
    """Ask Security Triage (advisory) to read the new issue."""
    data = gql(
        "query($id: ProjectID!) { aiCatalogConfiguredItems(projectId: $id) "
        "{ nodes { id item { name } } } }",
        {"id": f"gid://gitlab/Project/{pid}"},
    )
    consumer = triage_consumer(data["aiCatalogConfiguredItems"]["nodes"])
    if consumer is None:
        return "Security Triage is not enabled in this project"
    session = api(
        "POST",
        "ai/duo_workflows/workflows",
        {
            "project_id": pid,
            "issue_id": iid,
            "ai_catalog_item_consumer_id": consumer,
            "goal": (
                f"Security Watch filed issue #{iid}. For each source, say what it is and whether "
                "the findings can be exploited here, and propose the fix or the dismissal. "
                "Advisory only."
            ),
            "environment": "ambient",
            "start_workflow": True,
        },
    )
    return str(session.get("web_url") or session.get("id"))


def run(
    project: Project,
    findings: list[Finding],
    commit: str,
    at: str,
    dry_run: bool,
    start: Callable[[int], str],
    decisions: dict[int, Decision] | None = None,
) -> str:
    decisions = decisions or {}
    decided = [(f, decisions[f.id]) for f in findings if f.id in decisions]
    findings = [f for f in findings if f.id not in decisions]
    issues = project.pages(f"issues?state=opened&labels={LABEL}")
    mine = [i for i in issues if MARK in (i.get("description") or "")]
    open_issue = mine[0] if mine else None
    step = plan(findings, open_issue)
    if step.action == "none":
        return f"nothing to do ({len(findings)} open findings, {len(decided)} decided)"
    text = body(findings, commit, at, decided)
    if dry_run:
        print(text)
        return f"would {step.action}" + (f" and note: {step.note[:80]}" if step.note else "")
    if step.action == "create":
        created = project.api(
            "POST", f"{project.p}/issues", {"title": TITLE, "description": text, "labels": LABEL}
        )
        try:
            print("Security Triage:", start(int(created["iid"])))
        except Exception as exc:  # the issue is the signal; a person can still mention the flow
            print(f"could not start Security Triage: {exc}", file=sys.stderr)
        return str(created["web_url"])
    assert open_issue is not None
    project.api("PUT", f"{project.p}/issues/{open_issue['iid']}", {"description": text})
    if step.note:
        project.api("POST", f"{project.p}/issues/{open_issue['iid']}/notes", {"body": step.note})
    return str(open_issue["web_url"])


def main(argv: list[str] | None = None) -> int:  # pragma: no cover - environment
    from datetime import UTC, datetime

    parser = argparse.ArgumentParser(prog="security_watch")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    env = os.environ
    token = env.get("GITLAB_TOKEN")
    api = token_api(env["CI_API_V4_URL"], token) if token else glab_api()
    gql = default_transport()
    pid = env.get("CI_PROJECT_ID", "87574631")
    path = env.get(
        "CI_PROJECT_PATH", "gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens"
    )
    project = Project(api, pid)
    branch = env.get("CI_DEFAULT_BRANCH", "main")
    commit = project.get(f"repository/branches/{branch}")["commit"]["id"]
    findings = read_findings(gql, path)
    decisions = load_decisions(DECISIONS.read_text()) if DECISIONS.exists() else {}
    at = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M+00:00")
    print(
        run(
            project,
            findings,
            commit,
            at,
            args.dry_run,
            lambda iid: start_triage(gql, api, pid, iid),
            decisions,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
