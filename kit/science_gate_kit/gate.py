"""Owner sign-off for changes to a scientific score (stdlib only).

A merge request that changes the governed code passes when a code owner from the configured
CODEOWNERS section signed it off after its latest push, and the truth check of the same pipeline
is settled (``pass``, not ``moved`` or ``fail``). A sign-off is either a GitLab approval by an owner
other than the author, or the configured label added by an owner after the latest push (GitLab does
not let an author approve, and an agent-opened merge request has the triggering person as author).
Commits by a GitLab service account (Duo flows, bots) always need an explicit owner sign-off.

Environment (set by the CI/CD component): CI_API_V4_URL, CI_PROJECT_ID, CI_MERGE_REQUEST_IID,
SCIENCE_GATE_TOKEN (read_api; label history and versions need a signed-in caller),
SCIENCE_GATE_OWNERS_SECTION, SCIENCE_GATE_LABEL, SCIENCE_GATE_REPORT, SCIENCE_GATE_CODEOWNERS.
"""

from __future__ import annotations

import json
import re
import sys
import urllib.error
import urllib.request
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

SETTLED = {"pass"}


class GateError(RuntimeError):
    """The gate could not read what it needs (not a science decision)."""


def owners(codeowners: str, section: str) -> set[str]:
    """Usernames on the ``[section]`` header of a CODEOWNERS file."""
    for line in codeowners.splitlines():
        match = re.match(rf"^\[{re.escape(section)}\]\s+(.*)$", line.strip())
        if match:
            return {u.lstrip("@") for u in match.group(1).split() if u.startswith("@")}
    return set()


def is_service_account(email: str | None) -> bool:
    return bool(email) and email.split("@", 1)[0].startswith("service_account")


def _ts(iso: str) -> datetime:
    return datetime.fromisoformat(iso.replace("Z", "+00:00"))


def signed_off_by(events: list[dict[str, Any]], label: str, since: str) -> list[str]:
    """Who holds ``label`` now, if they added it after ``since`` (the latest push)."""
    current: dict[str, str] = {}
    for e in sorted(events, key=lambda e: e.get("created_at") or ""):
        if (e.get("label") or {}).get("name") != label:
            continue
        if e.get("action") == "add":
            current = {(e.get("user") or {}).get("username", ""): e["created_at"]}
        elif e.get("action") == "remove":
            current = {}
    return [u for u, at in current.items() if _ts(at) > _ts(since)]


def decide(
    owner_set: set[str],
    author: str,
    approvers: list[str],
    signers: list[str],
    agent_written: bool,
    label: str,
) -> tuple[bool, str]:
    exclude = set() if agent_written else {author}
    approving = sorted(set(approvers) & owner_set - exclude)
    if approving:
        return True, "approved by " + ", ".join("@" + u for u in approving)
    signing = sorted(set(signers) & owner_set - exclude)
    if signing:
        return True, "signed off by " + ", ".join("@" + u for u in signing) + f" with {label!r}"
    if author in owner_set and not agent_written:
        return True, f"authored by owner @{author}"
    who = "agent-written commits need" if agent_written else "needs"
    return False, f"{who} a sign-off from {', '.join('@' + u for u in sorted(owner_set)) or 'an owner'}"


def truth_verdict(report: Path) -> tuple[bool, str]:
    if not report.exists():
        return False, f"no truth report in this pipeline ({report})"
    status = json.loads(report.read_text())["summary"]["status"]
    if status in SETTLED:
        return True, "truth check pass"
    if status == "moved":
        return False, "approved values moved; merge the governed re-baseline first"
    return False, "an invariant fails"


def _get(url: str, token: str | None) -> Any:  # pragma: no cover - network
    req = urllib.request.Request(url, headers={"PRIVATE-TOKEN": token} if token else {})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        raise GateError(f"GitLab API {exc.code} for {url.split('/api/v4')[-1]}") from exc


def main(env: dict[str, str], get: Callable[[str, str | None], Any] = _get) -> int:
    base = f"{env['CI_API_V4_URL']}/projects/{env['CI_PROJECT_ID']}/merge_requests/{env['CI_MERGE_REQUEST_IID']}"
    token = env.get("SCIENCE_GATE_TOKEN") or None
    label = env.get("SCIENCE_GATE_LABEL", "science-signoff")
    codeowners = Path(env.get("SCIENCE_GATE_CODEOWNERS", ".gitlab/CODEOWNERS")).read_text()
    owner_set = owners(codeowners, env.get("SCIENCE_GATE_OWNERS_SECTION", "Science"))
    author = get(base, token)["author"]["username"]
    approvers = [a["user"]["username"] for a in get(f"{base}/approvals", token).get("approved_by", [])]
    commits = get(f"{base}/commits?per_page=100", token)
    agent_written = any(is_service_account(c.get("author_email")) for c in commits)
    versions = get(f"{base}/versions", token)
    since = versions[0]["created_at"] if versions else "1970-01-01T00:00:00Z"
    signers = signed_off_by(get(f"{base}/resource_label_events?per_page=100", token), label, since)
    ok, reason = decide(owner_set, author, approvers, signers, agent_written, label)
    if ok:
        ok, why = truth_verdict(Path(env.get("SCIENCE_GATE_REPORT", "reports/science-gate/report.json")))
        reason = f"{reason}; {why}"
    print(f"Science gate: {reason}.", file=sys.stdout if ok else sys.stderr)
    return 0 if ok else 1
