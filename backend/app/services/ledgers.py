"""Approval ledgers bundled with the build (``backend/ledgers/v<version>.json``).

A ledger lists every decision a person made and every step an agent took for one release, each
entry with the GitLab API path it was read from and a SHA-256 chained to the one before
(``ci/approval_ledger.py`` builds and verifies them against GitLab). The API serves them on the
public ``/verified`` page and re-checks each chain when it loads the file, so a ledger edited by
hand shows as broken. O(total entries), once per process.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime
from functools import lru_cache
from itertools import pairwise
from pathlib import Path
from typing import Any

from app.green import agents
from app.services import ledger_refresh

LEDGER_DIR = Path(__file__).resolve().parents[2] / "ledgers"
VERSION = re.compile(r"^\d+\.\d+\.\d+$")
# The work merged since the last release, not yet in one (ci/approval_ledger.py --version unreleased).
UNRELEASED = "unreleased"
SUMMARY_KEYS = ("version", "tag", "built_at", "head", "ok", "counts", "rules")


def _digest(data: Any) -> str:
    return hashlib.sha256(
        json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
    ).hexdigest()


def chain_intact(doc: dict[str, Any]) -> bool:
    """Every entry's hash matches its content and the chain ends at the recorded head."""
    head = hashlib.sha256(f"aqualens-approval-ledger:{doc['version']}".encode()).hexdigest()
    for entry in doc["entries"]:
        content = {k: v for k, v in entry.items() if k not in ("sha256", "chain")}
        if _digest(content) != entry["sha256"]:
            return False
        head = hashlib.sha256((head + entry["sha256"]).encode()).hexdigest()
        if head != entry["chain"]:
            return False
    return head == doc["head"]


# The lifecycle stage of each step of a science loop, for the timeline on /verified.
AGENT_STAGE = {
    "Upstream Analyst": "plan",
    "Science Triage": "create",
    "Science Fix Proposal": "create",
    "Science Fix": "create",
    "Drift Explainer": "verify",
    "Duo Code Review": "secure",
    "Restatement Writer": "govern",
    "Release Scribe Proposal": "release",
    "Release Scribe": "release",
    "Outcome Reporter": "monitor",
}
KIND_STAGE = {
    "issue-opened": "plan",
    "status": "plan",
    "assignment": "create",
    "commits": "create",
    "mr-opened": "create",
    "ready": "verify",
    "review-request": "secure",
    "label": "govern",
    "merged": "govern",
    "published": "release",
}
JOB_STAGE = {"earth-truth-rebaseline": "govern", "science-gate": "govern", "release": "release",
             "deploy-production": "deploy", "monitor-production": "monitor"}  # fmt: skip
# A person's action that can start an agent (as in ci/approval_ledger.py).
DECISIONS = {"person-note", "ready", "review-request", "approval", "status", "assignment"}
STEP_KINDS = DECISIONS | {"issue-opened", "agent-started", "commits", "mr-opened", "label", "job",
                          "merged", "published"}  # fmt: skip


def _ts(iso: str) -> datetime:
    return datetime.fromisoformat(iso.replace("Z", "+00:00"))


def _hours(start: str | None, end: str | None) -> float | None:
    if not start or not end:
        return None
    return round((_ts(end) - _ts(start)).total_seconds() / 3600, 1)


def _stage(entry: dict[str, Any]) -> str:
    if entry["kind"] == "agent-started":
        return AGENT_STAGE.get(entry.get("agent") or "", "create")
    if entry["kind"] == "job":
        return JOB_STAGE.get(entry.get("job") or "", "verify")
    if entry["kind"] == "approval":
        return "secure" if entry["actor_type"] == "agent" else "govern"
    return KIND_STAGE.get(entry["kind"], "plan" if entry["subject"].startswith("#") else "verify")


@lru_cache(maxsize=1)
def _committed_sessions() -> dict[str, dict[str, Any]]:
    return agents.load()


def _sessions() -> dict[str, dict[str, Any]]:
    """The lifecycle agents' sessions, by the ledger entry that recorded their start: the daily
    refresh job's when it can be read, else the committed snapshot."""
    fresh = ledger_refresh.latest()
    if fresh and fresh.get("sessions"):
        return agents.index(fresh["sessions"])
    return _committed_sessions()


def loops(
    doc: dict[str, Any], sessions: dict[str, dict[str, Any]] | None = None
) -> list[dict[str, Any]]:
    """Each science loop of a release: an evidence issue, the merge request an agent committed to
    after a person's go-ahead, and the release, as timeline steps with lifecycle numbers. Newest
    first. A loop is a merge request with agent commits; its evidence issue is the linked issue on
    which Science Fix was started."""
    entries = doc["entries"]
    known = _sessions() if sessions is None else sessions
    by_subject: dict[str, list[dict[str, Any]]] = {}
    for e in entries:
        by_subject.setdefault(e["subject"], []).append(e)
    release_steps = [
        e
        for e in entries
        if (e["kind"] == "job" and e["subject"] == "release") or e["kind"] == "published"
    ]
    published = next((e["at"] for e in release_steps if e["kind"] == "published"), None)
    # A loop is a merge request with Science Fix commits, its evidence issue and its merge.
    candidates = []
    for c in (e for e in entries if e["kind"] == "commits"):
        if not any(r.get("agent") == "Science Fix" for r in c.get("commits") or []):
            continue
        mr = c["subject"]
        issues = [
            i
            for i in doc.get("links", {}).get(mr, [])
            if any(
                e["kind"] == "agent-started" and e.get("agent") == "Science Fix"
                for e in by_subject.get(i, [])
            )
        ]
        merged = next((e for e in by_subject.get(mr, []) if e["kind"] == "merged"), None)
        if merged is not None:
            candidates.append((c, mr, issues[0] if issues else None, merged))
    out = []
    for c, mr, issue, merged in candidates:
        mr_entries = by_subject.get(mr, [])
        # Several fixes on one issue (a security issue holds every finding): each loop starts
        # after the previous fix on that issue merged, so no step is counted twice.
        since = max(
            (
                _ts(m["at"])
                for _, other, i, m in candidates
                if other != mr and i == issue and issue and _ts(m["at"]) < _ts(merged["at"])
            ),
            default=None,
        )
        own = sorted(
            [
                e
                for e in [*by_subject.get(issue or "", []), *mr_entries]
                if e["kind"] in STEP_KINDS
                and _ts(e["at"]) <= _ts(merged["at"])
                and (e["subject"] == mr or since is None or _ts(e["at"]) > since)
            ],
            key=lambda e: e["at"],
        )
        steps = [*own, *(e for e in release_steps if _ts(e["at"]) >= _ts(merged["at"]))]
        pairs = 0
        for prev, cur in pairwise(steps):
            if (
                prev["kind"] in DECISIONS
                and prev["actor_type"] == "person"
                and cur["kind"] == "agent-started"
            ):
                pairs += 1
        # A person's go-ahead belongs to the stage of the agent it started.
        stages = [_stage(e) for e in steps]
        for i in range(len(steps) - 1):
            if (
                steps[i]["kind"] in DECISIONS
                and steps[i]["actor_type"] == "person"
                and steps[i + 1]["kind"] == "agent-started"
            ):
                stages[i] = stages[i + 1]
        opened = next((e for e in steps if e["kind"] == "issue-opened"), None)
        first = next(
            (e for e in by_subject.get(issue or "", []) if e["kind"] == "issue-opened"), None
        )
        start = opened["at"] if opened else steps[0]["at"]
        runs = [e for e in steps if e["kind"] == "agent-started"]
        # What the loop fixed: Security Triage starts on security findings, Science Triage on science.
        kind = "security" if any(e.get("agent") == "Security Triage" for e in runs) else "science"
        counted = [known[e["api"]] for e in runs if e["api"] in known]
        out.append(
            {
                "mr": mr,
                "kind": kind,
                "mr_url": merged["url"],
                "issue": issue,
                "issue_url": (opened or first or {}).get("url"),
                "title": merged["summary"],
                "opened_at": start,
                "merged_at": merged["at"],
                "released_at": (
                    published if published and _ts(published) >= _ts(merged["at"]) else None
                ),
                "hours_to_merge": _hours(start, merged["at"]),
                "hours_to_release": (
                    _hours(merged["at"], published)
                    if published and _ts(published) >= _ts(merged["at"])
                    else None
                ),
                "go_aheads": pairs,
                "agent_runs": len(runs),
                # SCI for AI of this fix's agent sessions (app/green/agents.py), when collected.
                "agent_footprint": (
                    agents.footprint(counted, mr) | {"of_runs": len(runs)} if counted else None
                ),
                "agent_commits": sum(1 for r in c["commits"] if r.get("agent")),
                "person_actions": sum(
                    1 for e in steps if e["actor_type"] == "person" and e["kind"] != "commits"
                ),
                "steps": [
                    {
                        "stage": stages[i],
                        "kind": e["kind"],
                        "at": e["at"],
                        "actor": e["actor"],
                        "actor_type": e["actor_type"],
                        "agent": e.get("agent"),
                        "summary": e["summary"],
                        "url": e["url"],
                    }
                    for i, e in enumerate(steps)
                ],
            }
        )
    return sorted(out, key=lambda loop: loop["merged_at"], reverse=True)


def _key(version: str) -> tuple[int, ...]:
    """Newest first: the unreleased work sorts after every release."""
    if version == UNRELEASED:
        return (10**9,)
    return tuple(int(part) for part in version.split("."))


@lru_cache(maxsize=1)
def _load() -> dict[str, dict[str, Any]]:
    ledgers: dict[str, dict[str, Any]] = {}
    for path in [*LEDGER_DIR.glob("v*.json"), LEDGER_DIR / f"{UNRELEASED}.json"]:
        if not path.exists():
            continue
        doc = json.loads(path.read_text())
        if VERSION.match(doc.get("version", "")) or doc.get("version") == UNRELEASED:
            ledgers[doc["version"]] = {
                **doc,
                "chain_intact": chain_intact(doc),
                # once per process, like the chain check
                "loops": loops(doc, _committed_sessions()),
            }
    return ledgers


_FRESH: dict[tuple[str, int], dict[str, Any] | None] = {}
NEEDED = ("version", "head", "entries", "window", "counts", "rules", "built_at", "tag", "ok")


def _prepare(doc: dict[str, Any], sessions: dict[str, dict[str, Any]]) -> dict[str, Any] | None:
    """A refreshed ledger ready to serve, or None if it is incomplete, malformed or its chain is
    broken: the committed one is served instead, never an error."""
    try:
        if any(k not in doc for k in NEEDED) or not {"commit", "previous_tag"} <= set(
            doc["window"]
        ):
            return None
        if not chain_intact(doc):
            return None
        return {**doc, "chain_intact": True, "loops": loops(doc, sessions)}
    except Exception:
        return None


def _fresh_unreleased() -> dict[str, Any] | None:
    """The refresh job's unreleased ledger, prepared like a committed one, once per (head, sessions)
    pair. Safe across request threads: the value returned is the one found or built here."""
    fresh = ledger_refresh.latest()
    doc = (fresh or {}).get("ledger")
    if not isinstance(doc, dict):
        return None
    try:
        sessions = (
            agents.index(fresh["sessions"]) if fresh.get("sessions") else _committed_sessions()
        )
    except Exception:
        sessions = _committed_sessions()
    key = (str(doc.get("head")), len(sessions))
    if key in _FRESH:
        return _FRESH.get(key)
    prepared = _prepare(doc, sessions)
    _FRESH.clear()
    _FRESH[key] = prepared
    return prepared


def _all() -> dict[str, dict[str, Any]]:
    """Every ledger: the committed ones, with the unreleased one replaced by a fresher build."""
    docs = dict(_load())
    if (fresh := _fresh_unreleased()) is not None:
        docs[UNRELEASED] = fresh
    return docs


def summaries() -> list[dict[str, Any]]:
    """One line per release, newest first: counts, rules, head, whether the chain is intact."""
    docs = sorted(_all().values(), key=lambda d: _key(d["version"]), reverse=True)
    return [
        {
            **{k: d[k] for k in SUMMARY_KEYS},
            "commit": d["window"]["commit"],
            "previous_tag": d["window"]["previous_tag"] or None,
            "chain_intact": d["chain_intact"],
            "loops": d["loops"],
        }
        for d in docs
    ]


def ledger(version: str) -> dict[str, Any] | None:
    """The full ledger of one release (``1.1.0`` or its tag ``v1.1.0``), or None."""
    version = version.removeprefix("v")
    if not VERSION.match(version) and version != UNRELEASED:
        return None
    return _all().get(version)
