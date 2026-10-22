"""Tests for ci/main_health.py: a failing main is filed once, closed when it passes, and blocks merges."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import main_health as mh

ENV = {
    "CI_PROJECT_ID": "1",
    "CI_PIPELINE_ID": "50",
    "CI_PIPELINE_URL": "https://g/pipelines/50",
    "CI_COMMIT_SHORT_SHA": "abc123",
}


def job(name, status, allow_failure=False, stage="secure"):
    return {
        "id": hash(name) % 1000,
        "name": name,
        "status": status,
        "allow_failure": allow_failure,
        "stage": stage,
        "web_url": f"https://g/jobs/{name}",
    }


def issue_with(names, iid=7):
    return {
        "iid": iid,
        "web_url": f"https://g/issues/{iid}",
        "description": f"text\n<!-- failing-jobs: {json.dumps(names)} -->\n",
    }


class Fake:
    def __init__(self, jobs, open_issues):
        self.jobs, self.open = jobs, open_issues
        self.calls = []

    def __call__(self, method, path, body=None):
        self.calls.append((method, path, body))
        if method == "GET" and "/jobs" in path:
            return self.jobs
        if method == "GET":
            return self.open
        return {"iid": 9}

    def writes(self):
        return [c for c in self.calls if c[0] != "GET"]


def test_a_first_failure_opens_one_issue_naming_the_failed_jobs():
    fake = Fake([job("pip-audit", "failed"), job("backend", "success")], [])
    assert mh.main(["failing"], call=fake, env=ENV) == 0
    [(method, path, body)] = fake.writes()
    assert (method, path) == ("POST", "/projects/1/issues")
    assert body["labels"] == "main-failing"
    assert "`pip-audit`" in body["description"]
    assert "Do not merge anything until main passes again" in body["description"]
    assert mh.listed_jobs(body) == ["pip-audit"]


def test_allowed_failures_and_its_own_jobs_are_not_counted():
    fake = Fake(
        [job("green-report", "failed", allow_failure=True), job("main-failing", "failed")], []
    )
    mh.main(["failing"], call=fake, env=ENV)
    assert fake.writes() == []


def test_a_later_failure_adds_a_note_and_the_new_job_to_the_list():
    fake = Fake([job("pip-audit", "failed"), job("e2e", "failed")], [issue_with(["pip-audit"])])
    mh.main(["failing"], call=fake, env=ENV)
    put = next(c for c in fake.writes() if c[0] == "PUT")
    assert mh.listed_jobs(put[2]) == ["e2e", "pip-audit"]
    note = next(c for c in fake.writes() if c[0] == "POST")
    assert note[2]["body"].startswith("Now also failing: `e2e`")


def test_the_same_failure_again_is_one_note_and_no_rewrite():
    fake = Fake([job("pip-audit", "failed")], [issue_with(["pip-audit"])])
    mh.main(["failing"], call=fake, env=ENV)
    assert [c[0] for c in fake.writes()] == ["POST"]
    assert fake.writes()[0][2]["body"].startswith("Still failing.")


def test_green_closes_the_issue_only_when_every_listed_job_passed_again():
    fake = Fake([job("pip-audit", "success")], [issue_with(["pip-audit"])])
    mh.main(["green"], call=fake, env=ENV)
    assert ("PUT", "/projects/1/issues/7", {"state_event": "close"}) in fake.calls


def test_green_keeps_the_issue_when_this_pipeline_did_not_run_the_failed_job():
    # main pipelines run only what changed: a green run without pip-audit proves nothing about it
    fake = Fake([job("frontend", "success")], [issue_with(["pip-audit"])])
    assert "stays open" in mh.green(fake, ENV)
    assert fake.writes() == []


def test_green_crosses_off_what_passed_and_keeps_the_failed_run_links_of_the_rest():
    failed = [job("pip-audit", "failed"), job("e2e", "failed")]
    original = mh.describe(
        ["e2e", "pip-audit"], failed, {**ENV, "CI_PIPELINE_URL": "https://g/p/40"}
    )
    issue = {"iid": 7, "web_url": "https://g/issues/7", "description": original}
    fake = Fake([job("pip-audit", "success")], [issue])
    mh.green(fake, ENV)
    put = next(c for c in fake.writes() if c[0] == "PUT")
    assert mh.listed_jobs(put[2]) == ["e2e"]
    assert "https://g/p/40" in put[2]["description"]  # still the failing pipeline
    assert "[job " in put[2]["description"].split("| `e2e` |")[1].splitlines()[0]
    assert "| `pip-audit` |" not in put[2]["description"]


def test_check_passes_while_main_passes():
    assert mh.main(["check"], call=Fake([job("backend", "success")], []), env=ENV) == 0


def test_check_blocks_a_merge_request_that_does_not_fix_main(capsys):
    fake = Fake([job("frontend", "success")], [issue_with(["pip-audit"])])
    assert mh.main(["check"], call=fake, env=ENV) == 1
    out = capsys.readouterr().out
    assert (
        "does not fix pip-audit: do not merge it" in out and "retry this `main-health` job" in out
    )


def test_check_lets_the_fix_through():
    fake = Fake([job("pip-audit", "success")], [issue_with(["pip-audit"])])
    assert mh.main(["check"], call=fake, env=ENV) == 0


def test_check_does_not_block_merges_when_the_api_is_down():
    def broken(method, path, body=None):
        raise OSError("timeout")

    assert mh.main(["check"], call=broken, env=ENV) == 0


def test_an_unknown_mode_prints_the_usage():
    assert mh.main(["oops"], call=Fake([], []), env=ENV) == 2
