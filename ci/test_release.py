"""Tests for the release helpers: ci/release_version.py, ci/release_evidence.py, ci/science_gate.py."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import release_evidence as re_  # noqa: E402
import release_version as rv  # noqa: E402
import science_gate as sg  # noqa: E402


def test_release_version_needs_exactly_one_new_notes_file():
    assert rv.release_from([("M", "README.md"), ("A", "release-notes/v1.2.0.md")], set()) == (
        "1.2.0",
        "release-notes/v1.2.0.md",
    )
    assert rv.release_from([("A", "release-notes/v2.0.0-rc.1.md")], set())[0] == "2.0.0-rc.1"
    with pytest.raises(ValueError):
        rv.release_from([("M", "README.md")], set())
    with pytest.raises(ValueError):
        rv.release_from([("A", "release-notes/v1.0.0.md"), ("A", "release-notes/v1.1.0.md")], set())
    with pytest.raises(ValueError):
        rv.release_from([("A", "release-notes/latest.md")], set())


def test_finishing_notes_of_an_untagged_version_approves_it():
    edit = [("M", "CHANGELOG.md"), ("M", "release-notes/v1.1.0.md")]
    assert rv.release_from(edit, {"v1.0.0"}) == ("1.1.0", "release-notes/v1.1.0.md")
    # new notes beat an edit to older, still untagged notes
    both = [("M", "release-notes/v1.1.0.md"), ("A", "release-notes/v1.2.0.md")]
    assert rv.release_from(both, set())[0] == "1.2.0"
    with pytest.raises(ValueError, match="released notes are frozen: v1.1.0"):
        rv.release_from(edit, {"v1.0.0", "v1.1.0"})
    with pytest.raises(ValueError):
        rv.release_from([("D", "release-notes/v1.1.0.md")], set())


def test_changed_files_and_tags_come_from_git(tmp_path, monkeypatch):
    outputs = {
        "diff": "M\tCHANGELOG.md\nA\trelease-notes/v1.2.0.md\n",
        "ls-remote": "aaa\trefs/tags/v1.0.0\nbbb\trefs/tags/catalog-3\n",
    }
    monkeypatch.setattr(rv, "_git", lambda *args: outputs[args[0]])
    assert rv.changed_files("a", "b") == [("M", "CHANGELOG.md"), ("A", "release-notes/v1.2.0.md")]
    assert rv.released_tags() == {"v1.0.0", "catalog-3"}
    assert rv.main(["--before", "a", "--after", "b"]) == 0


def test_evidence_bundle_quotes_the_pipeline_and_hashes_every_file(tmp_path, monkeypatch):
    monkeypatch.setenv("CI_PIPELINE_URL", "https://gitlab.example/p/1")
    monkeypatch.setenv("CI_COMMIT_SHA", "abcdef1234567890")
    (tmp_path / "reports/earth-truth").mkdir(parents=True)
    summary = {
        "sites": 14,
        "status": "known",
        "new_violations": [],
        "known_violations": ["a", "b"],
        "sites_with_regressions": 0,
    }
    (tmp_path / "reports/earth-truth/report.json").write_text(json.dumps({"summary": summary}))
    (tmp_path / "reports/licences.md").write_text(
        "### Licence gate\n\n404 third-party components checked (115 Python, 289 npm): **pass**.\n"
    )
    (tmp_path / "api-digest.txt").write_text("registry/api@sha256:aaa\n")
    (tmp_path / "gl-container-scanning-report.json").write_text(
        json.dumps(
            {"vulnerabilities": [{"severity": "High"}, {"severity": "Low"}, {"severity": "Low"}]}
        )
    )
    (tmp_path / "gl-sbom-pypi-pip.cdx.json").write_text("{}")
    ledger = {
        "counts": {"merge_requests": 3, "person_entries": 20, "agent_entries": 9},
        "rules": [{"status": "pass"}, {"status": "pass"}, {"status": "pending"}],
        "head": "0123456789abcdef0123",
    }
    (tmp_path / "reports/approval-ledger.json").write_text(json.dumps(ledger))
    lab = {
        "n": 559,
        "spearman_rho": 0.66,
        "risk_level": {
            "alert_level_1_or_above": 255,
            "of_those_flagged_medium_or_high": 222,
            "below_alert_level_1": 304,
            "of_those_flagged_medium_or_high_anyway": 169,
        },
    }
    (tmp_path / "reports/gloria").mkdir(parents=True)
    (tmp_path / "reports/gloria/report.json").write_text(json.dumps({"summary": {"overall": lab}}))
    (tmp_path / "backend/truth").mkdir(parents=True)
    (tmp_path / "backend/truth/sites.lock.json").write_text("{}")
    notes = tmp_path / "release-notes/v1.1.0.md"
    notes.parent.mkdir()
    notes.write_text("# AquaLens v1.1.0\n\nApproved notes.\n")

    out = tmp_path / "evidence"
    manifest = re_.build(tmp_path, "1.1.0", notes, out)
    text = (out / "release-notes.md").read_text()
    assert text.startswith("# AquaLens v1.1.0\n\nApproved notes.")
    assert "14 reference scenes, status **known**, 0 new and 2 known violations" in text
    assert "404 third-party components checked" in text
    assert "1 high, 2 low" in text
    assert "`registry/api@sha256:aaa`" in text and "Web image: `missing`" in text
    assert (
        "Approval ledger: 3 merge requests, 20 entries by people and 9 by agents; "
        "rules: 2 pass, 1 pending; head `0123456789abcdef`" in text
    )
    assert (
        "Lab truth, GLORIA (out of sample): 559 match-ups, rank correlation 0.66; 222 of 255 "
        "alert-level samples flagged, 169 of 304 below it" in text
    )
    assert "Lab truth, NOAA (western Lake Erie): NOAA report missing" in text
    (tmp_path / "reports/noaa").mkdir(parents=True)
    (tmp_path / "reports/noaa/report.json").write_text(json.dumps({"summary": {}}))
    assert "NOAA report unreadable" in re_.verification(tmp_path, "1.1.0")
    assert (
        "Pipeline footprint (SCI, Eco CI): the green-report job of https://gitlab.example/p/1"
        in text
    )
    assert "gloria-lab-truth.json" in manifest and "reference-scenes.lock.json" in manifest
    assert "gl-sbom-pypi-pip.cdx.json" in manifest and "approval-ledger.json" in manifest
    assert json.loads((out / "manifest.json").read_text()) == manifest


def test_science_owners_come_from_codeowners():
    text = "[Science] @alice @bob\n/backend/truth/\n\n[Governance] @carol\n/ci/\n"
    assert sg.science_owners(text) == {"alice", "bob"}
    assert "talhaabidj1" in sg.science_owners(sg.CODEOWNERS.read_text())


@pytest.mark.parametrize(
    ("author", "approvers", "ok"),
    [
        ("ai-aqualens-science-fix-bot", ["alice"], True),  # agent wrote it, owner approved
        ("ai-aqualens-science-fix-bot", [], False),  # nobody approved
        ("ai-aqualens-science-fix-bot", ["mallory"], False),  # approver is not a science owner
        ("alice", [], True),  # the science owner wrote it
        ("mallory", ["mallory"], False),  # self-approval by a non-owner
    ],
)
def test_science_gate_decision(author, approvers, ok):
    assert sg.decide({"alice"}, author, approvers)[0] is ok


def test_science_gate_ignores_gitlabs_vacuous_approved_flag():
    env = {"CI_API_V4_URL": "https://g/api/v4", "CI_PROJECT_ID": "1", "CI_MERGE_REQUEST_IID": "7"}

    def fake_get(url, token):
        if url.endswith("/approvals"):
            return {"approved": True, "approvals_required": 0, "approved_by": []}
        if "/commits" in url:
            return []
        if url.endswith("/versions") or "/resource_label_events" in url:
            return []
        return {"author": {"username": "ai-aqualens-science-fix-bot"}}

    assert sg.main(env, get=fake_get) == 1


AGENT = "service_account_group_121124982_38fb8aa8@noreply.gitlab.com"


@pytest.mark.parametrize(
    ("approvers", "ok"),
    [
        ([], False),  # the flow opened it in alice's name: her authorship alone does not pass
        (["alice"], True),  # alice reviewed and approved the agent's code
        (["mallory"], False),  # an approver who is not a science owner
    ],
)
def test_agent_written_commits_need_an_explicit_owner_approval(approvers, ok, monkeypatch):
    env = {"CI_API_V4_URL": "https://g/api/v4", "CI_PROJECT_ID": "1", "CI_MERGE_REQUEST_IID": "42"}

    def fake_get(url, token):
        if url.endswith("/approvals"):
            return {"approved_by": [{"user": {"username": u}} for u in approvers]}
        if "/commits" in url:
            return [{"author_email": AGENT}, {"author_email": "alice@example.com"}]
        if url.endswith("/versions") or "/resource_label_events" in url:
            return []
        return {"author": {"username": "alice"}}

    owners_file = type("P", (), {"read_text": lambda self: "[Science] @alice\n"})()
    monkeypatch.setattr(sg, "CODEOWNERS", owners_file)
    assert (sg.main(env, get=fake_get) == 0) is ok


def test_service_accounts_are_recognised_by_their_commit_email():
    assert sg.is_service_account(AGENT)
    assert not sg.is_service_account("talhaabidj1@gmail.com")
    assert not sg.is_service_account(None)


def _label(action, user, at):
    return {"action": action, "user": {"username": user}, "label": {"name": "science-signoff"},
            "created_at": at}  # fmt: skip


def test_signoff_label_counts_only_after_the_latest_push():
    push = "2026-10-14T19:00:00.000Z"
    assert sg.signed_off_by([_label("add", "alice", "2026-10-14T19:05:00Z")], push) == ["alice"]
    assert sg.signed_off_by([_label("add", "alice", "2026-10-14T18:55:00Z")], push) == []  # stale
    removed = [
        _label("add", "alice", "2026-10-14T19:05:00Z"),
        _label("remove", "alice", "2026-10-14T19:06:00Z"),
    ]
    assert sg.signed_off_by(removed, push) == []
    other = [
        {
            "action": "add",
            "user": {"username": "alice"},
            "label": {"name": "bug"},
            "created_at": "2026-10-14T19:05:00Z",
        }
    ]
    assert sg.signed_off_by(other, push) == []


@pytest.mark.parametrize(
    ("label_by", "label_at", "ok"),
    [
        ("alice", "2026-10-14T19:05:00Z", True),  # the owner (also the nominal author) signs off
        ("alice", "2026-10-14T18:00:00Z", False),  # signed off before the latest push
        ("mallory", "2026-10-14T19:05:00Z", False),  # not a science owner
    ],
)
def test_agent_written_mr_passes_on_a_fresh_owner_signoff_label(
    label_by, label_at, ok, monkeypatch
):
    env = {"CI_API_V4_URL": "https://g/api/v4", "CI_PROJECT_ID": "1", "CI_MERGE_REQUEST_IID": "42"}

    def fake_get(url, token):
        if url.endswith("/approvals"):
            return {"approved_by": []}  # GitLab does not let the MR author approve
        if "/commits" in url:
            return [{"author_email": AGENT}]
        if url.endswith("/versions"):
            return [{"created_at": "2026-10-14T19:00:00.000Z"}]
        if "/resource_label_events" in url:
            return [_label("add", label_by, label_at)]
        return {"author": {"username": "alice"}}

    owners_file = type("P", (), {"read_text": lambda self: "[Science] @alice\n"})()
    monkeypatch.setattr(sg, "CODEOWNERS", owners_file)
    assert (sg.main(env, get=fake_get) == 0) is ok


def test_gate_explains_a_refused_api_call_instead_of_a_traceback(monkeypatch):
    import urllib.error

    def refuse(request, timeout):
        raise urllib.error.HTTPError(request.full_url, 401, "Unauthorized", {}, None)

    monkeypatch.setattr(sg.urllib.request, "urlopen", refuse)
    with pytest.raises(sg.GateError, match="SCIENCE_GATE_TOKEN"):
        sg._get("https://g/api/v4/projects/1/merge_requests/42/versions", None)


@pytest.mark.parametrize(
    ("status", "ok"),
    [("pass", True), ("known", True), ("moved", False), ("fail", False), (None, False)],
)
def test_signoff_waits_for_settled_earth_truth(status, ok, tmp_path, monkeypatch):
    """A sign-off cannot pass while approved values moved (re-baseline pending) or physics failed."""
    report = tmp_path / "report.json"
    if status:
        report.write_text(json.dumps({"summary": {"status": status}}))
    env = {"CI_API_V4_URL": "https://g/api/v4", "CI_PROJECT_ID": "1", "CI_MERGE_REQUEST_IID": "42",
           "EARTH_TRUTH_REPORT": str(report)}  # fmt: skip

    def fake_get(url, token):
        if url.endswith("/approvals"):
            return {"approved_by": []}
        if "/commits" in url:
            return [{"author_email": AGENT}]
        if url.endswith("/versions"):
            return [{"created_at": "2026-10-14T19:00:00.000Z"}]
        if "/resource_label_events" in url:
            return [_label("add", "alice", "2026-10-14T19:05:00Z")]
        return {"author": {"username": "alice"}}

    owners_file = type("P", (), {"read_text": lambda self: "[Science] @alice\n"})()
    monkeypatch.setattr(sg, "CODEOWNERS", owners_file)
    assert (sg.main(env, get=fake_get) == 0) is ok
