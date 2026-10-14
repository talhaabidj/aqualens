"""Science change control (AGENTS.md): no change to the science without a responsible person.

Runs in merge request pipelines that touch the governed science (reference scenes, expectations,
known violations, indices, risk model, satellite provider). It passes when either

- a science code owner (the [Science] section of .gitlab/CODEOWNERS) other than the author has
  approved the merge request (agents and flows author science fixes; a person approves them), or
- the author is a science code owner (a human-authored change by the person accountable for it).

GitLab's own ``approved`` flag is not used: with no approval rule it reports true even when nobody
approved. Approvals are read from the API (anonymously for this public project, or with
SCIENCE_GATE_TOKEN). After approving, re-run this job.
"""

from __future__ import annotations

import json
import os
import re
import sys
import urllib.request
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


def decide(owners: set[str], author: str, approvers: list[str]) -> tuple[bool, str]:
    approving_owners = sorted(set(approvers) & owners - {author})
    if approving_owners:
        return True, f"approved by science owner {', '.join('@' + u for u in approving_owners)}"
    if author in owners:
        return True, f"authored by science owner @{author}"
    return False, (
        f"needs approval from a science owner ({', '.join('@' + u for u in sorted(owners))}); "
        f"author @{author}, approved by {', '.join('@' + u for u in approvers) or 'nobody'}"
    )


def _get(url: str, token: str | None) -> Any:
    request = urllib.request.Request(url, headers={"PRIVATE-TOKEN": token} if token else {})
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def main(env: dict[str, str] | None = None, get=_get) -> int:
    env = dict(os.environ) if env is None else env
    base = f"{env['CI_API_V4_URL']}/projects/{env['CI_PROJECT_ID']}/merge_requests/{env['CI_MERGE_REQUEST_IID']}"
    token = env.get("SCIENCE_GATE_TOKEN") or None
    author = get(base, token)["author"]["username"]
    approvers = [
        a["user"]["username"] for a in get(f"{base}/approvals", token).get("approved_by", [])
    ]
    owners = science_owners(CODEOWNERS.read_text())
    ok, reason = decide(owners, author, approvers)
    print(f"Science change control: {reason}.", file=sys.stdout if ok else sys.stderr)
    if not ok:
        print(
            "Read the Earth Truth table in the merge request, approve it, then re-run this job.",
            file=sys.stderr,
        )
    return 0 if ok else 1


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
