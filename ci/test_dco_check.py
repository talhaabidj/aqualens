"""Tests for ci/dco_check.py: a person's commits need a sign-off; automation is left out."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dco_check as dco

ME = "talha@example.com"
SIGN = f"Signed-off-by: Talha Abid <{ME}>"
BOT = "service_account_group_121124982_38fb8aa81592e8af998008a25119c036@noreply.gitlab.com"


def commit(sha, message, email=ME, parents=1):
    return {
        "id": sha * 5,
        "short_id": sha,
        "title": message.splitlines()[0],
        "message": message,
        "author_email": email,
        "parent_ids": ["p"] * parents,
    }


def test_a_signed_commit_passes():
    assert dco.problems([commit("aaaaaaaa", f"Fix it\n\n{SIGN}\n")]) == []


def test_an_unsigned_commit_is_named():
    [line] = dco.problems([commit("bbbbbbbb", "Fix it\n")])
    assert line.startswith("bbbbbbbb Fix it")


def test_a_sign_off_by_someone_else_does_not_count():
    assert dco.problems([commit("cccccccc", "Fix\n\nSigned-off-by: X <x@example.com>\n")])


def test_merge_commits_and_automation_are_left_out():
    commits = [
        commit("dddddddd", "Merge branch 'x'", parents=2),
        commit("eeeeeeee", "Publish catalog-1.6.1", email="ci@gitlab.com"),
        commit("ffffffff", "Apply the approved proposal", email=BOT),
    ]
    assert dco.problems(commits) == []


def test_a_remediation_commit_in_the_same_merge_request_fixes_an_earlier_one():
    old = commit("12345678", "Fix it\n")
    fix = commit(
        "9abcdef0",
        "Add my sign-off to an earlier commit\n\n"
        f"I, Talha Abid <{ME}>, hereby add my Signed-off-by to this commit: 12345678\n\n{SIGN}\n",
    )
    assert dco.problems([old, fix]) == []


def test_a_remediation_must_itself_be_signed_by_the_same_person():
    old = commit("12345678", "Fix it\n")
    fix = commit(
        "9abcdef0",
        f"Remediate\n\nI, Talha Abid <{ME}>, hereby add my Signed-off-by to this commit: 12345678\n",
    )
    assert [p.split()[0] for p in dco.problems([old, fix])] == ["12345678", "9abcdef0"]


def test_a_remediation_cannot_sign_off_for_someone_else():
    alice = "alice@example.com"
    old = commit("12345678", "Fix it\n", email=alice)
    bob = commit(
        "9abcdef0",
        f"Remediate\n\nI, Alice <{alice}>, hereby add my Signed-off-by to this commit: 12345678\n\n"
        f"{SIGN}\n",
    )
    assert [p.split()[0] for p in dco.problems([old, bob])] == ["12345678"]


def test_main_reads_every_page_and_fails_on_a_missing_sign_off(capsys):
    signed = [commit(f"{n:08x}", f"Change {n}\n\n{SIGN}\n") for n in range(100)]
    pages = {1: signed, 2: [commit("bbbbbbbb", "Fix it\n")]}

    def get(path):
        page = int(path.rsplit("page=", 1)[1])
        return pages.get(page, [])

    env = {"CI_PROJECT_ID": "1", "CI_MERGE_REQUEST_IID": "5"}
    assert dco.main(get, env) == 1
    out = capsys.readouterr().out
    assert "bbbbbbbb Fix it" in out and "git commit -s" in out  # found on the second page
