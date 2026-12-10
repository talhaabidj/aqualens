"""Tests for ci/approval_ledger.py against a recorded GitLab (no network)."""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import approval_ledger as al

P = "projects/1"
WEB = "https://g/p"
OWNER = {"id": 1, "username": "owner"}
FIX = {"id": 2, "username": "ai-aqualens-science-fix"}
DUO = {"id": 3, "username": "GitLabDuo"}
REVIEW = {"id": 4, "username": "duo-code-review"}
TRIAGE = {"id": 6, "username": "ai-aqualens-science-triage"}
MALLORY = {"id": 5, "username": "mallory"}
SERVICE = "service_account_group_9_abc@noreply.gitlab.com"
RELEASE_SHA = "r" * 40
HEAD_SHA = "h" * 40


def note(nid: int, at: str, author: dict[str, Any], body: str, system: bool = False):
    return {"id": nid, "created_at": at, "author": author, "body": body, "system": system}


def world() -> dict[str, Any]:
    """One release: issue #2 -> go-ahead -> Science Fix commit on !5 -> review, sign-off, gate,
    merge -> release job. Plus !4, a plain merge by a person, and an earlier v0.9.0 tag."""
    mr5 = {
        "iid": 5,
        "title": "Fix the offset",
        "created_at": "2026-10-10T10:10:00Z",
        "author": OWNER,
        "merged_by": OWNER,
        "merged_at": "2026-10-10T12:00:01Z",
        "merge_commit_sha": RELEASE_SHA,
        "sha": HEAD_SHA,
        "web_url": f"{WEB}/-/merge_requests/5",
    }
    mr4 = {
        "iid": 4,
        "title": "Docs",
        "created_at": "2026-10-09T09:00:00Z",
        "author": OWNER,
        "merged_by": OWNER,
        "merged_at": "2026-10-09T10:00:00Z",
        "merge_commit_sha": "4" * 40,
        "sha": "e" * 40,
        "web_url": f"{WEB}/-/merge_requests/4",
    }
    mr3 = {**mr4, "iid": 3, "merged_at": "2026-10-01T10:00:00Z", "merge_commit_sha": "3" * 40}
    later = {**mr4, "iid": 6, "merged_at": "2026-10-10T13:00:00Z", "merge_commit_sha": "6" * 40}
    return {
        f"{P}/repository/commits/{RELEASE_SHA}": {
            "id": RELEASE_SHA,
            "committed_date": "2026-10-10T12:00:00Z",
        },
        f"{P}/repository/tags": [
            {
                "name": "v0.9.0",
                "commit": {"id": "3" * 40, "committed_date": "2026-10-01T10:00:00Z"},
            },
            {
                "name": "catalog-1.0.0",
                "commit": {"id": "c", "committed_date": "2026-10-05T00:00:00Z"},
            },
        ],
        f"{P}/merge_requests": [later, mr5, mr4, mr3],
        f"{P}/merge_requests/5": mr5,
        f"{P}/merge_requests/4": mr4,
        f"{P}/merge_requests/5/commits": [
            {
                "id": "a" * 40,
                "created_at": "2026-10-10T10:05:00Z",
                "author_name": "AquaLens · Science Fix",
                "author_email": SERVICE,
            },
            {
                "id": "b" * 40,
                "created_at": "2026-10-10T11:00:00Z",
                "author_name": "Owner",
                "author_email": "owner@example.com",
            },
        ],
        f"{P}/merge_requests/4/commits": [
            {
                "id": "d" * 40,
                "created_at": "2026-10-09T09:00:00Z",
                "author_name": "Owner",
                "author_email": "owner@example.com",
            },
        ],
        f"{P}/merge_requests/5/notes": [
            note(50, "2026-10-10T10:10:01Z", FIX, "mentioned in issue #2", system=True),
            note(51, "2026-10-10T11:10:00Z", OWNER, "requested review from @duo-code-review", True),
            note(
                52, "2026-10-10T11:10:01Z", REVIEW, "✅ Duo Code Review has started. You can view"
            ),
            note(53, "2026-10-10T11:12:00Z", DUO, "I finished my review and found nothing."),
            note(54, "2026-10-10T11:12:01Z", DUO, "approved this merge request", system=True),
        ],
        f"{P}/merge_requests/4/notes": [],
        f"{P}/merge_requests/5/resource_label_events": [
            {
                "id": 70,
                "created_at": "2026-10-10T11:30:00Z",
                "user": OWNER,
                "action": "add",
                "label": {"name": "science-signoff"},
            },
            {
                "id": 71,
                "created_at": "2026-10-10T11:31:00Z",
                "user": OWNER,
                "action": "add",
                "label": {"name": "documentation"},
            },
        ],
        f"{P}/merge_requests/4/resource_label_events": [],
        f"{P}/merge_requests/5/pipelines": [{"id": 900, "sha": HEAD_SHA}, {"id": 899, "sha": "x"}],
        f"{P}/merge_requests/4/pipelines": [],
        f"{P}/pipelines/900/jobs": [
            {"id": 9001, "name": "science-gate", "status": "success"},
            {"id": 9002, "name": "earth-truth-rebaseline", "status": "manual"},
            {"id": 9003, "name": "backend", "status": "success"},
        ],
        f"{P}/jobs/9001": {
            "id": 9001,
            "name": "science-gate",
            "status": "success",
            "ref": "refs/merge-requests/5/head",
            "user": OWNER,
            "created_at": "2026-10-10T11:00:00Z",
            "started_at": "2026-10-10T11:31:00Z",
            "finished_at": "2026-10-10T11:32:00Z",
            "commit": {"id": HEAD_SHA},
            "web_url": f"{WEB}/-/jobs/9001",
        },
        f"{P}/merge_requests/5/closes_issues": [{"iid": 2, "project_id": 1}],
        f"{P}/merge_requests/5/related_issues": [{"iid": 77, "project_id": 999}],
        f"{P}/merge_requests/4/closes_issues": [],
        f"{P}/merge_requests/4/related_issues": [],
        f"{P}/issues/2": {
            "iid": 2,
            "title": "Earth Truth failing",
            "created_at": "2026-10-10T09:00:00Z",
            "author": OWNER,
        },
        f"{P}/issues/2/notes": [
            note(
                20, "2026-10-10T10:00:00Z", OWNER, "@ai-aqualens-science-fix go-ahead on proposal"
            ),
            note(21, "2026-10-10T10:00:01Z", FIX, "✅ AquaLens · Science Fix has started. You can"),
            note(22, "2026-10-10T10:06:00Z", FIX, "Draft merge request opened: !5"),
            note(23, "2026-10-10T10:06:01Z", FIX, "mentioned in merge request !5", system=True),
        ],
        f"{P}/pipelines": [{"id": 950}],
        f"{P}/pipelines/950/jobs": [
            {"id": 9501, "name": "release", "status": "success"},
            {"id": 9502, "name": "deploy-production", "status": "manual"},
        ],
        f"{P}/jobs/9501": {
            "id": 9501,
            "name": "release",
            "status": "success",
            "ref": "main",
            "user": OWNER,
            "created_at": "2026-10-10T12:01:00Z",
            "started_at": "2026-10-10T12:30:00Z",
            "finished_at": "2026-10-10T12:31:00Z",
            "commit": {"id": RELEASE_SHA},
            "web_url": f"{WEB}/-/jobs/9501",
        },
        f"{P}/releases": [{"tag_name": "v1.0.0"}],
        f"{P}/releases/v1.0.0": {
            "name": "AquaLens v1.0.0",
            "released_at": "2026-10-10T12:31:00Z",
            "author": OWNER,
            "commit": {"id": RELEASE_SHA},
        },
        "users/1": {"bot": False},
        "users/2": {"bot": True},
        "users/3": {"bot": True},
        "users/4": {"bot": True},
        "users/5": {"bot": False},
        "users/6": {"bot": True},
    }


def getter(data: dict[str, Any]) -> al.Get:
    def get(path: str) -> Any:
        base, _, query = path.partition("?")
        params = dict(p.split("=", 1) for p in query.split("&") if "=" in p)
        if params.get("page", "1") != "1":
            return []
        if base in data:
            return copy.deepcopy(data[base])
        note_path = base.rsplit("/", 1)
        if note_path[0] in data and isinstance(data[note_path[0]], list):
            for item in data[note_path[0]]:
                if str(item.get("id")) == note_path[1]:
                    return copy.deepcopy(item)
        raise al.Gone(base)

    return get


def build(data: dict[str, Any] | None = None) -> dict[str, Any]:
    return al.build(
        getter(data or world()),
        "1",
        WEB,
        "main",
        "1.0.0",
        RELEASE_SHA,
        {"owner"},
        "2026-10-10T13:30:00Z",
    )


def rules(doc: dict[str, Any]) -> dict[str, str]:
    return {r["id"]: r["status"] for r in doc["rules"]}


def test_a_release_with_every_go_ahead_by_a_person_passes_all_rules():
    doc = build()
    assert doc["ok"], doc["rules"]
    assert set(rules(doc).values()) == {"pass"}
    assert doc["counts"]["merge_requests"] == 2  # !4 and !5; !3 is the previous release, !6 later
    assert doc["counts"]["agent_commits"] == 1
    assert doc["links"] == {"!5": ["#2"]}  # the issue in another project is not part of it
    kinds = [e["kind"] for e in doc["entries"]]
    assert kinds.count("agent-started") == 2 and "approval" in kinds and "published" in kinds
    assert not any(e["api"].endswith("/notes/50") for e in doc["entries"])  # "mentioned in"
    pairs = [(p["summary"][:30], s["agent"]) for p, s in al.go_aheads(doc["entries"])]
    assert pairs == [
        ("@ai-aqualens-science-fix go-ah", "Science Fix"),
        ("requested review from @duo-cod", "Duo Code Review"),
    ]
    gate = next(e for e in doc["entries"] if e["kind"] == "job" and e["job"] == "science-gate")
    assert gate["subject"] == "!5"
    label = [e for e in doc["entries"] if e["kind"] == "label"]
    assert [e["summary"] for e in label] == ["added the science-signoff label"]


def test_entries_are_in_time_order_and_chained():
    doc = build()
    times = [al._ts(e["at"]) for e in doc["entries"]]
    assert times == sorted(times)
    again = copy.deepcopy(doc["entries"])
    head = al.chain("1.0.0", again)
    assert head == doc["head"] == doc["entries"][-1]["chain"]


def test_an_agent_commit_before_the_go_ahead_fails():
    data = world()
    data[f"{P}/merge_requests/5/commits"][0]["created_at"] = "2026-10-10T09:59:00Z"
    doc = build(data)
    assert rules(doc)["agent-commits-after-go-ahead"] == "fail" and not doc["ok"]


def test_assigning_the_issue_to_the_flow_is_a_go_ahead():
    data = world()
    data[f"{P}/issues/2/notes"][0] = note(
        20, "2026-10-10T10:00:00Z", OWNER, "assigned to @ai-aqualens-science-fix", system=True
    )
    doc = build(data)
    assert rules(doc)["agent-commits-after-go-ahead"] == "pass" and doc["ok"]
    [first, _] = al.go_aheads(doc["entries"])
    assert (first[0]["kind"], first[1]["agent"]) == ("assignment", "Science Fix")


def test_a_status_change_by_a_person_is_a_recorded_go_ahead():
    data = world()
    data[f"{P}/issues/2/notes"][:0] = [
        note(18, "2026-10-10T09:30:00Z", OWNER, "set status to **In progress**", system=True),
        note(19, "2026-10-10T09:30:01Z", TRIAGE, "✅ AquaLens · Science Triage has started. You"),
    ]
    doc = build(data)
    pairs = [(p["kind"], s["agent"]) for p, s in al.go_aheads(doc["entries"])]
    assert ("status", "Science Triage") in pairs and doc["ok"]


def test_a_go_ahead_by_someone_who_is_not_a_science_owner_does_not_count():
    data = world()
    data[f"{P}/issues/2/notes"][0]["author"] = MALLORY
    assert rules(build(data))["agent-commits-after-go-ahead"] == "fail"


def test_a_merge_by_an_agent_fails():
    data = world()
    data[f"{P}/merge_requests/4"]["merged_by"] = FIX
    assert rules(build(data))["merged-by-person"] == "fail"


def test_a_science_gate_that_did_not_pass_before_the_merge_fails():
    data = world()
    data[f"{P}/jobs/9001"]["finished_at"] = "2026-10-10T12:30:00Z"
    assert rules(build(data))["science-gate-passed"] == "fail"
    data = world()
    data[f"{P}/jobs/9001"]["status"] = "failed"
    data[f"{P}/pipelines/900/jobs"][0]["status"] = "failed"
    assert rules(build(data))["science-gate-passed"] == "fail"


def test_before_the_release_job_runs_the_release_rule_is_pending_and_the_ledger_ok():
    data = world()
    data[f"{P}/pipelines/950/jobs"][0]["status"] = "manual"
    data[f"{P}/releases"] = []
    doc = build(data)
    assert rules(doc)["released-by-person"] == "pending" and doc["ok"]


def test_a_ledger_that_matches_gitlab_verifies():
    doc = build()
    problems, notes = al.verify(getter(world()), doc, "1", WEB, "main")
    assert problems == [] and notes == []


def test_a_ledger_is_verified_by_the_go_ahead_kinds_it_was_built_with():
    # A ledger built before status changes were recorded (no ``system_decisions``) still verifies
    # when GitLab holds a status change; a ledger that records them must include it.
    data = world()
    old = build()
    del old["system_decisions"]
    data[f"{P}/issues/2/notes"].insert(
        0, note(19, "2026-10-10T09:30:00Z", OWNER, "set status to **In progress**", system=True)
    )
    problems, _ = al.verify(getter(data), old, "1", WEB, "main")
    assert problems == []
    new = build()
    problems, _ = al.verify(getter(data), new, "1", WEB, "main")
    assert any("issues/2/notes/19: in GitLab but missing" in p for p in problems)


def test_verify_finds_an_edited_note_a_left_out_entry_and_a_rewritten_result():
    doc = build()
    data = world()
    data[f"{P}/issues/2/notes"][0]["body"] = "@ai-aqualens-science-fix go-ahead on something else"
    problems, _ = al.verify(getter(data), doc, "1", WEB, "main")
    assert any("issues/2/notes/20: body_sha256, summary differ" in p for p in problems)

    shorter = copy.deepcopy(doc)
    shorter["entries"] = [e for e in shorter["entries"] if e["kind"] != "label"]
    problems, _ = al.verify(getter(world()), shorter, "1", WEB, "main")
    assert any("resource_label_events/70: in GitLab but missing" in p for p in problems)
    assert any(p.startswith("head does not follow") for p in problems)

    flipped = copy.deepcopy(doc)
    flipped["rules"][0]["status"] = "fail"
    problems, _ = al.verify(getter(world()), flipped, "1", WEB, "main")
    assert "rules does not follow from the entries" in problems


def test_later_activity_and_later_links_do_not_break_an_old_ledger():
    doc = build()
    data = world()
    data[f"{P}/issues/2/notes"].append(note(24, "2026-10-12T00:00:00Z", OWNER, "Thanks, closing."))
    data[f"{P}/merge_requests/5/related_issues"].append({"iid": 9, "project_id": 1})
    problems, notes = al.verify(getter(data), doc, "1", WEB, "main")
    assert problems == []
    assert notes == ["!5 is now also linked to #9 (not part of this release)"]


def test_a_link_that_disappears_is_a_problem():
    doc = build()
    data = world()
    data[f"{P}/merge_requests/5/closes_issues"] = []
    problems, _ = al.verify(getter(data), doc, "1", WEB, "main")
    assert "!5 is no longer linked to #2" in problems


def test_main_writes_the_ledger_and_fails_on_a_broken_rule(tmp_path, monkeypatch):
    monkeypatch.setattr(al, "CODEOWNERS", tmp_path / "CODEOWNERS")
    monkeypatch.setenv("CI_PROJECT_ID", "1")
    monkeypatch.setenv("CI_PROJECT_URL", WEB)
    (tmp_path / "CODEOWNERS").write_text("[Science] @owner\n/backend/\n")
    out = tmp_path / "ledger.json"
    args = ["build", "--version", "1.0.0", "--commit", RELEASE_SHA, "--out", str(out)]
    assert al.main(args, get=getter(world())) == 0
    assert al.main(["verify", str(out)], get=getter(world())) == 0
    data = world()
    data[f"{P}/merge_requests/4"]["merged_by"] = FIX
    assert al.main(args, get=getter(data)) == 1
    assert json.loads(out.read_text())["ok"] is False


def test_an_unreadable_gitlab_exits_3(tmp_path):
    def down(path: str) -> Any:
        raise al.LedgerError("timed out")

    args = ["build", "--version", "1.0.0", "--commit", RELEASE_SHA, "--out", str(tmp_path / "x")]
    assert al.main(args, get=down) == 3


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        (
            "Advisory: no action taken. ### Science triage **Summary** Every scene",
            "Science triage Summary Every scene",
        ),
        ('✅ started <a href="x">here</a> [link](http://x)', "✅ started here link"),
    ],
)
def test_excerpt_is_plain_text(body, expected):
    assert al.excerpt(body) == expected


def test_a_person_typing_has_started_does_not_count_as_an_agent_run():
    data = world()
    # Only the forged note is left; the agent's own "has started" note is gone.
    data[f"{P}/issues/2/notes"][1] = note(
        21, "2026-10-10T10:00:01Z", OWNER, "✅ AquaLens · Science Fix has started. You can"
    )
    doc = build(data)
    forged = next(e for e in doc["entries"] if e["api"].endswith("/notes/21"))
    assert forged["kind"] == "person-note"
    assert rules(doc)["agent-commits-after-go-ahead"] == "fail"


def test_an_entry_deleted_from_gitlab_fails_verification():
    doc = build()
    data = world()
    del data[f"{P}/issues/2/notes"][3]  # a system note, not recorded: no effect
    data[f"{P}/issues/2/notes"].pop(2)  # the agent's "Draft merge request opened" note
    problems, _ = al.verify(getter(data), doc, "1", WEB, "main")
    assert any("issues/2/notes/22: no longer in GitLab" in p for p in problems)


class _Response:
    def __init__(self, body: Any):
        self.body = json.dumps(body).encode()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self, *args):
        return self.body


def _http(code: int):
    import urllib.error

    return urllib.error.HTTPError("https://g/api/v4/x", code, "error", {}, None)


def test_the_token_transport_retries_transient_errors_and_maps_the_rest(monkeypatch):
    import urllib.request

    answers: list[Any] = [TimeoutError("slow"), _http(503), _http(429), _Response({"ok": 1})]

    def urlopen(request, timeout):
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    waits: list[float] = []
    get = al.token_get("https://g/api/v4", "t", sleep=waits.append)
    assert get("projects/1") == {"ok": 1} and waits == [2, 4, 8]

    for code, error in ((404, al.Gone), (401, al.Refused), (403, al.Refused)):
        answers[:] = [_http(code)]
        with pytest.raises(error):
            get("projects/1")
    answers[:] = [_http(401)]
    with pytest.raises(al.LedgerError):  # no token (a fork): cannot read, not a finding
        al.token_get("https://g/api/v4", "", sleep=waits.append)("projects/1")
    answers[:] = [TimeoutError("slow")] * al.ATTEMPTS
    with pytest.raises(al.LedgerError):
        get("projects/1")


def test_a_refused_token_fails_instead_of_turning_the_check_off(tmp_path):
    def refused(path: str) -> Any:
        raise al.Refused("GitLab refused LEDGER_TOKEN (401)")

    ledger = tmp_path / "ledger.json"
    ledger.write_text(json.dumps(build()))
    assert al.main(["verify", str(ledger)], get=refused) == 1


def test_the_glab_transport_reads_the_status_not_digits_in_the_path():
    from types import SimpleNamespace

    def run(stderr: str):
        return lambda *a, **k: SimpleNamespace(returncode=1, stdout="", stderr=stderr)

    note = "projects/1/issues/2/notes/4034040312"  # a real-looking id with 403 and 404 in it
    waits: list[float] = []
    with pytest.raises(al.LedgerError):
        al.glab_get(run(f"glab: 502 Bad Gateway {note} (HTTP 502)"), waits.append)(note)
    assert waits == [2, 4, 8]  # a 5xx is tried again, then reported
    with pytest.raises(al.Gone):
        al.glab_get(run("glab: 404 Not found (HTTP 404)"))(note)
    with pytest.raises(al.Refused):
        al.glab_get(run("glab: 401 Unauthorized (HTTP 401)"))(note)
    with pytest.raises(al.Gone):  # a long error body before the status
        al.glab_get(run("glab: 404 " + "x" * 500 + " (HTTP 404)"))(note)
    answers = [
        SimpleNamespace(returncode=1, stdout="", stderr="dial tcp 172.65.251.78:443: i/o timeout"),
        SimpleNamespace(returncode=0, stdout='{"ok": 1}', stderr=""),
    ]
    assert al.glab_get(lambda *a, **k: answers.pop(0), lambda s: None)(note) == {"ok": 1}


def test_an_unreleased_ledger_is_named_so_and_its_release_rule_waits():
    assert al.tag_of("unreleased") == "unreleased" and al.tag_of("1.2.0") == "v1.2.0"
    data = world()
    data[f"{P}/releases"] = []
    del data[f"{P}/releases/v1.0.0"]
    data[f"{P}/pipelines/950/jobs"] = []
    doc = al.build(
        getter(data), "1", WEB, "main", "unreleased", RELEASE_SHA, {"owner"}, "2026-10-10T13:30:00Z"
    )
    assert doc["tag"] == "unreleased" and doc["ok"]
    assert rules(doc)["released-by-person"] == "pending"
