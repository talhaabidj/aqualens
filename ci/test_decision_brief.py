"""Unit tests for ci/decision_brief.py (offline)."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import decision_brief as db  # noqa: E402

OWNER = {"username": "owner"}


def note(author: str, body: str, system: bool = False, at: str = "2026-10-10T10:00:00Z"):
    return {"author": {"username": author}, "body": body, "system": system, "created_at": at}


def test_metrics_and_moved_sites_come_from_the_reports():
    assert db.parse_metrics("noaa_spearman_rho 0.81\nbad line here\nx y\n") == {
        "noaa_spearman_rho": 0.81
    }
    report = {
        "sites": {
            "erie": {"outputs": {"score": 30.0, "level": "low"}},
            "rawal": {"outputs": {"score": 70.0, "level": "high"}},
            "taihu": {"outputs": {"score": 25.04, "level": "low"}},
            "new_site": {"outputs": {"score": 10.0, "level": "low"}},
        }
    }
    approved = {
        "sites": {
            "erie": {"score": 31.0, "level": "low"},
            "rawal": {"score": 60.0, "level": "medium"},
            "taihu": {"score": 25.0, "level": "low"},
        }
    }
    moved = db.moved_sites(report, approved)
    assert [m["site"] for m in moved] == ["rawal", "erie"]  # largest move first; taihu < 0.1
    assert (moved[0]["was_level"], moved[0]["now_level"]) == ("medium", "high")


def test_the_brief_block_replaces_itself_and_keeps_the_rest():
    first = db.with_block("What and why.", f"{db.START}\nold\n{db.END}")
    assert first.startswith("What and why.\n\n") and "old" in first
    again = db.with_block(first + "\nFooter", f"{db.START}\nnew\n{db.END}")
    assert "new" in again and "old" not in again and again.endswith("Footer")


def test_go_aheads_name_the_action_that_gives_each_one():
    mr = {"draft": True, "state": "opened", "updated_at": "2026-10-10T09:00:00Z",
          "latest_push_at": "2026-10-10T09:00:00Z"}  # fmt: skip
    steps = db.go_aheads(mr, [], {}, [], {"owner"}, needs_rebaseline=True)
    assert [s.done for s in steps] == [False] * 7
    assert steps[0].text.startswith("**Mark this MR ready**")
    assert "earth-truth-rebaseline" in steps[2].text

    notes = [
        note("ai-aqualens-drift-explainer-gitlab-ai-hackathon", "### Earth Truth: ..."),
        note("owner", "requested review from @duo-code-review-gitlab-ai-hackathon", system=True),
    ]
    events = [
        {"label": {"name": "science-signoff"}, "action": "add", "user": OWNER,
         "created_at": "2026-10-10T11:00:00Z"},
    ]  # fmt: skip
    jobs = {"science-gate": "success", "earth-truth-rebaseline": "success"}
    steps = db.go_aheads({**mr, "draft": False}, notes, jobs, events, {"owner"}, True)
    assert [s.done for s in steps] == [True, True, True, True, True, False, False]


def test_a_signoff_before_the_latest_push_does_not_count():
    mr = {
        "draft": False,
        "state": "opened",
        "updated_at": "x",
        "latest_push_at": "2026-10-10T12:00:00Z",
    }
    events = [{"label": {"name": "science-signoff"}, "action": "add", "user": OWNER,
               "created_at": "2026-10-10T11:00:00Z"}]  # fmt: skip
    signoff = db.go_aheads(mr, [], {}, events, {"owner"}, False)[2]
    assert not signoff.done and "after the latest push" in signoff.text


def test_an_mr_already_out_of_draft_asks_for_drift_explainer_by_name():
    mr = {"draft": False, "state": "opened", "updated_at": "x", "latest_push_at": "x"}
    first = db.go_aheads(mr, [], {}, [], set(), False)[0]
    assert "@ai-aqualens-drift-explainer-gitlab-ai-hackathon" in first.text


def test_the_brief_quotes_only_what_the_reports_hold():
    moved = [{"site": "rawal", "was": 60.0, "now": 70.0, "was_level": "medium",
              "now_level": "high", "delta": 10.0}]  # fmt: skip
    text = db.render_brief(
        {"id": 5, "web_url": "https://p/5", "sha": "abcdef1234"},
        {"sites": 20, "new_violations": []},
        moved,
        {"noaa_spearman_rho": 0.79},
        {"noaa_spearman_rho": 0.81},
        [db.Step(False, "Run the manual `science-gate` job")],
    )
    assert "| rawal | 60.0 | 70.0 | **medium → high** |" in text
    assert "NOAA ρ 0.79 (main 0.81)" in text and "GLORIA" not in text
    assert "- ⬜ Run the manual `science-gate` job" in text and "- [" not in text
    assert text.startswith(db.START) and text.endswith(db.END)
    assert "no report yet" in db.render_brief(None, None, [], {}, {}, [])


def test_the_inbox_reads_the_next_step_from_the_issue():
    triage = note("ai-aqualens-science-triage-gitlab-ai-hackathon", "### Science triage")
    proposal = note(
        "ai-aqualens-science-fix-proposal-gitlab-ai-hackathon", "### Science fix proposal"
    )
    analyst = note("ai-aqualens-upstream-analyst-gitlab-ai-hackathon", "### Upstream analysis")
    status = note("owner", "set status to **In progress**", system=True)
    assert "move the issue to In progress" in db.evidence_step([])
    assert "read the analysis" in db.evidence_step([analyst])
    assert "was started" in db.evidence_step([analyst, status])
    assert "ai-aqualens-science-fix-proposal-gitlab" in db.evidence_step([analyst, status, triage])
    assert "assign the issue to** `@ai-aqualens-science-fix-gitlab" in db.evidence_step(
        [triage, proposal]
    )
    assert db.current_status([status, note("owner", "set status to **Done**", True)]) == "Done"


def test_a_security_issue_moves_from_triage_to_proposal_to_fix():
    triage = note("ai-aqualens-security-triage-gitlab-ai-hackathon", "### Security triage")
    proposal = note(
        "ai-aqualens-science-fix-proposal-gitlab-ai-hackathon", "### Science fix proposal"
    )
    fix = note(
        "ai-aqualens-science-fix-gitlab-ai-hackathon", "Draft merge request opened: !99 (https://x)"
    )
    assert "Security Triage reads it first" in db.security_step([])
    step = db.security_step([triage])
    assert "ai-aqualens-science-fix-proposal-gitlab" in step and "decisions" in step
    assert "assign the issue to** `@ai-aqualens-science-fix-gitlab" in db.security_step(
        [triage, proposal]
    )
    assert db.security_step([triage, proposal, fix]) == "review and merge !99"
    fix2 = note("ai-aqualens-science-fix-gitlab-ai-hackathon", "Draft merge request opened: !106")
    merged = db.security_step([triage, proposal, fix, fix2], lambda iid: "merged")
    assert merged.startswith("fixed in !99, !106") and "close the issue" in merged
    assert db.security_step([fix, fix2], lambda iid: "opened" if iid == 106 else "merged") == (
        "review and merge !106"
    )
    closed = db.security_step([fix], lambda iid: "closed")
    assert "!99 was closed without merging" in closed and "fixed" not in closed
    partly = db.security_step([fix, fix2], lambda iid: "closed" if iid == 99 else "merged")
    assert partly.startswith("fixed in !106;")


def test_release_requests_and_an_empty_inbox():
    scribe = note("ai-aqualens-release-scribe-proposal-gitlab-ai-hackathon", "### Release proposal")
    assert "release-scribe-proposal" in db.release_step([])
    assert "@ai-aqualens-release-scribe-gitlab" in db.release_step([scribe])
    assert "Nothing waits" in db.render_inbox([], "2026-10-19T06:00+00:00")
    body = db.render_inbox([("Evidence", "[#9](u) t", "move it")], "now")
    assert "| Evidence | [#9](u) t | move it |" in body


def test_only_science_paths_get_a_brief():
    assert db.is_science_change(["backend/app/science/noaa.py", "README.md"])
    assert not db.is_science_change(["frontend/app/page.tsx", "docs/green.md"])


def test_a_re_baseline_already_committed_counts_as_done():
    mr = {"draft": False, "state": "opened", "updated_at": "x", "latest_push_at": "x"}
    jobs = {"earth-truth-rebaseline": "manual"}  # manual again in the pipeline its commit started
    step = db.go_aheads(mr, [], jobs, [], set(), True, rebaselined=True)[2]
    assert step.done and step.text == "Approved values re-baselined"
    assert not db.go_aheads(mr, [], jobs, [], set(), True)[2].done


def test_the_brief_says_when_it_was_read_and_the_inbox_escapes_titles():
    text = db.render_brief(
        {"id": 5, "web_url": "u", "sha": "abcdef12"}, None, [], {}, {}, [], "2026-10-19T06:30+00:00"
    )
    assert "read `2026-10-19T06:30+00:00`" in text
    body = db.render_inbox([("Science MR", "[!9](u) a | b\nc", "do x")], "now")
    assert "| Science MR | [!9](u) a \\| b c | do x |" in body


def test_a_refresh_that_only_changes_the_read_time_writes_nothing():
    a = "x, read `2026-10-19T06:30+00:00`. y"
    assert db.same_brief(a, a.replace("06:30", "07:45"))
    assert not db.same_brief(a, a.replace(" y", " z"))


def test_a_change_that_moves_no_score_needs_no_restatement():
    mr = {"draft": False, "state": "merged", "updated_at": "x", "latest_push_at": "x"}
    texts = [s.text for s in db.go_aheads(mr, [], {}, [], set(), needs_rebaseline=False)]
    assert not any("restatement" in t.lower() or "re-baseline" in t for t in texts)
    assert texts[-1] == "Merge"


def test_a_merged_change_that_moved_scores_still_asks_for_its_restatement():
    mr = {"draft": False, "state": "merged", "updated_at": "x", "latest_push_at": "x"}
    # after the merge main holds the new values, so nothing "needs" a re-baseline any more
    steps = db.go_aheads(mr, [], {}, [], set(), False, scores_moved=True)
    assert steps[-1].text.startswith("After the merge: ask") and not steps[-1].done
    drafted = [note("ai-aqualens-restatement-writer", "### Restatement draft: science 1.2.0")]
    steps = db.go_aheads(mr, drafted, {}, [], set(), False)
    assert steps[-1].text == "Restatement drafted" and steps[-1].done


def test_the_inbox_names_every_kind_of_open_item():
    assert db.issue_kind(["earth-truth", "science"]) == "Evidence"
    assert db.issue_kind(["science"]) == "Science question"
    assert db.issue_kind(["release"]) == "Release"
    assert db.issue_kind(["security"]) == "Security"
    assert db.issue_kind(["main-failing"]) == "Main is failing"
    assert db.issue_kind([]) == "Issue"
    assert db.issue_kind(["go-ahead-inbox"]) is None and db.issue_kind(["dev-check"]) is None
    assert db.mr_step({"draft": True}, None).startswith("**mark it ready**")
    assert db.mr_step({"draft": False}, None) == "review it, then merge or close"
    assert (
        db.mr_step({}, ["Run the manual `science-gate` job"]) == "Run the manual `science-gate` job"
    )
    assert db.mr_step({}, []) == "every go-ahead is given"


def _watch(known=None, healthy=False):
    return {
        "healthy": healthy,
        "fingerprint": "dfbaf40832ba",
        "sites": [
            {
                "site": "winam_gulf",
                "acquired": "2026-10-14T08:04:51Z",
                "invariants": [
                    {
                        "name": "dark_water_nir_p10",
                        "passed": False,
                        "value": 0.04,
                        "threshold": 0.03,
                        "known": known,
                    },
                    {"name": "water_swir_p50", "passed": True, "value": 0.01, "threshold": 0.03},
                ],
            }
        ],
    }


CLOSED_9 = {"iid": 9, "state": "closed", "web_url": "https://g/9", "description": "fp dfbaf40832ba"}


def test_a_watched_failure_only_on_a_closed_issue_waits_for_a_decision():
    [(kind, text, step)] = db.undecided_watch(_watch(), [CLOSED_9])
    assert kind == "Watched lake"
    assert text.startswith(
        "Winam Gulf: `dark_water_nir_p10` 0.040 (limit 0.030), newest scene 2026-10-14"
    )
    assert "[#9](https://g/9), which is closed" in text
    assert "watch_decisions.json" in step


def test_a_watched_failure_on_an_open_issue_is_not_listed_twice():
    assert db.undecided_watch(_watch(), [{**CLOSED_9, "state": "opened"}]) == []


def test_a_recorded_decision_or_a_healthy_watch_lists_nothing():
    assert db.undecided_watch(_watch(known="a real bloom"), [CLOSED_9]) == []
    assert db.undecided_watch(_watch(healthy=True), []) == []
    assert db.undecided_watch(None, []) == []


def test_a_failure_nobody_filed_is_listed_without_an_issue_link():
    [(_, text, _)] = db.undecided_watch(_watch(), [])
    assert "closed" not in text


class _FakeApi:
    """GET only: main pipelines by page (each with its jobs), artifacts by job id (None = expired)."""

    def __init__(self, pipelines, artifacts, fail=False):
        self.pipelines, self.artifacts, self.fail = pipelines, artifacts, fail
        self.calls = []

    def __call__(self, method, path, body=None):
        self.calls.append(path)
        if self.fail:
            raise OSError("502")
        if "/pipelines?" in path:
            rows = [p for p in self.pipelines if "source=" not in path or p["source"] in path]
            if "status=success" in path:
                rows = [p for p in rows if p.get("status", "success") == "success"]
            page = int(path.rsplit("page=", 1)[1])
            return [{"id": p["id"]} for p in rows[(page - 1) * 20 : page * 20]]
        if "/pipelines/" in path:
            pid = int(path.split("/pipelines/")[1].split("/")[0])
            return next(p["jobs"] for p in self.pipelines if p["id"] == pid)
        job_id = int(path.split("/jobs/")[1].split("/")[0])
        if self.artifacts.get(job_id) is None:
            raise OSError("404")
        return self.artifacts[job_id]


def _pipe(pid, source, *jobs):
    return {
        "id": pid,
        "source": source,
        "jobs": [{"id": j, "name": n, "status": "success"} for j, n in jobs],
    }


def test_main_artifact_walks_pipelines_past_a_busy_day_and_expired_artifacts():
    # 30 push pipelines without the job, then two scheduled ones: the newer artifact expired
    pushes = [_pipe(100 + n, "push", (1000 + n, "backend")) for n in range(30)]
    pipelines = [
        *pushes,
        _pipe(50, "schedule", (7, "upstream-watch")),
        _pipe(40, "schedule", (6, "upstream-watch")),
    ]
    api = _FakeApi(pipelines, {7: None, 6: '{"healthy": false}'})
    project = db.Project(api, "1")
    assert project.watch_report() == {"healthy": False}
    assert not any("/pipelines/10" in c for c in api.calls)  # source=schedule skipped the pushes
    calls = len(api.calls)
    project.watch_report()
    assert len(api.calls) - calls == 2  # job ids remembered: only the two artifact reads again


def test_main_artifact_finds_a_job_on_push_pipelines_too():
    pipelines = [_pipe(9, "push", (90, "frontend")), _pipe(8, "push", (80, "earth-truth"))]
    project = db.Project(_FakeApi(pipelines, {80: "noaa_matchups 213"}), "1")
    assert project.main_artifact("reports/noaa/metrics.txt", "earth-truth") == "noaa_matchups 213"


def test_main_artifact_degrades_to_none_when_the_api_fails():
    project = db.Project(_FakeApi([], {}, fail=True), "1")
    assert project.main_artifact("reports/noaa/metrics.txt", "earth-truth") is None
    assert project.watch_report() is None


def test_main_artifact_reads_a_successful_job_in_a_pipeline_that_failed_elsewhere():
    # the morning's scheduled pipeline failed on pip-audit, but its upstream-watch job passed
    today = {**_pipe(60, "schedule", (8, "upstream-watch")), "status": "failed"}
    pipelines = [today, _pipe(50, "schedule", (7, "upstream-watch"))]
    project = db.Project(
        _FakeApi(pipelines, {8: '{"checked_at": "today"}', 7: '{"checked_at": "yesterday"}'}), "1"
    )
    assert project.watch_report() == {"checked_at": "today"}
