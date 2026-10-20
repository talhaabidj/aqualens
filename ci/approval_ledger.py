"""Approval ledger: every decision a person made and every step an agent took for one release.

A release is the set of merge requests merged into the default branch after the previous version
tag, up to the commit that approved the release. For each of them the ledger lists, in time order:

- the merge request: opened, its commits (by people or by an agent's service account), marked
  ready, Duo Code Review requested, approved, every agent note (Drift Explainer, Duo Code Review, ...), every
  note by a person, the ``science-signoff`` label, the manual gates of its last pipeline
  (``science-gate``, ``earth-truth-rebaseline``) with who started them, and who merged it;
- the issues it closes or that mention it: the evidence, each agent's note, each person's note, and
  each status change or assignment by a person (moving an issue to a status or assigning it to a
  flow are go-aheads too). GitLab posts "<agent> has started" right after the action that started
  an agent, so the ledger shows who started every agent and when;
- the release pipeline's manual jobs (``release``, ``deploy-production``, ``monitor-production``)
  with who started them, and the published release.

Each entry names the GitLab API path it was read from and holds a SHA-256 of what was read; the
entries are chained (each hash covers the one before) and the last hash is the ledger's head. The
``verify`` command reads every object again and fails if anything differs, so a committed ledger can
be checked against GitLab by anyone with read access.

Rules (the ledger is ``ok`` only when none fails):

1. ``merged-by-person``: a person merged every merge request.
2. ``agent-commits-after-go-ahead``: every commit by an agent's service account came after a science
   owner (``.gitlab/CODEOWNERS``) started that agent on the merge request or on a linked issue.
3. ``science-gate-passed``: where the last pipeline of a merge request had the science gate, the
   gate passed on that commit before the merge.
4. ``released-by-person``: a person started the job that tagged and published the release (pending
   until that job has run).

Usage:
  python ci/approval_ledger.py build --version 1.1.0 [--commit SHA] --out ledger.json [--summary F]
  python ci/approval_ledger.py build --version unreleased --commit SHA --out unreleased.json
      (the work merged since the last version tag, up to SHA; no release rule can pass yet)
  python ci/approval_ledger.py verify ledger.json
Auth: LEDGER_TOKEN (read_api) in CI, otherwise the local ``glab`` login. Label history needs a
signed-in caller. Exit codes: 0 ok, 1 a rule failed or the ledger does not match GitLab, 3 GitLab
could not be read.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gitlab_rate import RATE_LIMITED_ATTEMPTS, pace, retry_after  # noqa: E402
from science_gate import CODEOWNERS, SIGNOFF_LABEL, is_service_account, science_owners  # noqa: E402

Get = Callable[[str], Any]
"""Reads one GitLab REST path (relative to /api/v4) and returns the decoded JSON."""

PER_PAGE = 100
WORKERS = 8  # parallel reads; GitLab.com allows far more per minute
GATE_JOBS = ("science-gate", "earth-truth-rebaseline")
RELEASE_JOBS = ("release", "deploy-production", "monitor-production")
RAN = {"success", "failed", "canceled"}
STARTED = re.compile(r"^✅ (?:AquaLens · )?(?P<agent>.+?) has started\b")
VERSION_TAG = re.compile(r"^v\d+\.\d+\.\d+$")
SYSTEM_DECISIONS = (
    (re.compile(r"^marked this merge request as \*\*ready\*\*"), "ready"),
    (re.compile(r"^requested review from @"), "review-request"),
    (re.compile(r"^approved this merge request"), "approval"),
    (re.compile(r"^set status to \*\*"), "status"),
    (re.compile(r"^assigned to @"), "assignment"),
)
# The system notes a ledger records. A ledger stores the list it was built with
# (``system_decisions``) and is verified against that list, so a ledger built before status changes
# and assignments were recorded still verifies.
LEGACY_SYSTEM_DECISIONS = ("ready", "review-request", "approval")
SYSTEM_DECISION_KINDS = tuple(name for _, name in SYSTEM_DECISIONS)
# The actions by a person that can start an agent (the go-aheads).
DECISIONS = ("person-note", "ready", "review-request", "approval", "status", "assignment")


class LedgerError(RuntimeError):
    """GitLab could not be read (network, timeout, rate limit, server error, no token); says
    nothing about the release."""


class Gone(LookupError):
    """GitLab answered 404: the object does not exist (for a recorded entry: it was deleted)."""


class Refused(PermissionError):
    """GitLab refused the token (401/403): the check is misconfigured, so it fails."""


ATTEMPTS = 4  # transient errors are retried after 2, 4 and 8 seconds
# A 429 is retried up to gitlab_rate.RATE_LIMITED_ATTEMPTS times, each after the wait GitLab asks for.


# ---------------------------------------------------------------- transport
def token_get(api_v4: str, token: str, sleep: Callable[[float], None] = time.sleep) -> Get:
    """REST reads with a token (or anonymously). 404 is ``Gone``; 401/403 is ``Refused`` with a
    token and ``LedgerError`` without one (a fork's pipeline cannot read label history); timeouts,
    network errors and 5xx are retried, then ``LedgerError``. A 429 waits as long as GitLab asks
    (``Retry-After``), and a reader pauses when GitLab says few requests are left."""

    def get(path: str) -> Any:
        where = path.split("?")[0]
        headers = {"PRIVATE-TOKEN": token} if token else {}
        last: Exception | None = None
        wait = 0.0
        attempt = failures = 0
        while failures < ATTEMPTS and attempt < RATE_LIMITED_ATTEMPTS:
            if attempt:
                sleep(wait)
            attempt += 1
            request = urllib.request.Request(f"{api_v4}/{path}", headers=headers)
            try:
                with urllib.request.urlopen(request, timeout=60) as response:
                    body = json.load(response)
                    pace(getattr(response, "headers", None) or {}, sleep)
                    return body
            except urllib.error.HTTPError as exc:
                if exc.code == 404:
                    raise Gone(where) from exc
                if exc.code in (401, 403):
                    if token:
                        raise Refused(
                            f"GitLab refused LEDGER_TOKEN for {where} ({exc.code})"
                        ) from exc
                    raise LedgerError(f"{where} needs a signed-in caller ({exc.code})") from exc
                if exc.code != 429 and exc.code < 500:
                    raise
                last = exc
                if exc.code == 429:
                    wait = retry_after(exc.headers or {}, attempt)
                    continue
            except (urllib.error.URLError, TimeoutError) as exc:
                last = exc
            failures += 1
            wait = float(2**failures)
        raise LedgerError(f"GitLab did not answer {where} after {attempt} tries: {last}")

    return get


def glab_get(
    run: Callable[..., Any] = subprocess.run, sleep: Callable[[float], None] = time.sleep
) -> Get:
    """Reads through the local ``glab`` login. A network error, a 429 or a 5xx is tried again
    (after 2, 4 and 8 seconds), as in CI; a 404 is ``Gone`` and a 401/403 ``Refused`` at once."""

    def get(path: str) -> Any:
        where = path.split("?")[0]
        err = ""
        for attempt in range(ATTEMPTS):
            if attempt:
                sleep(2**attempt)
            out = run(["glab", "api", path], capture_output=True, text=True, check=False)
            if out.returncode == 0:
                return json.loads(out.stdout)
            err = out.stderr.strip()[:300]
            # glab ends an HTTP error with "(HTTP 404)"; the path itself may contain those digits.
            status = re.search(r"\(HTTP (\d{3})\)", out.stderr)  # the full text: it comes last
            code = int(status.group(1)) if status else 0
            if code == 404:
                raise Gone(where)
            if code in (401, 403):
                raise Refused(f"glab api {where}: {err}")
            if code and code != 429 and code < 500:
                break  # another client error: trying again would not help
        raise LedgerError(f"glab api {where}: {err}")

    return get


def default_get() -> Get:  # pragma: no cover - environment
    token = os.environ.get("LEDGER_TOKEN", "")
    if token or os.environ.get("CI"):
        # Without a token (a fork's pipeline) public objects still read; label history does not,
        # which ends the run as "could not be read" (exit 3), never as a finding.
        return token_get(os.environ.get("CI_API_V4_URL", "https://gitlab.com/api/v4"), token)
    return glab_get()


def get_all(get: Get, path: str) -> list[Any]:
    """Every page of a list endpoint."""
    items: list[Any] = []
    sep = "&" if "?" in path else "?"
    page = 1
    while True:
        batch = get(f"{path}{sep}per_page={PER_PAGE}&page={page}")
        items.extend(batch)
        if len(batch) < PER_PAGE:
            return items
        page += 1


def linked_issues(get: Get, project: str, mr_path: str) -> set[int]:
    """Issues of this project that a merge request closes or that mention it (an MR may also
    mention issues in other projects; those are not part of this project's release)."""
    found = get_all(get, f"{mr_path}/closes_issues") + get_all(get, f"{mr_path}/related_issues")
    return {i["iid"] for i in found if str(i.get("project_id")) == str(project)}


def read_all(fn: Callable[[Any], Any], items: Iterable[Any]) -> list[Any]:
    """``fn`` over ``items`` with parallel reads, results in input order."""
    with ThreadPoolExecutor(WORKERS) as pool:
        return list(pool.map(fn, items))


# ---------------------------------------------------------------- entries
def _ts(iso: str) -> datetime:
    return datetime.fromisoformat(iso.replace("Z", "+00:00"))


def digest(data: Any) -> str:
    return hashlib.sha256(
        json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
    ).hexdigest()


def excerpt(body: str, limit: int = 160) -> str:
    """The first words of a note as plain text, for the timeline."""
    text = re.sub(r"<[^>]+>", " ", body)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"[#*`>|_]+", " ", text)
    text = re.sub(r"^Advisory: no action taken\.\s*", "", " ".join(text.split()))
    return text if len(text) <= limit else text[: limit - 1].rsplit(" ", 1)[0] + " …"


def is_decision_note(note: dict[str, Any], kinds: Iterable[str] = SYSTEM_DECISION_KINDS) -> bool:
    """Notes the ledger records: every written note, and the system notes that are decisions of
    the given kinds."""
    wanted = set(kinds)
    return not note.get("system") or any(
        rx.match(note["body"]) for rx, name in SYSTEM_DECISIONS if name in wanted
    )


@dataclass
class Reader:
    """Turns one API path into one ledger entry. ``build`` and ``verify`` both use it, so an entry
    read again during verification is computed exactly as it was when the ledger was built."""

    get: Get
    project: str
    web: str
    _bots: dict[int, bool] = field(default_factory=dict)

    def actor(self, user: dict[str, Any] | None) -> dict[str, str]:
        if not user:
            return {"actor": "?", "actor_type": "person"}
        if user["id"] not in self._bots:
            self._bots[user["id"]] = bool(self.get(f"users/{user['id']}").get("bot"))
        return {
            "actor": user["username"],
            "actor_type": "agent" if self._bots[user["id"]] else "person",
        }

    def entry(self, api: str) -> dict[str, Any]:
        path, _, hint = api.partition("#")
        rel = path.removeprefix(f"projects/{self.project}/")
        if m := re.fullmatch(r"merge_requests/(\d+)", rel):
            return self._merge_request(path, int(m.group(1)), hint)
        if m := re.fullmatch(r"merge_requests/(\d+)/commits", rel):
            return self._commits(int(m.group(1)), get_all(self.get, path))
        if m := re.fullmatch(r"(merge_requests|issues)/(\d+)/notes/\d+", rel):
            return self._note(self.get(path), m.group(1), int(m.group(2)))
        if m := re.fullmatch(r"merge_requests/(\d+)/resource_label_events/\d+", rel):
            event = self.get(path)
            return {
                "kind": "label",
                "subject": f"!{m.group(1)}",
                "at": event["created_at"],
                **self.actor(event.get("user")),
                "summary": (
                    f"{'added' if event['action'] == 'add' else 'removed'} the "
                    f"{(event.get('label') or {}).get('name')} label"
                ),
                "url": f"{self.web}/-/merge_requests/{m.group(1)}",
            }
        if re.fullmatch(r"jobs/\d+", rel):
            job = self.get(path)
            mr_ref = re.match(r"refs/merge-requests/(\d+)/", job.get("ref") or "")
            return {
                "kind": "job",
                "subject": f"!{mr_ref.group(1)}" if mr_ref else "release",
                "job": job["name"],
                "at": job.get("started_at") or job["created_at"],
                **self.actor(job.get("user")),
                "summary": f"{job['name']}: {job['status']}",
                "status": job["status"],
                "commit": job["commit"]["id"],
                "finished_at": job.get("finished_at"),
                "url": job["web_url"],
            }
        if m := re.fullmatch(r"issues/(\d+)", rel):
            issue = self.get(path)
            return {
                "kind": "issue-opened",
                "subject": f"#{m.group(1)}",
                "at": issue["created_at"],
                **self.actor(issue.get("author")),
                "summary": issue["title"],
                "url": f"{self.web}/-/work_items/{m.group(1)}",
            }
        if m := re.fullmatch(r"releases/(.+)", rel):
            release = self.get(path)
            return {
                "kind": "published",
                "subject": urllib.parse.unquote(m.group(1)),
                "at": release["released_at"],
                **self.actor(release.get("author")),
                "summary": f"published {release['name']}",
                "commit": release["commit"]["id"],
                "url": f"{self.web}/-/releases/{m.group(1)}",
            }
        raise ValueError(f"no ledger entry for {api}")

    def _merge_request(self, path: str, iid: int, hint: str) -> dict[str, Any]:
        mr = self.get(path)
        base = {"subject": f"!{iid}", "url": mr["web_url"]}
        if hint == "opened":
            return {
                "kind": "mr-opened",
                **base,
                "at": mr["created_at"],
                **self.actor(mr.get("author")),
                "summary": mr["title"],
            }
        return {
            "kind": "merged",
            **base,
            "at": mr["merged_at"],
            **self.actor(mr.get("merged_by")),
            "summary": mr["title"],
            "head": mr["sha"],
        }

    def _commits(self, iid: int, commits: list[dict[str, Any]]) -> dict[str, Any]:
        rows = sorted(
            (
                {
                    "id": c["id"],
                    "at": c["created_at"],
                    "agent": (
                        c["author_name"].removeprefix("AquaLens · ")
                        if is_service_account(c["author_email"])
                        else None
                    ),
                }
                for c in commits
            ),
            key=lambda r: _ts(r["at"]),
        )
        agents = sorted({r["agent"] for r in rows if r["agent"]})
        by_agents = sum(1 for r in rows if r["agent"])
        summary = (
            f"{len(rows)} commit{'' if len(rows) == 1 else 's'}, {len(rows) - by_agents} by people"
        )
        if by_agents:
            summary += f", {by_agents} by {', '.join(agents)}"
        return {
            "kind": "commits",
            "subject": f"!{iid}",
            "at": rows[0]["at"],
            "actor": ", ".join(agents) if agents else "people",
            "actor_type": "agent" if agents else "person",
            "summary": summary,
            "commits": rows,
            "url": f"{self.web}/-/merge_requests/{iid}/commits",
        }

    def _note(self, note: dict[str, Any], kind: str, iid: int) -> dict[str, Any]:
        subject, page = (
            (f"!{iid}", "merge_requests") if kind == "merge_requests" else (f"#{iid}", "work_items")
        )
        body = note["body"]
        entry: dict[str, Any] = {
            "subject": subject,
            "at": note["created_at"],
            **self.actor(note.get("author")),
            "url": f"{self.web}/-/{page}/{iid}#note_{note['id']}",
            "body_sha256": hashlib.sha256(body.encode()).hexdigest(),
        }
        # Only an agent's own note counts as "<agent> has started"; a person typing it does not.
        if (started := STARTED.match(body)) and entry["actor_type"] == "agent":
            return {
                "kind": "agent-started",
                **entry,
                "agent": started["agent"],
                "summary": f"{started['agent']} started",
            }
        if note.get("system"):
            name = next(n for rx, n in SYSTEM_DECISIONS if rx.match(body))
            return {"kind": name, **entry, "summary": body}
        name = "agent-note" if entry["actor_type"] == "agent" else "person-note"
        return {"kind": name, **entry, "summary": excerpt(body)}


# ---------------------------------------------------------------- build
UNRELEASED = "unreleased"


def tag_of(version: str) -> str:
    """``v1.2.0`` for a release; ``unreleased`` for the work merged since the last version tag, a
    ledger built at a commit of the default branch that no release has tagged yet."""
    return version if version == UNRELEASED else f"v{version}"


def release_window(get: Get, project: str, version: str, commit: str) -> dict[str, str]:
    """The release commit, its time, and the previous version tag (if any) with its commit."""
    p = f"projects/{project}"
    end = get(f"{p}/repository/commits/{commit}")
    tags = [
        t
        for t in get_all(get, f"{p}/repository/tags")
        if VERSION_TAG.match(t["name"])
        and t["name"] != f"v{version}"
        and _ts(t["commit"]["committed_date"]) < _ts(end["committed_date"])
    ]
    previous = max(tags, key=lambda t: _ts(t["commit"]["committed_date"]), default=None)
    return {
        "commit": end["id"],
        "end": end["committed_date"],
        "previous_tag": previous["name"] if previous else "",
        "previous_commit": previous["commit"]["id"] if previous else "",
        "start": previous["commit"]["committed_date"] if previous else "",
    }


def merged_in(get: Get, project: str, branch: str, window: dict[str, str]) -> list[dict[str, Any]]:
    """Merge requests merged into ``branch`` for this release, oldest first.

    A merge commit's time and its MR's ``merged_at`` differ by up to a second, so the MR whose merge
    commit *is* the release (or previous release) commit sets that boundary when there is one.
    """
    merged = [
        m
        for m in get_all(
            get, f"projects/{project}/merge_requests?state=merged&target_branch={branch}"
        )
        if m.get("merged_at")
    ]

    def boundary(sha: str, fallback: str) -> str:
        hits = [
            m["merged_at"]
            for m in merged
            if sha and sha in (m.get("merge_commit_sha"), m.get("squash_commit_sha"))
        ]
        return hits[0] if hits else fallback

    end = boundary(window["commit"], window["end"])
    start = boundary(window["previous_commit"], window["start"])
    chosen = [
        m
        for m in merged
        if _ts(m["merged_at"]) <= _ts(end) and (not start or _ts(m["merged_at"]) > _ts(start))
    ]
    return sorted(chosen, key=lambda m: _ts(m["merged_at"]))


def collect_paths(
    get: Get,
    project: str,
    mrs: list[dict[str, Any]],
    commit: str,
    tag: str,
    links: dict[str, list[str]] | None = None,
    kinds: Iterable[str] = SYSTEM_DECISION_KINDS,
) -> tuple[list[str], dict[str, list[str]]]:
    """The API path of every ledger entry for these merge requests and the release commit, and
    the issues each merge request is linked to (read now, or ``links`` when given)."""
    p = f"projects/{project}"

    def for_mr(mr: dict[str, Any]) -> tuple[list[str], set[int]]:
        m = f"{p}/merge_requests/{mr['iid']}"
        found = [f"{m}#opened", f"{m}/commits", f"{m}#merged"]
        found += [
            f"{m}/notes/{n['id']}"
            for n in get_all(get, f"{m}/notes?sort=asc")
            if is_decision_note(n, kinds)
        ]
        found += [
            f"{m}/resource_label_events/{e['id']}"
            for e in get_all(get, f"{m}/resource_label_events")
            if (e.get("label") or {}).get("name") == SIGNOFF_LABEL
        ]
        head = next((pl for pl in get_all(get, f"{m}/pipelines") if pl["sha"] == mr["sha"]), None)
        if head:
            found += [
                f"{p}/jobs/{j['id']}"
                for j in get_all(get, f"{p}/pipelines/{head['id']}/jobs")
                if j["name"] in GATE_JOBS and j["status"] in RAN
            ]
        return found, linked_issues(get, project, m)

    paths: list[str] = []
    now: dict[str, list[str]] = {}
    for mr, (found, linked) in zip(mrs, read_all(for_mr, mrs), strict=True):
        paths += found
        if linked:
            now[f"!{mr['iid']}"] = [f"#{i}" for i in sorted(linked)]
    links = now if links is None else links
    issues = {int(i.lstrip("#")) for linked_ in links.values() for i in linked_}

    def for_issue(iid: int) -> list[str]:
        i = f"{p}/issues/{iid}"
        notes = get_all(get, f"{i}/notes?sort=asc")
        return [i, *(f"{i}/notes/{n['id']}" for n in notes if is_decision_note(n, kinds))]

    for found in read_all(for_issue, sorted(issues)):
        paths += found
    for pl in get_all(get, f"{p}/pipelines?sha={commit}"):
        paths += [
            f"{p}/jobs/{j['id']}"
            for j in get_all(get, f"{p}/pipelines/{pl['id']}/jobs")
            if j["name"] in RELEASE_JOBS and j["status"] in RAN
        ]
    if any(r["tag_name"] == tag for r in get_all(get, f"{p}/releases")):
        paths.append(f"{p}/releases/{urllib.parse.quote(tag, safe='')}")
    return paths, now


def chain(version: str, entries: list[dict[str, Any]]) -> str:
    """Sets each entry's ``sha256`` (of its content) and ``chain``; returns the head."""
    head = hashlib.sha256(f"aqualens-approval-ledger:{version}".encode()).hexdigest()
    for e in entries:
        e["sha256"] = digest({k: v for k, v in e.items() if k not in ("sha256", "chain")})
        head = hashlib.sha256((head + e["sha256"]).encode()).hexdigest()
        e["chain"] = head
    return head


def in_order(entries: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(entries, key=lambda e: (_ts(e["at"]), e["api"]))


# ---------------------------------------------------------------- rules
def _rule(
    rule_id: str, text: str, checked: int, failures: list[str], pending: bool = False
) -> dict[str, Any]:
    status = "fail" if failures else "pending" if pending else "pass"
    return {"id": rule_id, "text": text, "checked": checked, "status": status, "failures": failures}


def go_aheads(entries: list[dict[str, Any]]) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    """(person's decision, agent-started) pairs: the agent started right after that decision, on
    the same issue or merge request."""
    pairs = []
    last: dict[str, dict[str, Any]] = {}
    for e in entries:
        if e["kind"] in DECISIONS and e["actor_type"] == "person":
            last[e["subject"]] = e
        elif e["kind"] == "agent-started" and e["subject"] in last:
            pairs.append((last[e["subject"]], e))
    return pairs


def evaluate(
    entries: list[dict[str, Any]], owners: set[str], links: dict[str, list[str]]
) -> list[dict[str, Any]]:
    """The four rules over entries in time order; each with what it checked and what failed."""
    merges = [e for e in entries if e["kind"] == "merged"]
    pairs = go_aheads(entries)
    rules = [
        _rule(
            "merged-by-person",
            "A person merged every merge request.",
            len(merges),
            [
                f"{m['subject']} merged by {m['actor']}"
                for m in merges
                if m["actor_type"] != "person"
            ],
        )
    ]

    failures, checked = [], 0
    for c in (e for e in entries if e["kind"] == "commits"):
        for row in (r for r in c["commits"] if r["agent"]):
            checked += 1
            if not any(
                started["agent"] == row["agent"]
                and person["actor"] in owners
                and person["subject"] in {c["subject"], *links.get(c["subject"], [])}
                and _ts(started["at"]) < _ts(row["at"])
                for person, started in pairs
            ):
                failures.append(
                    f"{c['subject']} commit {row['id'][:8]} by {row['agent']}: "
                    "no go-ahead before it"
                )
    rules.append(
        _rule(
            "agent-commits-after-go-ahead",
            "Every commit by an agent came after a science owner started that agent.",
            checked,
            failures,
        )
    )

    failures, checked = [], 0
    for m in merges:
        gates = [
            e
            for e in entries
            if e["kind"] == "job"
            and e["job"] == "science-gate"
            and e["subject"] == m["subject"]
            and e["commit"] == m["head"]
        ]
        if not gates:
            continue
        checked += 1
        if not any(
            g["status"] == "success" and g["finished_at"] and _ts(g["finished_at"]) <= _ts(m["at"])
            for g in gates
        ):
            failures.append(
                f"{m['subject']} merged without a passed science gate on its last commit"
            )
    rules.append(
        _rule(
            "science-gate-passed",
            "Where the last pipeline of a merge request ran the science gate, it passed first.",
            checked,
            failures,
        )
    )

    releases = [e for e in entries if e["kind"] == "job" and e["job"] == "release"]
    failures = [
        f"release job started by {e['actor']}" for e in releases if e["actor_type"] != "person"
    ]
    released = any(e["status"] == "success" and e["actor_type"] == "person" for e in releases)
    rules.append(
        _rule(
            "released-by-person",
            "A person started the job that tagged and published the release.",
            len(releases),
            failures,
            pending=not released,
        )
    )
    return rules


def ledger(
    version: str,
    window: dict[str, str],
    entries: list[dict[str, Any]],
    owners: set[str],
    built_at: str,
    links: dict[str, list[str]],
) -> dict[str, Any]:
    entries = in_order(entries)
    head = chain(version, entries)
    rules = evaluate(entries, owners, links)
    people = [e for e in entries if e["actor_type"] == "person" and e["kind"] != "commits"]
    agents = [e for e in entries if e["actor_type"] == "agent"]
    return {
        "version": version,
        "tag": tag_of(version),
        "window": window,
        "built_at": built_at,
        "science_owners": sorted(owners),
        "system_decisions": list(SYSTEM_DECISION_KINDS),
        "links": links,
        "counts": {
            "merge_requests": sum(1 for e in entries if e["kind"] == "merged"),
            "person_entries": len(people),
            "agent_entries": len(agents),
            "agents_started": sum(1 for e in entries if e["kind"] == "agent-started"),
            "agent_commits": sum(
                1 for e in entries if e["kind"] == "commits" for r in e["commits"] if r["agent"]
            ),
        },
        "rules": rules,
        "ok": all(r["status"] != "fail" for r in rules),
        "head": head,
        "entries": entries,
    }


def summary(doc: dict[str, Any]) -> str:
    c = doc["counts"]
    lines = [
        f"### Approval ledger for {doc['tag']}",
        "",
        (
            f"{c['merge_requests']} merge requests; {c['person_entries']} entries by people "
            "(merges, go-aheads, sign-offs, gates, notes), "
            f"{c['agent_entries']} by agents ({c['agents_started']} agent runs, "
            f"{c['agent_commits']} agent commits). Head `{doc['head'][:16]}`."
        ),
        "",
        "| Rule | Checked | Result |",
        "|---|---|---|",
    ]
    for r in doc["rules"]:
        lines.append(f"| {r['text']} | {r['checked']} | {r['status']} |")
    for r in doc["rules"]:
        lines += [f"- {r['id']}: {f}" for f in r["failures"]]
    return "\n".join(lines) + "\n"


def build(
    get: Get,
    project: str,
    web: str,
    branch: str,
    version: str,
    commit: str,
    owners: set[str],
    now: str,
) -> dict[str, Any]:
    window = release_window(get, project, version, commit)
    mrs = merged_in(get, project, branch, window)
    reader = Reader(get, project, web)
    paths, links = collect_paths(get, project, mrs, window["commit"], tag_of(version))
    entries = read_all(lambda api: {**reader.entry(api), "api": api}, paths)
    return ledger(version, window, entries, owners, now, links)


def verify(
    get: Get, doc: dict[str, Any], project: str, web: str, branch: str
) -> tuple[list[str], list[str]]:
    """(problems, notes) comparing a ledger with GitLab now. Problems: an entry that changed, one
    GitLab has from before the ledger was built that the ledger leaves out, a recorded link between
    a merge request and an issue that is gone. Notes: links added since (an issue that mentions an
    old merge request later is not part of that release)."""
    reader = Reader(get, project, web)
    problems: list[str] = []
    notes: list[str] = []
    recorded_paths = {e["api"] for e in doc["entries"]}
    mrs = merged_in(get, project, branch, doc["window"])
    kinds = doc.get("system_decisions", LEGACY_SYSTEM_DECISIONS)
    paths, links = collect_paths(
        get, project, mrs, doc["window"]["commit"], doc["tag"], doc["links"], kinds
    )
    for mr in sorted(set(links) | set(doc["links"])):
        then, now = set(doc["links"].get(mr, [])), set(links.get(mr, []))
        problems += [f"{mr} is no longer linked to {i}" for i in sorted(then - now)]
        notes += [
            f"{mr} is now also linked to {i} (not part of this release)" for i in sorted(now - then)
        ]
    for api in paths:
        if api not in recorded_paths and _ts(reader.entry(api)["at"]) <= _ts(doc["built_at"]):
            problems.append(f"{api}: in GitLab but missing from the ledger")

    def reread(e: dict[str, Any]) -> dict[str, Any] | None:
        try:
            return {**reader.entry(e["api"]), "api": e["api"]}
        except Gone:
            return None

    current = read_all(reread, doc["entries"])
    for e, now in zip(doc["entries"], current, strict=True):
        if now is None:
            problems.append(f"{e['api']}: no longer in GitLab (deleted after the ledger was built)")
            continue
        recorded = {k: v for k, v in e.items() if k not in ("sha256", "chain")}
        if digest(now) != digest(recorded):
            changed = sorted(k for k in set(now) | set(recorded) if now.get(k) != recorded.get(k))
            problems.append(f"{e['api']}: {', '.join(changed)} differ from GitLab")
    content = [{k: v for k, v in e.items() if k not in ("sha256", "chain")} for e in doc["entries"]]
    again = ledger(
        doc["version"],
        doc["window"],
        content,
        set(doc["science_owners"]),
        doc["built_at"],
        doc["links"],
    )
    for key in ("head", "rules", "ok", "counts"):
        if again[key] != doc[key]:
            problems.append(f"{key} does not follow from the entries")
    for a, b in zip(again["entries"], doc["entries"], strict=True):
        if (a["sha256"], a["chain"]) != (b["sha256"], b["chain"]):
            problems.append(f"{b['api']}: hash or chain does not match its content")
    return problems, notes


def main(argv: list[str] | None = None, get: Get | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    sub = parser.add_subparsers(dest="command", required=True)
    b = sub.add_parser("build")
    b.add_argument("--version", required=True)
    b.add_argument("--commit", default=os.environ.get("CI_COMMIT_SHA", ""))
    b.add_argument("--out", type=Path, required=True)
    b.add_argument("--summary", type=Path)
    v = sub.add_parser("verify")
    v.add_argument("ledger", type=Path, nargs="+")
    args = parser.parse_args(argv)
    project = os.environ.get("CI_PROJECT_ID", "87574631")
    web = os.environ.get(
        "CI_PROJECT_URL",
        "https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens",
    )
    get = get or default_get()
    try:
        if args.command == "build":
            branch = os.environ.get("CI_DEFAULT_BRANCH", "main")
            commit = args.commit or branch
            owners = science_owners(CODEOWNERS.read_text())
            now = datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")
            doc = build(get, project, web, branch, args.version, commit, owners, now)
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")
            text = summary(doc)
            if args.summary:
                args.summary.write_text(text)
            print(text)
            return 0 if doc["ok"] else 1
        failed = False
        for path in args.ledger:
            doc = json.loads(path.read_text())
            branch = os.environ.get("CI_DEFAULT_BRANCH", "main")
            problems, notes = verify(get, doc, project, web, branch)
            for p in problems:
                print(f"{path}: {p}")
            for n in notes:
                print(f"{path}: note: {n}")
            rules = ", ".join(f"{r['id']} {r['status']}" for r in doc["rules"])
            print(
                f"{path}: {len(doc['entries'])} entries, head {doc['head'][:16]}; {rules}; "
                f"{'matches GitLab' if not problems else f'{len(problems)} differences'}"
            )
            failed |= bool(problems) or not doc["ok"]
        return 1 if failed else 0
    except LedgerError as exc:
        print(f"GitLab could not be read, nothing was decided: {exc}", file=sys.stderr)
        return 3
    except Refused as exc:
        print(f"{exc}: the ledger cannot be checked with this token", file=sys.stderr)
        return 1
    except Gone as exc:
        print(
            f"GitLab has no {exc}: a merge request or issue of this release is gone",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
