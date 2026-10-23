"""Science change control (AGENTS.md): no change to the science without a responsible person.

Runs in merge request pipelines that touch the governed science (reference scenes, expectations,
known violations, indices, hazard, confidence, risk model, satellite provider). It passes when either

- a science code owner (the [Science] section of .gitlab/CODEOWNERS) other than the author has
  approved the merge request, or
- the author is a science code owner and every commit is theirs (a human-authored change by the
  person accountable for it).

Agent-written commits always need an explicit approval from a science owner. A Duo flow opens its
merge request on behalf of the person who triggered it, so GitLab lists that person as the MR
author; the commits, though, are authored by the flow's service account. Any commit by a service
account therefore counts as agent-written, and the triggering owner's own approval is what passes
the gate.

GitLab.com does not let an MR's author approve it, and a flow's MR has the owner as its author. So a
science owner can also sign off by adding the ``science-signoff`` label: GitLab records who added
it and when, and it only counts when added after the MR's latest push (the server-side time of its
newest diff version), so any new commit needs a fresh sign-off.

GitLab's own ``approved`` flag is not used: with no approval rule it reports true even when nobody
approved. Approvals are read from the API (anonymously for this public project, or with
SCIENCE_GATE_TOKEN).

A sign-off also needs the science it signs to be settled: with EARTH_TRUTH_REPORT set (CI sets it
to this pipeline's report), the gate refuses while Earth Truth says approved values moved (the
governed re-baseline has not landed yet) or a physics check failed.

In CI this is a manual job that blocks the merge request until a science owner signs off and runs
it, so a science merge request waits for its sign-off instead of failing before it.
"""

from __future__ import annotations

import json
import os
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any

CODEOWNERS = Path(__file__).resolve().parent.parent / ".gitlab" / "CODEOWNERS"


def science_owners(text: str) -> set[str]:
    """Usernames listed on the [Science] section header of a CODEOWNERS file."""
    for line in text.splitlines():
        match = re.match(r"^\[Science\]\s+(.*)$", line.strip())
        if match:
            return {u.lstrip("@") for u in match.group(1).split() if u.startswith("@")}
    return set()


def is_service_account(email: str | None) -> bool:
    """GitLab service accounts (Duo flows among them) commit as service_account_...@noreply."""
    return bool(email) and email.split("@", 1)[0].startswith("service_account")


SIGNOFF_LABEL = "science-signoff"


def signed_off_by(events: list[dict[str, Any]], since: str) -> list[str]:
    """Users whose ``science-signoff`` label is on the MR, added after ``since`` (ISO time)."""
    current: dict[str, str] = {}
    for e in sorted(events, key=lambda e: e.get("created_at") or ""):
        if (e.get("label") or {}).get("name") != SIGNOFF_LABEL:
            continue
        who = (e.get("user") or {}).get("username", "")
        if e.get("action") == "add":
            current = {who: e["created_at"]}
        elif e.get("action") == "remove":
            current = {}
    return [u for u, at in current.items() if _ts(at) > _ts(since)]


def _ts(iso: str) -> datetime:
    return datetime.fromisoformat(iso.replace("Z", "+00:00"))


def decide(
    owners: set[str],
    author: str,
    approvers: list[str],
    agent_written: bool = False,
    signoffs: list[str] | None = None,
) -> tuple[bool, str]:
    # For agent-written commits the nominal author did not write the code, so their approval counts.
    approving_owners = sorted(set(approvers) & owners - (set() if agent_written else {author}))
    if approving_owners:
        return True, f"approved by science owner {', '.join('@' + u for u in approving_owners)}"
    signers = sorted(set(signoffs or []) & owners - (set() if agent_written else {author}))
    if signers:
        return True, (
            f"signed off by science owner {', '.join('@' + u for u in signers)} "
            f"with the {SIGNOFF_LABEL} label after the latest push"
        )
    if author in owners and not agent_written:
        return True, f"authored by science owner @{author}"
    who = "agent-written commits need" if agent_written else "needs"
    return False, (
        f"{who} approval from a science owner ({', '.join('@' + u for u in sorted(owners))}); "
        f"author @{author}, approved by {', '.join('@' + u for u in approvers) or 'nobody'}"
    )


SETTLED = {"pass", "known"}


def earth_truth_verdict(report: Path) -> tuple[bool, str]:
    """Whether this pipeline's Earth Truth result can be signed off, and why."""
    if not report.exists():
        return False, f"this pipeline has no Earth Truth report ({report})"
    status = json.loads(report.read_text())["summary"]["status"]
    if status in SETTLED:
        return True, f"Earth Truth {status}"
    if status == "moved":
        return False, "Earth Truth: approved values moved; merge the governed re-baseline first"
    return False, "Earth Truth: a physics check failed"


class GateError(RuntimeError):
    """The gate could not read what it needs to decide (not a science decision)."""


def _get(url: str, token: str | None) -> Any:
    request = urllib.request.Request(url, headers={"PRIVATE-TOKEN": token} if token else {})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.load(response)
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            raise GateError(
                f"GitLab refused {url.split('/merge_requests/')[-1]} ({exc.code}). Label history and "
                "diff versions need a signed-in caller: set SCIENCE_GATE_TOKEN (read_api)."
            ) from exc
        raise


def main(env: dict[str, str] | None = None, get=_get) -> int:
    env = dict(os.environ) if env is None else env
    base = f"{env['CI_API_V4_URL']}/projects/{env['CI_PROJECT_ID']}/merge_requests/{env['CI_MERGE_REQUEST_IID']}"
    token = env.get("SCIENCE_GATE_TOKEN") or None
    author = get(base, token)["author"]["username"]
    approvers = [
        a["user"]["username"] for a in get(f"{base}/approvals", token).get("approved_by", [])
    ]
    commits = get(f"{base}/commits?per_page=100", token)
    agent_written = any(is_service_account(c.get("author_email")) for c in commits)
    versions = get(f"{base}/versions", token)
    since = versions[0]["created_at"] if versions else "1970-01-01T00:00:00Z"
    signoffs = signed_off_by(get(f"{base}/resource_label_events?per_page=100", token), since)
    owners = science_owners(CODEOWNERS.read_text())
    ok, reason = decide(owners, author, approvers, agent_written, signoffs)
    if ok and env.get("EARTH_TRUTH_REPORT"):
        ok, why = earth_truth_verdict(Path(env["EARTH_TRUTH_REPORT"]))
        reason = f"{reason}; {why}"
    print(f"Science change control: {reason}.", file=sys.stdout if ok else sys.stderr)
    if not ok:
        print(
            "Read the Earth Truth table in the merge request, approve it (or, if you are its author, "
            f"add the {SIGNOFF_LABEL} label), then re-run this job.",
            file=sys.stderr,
        )
    return 0 if ok else 1


if __name__ == "__main__":  # pragma: no cover
    try:
        sys.exit(main())
    except GateError as exc:
        print(f"Science change control could not run: {exc}", file=sys.stderr)
        sys.exit(1)
