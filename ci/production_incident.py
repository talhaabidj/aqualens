"""Turn the daily production check (deploy/gcp/verify.sh) into an incident issue for a person.

``production-health`` runs this after verify.sh with its exit code:

- **down or degraded** (exit code not 0): one open issue labelled ``production-incident`` holds the
  outage. The first failed run opens it with the run's record (health, web, Earth Truth on the
  deployed build, the science's health); later failed runs add a note to it, so a long outage is
  one issue with a timeline, not one issue a day.
- **healthy** (exit 0) while an incident issue is open: one note says production answers again and
  the ``production-recovered`` label marks it, so later healthy runs stay quiet; a failure after
  that removes the label and says "Failing again". The issue stays open; a person closes it
  (Assisted: nothing is concluded for them).

Usage: python ci/production_incident.py <exit-code> [reports/production-health]
Auth: GITLAB_TOKEN (api), CI_API_V4_URL, CI_PROJECT_ID, CI_JOB_URL. Exit code: the given one, so
the job still fails on an outage.
"""

from __future__ import annotations

import json
import os
import sys
import urllib.parse
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any

LABEL = "production-incident"
RECOVERED = "production-recovered"  # set on the first healthy run after an incident
Call = Callable[[str, str, dict[str, Any] | None], Any]


def api(base: str, token: str) -> Call:  # pragma: no cover - network
    def call(method: str, path: str, body: dict[str, Any] | None = None) -> Any:
        data = json.dumps(body).encode() if body is not None else None
        request = urllib.request.Request(
            f"{base}{path}",
            data=data,
            method=method,
            headers={"PRIVATE-TOKEN": token, "Content-Type": "application/json"},
        )
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.load(response)

    return call


def record_text(folder: Path, job_url: str) -> str:
    health = folder / "health.json"
    r = json.loads(health.read_text()) if health.exists() else {}
    lines = [f"Daily production check: {job_url}", ""]
    if not r:
        lines.append("The check left no record (it stopped before it could write one).")
    elif r.get("up") is False:
        lines.append(
            f"The check stopped with exit code {r.get('exit_code')}: "
            "the API or the web app did not answer."
        )
    else:
        science = r.get("science_health") or {}
        recent = science.get("recent") or {}
        revision = r.get("revision") or "?"
        build = f"{r.get('build')} ({revision}), science v{r.get('science_version')}"
        truth = f"{r.get('earth_truth')}, {r.get('new_violations')} new violations"
        health_text = (
            f"{science.get('status')}: {recent.get('n')} assessments, "
            f"insufficient share {recent.get('insufficient_share')}"
        )
        gone = ", ".join(
            m["name"]
            for m in (r.get("models") or {}).get("models", [])
            if m.get("available") is False
        )
        lines += [
            "| Check | Result |",
            "|---|---|",
            f"| API health | {r.get('api_health_s')} s |",
            f"| Web app | HTTP {r.get('web_status')} in {r.get('web_s')} s |",
            f"| Build | {build} |",
            f"| Earth Truth on the deployed build | {truth} |",
            f"| Science health (last {science.get('window_days')} days) | {health_text} |",
            f"| Gemini models | {(r.get('models') or {}).get('status')}: {gone or 'none gone'} |",
        ]
    return "\n".join(lines) + "\n"


def report(code: int, folder: Path, env: dict[str, str], call: Call) -> str:
    pid = urllib.parse.quote(env["CI_PROJECT_ID"], safe="")
    open_issues = call(
        "GET", f"/projects/{pid}/issues?state=opened&labels={LABEL}&per_page=5", None
    )
    text = record_text(folder, env.get("CI_JOB_URL", "(local run)"))
    issue = open_issues[0] if open_issues else None
    recovered = bool(issue) and RECOVERED in (issue.get("labels") or [])
    notes = f"/projects/{pid}/issues/{issue['iid']}" if issue else ""
    if code != 0:
        if issue:
            if recovered:  # it had come back; say so once and clear the marker
                call("PUT", notes, {"remove_labels": RECOVERED})
            lead = "Failing again." if recovered else "Still failing."
            call("POST", f"{notes}/notes", {"body": f"{lead}\n\n" + text})
            return f"noted on #{issue['iid']}"
        created = call(
            "POST",
            f"/projects/{pid}/issues",
            {
                "title": "Production check failing",
                "labels": LABEL,
                "description": (
                    "The daily production check failed. Evidence below; nothing has been "
                    "changed. A person decides: roll back, redeploy, or ask Upstream Analyst or "
                    "Science Triage to look (mention them here).\n\n" + text
                ),
            },
        )
        return f"opened #{created['iid']}"
    if issue and not recovered:  # the first healthy run after a failure: say so once
        call("POST", f"{notes}/notes", {"body": "Production answers again.\n\n" + text})
        call("PUT", notes, {"add_labels": RECOVERED})
        return f"recovery noted on #{issue['iid']}"
    return "healthy" + (f"; recovery already noted on #{issue['iid']}" if issue else "")


def main(
    argv: list[str] | None = None, call: Call | None = None, env: dict[str, str] | None = None
) -> int:
    args = argv if argv is not None else sys.argv[1:]
    code = int(args[0])
    folder = Path(args[1] if len(args) > 1 else "reports/production-health")
    env = dict(os.environ) if env is None else env
    if call is None:  # pragma: no cover - network
        if not env.get("GITLAB_TOKEN"):
            print("GITLAB_TOKEN not set: no incident issue")
            return code
        call = api(env["CI_API_V4_URL"], env["GITLAB_TOKEN"])
    try:
        print(report(code, folder, env, call))
    except Exception as exc:  # the check's own result matters more than the issue
        print(f"could not file the incident issue: {exc}", file=sys.stderr)
    return code


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
