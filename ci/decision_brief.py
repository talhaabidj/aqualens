"""Decision brief and go-ahead inbox: what waits for a person, and everything needed to decide it.

A science go-ahead used to mean reading seven places: the issue, the merge request, its pipeline,
the Earth Truth job, the Drift Explainer note, the Duo review and the approval ledger. This script
gathers them.

- ``brief``: for one science merge request, a block in its description (between two markers,
  replaced on every run) with the Earth Truth verdict of its latest pipeline, the public reference
  scores that move against the approved values, the lab-truth numbers next to the default branch's,
  and the go-aheads given and still missing, each with the action that gives it.
- ``inbox``: one issue labelled ``go-ahead-inbox`` whose description lists everything open that
  waits for a person (evidence issues, science merge requests, release requests) and the next
  action on each; it also refreshes the brief of every open science merge request.

It only reads, and writes those two descriptions. It never comments, approves, labels or merges, so
the approval ledger (which records notes and decisions) is untouched by it. Everything is read
from the GitLab API, so the CI job and a person's machine compute the same thing.

Usage:  python ci/decision_brief.py brief --mr IID [--dry-run]
        python ci/decision_brief.py inbox [--dry-run]
Auth:   GITLAB_TOKEN (CI) or the local ``glab`` login. ``--dry-run`` prints instead of writing.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gitlab_rate import RATE_LIMITED_ATTEMPTS, pace, retry_after  # noqa: E402
from science_gate import CODEOWNERS, SIGNOFF_LABEL, science_owners, signed_off_by  # noqa: E402

Api = Callable[[str, str, dict[str, Any] | None], Any]
"""(method, path relative to /api/v4, JSON body or None) -> decoded JSON (raw text for files)."""

START, END = "<!-- decision-brief:start -->", "<!-- decision-brief:end -->"
SCIENCE_PATHS = ("backend/app/services/", "backend/app/science/", "backend/truth/")
INBOX_LABEL = "go-ahead-inbox"
DONE, TODO = "✅", "⬜"
SKIP_LABELS = {INBOX_LABEL, "dev-check"}
INBOX_TITLE = "Go-ahead inbox: what waits for a person"
MOVE = 0.1  # a reference score that moves less than this (points) is not listed
DRIFT = "ai-aqualens-drift-explainer"
TRIAGE = "ai-aqualens-science-triage"
PROPOSAL = "ai-aqualens-science-fix-proposal"
FIX = "ai-aqualens-science-fix"
ANALYST = "ai-aqualens-upstream-analyst"
SECURITY_TRIAGE = "ai-aqualens-security-triage"
RELEASE_PROPOSAL = "ai-aqualens-release-scribe-proposal"
RELEASE = "ai-aqualens-release-scribe"


# ---------------------------------------------------------------- transport
TRANSIENT_ATTEMPTS = 4  # a timeout or a 5xx on a GET or PUT is tried again after 2, 4 and 8 s
IDEMPOTENT = {"GET", "PUT"}


def token_api(api_v4: str, token: str, sleep: Callable[[float], None] = time.sleep) -> Api:
    """REST calls with a token. A 429 (GitLab did not act on the call) is tried again after the wait
    GitLab asks for; when few requests are left in GitLab's window, the next call waits for it. A
    timeout, a dropped connection or a 5xx is tried again for a GET or a PUT, which are safe to
    repeat; a POST is not, since GitLab may have acted on it."""

    def call(method: str, path: str, body: dict[str, Any] | None = None) -> Any:
        data = json.dumps(body).encode() if body is not None else None
        transient = 0
        for attempt in range(1, RATE_LIMITED_ATTEMPTS + TRANSIENT_ATTEMPTS + 1):
            req = urllib.request.Request(
                f"{api_v4}/{path}",
                data=data,
                method=method,
                headers={"PRIVATE-TOKEN": token, "Content-Type": "application/json"},
            )
            try:
                with urllib.request.urlopen(req, timeout=60) as resp:
                    raw = resp.read()
                    pace(getattr(resp, "headers", None) or {}, sleep)
                break
            except urllib.error.HTTPError as exc:
                if exc.code == 429 and attempt - transient < RATE_LIMITED_ATTEMPTS:
                    sleep(retry_after(exc.headers or {}, attempt))
                    continue
                if exc.code >= 500 and method in IDEMPOTENT and transient + 1 < TRANSIENT_ATTEMPTS:
                    transient += 1
                    sleep(float(2**transient))
                    continue
                raise
            except (urllib.error.URLError, TimeoutError):
                if method not in IDEMPOTENT or transient + 1 >= TRANSIENT_ATTEMPTS:
                    raise
                transient += 1
                sleep(float(2**transient))
        try:
            return json.loads(raw or b"null")
        except ValueError:
            return raw.decode()

    return call


def glab_api() -> Api:  # pragma: no cover - environment
    def call(method: str, path: str, body: dict[str, Any] | None = None) -> Any:
        cmd = ["glab", "api", "-X", method, path]
        if body is not None:
            cmd += ["-H", "Content-Type: application/json", "--input", "-"]
        out = subprocess.run(
            cmd, input=json.dumps(body) if body is not None else None,
            capture_output=True, text=True, check=True,
        )  # fmt: skip
        try:
            return json.loads(out.stdout or "null")
        except ValueError:
            return out.stdout

    return call


# ---------------------------------------------------------------- reading
def parse_metrics(text: str) -> dict[str, float]:
    """A GitLab metrics report (``name value`` per line) as a dict."""
    out: dict[str, float] = {}
    for line in (text or "").splitlines():
        parts = line.split()
        if len(parts) == 2:
            try:
                out[parts[0]] = float(parts[1])
            except ValueError:
                continue
    return out


def moved_sites(report: dict[str, Any], approved: dict[str, Any]) -> list[dict[str, Any]]:
    """Reference sites whose score or level differs from the approved values, largest move first."""
    rows = []
    for site, now in (report.get("sites") or {}).items():
        out = now.get("outputs") or {}
        was = (approved.get("sites") or {}).get(site)
        if not was or out.get("score") is None:
            continue
        delta = float(out["score"]) - float(was["score"])
        if abs(delta) >= MOVE or out.get("level") != was.get("level"):
            rows.append(
                {
                    "site": site,
                    "was": float(was["score"]),
                    "now": float(out["score"]),
                    "was_level": was.get("level"),
                    "now_level": out.get("level"),
                    "delta": delta,
                }
            )
    return sorted(rows, key=lambda r: -abs(r["delta"]))


def is_science_change(paths: list[str]) -> bool:
    return any(p.startswith(SCIENCE_PATHS) for p in paths)


@dataclass
class Step:
    done: bool
    text: str
    """What was done, or the action that does it."""


def go_aheads(
    mr: dict[str, Any],
    notes: list[dict[str, Any]],
    jobs: dict[str, str],
    label_events: list[dict[str, Any]],
    owners: set[str],
    needs_rebaseline: bool,
    rebaselined: bool = False,
    scores_moved: bool | None = None,
) -> list[Step]:
    """The go-aheads a science merge request needs, in order, done or with the action to take."""
    by = {n["author"]["username"] for n in notes if not n.get("system")}
    bodies = [n["body"] for n in notes]
    drift = any(u.startswith(DRIFT) for u in by)
    duo = any(
        n["author"]["username"] == "GitLabDuo"
        or re.match(r"^requested review from @duo", n["body"])
        for n in notes
    )
    signed = signed_off_by(label_events, mr.get("latest_push_at") or mr["updated_at"])
    restated = any("### Restatement draft" in b for b in bodies)
    steps = [
        Step(
            drift,
            (
                "Drift Explainer posted the before/after"
                if drift
                else (
                    "**Mark this MR ready**: Drift Explainer posts the before/after"
                    if mr.get("draft")
                    else f"Ask `@{DRIFT}-gitlab-ai-hackathon` for the before/after"
                )
            ),
        ),
        Step(
            duo,
            (
                "Duo Code Review requested"
                if duo
                else "Add `duo-code-review-gitlab-ai-hackathon` as a reviewer"
            ),
        ),
    ]
    if needs_rebaseline:
        # Done when the job ran in this pipeline, or when an earlier run already committed values
        # that match this pipeline's report (the job is then manual again in the new pipeline).
        ran = jobs.get("earth-truth-rebaseline") == "success" or rebaselined
        steps.append(
            Step(
                ran,
                (
                    "Approved values re-baselined"
                    if ran
                    else "Run the manual `earth-truth-rebaseline` job (approved values moved)"
                ),
            )
        )
    owner_signed = bool(set(signed) & owners)
    steps.append(
        Step(
            owner_signed,
            (
                f"`{SIGNOFF_LABEL}` by {', '.join(sorted(set(signed) & owners))} after the latest push"
                if owner_signed
                else f"A science owner adds `{SIGNOFF_LABEL}` (after the latest push)"
            ),
        )
    )
    gate = jobs.get("science-gate") == "success"
    steps.append(
        Step(gate, "`science-gate` passed" if gate else "Run the manual `science-gate` job")
    )
    steps.append(Step(mr.get("state") == "merged", "Merge"))
    # Only a change that moves public scores is restated. After the merge, main holds the new
    # values, so the caller says whether scores moved from the MR's own diff.
    if (needs_rebaseline if scores_moved is None else scores_moved) or restated:
        steps.append(
            Step(
                restated,
                (
                    "Restatement drafted"
                    if restated
                    else "After the merge: ask `@ai-aqualens-restatement-writer-gitlab-ai-hackathon` "
                    "for the public notice"
                ),
            )
        )
    return steps


def render_brief(
    pipeline: dict[str, Any] | None,
    et_summary: dict[str, Any] | None,
    moved: list[dict[str, Any]],
    metrics: dict[str, float],
    main_metrics: dict[str, float],
    steps: list[Step],
    read_at: str | None = None,
) -> str:
    """The description block. Numbers come only from the reports it was given."""
    lines = [START, "### Decision brief", ""]
    if pipeline:
        lines.append(
            f"From [pipeline {pipeline['id']}]({pipeline['web_url']}) on `{pipeline['sha'][:8]}`"
            + (f", read `{read_at}`" if read_at else "")
            + ". Written by CI from the pipeline's reports and refreshed by the daily go-ahead "
            "inbox; a go-ahead given since then shows at the next refresh. It decides nothing."
        )
    if et_summary is None:
        lines += ["", "**Earth Truth:** no report yet (the job has not finished)."]
    else:
        new = et_summary.get("new_violations") or []
        verdict = (
            "❌ new physics violations: " + ", ".join(str(v) for v in new)
            if new
            else "✅ every physics invariant holds"
        )
        lines += [
            "",
            f"**Earth Truth:** {verdict} on {et_summary.get('sites', '?')} reference scenes; "
            f"{len(moved)} public reference score(s) move against the approved values.",
        ]
    if moved:
        lines += ["", "| Site | Approved | Now | Level |", "|---|---|---|---|"]
        for r in moved[:10]:
            level = (
                f"**{r['was_level']} → {r['now_level']}**"
                if r["was_level"] != r["now_level"]
                else str(r["now_level"])
            )
            lines.append(f"| {r['site']} | {r['was']:.1f} | {r['now']:.1f} | {level} |")
        if len(moved) > 10:
            lines.append(f"| … {len(moved) - 10} more | | | |")
    lab = []
    for key, name in (("noaa_spearman_rho", "NOAA"), ("gloria_spearman_rho", "GLORIA")):
        if key in metrics:
            was = main_metrics.get(key)
            lab.append(
                f"{name} ρ {metrics[key]:.2f}" + (f" (main {was:.2f})" if was is not None else "")
            )
    if lab:
        lines += ["", "**Lab truth:** " + " · ".join(lab)]
    lines += ["", "**Go-aheads:**", ""]
    # Plain marks, not a Markdown task list: GitLab records each box the job ticks as an action by
    # the token's owner ("marked the checklist item ... as completed"), which a person did not take.
    lines += [f"- {DONE if s.done else TODO} {s.text}" for s in steps]
    lines.append(END)
    return "\n".join(lines)


READ_AT = re.compile(r", read `[^`]*`")


def same_brief(a: str, b: str) -> bool:
    """Equal apart from when the brief was read: a refresh that changes nothing writes nothing."""
    return READ_AT.sub("", a) == READ_AT.sub("", b)


def with_block(description: str, block: str) -> str:
    """The description with the brief block replaced (or appended)."""
    description = description or ""
    if START in description and END in description:
        head, _, rest = description.partition(START)
        _, _, tail = rest.partition(END)
        return head + block + tail
    return description.rstrip() + "\n\n" + block + "\n"


# ---------------------------------------------------------------- inbox
def current_status(notes: list[dict[str, Any]]) -> str | None:
    """The work item status, from the latest "set status to **…**" system note."""
    status = None
    for n in notes:
        if n.get("system") and (m := re.match(r"^set status to \*\*(.+?)\*\*", n["body"])):
            status = m.group(1)
    return status


def evidence_step(notes: list[dict[str, Any]]) -> str:
    """The next action on an Earth Truth evidence issue, read from its notes."""
    status = current_status(notes)
    authors = [n["author"]["username"] for n in notes if not n.get("system")]
    bodies = [n["body"] for n in notes if not n.get("system")]
    if any(a.startswith(FIX) and not a.startswith(PROPOSAL) for a in authors):
        return "a draft MR is open: see its decision brief"
    if any(a.startswith(PROPOSAL) for a in authors) and any(
        "### Science fix proposal" in b for b in bodies
    ):
        return f"read the proposal, then **assign the issue to** `@{FIX}-gitlab-ai-hackathon`"
    if any(a.startswith(TRIAGE) for a in authors):
        return f"read the triage, then **assign the issue to** `@{PROPOSAL}-gitlab-ai-hackathon`"
    if status == "In progress":
        return "Science Triage was started; its note follows"
    if any(a.startswith(ANALYST) for a in authors):
        return "read the analysis, then **move the issue to In progress** (or close it)"
    return "read the evidence, then **move the issue to In progress** (or close it)"


def security_step(
    notes: list[dict[str, Any]], mr_state: Callable[[int], str] = lambda iid: "opened"
) -> str:
    """The next action on a Security Watch issue, read from its notes and its fix MRs' state."""
    authors = [n["author"]["username"] for n in notes if not n.get("system")]
    bodies = [n["body"] for n in notes if not n.get("system")]
    fix_mrs = sorted(
        {
            int(m)
            for n in notes
            if not n.get("system")
            and n["author"]["username"].startswith(FIX)
            and not n["author"]["username"].startswith(PROPOSAL)
            for m in re.findall(r"merge request opened: !(\d+)", n["body"])
        }
    )
    states = {m: mr_state(m) for m in fix_mrs}
    open_mrs = [m for m, st in states.items() if st == "opened"]
    if open_mrs:
        return f"review and merge {', '.join(f'!{m}' for m in open_mrs)}"
    closed = [m for m, st in states.items() if st == "closed"]
    if closed and not any(st == "merged" for st in states.values()):
        return (
            f"{', '.join(f'!{m}' for m in closed)} was closed without merging: ask Security "
            "Triage or Science Fix Proposal for a new fix, or record a decision"
        )
    if fix_mrs:
        done = ", ".join(f"!{m}" for m, st in states.items() if st == "merged")
        return (
            f"fixed in {done}; Security Watch shows what is left: close the issue when nothing "
            "is, or ask Security Triage again when a fix is released"
        )
    if any(a.startswith(PROPOSAL) for a in authors) and any(
        "### Science fix proposal" in b for b in bodies
    ):
        return f"read the proposal, then **assign the issue to** `@{FIX}-gitlab-ai-hackathon`"
    if any(a.startswith(SECURITY_TRIAGE) for a in authors):
        return (
            f"read the triage, then **assign the issue to** `@{PROPOSAL}-gitlab-ai-hackathon` "
            "(for a fix, or for the decisions it records)"
        )
    return f"Security Triage reads it first (or mention `@{SECURITY_TRIAGE}-gitlab-ai-hackathon`)"


def issue_kind(labels: list[str]) -> str | None:
    """What an open issue is, for the inbox; None for issues the inbox leaves out."""
    if SKIP_LABELS & set(labels):
        return None
    if "main-failing" in labels:
        return "Main is failing"
    if "security" in labels:
        return "Security"
    if "earth-truth" in labels:
        return "Evidence"
    if "release" in labels:
        return "Release"
    if "science" in labels:
        return "Science question"
    return "Issue"


MAIN_FAILING_STEP = (
    "read which jobs fail, then fix them in a merge request; merge nothing else until main "
    "passes (the issue closes itself then)"
)


def mr_step(mr: dict[str, Any], brief_missing: list[str] | None) -> str:
    """The next go-ahead on an open merge request (``brief_missing``: a science MR's open steps)."""
    if brief_missing is not None:
        return brief_missing[0] if brief_missing else "every go-ahead is given"
    if mr.get("draft"):
        return "**mark it ready** when it is ready for review"
    return "review it, then merge or close"


def release_step(notes: list[dict[str, Any]]) -> str:
    authors = [n["author"]["username"] for n in notes if not n.get("system")]
    if any(a.startswith(RELEASE) and not a.startswith(RELEASE_PROPOSAL) for a in authors):
        return "the release MR is open: merge it, then run `release` and `deploy-production`"
    if any(a.startswith(RELEASE_PROPOSAL) for a in authors):
        return f"read the proposal, then **assign the issue to** `@{RELEASE}-gitlab-ai-hackathon`"
    return f"**assign the issue to** `@{RELEASE_PROPOSAL}-gitlab-ai-hackathon` for the notes"


WATCH_STEP = (
    "decide: if it is a real condition of that lake, record it with the reason in "
    "`backend/truth/watch_decisions.json` (a merge request); if it is not, reopen the issue and "
    "move it to **In progress** for Science Triage"
)


def undecided_watch(
    report: dict[str, Any] | None, issues: list[dict[str, Any]]
) -> list[tuple[str, str, str]]:
    """Inbox rows for checks failing on a watched lake's newest scene that wait for a decision.

    A failure waits when no open ``earth-truth`` issue carries the report's fingerprint and no
    person recorded it as known (``known`` in the report, from watch_decisions.json). Closing an
    issue is not a decision: on 14-22 October Winam Gulf failed every day after #9 was closed by a
    fix to the reporting, and nothing listed it. ``issues``: every earth-truth issue, any state.
    """
    if not report or report.get("healthy"):
        return []
    fingerprint = report.get("fingerprint") or ""
    carrying = [i for i in issues if fingerprint and fingerprint in (i.get("description") or "")]
    if any(i.get("state") == "opened" for i in carrying):
        return []  # the open issue is already a row
    closed = carrying[0] if carrying else None
    where = (
        f"; reported on [#{closed['iid']}]({closed['web_url']}), which is closed" if closed else ""
    )
    rows = []
    for site in report.get("sites") or []:
        for check in site.get("invariants") or []:
            if check.get("passed") or check.get("known"):
                continue
            place = " ".join(w.capitalize() for w in str(site["site"]).split("_"))
            value, limit = check.get("value"), check.get("threshold")
            measured = (
                f" {value:.3f} (limit {limit:.3f})"
                if isinstance(value, int | float) and isinstance(limit, int | float)
                else ""
            )
            seen = str(site.get("acquired") or "")[:10]
            text = f"{place}: `{check['name']}`{measured}, newest scene {seen}{where}"
            rows.append(("Watched lake", text, WATCH_STEP))
    return rows


def render_inbox(rows: list[tuple[str, str, str]], when: str) -> str:
    """(kind, link, next action) rows as the inbox description."""
    lines = [
        "Everything open in AquaLens that waits for a person, and the action that moves it on. "
        "Refreshed by the `go-ahead-inbox` CI job (daily, and after every merge to main); it only "
        "reads, and writes this description and the decision brief of each science merge request.",
        "",
        f"Updated: `{when}`",
        "",
    ]
    if not rows:
        return "\n".join(lines + ["Nothing waits for a go-ahead."]) + "\n"
    lines += ["| What | Item | Next go-ahead |", "|---|---|---|"]

    def cell(text: str) -> str:
        return " ".join(text.split()).replace("|", "\\|")

    lines += [f"| {cell(k)} | {cell(link)} | {cell(action)} |" for k, link, action in rows]
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- orchestration
class Project:  # pragma: no cover - network
    def __init__(self, api: Api, pid: str):
        self.api, self.pid = api, pid
        self.p = f"projects/{pid}"
        self._jobs: dict[tuple[str, str | None], list[int]] = {}

    def get(self, path: str) -> Any:
        return self.api("GET", f"{self.p}/{path}", None)

    def pages(self, path: str) -> list[Any]:
        """Every row of a list endpoint, 100 a page."""
        sep = "&" if "?" in path else "?"
        rows: list[Any] = []
        page = 1
        while True:
            batch = self.get(f"{path}{sep}per_page=100&page={page}")
            rows += batch
            if len(batch) < 100:
                return rows
            page += 1

    def artifact(self, job_id: int, path: str) -> str | None:
        try:
            raw = self.api("GET", f"{self.p}/jobs/{job_id}/artifacts/{path}", None)
        except Exception:
            return None
        return raw if isinstance(raw, str) else json.dumps(raw)

    def main_artifact(self, path: str, job: str, source: str | None = None) -> str | None:
        """``path`` from the newest successful ``job`` on main.

        Not GitLab's "latest artifact for a ref": that reads only the newest successful main
        pipeline, and main pipelines run only what changed (Upstream Watch runs only on the
        schedule), so it is usually missing there. Not the newest N jobs either: on a busy day the
        morning's scheduled job is already older than that. This walks main's pipelines, newest
        first, whatever their status (a scheduled pipeline can fail on pip-audit while its
        upstream-watch job succeeded) (``source`` narrows them, e.g. "schedule"), up to 60, and reads
        the job's artifact; an expired one moves on to the next pipeline. The job ids found are
        remembered for the rest of the run. An API error leaves the caller without the artifact.
        """
        key = (job, source)
        if key not in self._jobs:
            self._jobs[key] = self._find_jobs(job, source)
        for job_id in self._jobs[key]:
            if (raw := self.artifact(job_id, path)) is not None:
                return raw
        return None

    def _find_jobs(self, job: str, source: str | None) -> list[int]:
        """Ids of successful ``job`` runs on main, newest first, from at most 60 pipelines of any
        status: the job's own status is what counts."""
        found: list[int] = []
        narrow = f"&source={source}" if source else ""
        try:
            for page in (1, 2, 3):
                pipelines = self.get(f"pipelines?ref=main{narrow}&per_page=20&page={page}")
                for pipeline in pipelines:
                    for j in self.get(f"pipelines/{pipeline['id']}/jobs?per_page=100"):
                        if j["name"] == job and j["status"] == "success":
                            found.append(j["id"])
                    if len(found) >= 3:
                        return found
                if len(pipelines) < 20:
                    break
        except Exception:
            return found
        return found

    def watch_report(self) -> dict[str, Any] | None:
        """The newest Upstream Watch report (it runs in the daily scheduled pipeline)."""
        raw = self.main_artifact(
            "reports/upstream-watch/report.json", "upstream-watch", source="schedule"
        )
        return json.loads(raw) if raw else None

    def paths(self, iid: int) -> list[str]:
        return [d["new_path"] for d in self.get(f"merge_requests/{iid}/diffs?per_page=100")]

    def brief(self, iid: int, owners: set[str]) -> str:
        mr = self.get(f"merge_requests/{iid}")
        versions = self.get(f"merge_requests/{iid}/versions")
        if versions:
            mr["latest_push_at"] = versions[0]["created_at"]
        pipelines = self.get(f"merge_requests/{iid}/pipelines")
        pipeline = next((p for p in pipelines if p["sha"] == mr["sha"]), None)
        jobs: dict[str, str] = {}
        et_job = None
        if pipeline:
            for j in self.get(
                f"pipelines/{pipeline['id']}/jobs?per_page=100&include_retried=false"
            ):
                jobs.setdefault(j["name"], j["status"])
                if j["name"] == "earth-truth" and j["status"] in ("success", "failed"):
                    et_job = j["id"]
        report = (
            json.loads(self.artifact(et_job, "reports/earth-truth/report.json") or "null")
            if et_job
            else None
        )
        approved = json.loads(self._raw_file("backend/truth/expectations.json") or "{}")
        moved = moved_sites(report or {}, approved)
        # At the MR head commit: it outlives a deleted source branch and is what the report used.
        on_branch = json.loads(self._raw_file("backend/truth/expectations.json", mr["sha"]) or "{}")
        rebaselined = bool(report and moved and on_branch and not moved_sites(report, on_branch))
        metrics: dict[str, float] = {}
        if et_job:
            for f in ("reports/noaa/metrics.txt", "reports/gloria/metrics.txt"):
                metrics.update(parse_metrics(self.artifact(et_job, f) or ""))
        main_metrics: dict[str, float] = {}
        for f in ("reports/noaa/metrics.txt", "reports/gloria/metrics.txt"):
            main_metrics.update(parse_metrics(self.main_artifact(f, "earth-truth") or ""))
        notes = self.get(f"merge_requests/{iid}/notes?per_page=100&sort=asc")
        labels = self.get(f"merge_requests/{iid}/resource_label_events?per_page=100")
        summary = (report or {}).get("summary")
        needs = bool(summary and summary.get("exit_code") == 4) or bool(moved)
        # A governed re-baseline commits the moved values in this MR: that survives the merge.
        moved_scores = needs or "backend/truth/expectations.json" in self.paths(iid)
        steps = go_aheads(mr, notes, jobs, labels, owners, needs, rebaselined, moved_scores)
        return render_brief(pipeline, summary, moved, metrics, main_metrics, steps, self.now())

    def now(self) -> str:
        from datetime import UTC, datetime

        return datetime.now(UTC).isoformat(timespec="minutes")

    def _raw_file(self, path: str, ref: str = "main") -> str | None:
        q = urllib.parse.quote(path, safe="")
        r = urllib.parse.quote(ref, safe="")
        try:
            raw = self.api("GET", f"{self.p}/repository/files/{q}/raw?ref={r}", None)
        except Exception:
            return None
        return raw if isinstance(raw, str) else json.dumps(raw)

    def write_brief(self, iid: int, block: str, dry: bool) -> bool:
        mr = self.get(f"merge_requests/{iid}")
        new = with_block(mr.get("description") or "", block)
        if same_brief(new, mr.get("description") or ""):
            return False
        if dry:
            print(block)
        else:
            self.api("PUT", f"{self.p}/merge_requests/{iid}", {"description": new})
        return True


def main(
    argv: list[str] | None = None, api: Api | None = None
) -> int:  # pragma: no cover - network
    parser = argparse.ArgumentParser(prog="python ci/decision_brief.py")
    sub = parser.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("brief")
    b.add_argument("--mr", type=int, required=True)
    b.add_argument("--dry-run", action="store_true")
    i = sub.add_parser("inbox")
    i.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    env = os.environ
    if api is None:
        token = env.get("GITLAB_TOKEN")
        api = token_api(env["CI_API_V4_URL"], token) if token else glab_api()
    pid = env.get("CI_PROJECT_ID", "87574631")
    project = Project(api, pid)
    owners = science_owners(CODEOWNERS.read_text())
    if args.cmd == "brief":
        if not is_science_change(project.paths(args.mr)):
            print(f"!{args.mr} changes no science: no brief")
            return 0
        changed = project.write_brief(args.mr, project.brief(args.mr, owners), args.dry_run)
        done = "would change" if args.dry_run else "written"
        print(f"!{args.mr}: brief {done if changed else 'unchanged'}")
        return 0
    from datetime import UTC, datetime, timedelta

    rows: list[tuple[str, str, str]] = []
    # Everything open waits for a person: every issue (but the inbox itself and development
    # checks) and every merge request, read page by page.
    for issue in project.pages("issues?state=opened&sort=asc"):
        kind = issue_kind(issue.get("labels") or [])
        if kind is None:
            continue
        link = f"[#{issue['iid']}]({issue['web_url']}) {issue['title']}"
        if kind == "Issue":
            rows.append((kind, link, "read it, then assign, answer or close it"))
            continue
        if kind == "Main is failing":  # first: nothing else can be merged until it is fixed
            rows.insert(0, (kind, link, MAIN_FAILING_STEP))
            continue
        notes = project.get(f"issues/{issue['iid']}/notes?per_page=100&sort=asc")
        if kind == "Security":
            step = security_step(notes, lambda iid: project.get(f"merge_requests/{iid}")["state"])
        else:
            step = {"Release": release_step}.get(kind, evidence_step)(notes)
        rows.append((kind, link, step))
    rows += undecided_watch(
        project.watch_report(), project.pages("issues?state=all&labels=earth-truth")
    )
    since = (datetime.now(UTC) - timedelta(days=3)).isoformat(timespec="seconds")
    for mr in project.pages(f"merge_requests?state=merged&updated_after={since}"):
        if is_science_change(project.paths(mr["iid"])):
            project.write_brief(mr["iid"], project.brief(mr["iid"], owners), args.dry_run)
    for mr in project.pages("merge_requests?state=opened&sort=asc"):
        link = f"[!{mr['iid']}]({mr['web_url']}) {mr['title']}"
        if is_science_change(project.paths(mr["iid"])):
            block = project.brief(mr["iid"], owners)
            project.write_brief(mr["iid"], block, args.dry_run)
            missing = re.findall(rf"^- {TODO} (.+)$", block, re.M)
            rows.append(("Science MR", link, mr_step(mr, missing)))
        else:
            rows.append(("Merge request", link, mr_step(mr, None)))
    body = render_inbox(rows, datetime.now(UTC).isoformat(timespec="minutes"))
    if args.dry_run:
        print(body)
        return 0
    found = project.get(f"issues?state=opened&labels={INBOX_LABEL}&per_page=5")
    if found:
        if found[0].get("description") != body:
            project.api("PUT", f"{project.p}/issues/{found[0]['iid']}", {"description": body})
        print(f"inbox: {found[0]['web_url']}")
    else:
        made = project.api(
            "POST",
            f"{project.p}/issues",
            {"title": INBOX_TITLE, "description": body, "labels": INBOX_LABEL},
        )
        print(f"inbox: {made['web_url']}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
