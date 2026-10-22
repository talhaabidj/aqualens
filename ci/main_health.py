"""Keep a failing main pipeline in front of a person, and stop merges on top of it.

On 20-21 October main failed for nine hours (pip-audit on advisories published that night) while
twelve merge requests were merged: their own pipelines were green because they did not touch the
dependencies, and nothing told anyone that main was red. Three parts close that gap:

- ``failing`` (main and the daily schedule, when a job failed): one open issue labelled
  ``main-failing`` names the failed jobs with links. A later failure adds a note to the same issue.
- ``green`` (main and the daily schedule, when every job passed): the failed jobs that ran again
  in this pipeline and passed are crossed off; when none is left the issue gets a note and is
  closed. A job this pipeline did not run stays on the list (main pipelines run only what changed).
- ``check`` (every merge request pipeline, last): while the issue is open, the merge request
  fails unless its own pipeline ran every job main is failing and they passed, that is, unless it
  is the fix. ("Pipelines must succeed" would make GitLab refuse that merge; this project's role
  cannot turn it on, so the red job and the inbox are the stop.)

The go-ahead inbox lists the open issue first (ci/decision_brief.py).

Usage: python ci/main_health.py failing|green|check
Auth: GITLAB_TOKEN (api) for failing and green; check only reads public data. Uses CI_API_V4_URL,
CI_PROJECT_ID, CI_PIPELINE_ID, CI_PIPELINE_URL, CI_COMMIT_SHORT_SHA.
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

LABEL = "main-failing"
TITLE = "Main is failing"
Call = Callable[[str, str, dict[str, Any] | None], Any]
# The failing jobs, kept in the issue description where this script reads them back.
JOBS_BLOCK = re.compile(r"<!-- failing-jobs: (\[.*?\]) -->")
# Jobs that are not part of the pipeline's verdict on the code: this script itself.
OWN_JOBS = {"main-failing", "main-green", "main-health"}


def api(base: str, token: str | None) -> Call:  # pragma: no cover - network
    def call(method: str, path: str, body: dict[str, Any] | None = None) -> Any:
        data = json.dumps(body).encode() if body is not None else None
        headers = {"Content-Type": "application/json"}
        if token:
            headers["PRIVATE-TOKEN"] = token
        request = urllib.request.Request(f"{base}{path}", data=data, method=method, headers=headers)
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.load(response)

    return call


def pipeline_jobs(call: Call, pid: str, pipeline: str) -> list[dict[str, Any]]:
    """The latest attempt of every job in a pipeline (retried attempts left out)."""
    rows: list[dict[str, Any]] = []
    page = 1
    while True:
        batch = call(
            "GET", f"/projects/{pid}/pipelines/{pipeline}/jobs?per_page=100&page={page}", None
        )
        rows += batch
        if len(batch) < 100:
            return [j for j in rows if j["name"] not in OWN_JOBS]
        page += 1


def failed_names(jobs: list[dict[str, Any]]) -> list[str]:
    """Jobs that failed and count against the pipeline (allowed failures do not)."""
    return sorted({j["name"] for j in jobs if j["status"] == "failed" and not j["allow_failure"]})


def listed_jobs(issue: dict[str, Any]) -> list[str]:
    found = JOBS_BLOCK.search(issue.get("description") or "")
    return list(json.loads(found.group(1))) if found else []


def jobs_table(jobs: list[dict[str, Any]], names: list[str]) -> str:
    rows = ["| Job | Stage | Log |", "|---|---|---|"]
    for name in names:
        job = next((j for j in jobs if j["name"] == name), None)
        if job:
            rows.append(
                f"| `{name}` | {job.get('stage', '')} | [job {job['id']}]({job['web_url']}) |"
            )
        else:
            rows.append(f"| `{name}` | | |")
    return "\n".join(rows)


def cross_off(description: str, fixed: list[str], left: list[str]) -> str:
    """The issue as it was, minus the table rows of ``fixed`` jobs, with the list set to ``left``.

    The rows that stay keep the links to the failed run; a passing pipeline has none to give.
    """
    lines = [
        line
        for line in description.splitlines()
        if not any(line.startswith(f"| `{name}` |") for name in fixed)
    ]
    kept = JOBS_BLOCK.sub(f"<!-- failing-jobs: {json.dumps(left)} -->", "\n".join(lines))
    return kept + ("\n" if description.endswith("\n") else "")


def describe(names: list[str], jobs: list[dict[str, Any]], env: dict[str, str]) -> str:
    return (
        f"The main pipeline failed: {env.get('CI_PIPELINE_URL', '(local run)')} "
        f"(commit `{env.get('CI_COMMIT_SHORT_SHA', '?')}`).\n\n"
        f"{jobs_table(jobs, names)}\n\n"
        "**What happens now.** Do not merge anything until main passes again, unless it is the "
        "fix (its own pipeline runs these jobs and they pass). Every other merge request's "
        "`main-health` job turns red to say so; GitLab does not block the merge button here, so "
        "the stop is yours. Nothing else has been changed. A person decides how to fix it: open a fix merge request, or ask "
        "a flow for help in a comment here.\n\n"
        "This issue closes itself when every job above passes on main again.\n\n"
        f"<!-- failing-jobs: {json.dumps(names)} -->\n"
    )


def open_issue(call: Call, pid: str) -> dict[str, Any] | None:
    found = call("GET", f"/projects/{pid}/issues?state=opened&labels={LABEL}&per_page=5", None)
    return found[0] if found else None


def failing(call: Call, env: dict[str, str]) -> str:
    pid = urllib.parse.quote(env["CI_PROJECT_ID"], safe="")
    jobs = pipeline_jobs(call, pid, env["CI_PIPELINE_ID"])
    names = failed_names(jobs)
    if not names:
        return "no failed job counts against this pipeline: nothing to file"
    issue = open_issue(call, pid)
    if issue is None:
        made = call(
            "POST",
            f"/projects/{pid}/issues",
            {"title": TITLE, "labels": LABEL, "description": describe(names, jobs, env)},
        )
        return f"opened #{made['iid']}"
    known = listed_jobs(issue)
    merged = sorted(set(known) | set(names))
    path = f"/projects/{pid}/issues/{issue['iid']}"
    if merged != known:
        call("PUT", path, {"description": describe(merged, jobs, env)})
    new = [n for n in names if n not in known]
    lead = "Still failing" if not new else "Now also failing: " + ", ".join(f"`{n}`" for n in new)
    call(
        "POST",
        f"{path}/notes",
        {
            "body": f"{lead}. {env.get('CI_PIPELINE_URL', '(local run)')}\n\n{jobs_table(jobs, names)}"
        },
    )
    return f"noted on #{issue['iid']}"


def green(call: Call, env: dict[str, str]) -> str:
    pid = urllib.parse.quote(env["CI_PROJECT_ID"], safe="")
    issue = open_issue(call, pid)
    if issue is None:
        return "main passes and no failing issue is open"
    jobs = pipeline_jobs(call, pid, env["CI_PIPELINE_ID"])
    passed = {j["name"] for j in jobs if j["status"] == "success"}
    known = listed_jobs(issue)
    left = [n for n in known if n not in passed]
    fixed = [n for n in known if n in passed]
    path = f"/projects/{pid}/issues/{issue['iid']}"
    url = env.get("CI_PIPELINE_URL", "(local run)")
    if left == known:
        return f"#{issue['iid']} stays open: this pipeline did not run {', '.join(left)}"
    if left:
        call("PUT", path, {"description": cross_off(issue.get("description") or "", fixed, left)})
        done = ", ".join(f"`{n}`" for n in fixed)
        call("POST", f"{path}/notes", {"body": f"{done} passed again on main: {url}"})
        return f"#{issue['iid']}: {len(left)} job(s) still failing"
    call("POST", f"{path}/notes", {"body": f"Every job passes on main again: {url}. Closing."})
    call("PUT", path, {"state_event": "close"})
    return f"closed #{issue['iid']}"


def check(call: Call, env: dict[str, str]) -> tuple[int, str]:
    pid = urllib.parse.quote(env["CI_PROJECT_ID"], safe="")
    issue = open_issue(call, pid)
    if issue is None:
        return 0, "main is passing"
    known = listed_jobs(issue)
    jobs = pipeline_jobs(call, pid, env["CI_PIPELINE_ID"])
    passed = {j["name"] for j in jobs if j["status"] == "success"}
    missing = [n for n in known if n not in passed]
    if not missing:
        return 0, f"main is failing ({issue['web_url']}), and this merge request fixes it"
    return 1, (
        f"Main is failing: {issue['web_url']}\n"
        f"This merge request does not fix {', '.join(missing)}: do not merge it until main passes "
        "again (GitLab does not block the merge button here). Fix main first, or make this merge "
        "request the fix; once main is green, retry this `main-health` job."
    )


def main(
    argv: list[str] | None = None, call: Call | None = None, env: dict[str, str] | None = None
) -> int:
    args = argv if argv is not None else sys.argv[1:]
    mode = args[0] if args else ""
    env = dict(os.environ) if env is None else env
    if mode not in ("failing", "green", "check"):
        print(__doc__)
        return 2
    if call is None:  # pragma: no cover - network
        token = env.get("GITLAB_TOKEN")
        if mode != "check" and not token:
            print("GITLAB_TOKEN not set: no issue written")
            return 0
        call = api(env["CI_API_V4_URL"], token)
    if mode == "check":
        try:
            code, message = check(call, env)
        except Exception as exc:  # an API outage must not block every merge request
            print(f"could not read main's state ({exc}); not blocking", file=sys.stderr)
            return 0
        print(message)
        return code
    try:
        print((failing if mode == "failing" else green)(call, env))
    except Exception as exc:  # the pipeline's own result matters more than the issue
        print(f"could not update the main-failing issue: {exc}", file=sys.stderr)
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
