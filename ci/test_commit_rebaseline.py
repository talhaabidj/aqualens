"""Tests for ci/commit_rebaseline.py: only a science owner's run commits, and only the tool's output."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import commit_rebaseline as cr
import dco_check

ENV = {
    "GITLAB_USER_LOGIN": "talhaabidj1",
    "CI_API_V4_URL": "https://g/api/v4",
    "CI_PROJECT_ID": "1",
    "CI_MERGE_REQUEST_SOURCE_BRANCH_NAME": "science/7-edge",
    "CI_COMMIT_SHA": "abc12345",
    "CI_JOB_URL": "https://g/jobs/9",
    "CI_MERGE_REQUEST_DIFF_BASE_SHA": "base1234",
    "GITLAB_USER_NAME": "Talha Abid",
    "GITLAB_USER_EMAIL": "talhaabidj1@gmail.com",
    "REBASELINE_TOKEN": "t",
}


NONE = lambda base: ["backend/app/services/indices.py"]  # noqa: E731


@pytest.fixture
def tool_output(tmp_path, monkeypatch):
    (tmp_path / "backend/truth").mkdir(parents=True)
    (tmp_path / cr.EXPECTATIONS).write_text('{"sites": {"a": 2}}\n')
    monkeypatch.setattr(cr, "ROOT", tmp_path)


def test_a_moved_baseline_is_committed_unchanged_to_the_merge_request_branch(tool_output):
    calls = []

    def call(method, url, token, body=None):
        calls.append((method, url, body))
        if method == "GET":
            return {"commit": {"id": "abc12345"}}
        return {"short_id": "def6789"}

    assert cr.main(ENV, call=call, read_head=lambda p: '{"sites": {"a": 1}}\n', changes=NONE) == 0
    (_, branch_url, _), (method, url, body) = calls
    assert branch_url.endswith("/repository/branches/science%2F7-edge")
    assert (method, url) == ("POST", "https://g/api/v4/projects/1/repository/commits")
    assert body["branch"] == "science/7-edge"
    assert body["actions"] == [
        {"action": "update", "file_path": cr.EXPECTATIONS, "content": '{"sites": {"a": 2}}\n'}
    ]
    assert "started by talhaabidj1" in body["commit_message"]
    assert (body["author_name"], body["author_email"]) == ("Talha Abid", "talhaabidj1@gmail.com")
    # The dco job accepts it as the starter's own signed-off commit (MR 170 failed without it).
    signed = "Signed-off-by: Talha Abid <talhaabidj1@gmail.com>"
    assert body["commit_message"].rstrip().endswith(signed)
    commit = {
        "id": "def6789aa",
        "short_id": "def6789",
        "title": "re-baseline",
        "parent_ids": ["abc"],
        "author_email": body["author_email"],
        "message": body["commit_message"],
    }
    assert dco_check.problems([commit]) == []


def test_no_commit_without_the_starters_email_to_sign_off_with(tool_output):
    calls = []
    env = {**ENV, "GITLAB_USER_EMAIL": ""}
    call = lambda *a, **k: calls.append(a)  # noqa: E731
    assert cr.main(env, call=call, read_head=lambda p: "", changes=NONE) == 1
    assert calls == []


def test_nothing_is_committed_when_the_values_did_not_move(tool_output):
    def call(*args, **kwargs):
        raise AssertionError("no API call expected")

    assert cr.main(ENV, call=call, read_head=lambda p: '{"sites": {"a": 2}}\n', changes=NONE) == 0


def test_a_run_started_by_someone_other_than_a_science_owner_commits_nothing(tool_output):
    def call(*args, **kwargs):
        raise AssertionError("no API call expected")

    assert (
        cr.main(
            {**ENV, "GITLAB_USER_LOGIN": "mallory"}, call=call, read_head=lambda p: "", changes=NONE
        )
        == 1
    )


def test_a_branch_that_moved_since_the_pipeline_is_refused(tool_output):
    def call(method, url, token, body=None):
        assert method == "GET", "must not commit onto a newer branch head"
        return {"commit": {"id": "ffff0000"}}

    assert cr.main(ENV, call=call, read_head=lambda p: "{}\n", changes=NONE) == 1


def test_a_merge_request_that_changes_ci_cannot_run_the_rebaseline(tool_output):
    def call(*args, **kwargs):
        raise AssertionError("no API call expected")

    def touched(base):
        assert base == "base1234"
        return ["backend/app/services/indices.py", "ci/commit_rebaseline.py"]

    assert cr.main(ENV, call=call, read_head=lambda p: "{}\n", changes=touched) == 1
    owners = lambda base: [".gitlab/CODEOWNERS"]  # noqa: E731 (an MR that adds a science owner)
    assert cr.main(ENV, call=call, read_head=lambda p: "{}\n", changes=owners) == 1
    assert cr.main({**ENV, "CI_MERGE_REQUEST_DIFF_BASE_SHA": ""}, call=call) == 1
