"""The go-ahead guard: a merge request is checked, commit by commit, before it can merge.

A prompt is not a control. The acting flows (Science Fix, Release Scribe) carry a GO-AHEAD CHECK
in their prompts and ``ci/duo_policy.py`` proves, from the repository, that no flow can act before a
go-ahead. This job checks what actually happened, from GitLab's own records, on every merge
request pipeline:

- every commit authored by a flow's service account must come after a person's decision on this
  merge request or on an issue it is linked to (a note, an assignment, a status change, marking it
  ready, a review request or an approval) that started that same flow, in that order:
  decision → "<flow> has started" → the commit;
- the person is named, with the note, and so is the person who asked for the work (the issue's
  author or the merge request's author). When they are the same person it says so: that is weaker
  separation of duties, stated, never hidden;
- a commit with no such go-ahead fails the job, and so the merge request.

It reads the same records the approval ledger (``ci/approval_ledger.py``) reads, with the same
reader, so the ledger that is rebuilt per release and this check on each merge request agree.
The project is public, but GitLab.com serves notes only to signed-in callers, so the job reads
with a read-only token (``GOAHEAD_TOKEN``), as the science gate does; without one it reads anonymously.

Exit codes: 0 every agent commit has its go-ahead (or there are none); 1 one or more have none;
3 GitLab could not be read (says nothing about the merge request).

Usage: python ci/goahead_guard.py [--project ID] [--mr IID] [--report-dir DIR]
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from approval_ledger import (
    Get,
    LedgerError,
    Reader,
    _ts,
    default_get,
    get_all,
    go_aheads,
    in_order,
    is_decision_note,
    linked_issues,
    token_get,
)

ATTEMPTS = 3


def anon_get(api_v4: str) -> Get:
    """Reads a public project's records without a token (what any judge can read)."""

    def get(path: str) -> Any:
        url = f"{api_v4}/{path}"
        last: Exception | None = None
        for attempt in range(ATTEMPTS):
            try:
                with urllib.request.urlopen(url, timeout=30) as resp:
                    return json.loads(resp.read())
            except urllib.error.HTTPError as exc:
                if exc.code in (404, 401, 403):
                    raise LedgerError(f"GitLab answered {exc.code} for {path}") from exc
                last = exc
            except (urllib.error.URLError, TimeoutError) as exc:
                last = exc
            if attempt < ATTEMPTS - 1:
                import time

                time.sleep(2 * (attempt + 1))
        raise LedgerError(f"GitLab could not be read: {path} ({last})")

    return get


def entries_for(
    get: Get, project: str, web: str, iid: int
) -> tuple[list[dict[str, Any]], list[str]]:
    """The ledger entries of one merge request and the issues it is linked to, in time order."""
    reader = Reader(get, project, web)
    p = f"projects/{project}"
    m = f"{p}/merge_requests/{iid}"
    paths = [f"{m}#opened", f"{m}/commits"]
    paths += [
        f"{m}/notes/{n['id']}"
        for n in get_all(get, f"{m}/notes?sort=asc")
        if is_decision_note(n)
    ]
    linked = sorted(linked_issues(get, project, m))
    for issue in linked:
        i = f"{p}/issues/{issue}"
        paths.append(i)
        paths += [
            f"{i}/notes/{n['id']}"
            for n in get_all(get, f"{i}/notes?sort=asc")
            if is_decision_note(n)
        ]
    entries = []
    for path in paths:
        entry = reader.entry(path)
        entry["api"] = path  # the ledger sorts by time, then by path
        entries.append(entry)
    return in_order(entries), [f"#{i}" for i in linked]


def check(
    entries: list[dict[str, Any]], subject: str, links: list[str]
) -> dict[str, Any]:
    """Each agent commit on ``subject`` with the go-ahead it ran on, or ``None``.

    The go-ahead must be a person's decision on this merge request or a linked issue, followed by
    that same flow's "has started" note, before the commit (the ledger's rule 2, per commit, with
    the people named). The requester is the author of the subject the go-ahead was given on.
    """
    allowed = {subject, *links}
    pairs = [
        (person, started)
        for person, started in go_aheads(entries)
        if person["subject"] in allowed
    ]
    requesters = {
        e["subject"]: e["actor"]
        for e in entries
        if e["kind"] in ("issue-opened", "mr-opened") and e["actor_type"] == "person"
    }
    rows: list[dict[str, Any]] = []
    for c in (e for e in entries if e["kind"] == "commits" and e["subject"] == subject):
        for row in (r for r in c["commits"] if r["agent"]):
            match = None
            for person, started in pairs:
                if started["agent"] == row["agent"] and _ts(started["at"]) < _ts(
                    row["at"]
                ):
                    match = (person, started)  # the latest go-ahead before the commit
            if match is None:
                rows.append(
                    {
                        "commit": row["id"],
                        "agent": row["agent"],
                        "at": row["at"],
                        "go_ahead": None,
                    }
                )
                continue
            person, started = match
            requester = requesters.get(person["subject"], "?")
            rows.append(
                {
                    "commit": row["id"],
                    "agent": row["agent"],
                    "at": row["at"],
                    "go_ahead": {
                        "by": person["actor"],
                        "kind": person["kind"],
                        "on": person["subject"],
                        "at": person["at"],
                        "url": person["url"],
                        "started_at": started["at"],
                        "requester": requester,
                        "same_person": requester == person["actor"],
                    },
                }
            )
    checked = len(rows)
    failures = [r for r in rows if r["go_ahead"] is None]
    return {
        "subject": subject,
        "links": links,
        "checked": checked,
        "failures": len(failures),
        "ok": not failures,
        "commits": rows,
    }


def summary(result: dict[str, Any]) -> str:
    lines = [f"## Go-ahead guard: {result['subject']}", ""]
    if result["links"]:
        lines.append(f"Linked issues: {', '.join(result['links'])}")
        lines.append("")
    if not result["checked"]:
        lines.append("No commit by an agent on this merge request; nothing to check.")
        return "\n".join(lines)
    lines += [
        "| Commit | By | Go-ahead | Requester | Same person |",
        "|---|---|---|---|---|",
    ]
    for r in result["commits"]:
        g = r["go_ahead"]
        if g is None:
            lines.append(f"| `{r['commit'][:8]}` | {r['agent']} | **none found** | | |")
        else:
            lines.append(
                f"| `{r['commit'][:8]}` | {r['agent']} | [{g['kind']} by @{g['by']} on {g['on']}]({g['url']}) "
                f"at {g['at'][11:16]} UTC, {r['agent']} started {g['started_at'][11:16]} | @{g['requester']} | "
                f"{'yes' if g['same_person'] else 'no'} |"
            )
    lines.append("")
    lines.append(
        f"{result['checked']} agent commit{'' if result['checked'] == 1 else 's'} checked, "
        f"{result['failures']} without a go-ahead."
    )
    return "\n".join(lines)


def main(argv: list[str] | None = None, get: Get | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python ci/goahead_guard.py")
    parser.add_argument("--project", default=os.environ.get("CI_PROJECT_ID"))
    parser.add_argument(
        "--mr", type=int, default=int(os.environ.get("CI_MERGE_REQUEST_IID") or 0)
    )
    parser.add_argument("--web", default=os.environ.get("CI_PROJECT_URL", ""))
    parser.add_argument("--report-dir", type=Path, default=Path("reports/goahead"))
    args = parser.parse_args(argv)
    if not args.project or not args.mr:
        print("goahead guard: not a merge request pipeline; nothing to check")
        return 0
    api = os.environ.get("CI_API_V4_URL", "https://gitlab.com/api/v4")
    token = os.environ.get("GOAHEAD_TOKEN")
    reader = get or (token_get(api, token) if token else default_get())
    try:
        entries, links = entries_for(reader, str(args.project), args.web, args.mr)
    except LedgerError as exc:
        print(f"goahead guard: {exc}", file=sys.stderr)
        return 3
    result = check(entries, f"!{args.mr}", links)
    text = summary(result)
    args.report_dir.mkdir(parents=True, exist_ok=True)
    (args.report_dir / "summary.md").write_text(text + "\n")
    (args.report_dir / "result.json").write_text(json.dumps(result, indent=1))
    print(text)
    for r in result["commits"]:
        g = r["go_ahead"]
        if g is None:
            print(
                f"  ✗ commit {r['commit'][:8]} by {r['agent']}: no go-ahead before it",
                file=sys.stderr,
            )
        else:
            print(
                f"  ✓ commit {r['commit'][:8]} by {r['agent']}: {g['kind']} by @{g['by']} on {g['on']}"
            )
    return 1 if result["failures"] else 0


if __name__ == "__main__":
    sys.exit(main())
