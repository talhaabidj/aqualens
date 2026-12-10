"""Tests for ci/goahead_guard.py: every agent commit on a merge request needs its go-ahead."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import goahead_guard as gg

PROJECT = "87574631"
WEB = "https://gitlab.example/aqualens"
OWNER = {"id": 1, "username": "talhaabidj1"}
MAZEN = {"id": 2, "username": "second-person"}
FIX = {"id": 90, "username": "ai-aqualens-science-fix-gitlab-ai-hackathon"}
PROPOSAL = {
    "id": 91,
    "username": "ai-aqualens-science-fix-proposal-gitlab-ai-hackathon",
}
FIX_EMAIL = "service_account_group_40568541_bot_science_fix@noreply.gitlab.com"


class Fake:
    """A GitLab that answers from a dict of paths; list endpoints ignore paging parameters."""

    def __init__(self, data: dict[str, Any]) -> None:
        self.data = data

    def __call__(self, path: str) -> Any:
        key = path.split("?", 1)[0]
        if key not in self.data:
            raise gg.LedgerError(f"GitLab answered 404 for {path}")
        return self.data[key]


def _note(
    nid: int, author: dict[str, Any], body: str, at: str, system: bool = False
) -> dict[str, Any]:
    return {
        "id": nid,
        "author": author,
        "body": body,
        "created_at": at,
        "system": system,
    }


def _world(
    *,
    commit_at: str = "2026-10-23T17:55:00Z",
    go_ahead_at: str | None = "2026-10-23T17:50:00Z",
    started_at: str = "2026-10-23T17:50:30Z",
    go_ahead_by: dict[str, Any] = OWNER,
    go_ahead_kind: str = "mention",
    requester: dict[str, Any] = OWNER,
    author_email: str = FIX_EMAIL,
    linked: bool = True,
) -> Fake:
    p = f"projects/{PROJECT}"
    m = f"{p}/merge_requests/170"
    issue_notes = [
        _note(
            1,
            PROPOSAL,
            "Advisory: no action taken. Nothing is committed until the person who gave the go-ahead above …",
            "2026-10-23T16:53:00Z",
        ),
    ]
    if go_ahead_at:
        if go_ahead_kind == "mention":
            issue_notes.append(
                _note(
                    2,
                    go_ahead_by,
                    "@ai-aqualens-science-fix-gitlab-ai-hackathon go-ahead on the proposal",
                    go_ahead_at,
                )
            )
        else:
            issue_notes.append(
                _note(
                    2,
                    go_ahead_by,
                    "assigned to @ai-aqualens-science-fix-gitlab-ai-hackathon",
                    go_ahead_at,
                    system=True,
                )
            )
        issue_notes.append(
            _note(
                3,
                FIX,
                "✅ AquaLens · Science Fix has started. You can view progress",
                started_at,
            )
        )
    data: dict[str, Any] = {
        m: {
            "iid": 170,
            "web_url": f"{WEB}/-/merge_requests/170",
            "created_at": commit_at,
            "author": OWNER,
            "title": "Lower confidence",
            "sha": "abc",
            "merged_at": None,
            "merged_by": None,
        },
        f"{m}/commits": [
            {
                "id": "deadbeef0001",
                "author_name": "AquaLens · Science Fix",
                "author_email": author_email,
                "created_at": commit_at,
            },
            {
                "id": "cafe00000002",
                "author_name": "Talha Abid",
                "author_email": "talhaabidj1@gmail.com",
                "created_at": "2026-10-23T18:08:00Z",
            },
        ],
        f"{m}/notes": [],
        f"{m}/closes_issues": (
            [{"iid": 12, "project_id": int(PROJECT)}] if linked else []
        ),
        f"{m}/related_issues": [],
        f"{p}/issues/12": {
            "iid": 12,
            "created_at": "2026-10-23T15:00:00Z",
            "author": requester,
            "title": "A science question",
        },
        f"{p}/issues/12/notes": issue_notes,
        "users/1": {"id": 1, "bot": False},
        "users/2": {"id": 2, "bot": False},
        "users/90": {"id": 90, "bot": True},
        "users/91": {"id": 91, "bot": True},
    }
    for n in issue_notes:
        data[f"{p}/issues/12/notes/{n['id']}"] = n
    return Fake(data)


def _run(fake: Fake) -> dict[str, Any]:
    entries, links = gg.entries_for(fake, PROJECT, WEB, 170)
    return gg.check(entries, "!170", links)


def test_an_agent_commit_after_a_persons_go_ahead_passes_and_names_both_people():
    result = _run(_world())
    assert result["ok"] and result["checked"] == 1 and result["failures"] == 0
    [row] = result["commits"]
    assert row["agent"] == "Science Fix"
    assert row["go_ahead"]["by"] == "talhaabidj1" and row["go_ahead"]["on"] == "#12"
    assert row["go_ahead"]["kind"] == "person-note"
    assert (
        row["go_ahead"]["requester"] == "talhaabidj1"
        and row["go_ahead"]["same_person"] is True
    )


def test_a_second_person_giving_the_go_ahead_is_recorded_as_separate():
    result = _run(_world(go_ahead_by=MAZEN))
    [row] = result["commits"]
    assert (
        row["go_ahead"]["by"] == "second-person"
        and row["go_ahead"]["same_person"] is False
    )


def test_an_assignment_counts_as_a_go_ahead():
    result = _run(_world(go_ahead_kind="assignment"))
    assert result["ok"] and result["commits"][0]["go_ahead"]["kind"] == "assignment"


def test_an_agent_commit_with_no_go_ahead_fails():
    result = _run(_world(go_ahead_at=None))
    assert not result["ok"] and result["failures"] == 1
    assert result["commits"][0]["go_ahead"] is None


def test_a_go_ahead_given_after_the_commit_does_not_count():
    result = _run(
        _world(go_ahead_at="2026-10-23T18:30:00Z", started_at="2026-10-23T18:31:00Z")
    )
    assert not result["ok"]


def test_a_go_ahead_on_an_unlinked_issue_does_not_count():
    result = _run(_world(linked=False))
    assert not result["ok"] and result["links"] == []


def test_commits_by_people_are_not_checked():
    result = _run(_world(author_email="someone@example.com"))
    assert result["checked"] == 0 and result["ok"]
    assert "nothing to check" in gg.summary(result)


def test_summary_and_main_name_the_go_ahead_and_fail_without_one(tmp_path, capsys):
    fake = _world()
    assert (
        gg.main(
            [
                "--project",
                PROJECT,
                "--mr",
                "170",
                "--web",
                WEB,
                "--report-dir",
                str(tmp_path),
            ],
            get=fake,
        )
        == 0
    )
    out = capsys.readouterr().out
    assert (
        "person-note by @talhaabidj1 on #12" in out and "| @talhaabidj1 | yes |" in out
    )
    assert (tmp_path / "summary.md").exists() and json.loads(
        (tmp_path / "result.json").read_text()
    )["ok"]
    assert (
        gg.main(
            [
                "--project",
                PROJECT,
                "--mr",
                "170",
                "--web",
                WEB,
                "--report-dir",
                str(tmp_path),
            ],
            get=_world(go_ahead_at=None),
        )
        == 1
    )
    assert "no go-ahead before it" in capsys.readouterr().err


def test_outside_a_merge_request_pipeline_there_is_nothing_to_check(
    capsys, monkeypatch
):
    monkeypatch.delenv("CI_MERGE_REQUEST_IID", raising=False)
    assert gg.main(["--project", PROJECT, "--mr", "0"]) == 0
    assert "nothing to check" in capsys.readouterr().out


def test_gitlab_not_answering_is_exit_3_not_a_verdict(tmp_path):
    def broken(path: str) -> Any:
        raise gg.LedgerError("timeout")

    assert (
        gg.main(
            ["--project", PROJECT, "--mr", "170", "--report-dir", str(tmp_path)],
            get=broken,
        )
        == 3
    )


@pytest.mark.parametrize("kind", ["mention", "assignment"])
def test_the_latest_go_ahead_before_the_commit_is_the_one_named(kind):
    fake = _world(go_ahead_kind=kind)
    p = f"projects/{PROJECT}"
    # An earlier go-ahead by another person, then the owner's; the later one is the one that counts.
    early = _note(
        4,
        MAZEN,
        "@ai-aqualens-science-fix-gitlab-ai-hackathon go-ahead",
        "2026-10-23T17:00:00Z",
    )
    early_started = _note(
        5, FIX, "✅ AquaLens · Science Fix has started.", "2026-10-23T17:01:00Z"
    )
    fake.data[f"{p}/issues/12/notes"] = [
        early,
        early_started,
        *fake.data[f"{p}/issues/12/notes"],
    ]
    fake.data[f"{p}/issues/12/notes/4"] = early
    fake.data[f"{p}/issues/12/notes/5"] = early_started
    result = _run(fake)
    assert result["ok"] and result["commits"][0]["go_ahead"]["by"] == "talhaabidj1"
