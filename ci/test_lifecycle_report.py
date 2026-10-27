"""Tests for ci/lifecycle_report.py: one document about how the service is looked after, from
recorded jobs, artifacts and issues; a missing record says "not run yet", never a guess.
"""

from __future__ import annotations

import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lifecycle_report as lr

P = "1"
URL = "https://g/aqualens"


def job(
    name: str,
    jid: int,
    status: str = "success",
    ref: str = "main",
    at: str = "2026-10-25T06:00:00Z",
) -> dict[str, Any]:
    return {
        "id": jid,
        "name": name,
        "status": status,
        "ref": ref,
        "finished_at": at,
        "web_url": f"https://g/jobs/{jid}",
        "pipeline": {"id": jid * 10},
    }


JOBS = [
    job("green-report", 90),
    job("goahead", 80, ref="refs/merge-requests/188/head"),
    job("goahead", 79, "failed", ref="refs/merge-requests/177/head"),
    job("agent-notes", 70, ref="refs/merge-requests/183/head"),
    job("mutation", 60),
    job("earth-truth", 50),
    job("then-vs-now", 45),
    job("package-api", 40),
    job("pip-audit", 35),
    job("deploy-staging", 30, at="2026-10-18T05:00:00Z"),
    job("ledger-refresh", 20),
    job("upstream-watch", 10, ref="main"),
]

WATCH = {
    "checked_at": "2026-10-25T06:18:46+00:00",
    "healthy": True,
    "sites": [
        {
            "site": "rawal",
            "acquired": "2026-10-21",
            "invariants": [{"name": "nir", "passed": True}],
        },
        {
            "site": "winam",
            "acquired": "2026-10-22",
            "invariants": [{"name": "nir", "passed": False, "known": None}],
        },
        {"site": "atitlan", "skipped": "no scene with <20% cloud", "invariants": []},
    ],
    "provider": {"checked": True, "healthy": True, "affects_aqualens": False},
}

LEDGER = {
    "version": "unreleased",
    "built_at": "2026-10-25T05:00:00Z",
    "counts": {"merge_requests": 38, "agents_started": 60, "agent_commits": 4},
    "rules": [{"id": "a", "status": "pass"}],
}

SECURITY = {
    "iid": 13,
    "web_url": "https://g/13",
    "updated_at": "2026-10-22T11:52:00Z",
    "description": "head `84cae428`: **1 Critical and 56 High findings are open**, from 1 sources. 14 more are decided (below).",
}

INBOX = {
    "iid": 11,
    "web_url": "https://g/11",
    "updated_at": "2026-10-25T10:55:00Z",
    "description": "Updated: x\n\n| What | Item | Next go-ahead |\n|---|---|---|\n| Security | [#13](https://g/13) Security Watch: findings wait | close it, or ask again |\n| Merge request | [!157](https://g/mr/157) List what a lockfile change moves | review it, then **merge** or close |\n",
}


def gitlab(*, failing_main: bool = False, pipelines_ok: bool = True) -> tuple[Any, list[str]]:
    calls: list[str] = []

    def get(path: str) -> Any:
        calls.append(path)
        if "/jobs?scope" in path:
            return JOBS if "page=1" in path else []
        if "pipelines?ref=main" in path:
            st = "success" if pipelines_ok else "failed"
            return [
                {
                    "id": 3,
                    "sha": "abc",
                    "status": st,
                    "updated_at": "2026-10-25T08:30:00Z",
                    "web_url": "https://g/p/3",
                },
                {
                    "id": 2,
                    "sha": "ab0",
                    "status": "success",
                    "updated_at": "2026-10-24T08:00:00Z",
                },
                {
                    "id": 1,
                    "sha": "a00",
                    "status": "failed",
                    "updated_at": "2026-10-23T08:00:00Z",
                },
            ]
        if "labels=main-failing" in path:
            return [{"title": "Main is failing", "web_url": "https://g/15"}] if failing_main else []
        if "labels=outside-check" in path:
            return [{"iid": 16, "web_url": "https://g/16"}]
        if "labels=security" in path:
            return [SECURITY]
        if "labels=go-ahead-inbox" in path:
            return [INBOX]
        if path.endswith("jobs/10/artifacts/reports/upstream-watch/report.json"):
            return WATCH
        if path.endswith("jobs/20/artifacts/reports/ledger/unreleased.json"):
            return LEDGER
        if path.endswith("jobs/70/artifacts/reports/agent-notes/report.json"):
            return {"totals": {"cited": 1158, "backed": 990, "backed_share": 0.855}}
        if path.endswith("jobs/60/artifacts/reports/mutation/report.json"):
            return {
                "checks": [
                    {"total": 2000, "killed": 1400},
                    {"total": 612, "killed": 375},
                ]
            }
        if path.endswith("jobs/45/artifacts/reports/then-vs-now/report.json"):
            return {
                "earth_truth": {
                    "level_changed": 2,
                    "rows": [
                        {"then": {"failed": ["a", "b"], "checks": [1, 2, 3]}},
                        {"then": {"failed": [], "checks": [1, 2]}},
                        {"then": {"failed": ["a"], "checks": [1, 2, 3]}},
                    ],
                }
            }
        if path.endswith("jobs/90/artifacts/reports/green/report.json"):
            return {"sci_g_per_pipeline": 0.34, "energy_joules": 1200.5}
        if "merge_requests?state=all" in path:
            return [
                {"iid": 171, "web_url": "https://g/mr/171", "description": "no brief here"},
                {
                    "iid": 170,
                    "web_url": "https://g/mr/170",
                    "description": "x <!-- decision-brief:start --> brief <!-- decision-brief:end -->",
                },
            ]
        if path.endswith("merge_requests/170/notes?per_page=100&sort=desc"):
            return [
                {"id": 1, "author": {"username": "GitLabDuo"}},
                {
                    "id": 4034098013,
                    "author": {"username": "ai-aqualens-drift-explainer-gitlab-ai-hackathon"},
                },
            ]
        if "artifacts" in path:
            raise OSError("404")
        raise AssertionError(path)

    return get, calls


def repo(tmp_path: Path, *, ledger: bool = True) -> Path:
    (tmp_path / "backend/ledgers").mkdir(parents=True)
    if ledger:
        (tmp_path / "backend/ledgers/v1.1.0.json").write_text(
            json.dumps(
                {
                    "version": "1.1.0",
                    "tag": "v1.1.0",
                    "built_at": "2026-10-17T13:43:37Z",
                    "ok": True,
                    "counts": {
                        "merge_requests": 63,
                        "agents_started": 53,
                        "agent_commits": 9,
                    },
                    "rules": [
                        {"id": "r1", "status": "pass"},
                        {"id": "r2", "status": "pass"},
                    ],
                }
            )
        )
    (tmp_path / "backend/truth").mkdir(parents=True)
    (tmp_path / "backend/truth/expectations.json").write_text(
        json.dumps({f"s{i}": {} for i in range(20)})
    )
    (tmp_path / "frontend/lib").mkdir(parents=True)
    (tmp_path / "frontend/lib/science.json").write_text(
        json.dumps(
            {
                "confidence": {
                    "lab_rms_points": 24.2,
                    "lab_within_rms_share": 0.638,
                    "lab_rms_samples": 174,
                }
            }
        )
    )
    (tmp_path / "ci").mkdir()
    (tmp_path / "ci/security-decisions.toml").write_text(
        '[[decision]]\nids = [1]\nkind = "false positive"\nreason = "r"\ndecided = "d"\n\n[[decision]]\nids = [2]\nkind = "used in tests"\nreason = "r"\ndecided = "d"\n'
    )
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs/assisted_loop.md").write_text(
        "## Refusals on record\n\n| What refused | Where | Why |\n|---|---|---|\n| The science gate | MR 42 | no sign-off |\n| A flow | #10 | no go-ahead |\n\n## Next\n"
    )
    (tmp_path / "docs/incidents.json").write_text(
        json.dumps(
            [
                {
                    "when": "May 2026",
                    "what": "wrong scores",
                    "found_by": "Earth Truth",
                    "done": "fix",
                    "changed": "checks",
                    "links": [],
                }
            ]
        )
    )
    (tmp_path / "deploy/gcp").mkdir(parents=True)
    (tmp_path / "deploy/gcp/deploy.sh").write_text("#!/bin/sh\n")
    return tmp_path


def test_every_stage_has_a_result_facts_and_links_from_records(tmp_path: Path) -> None:
    get, _ = gitlab()
    doc = lr.build(get, P, repo(tmp_path), URL, now=datetime(2026, 10, 25, 12, tzinfo=UTC))
    assert doc["generated_at"] == "2026-10-25T12:00:00Z"
    by = {s["id"]: s for s in doc["stages"]}
    assert list(by) == list(lr.STAGES)
    assert by["plan"]["result"] == "warn"  # Winam fails a check nobody recorded as known
    assert (
        by["plan"]["facts"][0]
        == "Upstream Watch read 2 of 3 watched lakes; 1 skipped (no clear scene)"
    )
    assert "1 lake fails a physics check" in by["plan"]["facts"]
    assert "Outside Check: 1 finding waiting for a decision" in by["plan"]["facts"]
    assert by["create"]["facts"][0].startswith("4 agent commits in 38 merge requests")
    assert "2 refusals on record" in by["create"]["facts"]
    assert by["verify"]["result"] == "ok"
    assert by["verify"]["facts"][:3] == [
        "Earth Truth passed on main: the production science on 20 real scenes",
        "lab-checked: within ±24 points on 64 % of 174 samples",
        "the May code under today's checks: 3 of 8 checks fail; the level differs on 2 of 3 scenes",
    ]
    assert by["secure"]["result"] == "warn"
    assert (
        by["secure"]["facts"][0] == "1 Critical and 56 High findings open, 14 decided by a person"
    )
    assert "2 recorded decisions in ci/security-decisions.toml" in by["secure"]["facts"]
    assert by["release"]["facts"][0].startswith(
        "v1.1.0 released 2026-10-17: 63 merge requests, 53 agent runs, 9 agent commits"
    )
    assert by["release"]["links"] == [
        {"title": "release v1.1.0", "url": "https://g/aqualens/-/releases/v1.1.0"}
    ]
    assert (
        by["configure"]["result"] == "none"
        and "no production deployment run yet" in by["configure"]["facts"]
    )
    assert by["monitor"]["facts"] == [
        "staging deployed inside CI on 2026-10-18: checks passed",
        "production: not deployed, no daily check yet",
    ]
    assert (
        by["govern"]["facts"][0]
        == "go-ahead guard: 1 of 2 recent merge request pipelines matched every agent commit to a person's go-ahead"
    )
    assert (
        "agent notes judged by code: 990 of 1158 numbers backed by a record (86 %)"
        in by["govern"]["facts"]
    )
    assert (
        "the guards tested by breaking them: 1775 of 2612 planted bugs caught (68 %)"
        in by["govern"]["facts"]
    )
    assert by["govern"]["result"] == "warn"  # one guard run failed
    assert all(l["url"] for s in doc["stages"] for l in s["links"])
    assert doc["production"] == {"deployed": False}
    assert (
        doc["main"]["status"] == "success" and doc["main"]["green_since"] == "2026-10-24T08:00:00Z"
    )
    assert doc["pipelines_footprint"] == [
        {
            "pipeline_id": 900,
            "finished_at": "2026-10-25T06:00:00Z",
            "sci_g": 0.34,
            "energy_joules": 1200.5,
            "url": "https://g/jobs/90",
        }
    ]
    assert doc["incidents"][0]["what"] == "wrong scores"


def test_the_inbox_rows_are_parsed_with_their_links_and_next_action() -> None:
    items = lr.parse_inbox(INBOX["description"])
    assert items == [
        {
            "kind": "Security",
            "ref": "#13",
            "url": "https://g/13",
            "title": "Security Watch: findings wait",
            "next": "close it, or ask again",
        },
        {
            "kind": "Merge request",
            "ref": "!157",
            "url": "https://g/mr/157",
            "title": "List what a lockfile change moves",
            "next": "review it, then merge or close",
        },
    ]
    get, _ = gitlab()
    assert lr.inbox(get, P)["items"] == items


def test_a_red_main_shows_in_the_strip_and_in_govern(tmp_path: Path) -> None:
    get, _ = gitlab(failing_main=True, pipelines_ok=False)
    doc = lr.build(get, P, repo(tmp_path), URL)
    assert doc["main"]["status"] == "failed" and doc["main"]["green_since"] is None
    assert doc["main"]["failing_issue"] == {
        "title": "Main is failing",
        "url": "https://g/15",
    }
    govern = next(s for s in doc["stages"] if s["id"] == "govern")
    assert "main is failing; merges stop until it is fixed" in govern["facts"]


def test_missing_records_say_not_run_yet_and_nothing_raises(tmp_path: Path) -> None:
    def get(path: str) -> Any:
        if "/jobs?scope" in path or "pipelines?ref=main" in path or "issues?" in path:
            return []
        raise OSError("down")

    r = repo(tmp_path, ledger=False)
    (r / "docs/assisted_loop.md").unlink()
    doc = lr.build(get, P, r, URL)
    by = {s["id"]: s for s in doc["stages"]}
    assert by["plan"]["facts"] == ["Upstream Watch: not run yet"] and by["plan"]["result"] == "none"
    assert by["create"]["facts"] == ["Approval ledger since the last release: not run yet"]
    assert by["release"]["result"] == "none"
    assert by["verify"]["facts"][0] == "Earth Truth: not run on main yet"
    assert by["secure"]["facts"][0] == "Security Watch: no open findings"
    assert doc["inbox"] == {"url": None, "updated_at": None, "items": []}
    assert doc["pipelines_footprint"] == [] and doc["main"]["status"] == "unknown"


def test_security_counts_are_read_from_the_issue_text() -> None:
    assert lr.parse_security(SECURITY["description"]) == {
        "critical": 1,
        "high": 56,
        "decided": 14,
    }
    assert lr.parse_security("nothing here") == {"critical": 0, "high": 0, "decided": 0}


def test_newest_job_by_name_honours_ref_and_status() -> None:
    assert lr.newest(JOBS, "goahead", ref=None, status=None)["id"] == 80
    assert lr.newest(JOBS, "goahead") is None  # none on main
    assert lr.newest(JOBS, "goahead", ref=None, status="failed")["id"] == 79
    assert lr.newest(JOBS, "nothing", ref=None, status=None) is None


def test_the_committed_unreleased_ledger_is_used_when_the_artifact_is_not_the_unreleased_one(
    tmp_path: Path,
) -> None:
    r = repo(tmp_path)
    (r / "backend/ledgers/unreleased.json").write_text(
        json.dumps(
            {
                **LEDGER,
                "counts": {
                    "merge_requests": 1,
                    "agents_started": 2,
                    "agent_commits": 3,
                },
            }
        )
    )

    def get(path: str) -> Any:
        if "/jobs?scope" in path:
            return [job("ledger-refresh", 20)] if "page=1" in path else []
        if "artifacts" in path:
            return {"version": "1.1.0"}  # a released ledger by mistake
        return []

    stage = lr.create_stage(get, P, lr.scan_jobs(get, P), r)
    assert stage["facts"][0].startswith("3 agent commits in 1 merge requests")


def test_without_a_token_the_jobs_are_read_pipeline_by_pipeline() -> None:
    def get(path: str) -> Any:
        if "/jobs?scope" in path:
            raise OSError("401")
        if "pipelines?per_page=100&page=1" in path:
            return [{"id": 3}, {"id": 2}]
        if path.endswith("pipelines/3/jobs?per_page=100"):
            return [job("earth-truth", 31, at="2026-10-25T08:00:00Z"), job("x", 32, "running")]
        if path.endswith("pipelines/2/jobs?per_page=100"):
            return [
                job(
                    "goahead",
                    21,
                    "failed",
                    ref="refs/merge-requests/9/head",
                    at="2026-10-24T08:00:00Z",
                )
            ]
        raise AssertionError(path)

    jobs = lr.scan_jobs(get, P)
    assert [j["id"] for j in jobs] == [31, 21]  # newest first, running jobs left out


def test_package_falls_back_to_the_release_when_its_pipeline_is_older_than_the_jobs_read(
    tmp_path: Path,
) -> None:
    release = lr.release_info(repo(tmp_path), URL)
    assert release is not None and release["url"] == "https://g/aqualens/-/releases/v1.1.0"
    stage = lr.package_stage([], release)
    assert stage["result"] == "ok" and stage["last_run_at"] == "2026-10-17T13:43:37Z"
    assert stage["facts"][0].startswith("v1.1.0: API and web images built by commit SHA")
    assert stage["links"] == [
        {"title": "release v1.1.0", "url": "https://g/aqualens/-/releases/v1.1.0"}
    ]
    assert lr.package_stage([], None)["facts"] == ["Image build: not run yet"]


def test_the_newest_decision_brief_and_drift_explainer_note_are_linked_from_the_cards(
    tmp_path: Path,
) -> None:
    get, _ = gitlab()
    links = lr.latest_science_mr_links(get, P)
    assert links == {
        "brief": {"title": "newest decision brief: !170", "url": "https://g/mr/170"},
        "drift": {
            "title": "newest Drift Explainer before/after: !170",
            "url": "https://g/mr/170#note_4034098013",
        },
    }
    doc = lr.build(get, P, repo(tmp_path), URL)
    by = {s["id"]: s for s in doc["stages"]}
    assert by["create"]["links"][-1]["title"] == "newest decision brief: !170"
    assert by["verify"]["links"][-1]["url"].endswith("#note_4034098013")
    assert any(f.startswith("newest decision brief: !170:") for f in by["create"]["facts"])
    assert any(
        f.startswith("newest Drift Explainer before/after: !170:") for f in by["verify"]["facts"]
    )

    def no_page(path: str) -> Any:  # a record without web_url cannot be linked
        if "merge_requests?state=all" in path:
            return [{"iid": 9, "description": "<!-- decision-brief:start -->"}]
        return []

    assert lr.latest_science_mr_links(no_page, P) == {"brief": None, "drift": None}

    def none(path: str) -> Any:
        if (
            "/jobs?scope" in path
            or "pipelines" in path
            or "issues?" in path
            or "merge_requests" in path
        ):
            return []
        raise OSError("down")

    assert lr.latest_science_mr_links(none, P) == {"brief": None, "drift": None}


def test_a_hosted_deploy_counts_as_production_with_its_own_check(tmp_path: Path) -> None:
    """The Render + Vercel deploy job (deploy-hosted) runs the production checks itself; until a
    daily check exists, its health record is the production record."""
    base, _ = gitlab()
    hosted = job("deploy-hosted", 95, at="2026-10-26T15:52:00Z")
    record = {"checked_at": "2026-10-26T15:51:40+00:00", "up": True}

    def get(path: str) -> Any:
        if "/jobs?scope" in path:
            return [hosted, *JOBS] if "page=1" in path else []
        if path.endswith("jobs/95/artifacts/reports/production-health/health.json"):
            return record
        return base(path)

    doc = lr.build(get, P, repo(tmp_path), URL)
    by = {s["id"]: s for s in doc["stages"]}
    assert by["configure"]["result"] == "ok"
    assert by["configure"]["facts"] == ["deploy-hosted (Render API + Vercel web app) succeeded"]
    assert by["configure"]["links"] == [{"title": "deploy-hosted job", "url": "https://g/jobs/95"}]
    assert "production up at the last check (2026-10-26T15:51 UTC)" in by["monitor"]["facts"]
    assert by["monitor"]["result"] == "ok"
    assert doc["production"] == {"deployed": True}


def test_a_production_record_reads_up_or_down_by_verify_sh_rule(tmp_path: Path) -> None:
    """Records from 27 Oct state "up"; older ones carry it only on an early exit, and otherwise
    follow verify.sh's rule (27 Oct: every passing check read as down)."""
    base, _ = gitlab()
    daily = job("production-health", 94, ref="refs/pipelines/9", at="2026-10-27T06:14:09Z")
    passing = {
        "checked_at": "2026-10-27T06:14:05+00:00",
        "web_status": 200,
        "earth_truth": "pass",
        "science_health": {"status": "ok"},
        "models": {"status": "ok"},
    }
    root = repo(tmp_path)

    def monitor(record: dict[str, Any]) -> dict[str, Any]:
        def get(path: str) -> Any:
            if "/jobs?scope" in path:
                return [daily, *JOBS] if "page=1" in path else []
            if path.endswith("jobs/94/artifacts/reports/production-health/health.json"):
                return record
            return base(path)

        return {s["id"]: s for s in lr.build(get, P, root, URL)["stages"]}["monitor"]

    up = monitor(passing)
    assert "production up at the last daily check (2026-10-27T06:14 UTC)" in up["facts"]
    assert up["result"] == "ok"
    for record in (
        {"checked_at": "2026-10-27T06:10:31Z", "up": False, "exit_code": 28},
        {**passing, "web_status": 503},
        {**passing, "earth_truth": "fail"},
        {**passing, "science_health": {"status": "degraded"}},
        {**passing, "models": {"status": "retired"}},
        {**passing, "up": False},
    ):
        down = monitor(record)
        assert any(f.startswith("production down at the last daily check") for f in down["facts"])
        assert down["result"] == "warn"
    assert monitor({**passing, "web_status": 503, "up": True})["result"] == "ok"


def test_a_failed_deploy_without_a_record_does_not_hide_an_older_good_check(tmp_path: Path) -> None:
    """A deploy job that failed before its checks leaves no health record; the newest job that did
    leave one is the production record, and a deploy job off main is never one."""
    base, _ = gitlab()
    failed = job("deploy-hosted", 97, "failed", at="2026-10-27T09:00:00Z")
    branch = job("deploy-hosted", 96, ref="feature", at="2026-10-27T08:00:00Z")
    daily = job("production-health", 94, ref="refs/pipelines/9", at="2026-10-27T06:00:00Z")
    record = {"checked_at": "2026-10-27T06:00:10+00:00", "up": True}

    def get(path: str) -> Any:
        if "/jobs?scope" in path:
            return [failed, branch, daily, *JOBS] if "page=1" in path else []
        if path.endswith("jobs/96/artifacts/reports/production-health/health.json"):
            return {"checked_at": "2026-10-27T08:00:00+00:00", "up": False}
        if path.endswith("jobs/94/artifacts/reports/production-health/health.json"):
            return record
        if "/artifacts/" in path and "production-health" in path:
            return None
        return base(path)

    doc = lr.build(get, P, repo(tmp_path), URL)
    by = {s["id"]: s for s in doc["stages"]}
    assert "production up at the last daily check (2026-10-27T06:00 UTC)" in by["monitor"]["facts"]
    assert by["monitor"]["links"][-1] == {
        "title": "production-health job",
        "url": "https://g/jobs/94",
    }
    assert doc["production"] == {"deployed": True}
    assert by["configure"]["facts"] == ["deploy-hosted (Render API + Vercel web app) failed"]


def test_a_pipeline_that_measured_nothing_is_not_shown_as_zero_grams(tmp_path: Path) -> None:
    base, _ = gitlab()
    empty = job("green-report", 99, at="2026-10-26T21:19:00Z")

    def get(path: str) -> Any:
        if "/jobs?scope" in path:
            return [empty, *JOBS] if "page=1" in path else []
        if path.endswith("jobs/99/artifacts/reports/green/report.json"):
            return {"sci_g_per_pipeline": 0, "energy_joules": 0, "sci_g_full": 0.31}
        return base(path)

    rows = lr.build(get, P, repo(tmp_path), URL)["pipelines_footprint"]
    assert [r["sci_g"] for r in rows] == [0.34]  # job 90's measured run; the empty one is left out
