"""Every commit a person makes carries the Developer Certificate of Origin sign-off.

The hackathon rules put this project's own work under the MIT License and GitLab's Developer
Certificate of Origin 1.1. From 21 October commits went in without the ``Signed-off-by:`` line
because nothing checked it. This job checks every commit of a merge request:

- a person's commit needs ``Signed-off-by: Name <email>`` with its author's email;
- a commit already pushed without one is fixed by a later commit in the same merge request, by the
  same author and signed off, whose message says, for each SHA,
  ``I, Name <email>, hereby add my Signed-off-by to this commit: SHA`` with that author's email (the
  remediation line the common DCO bots accept); history is never rewritten;
- commits made by automation are not a person's certificate and are left out: GitLab CI's catalog
  sync, and the AquaLens flows' service accounts, which commit only after a person's go-ahead; the
  person who merges them certifies them.

Usage: python ci/dco_check.py (in a merge request pipeline; reads public data only).
Uses CI_API_V4_URL, CI_PROJECT_ID, CI_MERGE_REQUEST_IID.
"""

from __future__ import annotations

import json
import os
import re
import sys
import urllib.parse
import urllib.request
from collections.abc import Callable
from typing import Any

Get = Callable[[str], Any]
AUTOMATION = (
    re.compile(r"^ci@gitlab\.com$"),
    re.compile(r"^service_account_group_\d+_[0-9a-f]+@noreply\.gitlab\.com$"),
)
SIGNED = re.compile(r"^Signed-off-by: .+ <(?P<email>[^>]+)>\s*$", re.M)
REMEDIATION = re.compile(
    r"^I, .+ <(?P<email>[^>]+)>, hereby add my Signed-off-by to this commit: "
    r"(?P<sha>[0-9a-f]{7,40})\s*$",
    re.M,
)


def get_json(base: str) -> Get:  # pragma: no cover - network
    def get(path: str) -> Any:
        with urllib.request.urlopen(f"{base}{path}", timeout=30) as response:
            return json.load(response)

    return get


def is_automation(email: str) -> bool:
    return any(p.match(email) for p in AUTOMATION)


def problems(commits: list[dict[str, Any]]) -> list[str]:
    """One line per commit that a person made and did not sign off (or remediate)."""
    # A remediation counts only for the person who carries it: their own commit, their own
    # sign-off, their own email in the line. Otherwise anyone could sign off for someone else.
    remediated = {
        (m["email"].lower(), m["sha"])
        for c in commits
        if not is_automation(c["author_email"])
        and c["author_email"].lower() in {e.lower() for e in SIGNED.findall(c["message"])}
        for m in REMEDIATION.finditer(c["message"])
        if m["email"].lower() == c["author_email"].lower()
    }
    found = []
    for c in commits:
        email = c["author_email"]
        if len(c.get("parent_ids") or []) > 1 or is_automation(email):
            continue
        if email.lower() in {e.lower() for e in SIGNED.findall(c["message"])}:
            continue
        if any(e == email.lower() and c["id"].startswith(sha) for e, sha in remediated):
            continue
        found.append(f"{c['short_id']} {c['title']} ({email})")
    return found


def mr_commits(get: Get, pid: str, iid: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    page = 1
    while True:
        batch = get(f"/projects/{pid}/merge_requests/{iid}/commits?per_page=100&page={page}")
        rows += batch
        if len(batch) < 100:
            return rows
        page += 1


def main(get: Get | None = None, env: dict[str, str] | None = None) -> int:
    env = dict(os.environ) if env is None else env
    pid = urllib.parse.quote(env["CI_PROJECT_ID"], safe="")
    get = get or get_json(env["CI_API_V4_URL"])
    commits = mr_commits(get, pid, env["CI_MERGE_REQUEST_IID"])
    missing = problems(commits)
    if not missing:
        print(f"All {len(commits)} commits are signed off or made by automation.")
        return 0
    print("These commits have no Signed-off-by line from their author:")
    for line in missing:
        print(f"  {line}")
    print(
        "\nSign off new commits with `git commit -s`. For a commit already pushed, add a commit with"
        " one line per commit:\n  I, Name <email>, hereby add my Signed-off-by to this commit: <sha>"
        "\nand your own Signed-off-by line (the Developer Certificate of Origin 1.1)."
    )
    return 1


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
