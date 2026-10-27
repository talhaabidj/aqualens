"""Lifecycle report: how this service is looked after, as one document from records no model wrote.

The product shows how its science is checked (``/verified``) but not how the service itself is
looked after after the code is written: what the daily watches read, what the agents committed and
on whose go-ahead, what the scanners found and who decided, what was released, deployed and
monitored, and what the guards on the guards measure. All of that exists as GitLab jobs, artifacts
and issues. This script reads those records once a day and writes ``reports/lifecycle/lifecycle.json``
for the API to serve (``GET /api/v1/verified/lifecycle``) and the ``/verified/lifecycle`` page to show.

Every stage of GitLab's lifecycle (plan, create, verify, package, secure, release, configure,
monitor, govern) gets ``{"result", "last_run_at", "facts": [...], "links": [...]}``. ``result`` is
``ok``, ``warn`` or ``none`` (nothing has run). A missing record gives a "not run yet" fact, never a
guess. Everything comes from the public GitLab API (no token needed; ``GITLAB_TOKEN`` is used when
present for the rate limit) and from files in the checkout (ledgers, truth, decisions, incidents).

Usage:  python ci/lifecycle_report.py build --out reports/lifecycle [--repo .]
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tomllib
import urllib.parse
import urllib.request
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

Get = Callable[[str], Any]
"""path relative to /api/v4 -> decoded JSON (raises on any HTTP error)."""

STAGES = (
    "plan",
    "create",
    "verify",
    "package",
    "secure",
    "release",
    "configure",
    "monitor",
    "govern",
)
SCAN_PAGES = 5  # newest 500 jobs: enough for every daily job and the last weeks of merge requests
PIPELINE_PAGES = 2  # without a token: the newest 200 pipelines, one jobs call each
FOOTPRINT_RUNS = 10
GOAHEAD_RUNS = 30


# ---------------------------------------------------------------------------------- GitLab access


def api_get(api: str, project: str, token: str | None) -> Get:  # pragma: no cover - network
    def get(path: str) -> Any:
        req = urllib.request.Request(f"{api}/{path}")
        if token:
            req.add_header("PRIVATE-TOKEN", token)
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read())

    return get


def _try(get: Get, path: str, default: Any = None) -> Any:
    try:
        return get(path)
    except Exception:  # noqa: BLE001 (a failed read is a missing record)
        return default


def scan_jobs(get: Get, project: str, pages: int = SCAN_PAGES) -> list[dict[str, Any]]:
    """The newest finished jobs of the project (success and failed), newest first.

    The project-wide jobs list needs a token even on a public project; with one (CI) it is read
    in pages. Without one, the newest pipelines are walked and their jobs read one pipeline at a
    time, which the public API allows.
    """
    jobs: list[dict[str, Any]] = []
    try:
        for page in range(1, pages + 1):
            batch = get(
                f"projects/{project}/jobs?scope[]=success&scope[]=failed&per_page=100&page={page}"
            )
            if not batch:
                break
            jobs.extend(batch)
            if len(batch) < 100:
                break
        return jobs
    except Exception:  # noqa: BLE001 (401 without a token: walk the pipelines instead)
        jobs = []
    for page in range(1, PIPELINE_PAGES + 1):
        pipelines = _try(get, f"projects/{project}/pipelines?per_page=100&page={page}", []) or []
        for pipeline in pipelines:
            for j in (
                _try(get, f"projects/{project}/pipelines/{pipeline['id']}/jobs?per_page=100", [])
                or []
            ):
                if j.get("status") in ("success", "failed"):
                    jobs.append(j)
        if len(pipelines) < 100:
            break
    jobs.sort(key=lambda j: j.get("finished_at") or "", reverse=True)
    return jobs


def newest(
    jobs: list[dict[str, Any]],
    name: str,
    ref: str | None = "main",
    status: str | None = "success",
) -> dict[str, Any] | None:
    for j in jobs:
        if j.get("name") != name:
            continue
        if ref and j.get("ref") != ref:
            continue
        if status and j.get("status") != status:
            continue
        return j
    return None


def artifact(get: Get, project: str, job: dict[str, Any] | None, path: str) -> Any:
    if not job:
        return None
    return _try(get, f"projects/{project}/jobs/{job['id']}/artifacts/{path}")


def link(title: str, url: str | None) -> dict[str, str]:
    return {"title": title, "url": url or ""}


def _stage(
    result: str, last_run_at: str | None, facts: list[str], links: list[dict[str, str]]
) -> dict[str, Any]:
    return {
        "result": result,
        "last_run_at": last_run_at,
        "facts": facts,
        "links": [l for l in links if l["url"]],
    }


def not_run(what: str) -> dict[str, Any]:
    return _stage("none", None, [f"{what}: not run yet"], [])


# ---------------------------------------------------------------------------------- the strip


def main_status(get: Get, project: str) -> dict[str, Any]:
    """The default branch's newest finished pipeline, how long it has been green, and the open
    main-failing issue if any."""
    pipelines = _try(get, f"projects/{project}/pipelines?ref=main&per_page=30", []) or []
    finished = [p for p in pipelines if p.get("status") in ("success", "failed")]
    newest_p = finished[0] if finished else None
    green_since = None
    if newest_p and newest_p["status"] == "success":
        for p in finished:
            if p["status"] != "success":
                break
            green_since = p.get("updated_at") or p.get("created_at")
    failing = (
        _try(
            get,
            f"projects/{project}/issues?state=opened&labels=main-failing&per_page=1",
            [],
        )
        or []
    )
    return {
        "sha": (newest_p or {}).get("sha"),
        "status": (newest_p or {}).get("status", "unknown"),
        "url": (newest_p or {}).get("web_url"),
        "green_since": green_since,
        "failing_issue": (link(failing[0]["title"], failing[0]["web_url"]) if failing else None),
    }


def release_info(repo: Path, project_url: str | None = None) -> dict[str, Any] | None:
    """The newest released approval ledger in the checkout."""
    ledgers = sorted(repo.glob("backend/ledgers/v*.json"))
    if not ledgers:
        return None
    doc = json.loads(ledgers[-1].read_text(encoding="utf-8"))
    rules = doc.get("rules") or []
    return {
        "version": doc.get("version"),
        "tag": doc.get("tag"),
        "url": f"{project_url}/-/releases/{doc.get('tag')}" if project_url else None,
        "built_at": doc.get("built_at"),
        "ok": bool(doc.get("ok")),
        "counts": doc.get("counts") or {},
        "rules_pass": sum(1 for r in rules if r.get("status") == "pass"),
        "rules": len(rules),
    }


DRIFT_AGENT = "drift-explainer"
BRIEF_MARK = "<!-- decision-brief:start -->"


def latest_science_mr_links(
    get: Get, project: str, pages: int = 2
) -> dict[str, dict[str, str] | None]:
    """The newest merge request carrying a decision brief, and the newest Drift Explainer note.

    Both live on individual merge requests (the brief in the description, the before/after as a
    note by the flow's service account), so the lifecycle page could not show them. One pass over
    the newest merge requests by update time; notes are read only for the ones that carry a brief,
    until one Drift Explainer note is found.
    """
    brief: dict[str, str] | None = None
    drift: dict[str, str] | None = None
    for page in range(1, pages + 1):
        mrs = (
            _try(
                get,
                f"projects/{project}/merge_requests?state=all&order_by=updated_at&per_page=50&page={page}",
                [],
            )
            or []
        )
        for mr in mrs:
            if BRIEF_MARK not in (mr.get("description") or ""):
                continue
            if not mr.get("web_url"):
                continue  # a record without a page cannot be linked
            if brief is None:
                brief = link(f"newest decision brief: !{mr['iid']}", mr["web_url"])
            if drift is None:
                notes = (
                    _try(
                        get,
                        f"projects/{project}/merge_requests/{mr['iid']}/notes?per_page=100&sort=desc",
                        [],
                    )
                    or []
                )
                note = next(
                    (
                        n
                        for n in notes
                        if DRIFT_AGENT in ((n.get("author") or {}).get("username") or "")
                    ),
                    None,
                )
                if note and mr.get("web_url"):
                    drift = link(
                        f"newest Drift Explainer before/after: !{mr['iid']}",
                        f"{mr.get('web_url')}#note_{note['id']}",
                    )
            if brief and drift:
                return {"brief": brief, "drift": drift}
        if len(mrs) < 50:
            break
    return {"brief": brief, "drift": drift}


# ---------------------------------------------------------------------------------- stages


def plan_stage(get: Get, project: str, jobs: list[dict[str, Any]]) -> dict[str, Any]:
    watch = newest(jobs, "upstream-watch", ref=None)
    report = artifact(get, project, watch, "reports/upstream-watch/report.json") or {}
    facts: list[str] = []
    links: list[dict[str, str]] = []
    result = "none"
    if watch and report:
        sites = report.get("sites") or []
        read = [s for s in sites if s.get("acquired")]
        skipped = [s for s in sites if s.get("skipped")]
        failing = [
            s
            for s in read
            if any(not i.get("passed") and not i.get("known") for i in s.get("invariants") or [])
        ]
        facts.append(
            f"Upstream Watch read {len(read)} of {len(sites)} watched lakes"
            + (f"; {len(skipped)} skipped (no clear scene)" if skipped else "")
        )
        facts.append(
            "every physics check held"
            if not failing
            else f"{len(failing)} {'lake fails' if len(failing) == 1 else 'lakes fail'} a physics check"
        )
        provider = report.get("provider") or {}
        if provider.get("checked"):
            facts.append(
                "data provider: delivers what the science assumes"
                if provider.get("healthy")
                else (
                    "data provider changed; results affected"
                    if provider.get("affects_aqualens")
                    else "data provider changed; results not affected"
                )
            )
        result = (
            "ok"
            if not failing
            and (
                not provider.get("checked")
                or provider.get("healthy")
                or not provider.get("affects_aqualens")
            )
            else "warn"
        )
        links.append(link("Upstream Watch job", watch.get("web_url")))
    else:
        facts.append("Upstream Watch: not run yet")
    outside = (
        _try(
            get,
            f"projects/{project}/issues?state=opened&labels=outside-check&per_page=5",
            [],
        )
        or []
    )
    if outside:
        facts.append(
            f"Outside Check: {len(outside)} finding{'s' if len(outside) != 1 else ''} waiting for a decision"
        )
        links.append(link(f"#{outside[0]['iid']}", outside[0]["web_url"]))
    return _stage(result, (watch or {}).get("finished_at"), facts, links)


def refusals_on_record(repo: Path) -> int:
    """Rows of the refusals table in docs/assisted_loop.md (header and rule rows left out)."""
    text = (
        (repo / "docs/assisted_loop.md").read_text(encoding="utf-8")
        if (repo / "docs/assisted_loop.md").exists()
        else ""
    )
    m = re.search(r"^## Refusals on record\n(.*?)(?=^## |\Z)", text, re.DOTALL | re.MULTILINE)
    if not m:
        return 0
    rows = [l for l in m.group(1).splitlines() if l.startswith("| ")]
    return max(0, len(rows) - 1)  # the header row


def create_stage(get: Get, project: str, jobs: list[dict[str, Any]], repo: Path) -> dict[str, Any]:
    refresh = newest(jobs, "ledger-refresh")
    ledger = artifact(get, project, refresh, "reports/ledger/unreleased.json")
    if not isinstance(ledger, dict) or ledger.get("version") != "unreleased":
        committed = repo / "backend/ledgers/unreleased.json"
        ledger = json.loads(committed.read_text(encoding="utf-8")) if committed.exists() else None
    if not ledger:
        return not_run("Approval ledger since the last release")
    counts = ledger.get("counts") or {}
    rules = ledger.get("rules") or []
    broken = [r.get("id") for r in rules if r.get("status") == "fail"]
    facts = [
        (
            f"{counts.get('agent_commits', 0)} agent commits in {counts.get('merge_requests', 0)} merge requests since the last release, every one on a recorded go-ahead"
            if not broken
            else f"ledger rule broken: {', '.join(map(str, broken))}"
        ),
        f"{counts.get('agents_started', 0)} agent runs started by a person's action",
    ]
    refusals = refusals_on_record(repo)
    if refusals:
        facts.append(f"{refusals} refusals on record")
    return _stage(
        "warn" if broken else "ok",
        ledger.get("built_at"),
        facts,
        [link("ledger-refresh job", (refresh or {}).get("web_url"))],
    )


def verify_stage(get: Get, project: str, jobs: list[dict[str, Any]], repo: Path) -> dict[str, Any]:
    et = newest(jobs, "earth-truth", status=None)
    expectations = repo / "backend/truth/expectations.json"
    scenes = 0
    if expectations.exists():
        doc = json.loads(expectations.read_text(encoding="utf-8"))
        scenes = len(doc.get("sites", doc))

    facts: list[str] = []
    links: list[dict[str, str]] = []
    result = "none"
    if et:
        ok = et.get("status") == "success"
        facts.append(
            f"Earth Truth {'passed' if ok else 'failed'} on main: the production science on {scenes} real scenes"
        )
        result = "ok" if ok else "warn"
        links.append(link("earth-truth job", et.get("web_url")))
    else:
        facts.append("Earth Truth: not run on main yet")
    science = repo / "frontend/lib/science.json"
    if science.exists():
        conf = json.loads(science.read_text(encoding="utf-8")).get("confidence") or {}
        if conf.get("lab_rms_points") and conf.get("lab_within_rms_share") is not None:
            facts.append(
                f"lab-checked: within ±{round(conf['lab_rms_points'])} points on {round(conf['lab_within_rms_share'] * 100)} % of {conf.get('lab_rms_samples', '?')} samples"
            )
    tvn = newest(jobs, "then-vs-now", status=None)
    report = artifact(get, project, tvn, "reports/then-vs-now/report.json") if tvn else None
    if isinstance(report, dict):
        earth = report.get("earth_truth") or {}
        rows = earth.get("rows") or []
        failed = sum(len((r.get("then") or {}).get("failed") or []) for r in rows)
        checks = sum(len((r.get("then") or {}).get("checks") or []) for r in rows)
        moved = earth.get("level_changed")
        if rows and checks:
            facts.append(
                f"the May code under today's checks: {failed} of {checks} checks fail"
                + (
                    f"; the level differs on {moved} of {len(rows)} scenes"
                    if moved is not None
                    else ""
                )
            )
        links.append(link("then-vs-now job", tvn.get("web_url")))
    return _stage(result, (et or {}).get("finished_at"), facts, links)


def package_stage(jobs: list[dict[str, Any]], release: dict[str, Any] | None) -> dict[str, Any]:
    pkg = newest(jobs, "package-api", status=None)
    if not pkg and release:
        return _stage(
            "ok",
            release["built_at"],
            [
                (
                    f"v{release['version']}: API and web images built by commit SHA, scanned, "
                    "with SBOMs and the evidence bundle (release pipeline older than the jobs read)"
                )
            ],
            [link(f"release {release['tag']}", f"{release.get('url') or ''}")],
        )
    if not pkg:
        return not_run("Image build")
    facts = [
        "API and web images built by commit SHA, scanned, with SBOMs"
        + (f"; evidence bundle for v{release['version']}" if release else "")
    ]
    return _stage(
        "ok" if pkg.get("status") == "success" else "warn",
        pkg.get("finished_at"),
        facts,
        [link("package-api job", pkg.get("web_url"))],
    )


def parse_security(description: str) -> dict[str, int]:
    m = re.search(r"\*\*(\d+) Critical and (\d+) High findings are open\*\*", description or "")
    d = re.search(r"(\d+) more are decided", description or "")
    return {
        "critical": int(m.group(1)) if m else 0,
        "high": int(m.group(2)) if m else 0,
        "decided": int(d.group(1)) if d else 0,
    }


def secure_stage(get: Get, project: str, jobs: list[dict[str, Any]], repo: Path) -> dict[str, Any]:
    issues = (
        _try(
            get,
            f"projects/{project}/issues?state=opened&labels=security&per_page=1",
            [],
        )
        or []
    )
    facts: list[str] = []
    links: list[dict[str, str]] = []
    result = "ok"
    last = None
    if issues:
        counts = parse_security(issues[0].get("description") or "")
        facts.append(
            f"{counts['critical']} Critical and {counts['high']} High findings open, {counts['decided']} decided by a person"
        )
        links.append(link(f"#{issues[0]['iid']}", issues[0]["web_url"]))
        result = "warn" if counts["critical"] else "ok"
        last = issues[0].get("updated_at")
    else:
        facts.append("Security Watch: no open findings")
    decisions = repo / "ci/security-decisions.toml"
    if decisions.exists():
        n = len(tomllib.loads(decisions.read_text(encoding="utf-8")).get("decision") or [])
        facts.append(f"{n} recorded decisions in ci/security-decisions.toml")
    audit = newest(jobs, "pip-audit", status=None)
    if audit:
        facts.append(
            f"pip-audit on main: {'passed' if audit.get('status') == 'success' else 'failed'}"
        )
        links.append(link("pip-audit job", audit.get("web_url")))
        if audit.get("status") != "success":
            result = "warn"
    return _stage(result, last, facts, links)


def release_stage(release: dict[str, Any] | None, project_url: str) -> dict[str, Any]:
    if not release:
        return not_run("Release")
    c = release["counts"]
    facts = [
        f"v{release['version']} released {str(release['built_at'] or '')[:10]}: {c.get('merge_requests', 0)} merge requests, {c.get('agents_started', 0)} agent runs, {c.get('agent_commits', 0)} agent commits",
        (
            f"approval ledger: {release['rules_pass']} of {release['rules']} rules hold"
            if release["ok"]
            else "approval ledger: a rule is broken"
        ),
    ]
    return _stage(
        "ok" if release["ok"] else "warn",
        release["built_at"],
        facts,
        [
            link(
                f"release {release['tag']}",
                f"{project_url}/-/releases/{release['tag']}",
            )
        ],
    )


# The two deployment layouts: Cloud Run (deploy/gcp) and Render + Vercel (deploy/hosted). Both
# deploy jobs run the same production checks and leave reports/production-health/health.json.
DEPLOY_JOBS = ("deploy-production", "deploy-hosted")
LAYOUT = {"deploy-production": "Cloud Run", "deploy-hosted": "Render API + Vercel web app"}


def newest_of(
    jobs: list[dict[str, Any]], names: tuple[str, ...], ref: str | None = "main"
) -> dict[str, Any] | None:
    """The newest job named any of ``names`` (jobs come newest first), whatever its status."""
    for j in jobs:
        if j.get("name") in names and (not ref or j.get("ref") == ref):
            return j
    return None


def configure_stage(jobs: list[dict[str, Any]], repo: Path) -> dict[str, Any]:
    deploy = newest_of(jobs, DEPLOY_JOBS)
    if not deploy:
        written = [
            f"{layout} deployment written (deploy/{folder})"
            for layout, folder in (("Cloud Run", "gcp"), ("Render + Vercel", "hosted"))
            if (repo / f"deploy/{folder}/deploy.sh").exists()
        ]
        return _stage(
            "none",
            None,
            [*(written or ["no deployment code"]), "no production deployment run yet"],
            [],
        )
    name = str(deploy.get("name"))
    return _stage(
        "ok" if deploy.get("status") == "success" else "warn",
        deploy.get("finished_at"),
        [
            f"{name} ({LAYOUT[name]}) {'succeeded' if deploy.get('status') == 'success' else 'failed'}"
        ],
        [link(f"{name} job", deploy.get("web_url"))],
    )


def production_up(record: dict[str, Any]) -> bool:
    """Whether a production health record (deploy/gcp/verify.sh) says production is up.

    Records from 27 Oct on state it as "up". Older ones carry it only when a request failed early
    ("up": false); otherwise it follows from the record, by verify.sh's own rule.
    """
    if "up" in record:
        return bool(record["up"])
    web = record.get("web_status")
    return (
        isinstance(web, int)
        and 200 <= web < 300
        and record.get("earth_truth") != "fail"
        and (record.get("science_health") or {}).get("status") != "degraded"
        and (record.get("models") or {}).get("status") != "retired"
    )


def monitor_stage(get: Get, project: str, jobs: list[dict[str, Any]]) -> dict[str, Any]:
    facts: list[str] = []
    links: list[dict[str, str]] = []
    result = "none"
    last = None
    staging = newest(jobs, "deploy-staging", status=None)
    if staging:
        facts.append(
            f"staging deployed inside CI on {str(staging.get('finished_at') or '')[:10]}: {'checks passed' if staging.get('status') == 'success' else 'checks failed'}"
        )
        links.append(link("deploy-staging job", staging.get("web_url")))
        result = "ok" if staging.get("status") == "success" else "warn"
        last = staging.get("finished_at")
    # The newest production check that left a record: the daily one (any ref, it runs on the
    # schedule), or the one a deploy job on main ran right after deploying. A deploy job that failed
    # before its checks leaves none and must not hide an older good record. At most a few jobs are
    # read.
    health: dict[str, Any] | None = None
    record: Any = None
    candidates = [
        j
        for j in jobs
        if j.get("name") == "production-health"
        or (j.get("name") in DEPLOY_JOBS and j.get("ref") == "main")
    ]
    for j in candidates[:5]:
        found = artifact(get, project, j, "reports/production-health/health.json")
        if isinstance(found, dict):
            health, record = j, found
            break
    if health is not None and isinstance(record, dict):
        up = production_up(record)
        when = "daily check" if health and health.get("name") == "production-health" else "check"
        facts.append(
            f"production {'up' if up else 'down'} at the last {when} ({str(record.get('checked_at') or '')[:16]} UTC)"
        )
        links.append(link(f"{health.get('name')} job", health.get("web_url")))
        result = "ok" if up else "warn"
        last = health.get("finished_at")
    else:
        facts.append("production: not deployed, no daily check yet")
    return _stage(result, last, facts, links)


def govern_stage(
    get: Get, project: str, jobs: list[dict[str, Any]], main: dict[str, Any]
) -> dict[str, Any]:
    facts: list[str] = []
    links: list[dict[str, str]] = []
    result = "ok"
    guard_jobs = [j for j in jobs if j.get("name") == "goahead"][:GOAHEAD_RUNS]
    if guard_jobs:
        passed = sum(1 for j in guard_jobs if j.get("status") == "success")
        facts.append(
            f"go-ahead guard: {passed} of {len(guard_jobs)} recent merge request pipelines matched every agent commit to a person's go-ahead"
        )
        links.append(link("newest goahead job", guard_jobs[0].get("web_url")))
        if passed < len(guard_jobs):
            result = "warn"
    notes = newest(jobs, "agent-notes", ref=None)
    report = artifact(get, project, notes, "reports/agent-notes/report.json") if notes else None
    if isinstance(report, dict) and (report.get("totals") or {}).get("backed_share") is not None:
        t = report["totals"]
        facts.append(
            f"agent notes judged by code: {t['backed']} of {t['cited']} numbers backed by a record ({round(t['backed_share'] * 100)} %)"
        )
        links.append(link("agent-notes job", notes.get("web_url")))
    mutation = newest(jobs, "mutation", ref=None)
    mreport = artifact(get, project, mutation, "reports/mutation/report.json") if mutation else None
    if isinstance(mreport, dict) and mreport.get("checks"):
        total = sum(r.get("total", 0) for r in mreport["checks"])
        killed = sum(r.get("killed", 0) for r in mreport["checks"])
        if total:
            facts.append(
                f"the guards tested by breaking them: {killed} of {total} planted bugs caught ({round(killed / total * 100)} %)"
            )
        links.append(link("mutation job", mutation.get("web_url")))
    if main.get("failing_issue"):
        facts.append("main is failing; merges stop until it is fixed")
        links.append(main["failing_issue"])
        result = "warn"
    else:
        facts.append("main-health: green")
    if not facts:
        return not_run("Governance checks")
    last = (guard_jobs[0] if guard_jobs else notes or mutation or {}).get("finished_at")
    return _stage(result, last, facts, links)


# ---------------------------------------------------------------------------------- lists


def parse_inbox(description: str) -> list[dict[str, str]]:
    """The rows of the go-ahead inbox table: what, item (title), link, next action."""
    out = []
    for line in (description or "").splitlines():
        if not line.startswith("| ") or line.startswith(("| What", "|---")):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 3:
            continue
        m = re.match(r"\[([^\]]+)\]\(([^)]+)\)\s*(.*)", cells[1])
        out.append(
            {
                "kind": cells[0],
                "ref": m.group(1) if m else "",
                "url": m.group(2) if m else "",
                "title": (m.group(3) if m else cells[1]).strip(),
                "next": re.sub(r"\*\*", "", cells[2]),
            }
        )
    return out


def inbox(get: Get, project: str) -> dict[str, Any]:
    issues = (
        _try(
            get,
            f"projects/{project}/issues?state=opened&labels=go-ahead-inbox&per_page=1",
            [],
        )
        or []
    )
    if not issues:
        return {"url": None, "updated_at": None, "items": []}
    return {
        "url": issues[0]["web_url"],
        "updated_at": issues[0].get("updated_at"),
        "items": parse_inbox(issues[0].get("description") or ""),
    }


def incidents(repo: Path) -> list[dict[str, Any]]:
    f = repo / "docs/incidents.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else []


def pipelines_footprint(get: Get, project: str, jobs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """SCI per pipeline from the newest green-report jobs on main."""
    out = []
    for j in [
        j
        for j in jobs
        if j.get("name") == "green-report"
        and j.get("ref") == "main"
        and j.get("status") == "success"
    ][:FOOTPRINT_RUNS]:
        r = artifact(get, project, j, "reports/green/report.json")
        # A pipeline that ran none of the Eco CI jobs (a docs-only or CI-only merge) measured
        # nothing: its 0 is not a footprint and is left out rather than shown as "0 g".
        if (
            isinstance(r, dict)
            and r.get("sci_g_per_pipeline") is not None
            and (r.get("energy_joules") or 0) > 0
        ):
            out.append(
                {
                    "pipeline_id": (
                        j.get("pipeline", {}).get("id")
                        if isinstance(j.get("pipeline"), dict)
                        else None
                    ),
                    "finished_at": j.get("finished_at"),
                    "sci_g": r["sci_g_per_pipeline"],
                    "energy_joules": r.get("energy_joules"),
                    "url": j.get("web_url"),
                }
            )
    return out


# ---------------------------------------------------------------------------------- build


def build(
    get: Get, project: str, repo: Path, project_url: str, now: datetime | None = None
) -> dict[str, Any]:
    jobs = scan_jobs(get, project)
    main = main_status(get, project)
    release = release_info(repo, project_url)
    mr_links = latest_science_mr_links(get, project)
    stages = {
        "plan": plan_stage(get, project, jobs),
        "create": create_stage(get, project, jobs, repo),
        "verify": verify_stage(get, project, jobs, repo),
        "package": package_stage(jobs, release),
        "secure": secure_stage(get, project, jobs, repo),
        "release": release_stage(release, project_url),
        "configure": configure_stage(jobs, repo),
        "monitor": monitor_stage(get, project, jobs),
        "govern": govern_stage(get, project, jobs, main),
    }
    if mr_links["brief"]:
        stages["create"]["facts"].append(
            f"{mr_links['brief']['title']}: the Earth Truth verdict, the scores that move, "
            "the lab truth and the go-aheads still missing, written by CI into the merge request"
        )
        stages["create"]["links"].append(mr_links["brief"])
    if mr_links["drift"]:
        stages["verify"]["facts"].append(
            f"{mr_links['drift']['title']}: what the change does to public scores, as a note "
            "on the merge request"
        )
        stages["verify"]["links"].append(mr_links["drift"])
    box = inbox(get, project)
    return {
        "generated_at": (now or datetime.now(UTC)).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "project_url": project_url,
        "main": main,
        "release": release,
        "production": {
            "deployed": stages["monitor"]["result"] != "none"
            and any(
                "production up" in f or "production down" in f for f in stages["monitor"]["facts"]
            )
        },
        "stages": [{"id": s, **stages[s]} for s in STAGES],
        "inbox": box,
        "incidents": incidents(repo),
        "pipelines_footprint": pipelines_footprint(get, project, jobs),
        "jobs_scanned": len(jobs),
    }


def main(argv: list[str] | None = None) -> int:  # pragma: no cover - CLI
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--out", type=Path, default=Path("reports/lifecycle"))
    b.add_argument("--repo", type=Path, default=Path("."))
    args = p.parse_args(argv)
    api = os.environ.get("CI_API_V4_URL", "https://gitlab.com/api/v4")
    project = os.environ.get("CI_PROJECT_ID", "87574631")
    project_url = os.environ.get(
        "CI_PROJECT_URL",
        "https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens",
    )
    get = api_get(api, urllib.parse.quote(project, safe=""), os.environ.get("GITLAB_TOKEN"))
    doc = build(get, urllib.parse.quote(project, safe=""), args.repo, project_url)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "lifecycle.json").write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    lines = [f"# Lifecycle report, {doc['generated_at']}", ""]
    for s in doc["stages"]:
        lines.append(f"- **{s['id']}** ({s['result']}): " + "; ".join(s["facts"]))
    (args.out / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
