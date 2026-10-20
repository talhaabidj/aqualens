"""Approval ledgers on /verified: the bundled ones are intact, a hand edit shows, the API serves them."""

from __future__ import annotations

import copy
import hashlib
import json

import pytest

from app.services import ledgers


def _entry(n: int, **extra) -> dict:
    return {
        "kind": "merged",
        "subject": f"!{n}",
        "at": f"2026-10-1{n}T10:00:00Z",
        "actor": "owner",
        "actor_type": "person",
        "summary": f"change {n}",
        "url": f"https://g/p/-/merge_requests/{n}",
        "api": f"projects/1/merge_requests/{n}#merged",
        "head": "h" * 40,
        **extra,
    }


def _chained(version: str, entries: list[dict]) -> dict:
    head = hashlib.sha256(f"aqualens-approval-ledger:{version}".encode()).hexdigest()
    for e in entries:
        e["sha256"] = ledgers._digest(e)
        head = hashlib.sha256((head + e["sha256"]).encode()).hexdigest()
        e["chain"] = head
    rule = {"id": "merged-by-person", "text": "A person merged.", "checked": 2, "status": "pass"}
    return {
        "version": version,
        "tag": f"v{version}",
        "window": {"commit": "c" * 40, "previous_tag": ""},
        "built_at": "2026-10-20T00:00:00Z",
        "science_owners": ["owner"],
        "links": {},
        "counts": {
            "merge_requests": len(entries),
            "person_entries": len(entries),
            "agent_entries": 0,
            "agents_started": 0,
            "agent_commits": 0,
        },
        "rules": [{**rule, "failures": []}],
        "ok": True,
        "head": head,
        "entries": entries,
    }


@pytest.fixture
def ledger_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(ledgers, "LEDGER_DIR", tmp_path)
    ledgers._load.cache_clear()
    yield tmp_path
    ledgers._load.cache_clear()


def test_every_bundled_ledger_is_intact_and_passes_its_rules():
    ledgers._load.cache_clear()
    found = ledgers.summaries()
    assert "1.1.0" in {s["version"] for s in found}
    for s in found:
        assert s["chain_intact"], s["version"]
        assert s["ok"] and all(r["status"] != "fail" for r in s["rules"])


def test_a_hand_edited_entry_breaks_the_chain(ledger_dir):
    doc = _chained("1.2.0", [_entry(1), _entry(2)])
    assert ledgers.chain_intact(doc)
    edited = copy.deepcopy(doc)
    edited["entries"][0]["actor"] = "someone-else"
    assert not ledgers.chain_intact(edited)
    dropped = copy.deepcopy(doc)
    dropped["entries"].pop(0)
    assert not ledgers.chain_intact(dropped)
    (ledger_dir / "v1.2.0.json").write_text(json.dumps(edited))
    assert ledgers.summaries()[0]["chain_intact"] is False


def test_summaries_are_newest_first(ledger_dir):
    for version in ("1.9.0", "1.10.0"):
        (ledger_dir / f"v{version}.json").write_text(json.dumps(_chained(version, [_entry(1)])))
    assert [s["version"] for s in ledgers.summaries()] == ["1.10.0", "1.9.0"]


def test_verified_lists_the_ledgers_and_serves_one_with_an_etag(client, ledger_dir):
    doc = _chained("1.2.0", [_entry(1), _entry(2)])
    (ledger_dir / "v1.2.0.json").write_text(json.dumps(doc))
    approvals = client.get("/api/v1/verified").json()["approvals"]
    assert [a["version"] for a in approvals] == ["1.2.0"] and approvals[0]["chain_intact"]

    r = client.get("/api/v1/verified/releases/1.2.0")
    assert r.status_code == 200
    body = r.json()
    assert [e["subject"] for e in body["entries"]] == ["!1", "!2"]
    assert body["head"] == doc["head"] and body["chain_intact"] is True
    etag = r.headers["etag"]
    assert (
        client.get("/api/v1/verified/releases/1.2.0", headers={"If-None-Match": etag}).status_code
        == 304
    )
    assert (
        client.get(
            "/api/v1/verified/releases/1.2.0", headers={"If-None-Match": f"W/{etag}"}
        ).status_code
        == 304
    )


@pytest.mark.parametrize("version", ["9.9.9", "latest", "..%2F..%2Fapp"])
def test_an_unknown_release_is_404(client, ledger_dir, version):
    assert client.get(f"/api/v1/verified/releases/{version}").status_code == 404


def test_the_science_loops_of_a_release_are_read_from_its_ledger():
    ledgers._load.cache_clear()
    doc = ledgers.ledger("1.1.0")
    assert doc is not None
    loops = ledgers.loops(doc)
    # every loop is a merge request Science Fix committed to, newest first, ending in a merge
    assert loops and all(loop["agent_commits"] >= 1 for loop in loops)
    assert [loop["merged_at"] for loop in loops] == sorted(
        (loop["merged_at"] for loop in loops), reverse=True
    )
    latest = loops[0]
    assert latest["mr"] == "!68" and latest["issue"] == "#7"
    assert latest["go_aheads"] >= 4 and latest["agent_runs"] >= latest["go_aheads"]
    assert 0 < latest["hours_to_merge"] < 48 and latest["released_at"]
    stages = {step["stage"] for step in latest["steps"]}
    assert {"plan", "create", "verify", "secure", "govern", "release"} <= stages
    # a person's action right before an agent started is what the go-ahead count counts
    kinds = [step["kind"] for step in latest["steps"]]
    assert kinds[0] == "issue-opened" and "merged" in kinds and kinds[-1] == "published"


def test_status_and_assignment_go_aheads_count_and_get_a_stage():
    entries = [
        _entry(1, kind="issue-opened", subject="#1", url="u1"),
        _entry(1, kind="status", subject="#1", summary="set status to **In progress**"),
        _entry(1, kind="agent-started", subject="#1", actor="ai-triage", actor_type="agent",
               agent="Science Triage"),
        _entry(1, kind="assignment", subject="#1", summary="assigned to @ai-aqualens-science-fix"),
        _entry(1, kind="agent-started", subject="#1", actor="ai-fix", actor_type="agent",
               agent="Science Fix"),
        _entry(2, kind="commits", subject="!2", actor="Science Fix", actor_type="agent",
               commits=[{"id": "a", "at": "2026-10-12T10:00:00Z", "agent": "Science Fix"}]),
        _entry(2, kind="merged", subject="!2"),
    ]  # fmt: skip
    for i, e in enumerate(entries):
        e["at"] = f"2026-10-12T10:{i:02d}:00Z"
    doc = _chained("1.2.0", entries)
    doc["links"] = {"!2": ["#1"]}
    [loop] = ledgers.loops(doc)
    assert loop["go_aheads"] == 2 and loop["agent_runs"] == 2
    # the status change started Science Triage, so it takes Triage's stage
    assert [s["stage"] for s in loop["steps"][:5]] == [
        "plan",
        "create",
        "create",
        "create",
        "create",
    ]
    assert loop["released_at"] is None and loop["hours_to_release"] is None
    assert loop["kind"] == "science"
    entries[2]["agent"] = "Security Triage"  # the same loop, started by a security finding
    [security] = ledgers.loops(_chained("1.2.0", entries) | {"links": {"!2": ["#1"]}})
    assert security["kind"] == "security"


def test_an_agents_own_step_keeps_its_stage_before_another_agent_starts():
    entries = [
        _entry(1, kind="issue-opened", subject="#1", url="u1"),
        _entry(1, kind="assignment", subject="#1", summary="assigned to @ai-aqualens-science-fix"),
        _entry(1, kind="agent-started", subject="#1", actor="ai-fix", actor_type="agent",
               agent="Science Fix"),
        _entry(2, kind="commits", subject="!2", actor="Science Fix", actor_type="agent",
               commits=[{"id": "a", "at": "x", "agent": "Science Fix"}]),
        _entry(2, kind="approval", subject="!2", actor="GitLabDuo", actor_type="agent"),
        _entry(2, kind="agent-started", subject="!2", actor="ai-rw", actor_type="agent",
               agent="Restatement Writer"),
        _entry(2, kind="merged", subject="!2"),
    ]  # fmt: skip
    for i, e in enumerate(entries):
        e["at"] = f"2026-10-12T10:{i:02d}:00Z"
    doc = _chained("1.2.0", entries)
    doc["links"] = {"!2": ["#1"]}
    [loop] = ledgers.loops(doc)
    approval = next(s for s in loop["steps"] if s["kind"] == "approval")
    assert approval["stage"] == "secure"  # not pulled into Restatement Writer's stage
    assert loop["go_aheads"] == 1


def test_the_work_since_the_last_release_is_shown_first_and_served_by_name(ledger_dir, client):
    (ledger_dir / "v1.2.0.json").write_text(json.dumps(_chained("1.2.0", [_entry(1)])))
    unreleased = _chained("unreleased", [_entry(2)])
    unreleased["tag"] = "unreleased"
    (ledger_dir / "unreleased.json").write_text(json.dumps(unreleased))
    ledgers._load.cache_clear()
    assert [s["version"] for s in ledgers.summaries()] == ["unreleased", "1.2.0"]
    assert ledgers.ledger("unreleased")["tag"] == "unreleased"
    body = client.get("/api/v1/verified/releases/unreleased").json()
    assert body["version"] == "unreleased" and body["chain_intact"]


def test_a_fresher_unreleased_ledger_from_the_refresh_job_is_served(
    ledger_dir, client, monkeypatch
):
    from app.services import ledger_refresh

    (ledger_dir / "v1.2.0.json").write_text(json.dumps(_chained("1.2.0", [_entry(1)])))
    committed = _chained("unreleased", [_entry(2)])
    committed["tag"] = "unreleased"
    (ledger_dir / "unreleased.json").write_text(json.dumps(committed))
    ledgers._load.cache_clear()
    newer = _chained("unreleased", [_entry(2), _entry(3)])
    newer["tag"] = "unreleased"
    monkeypatch.setattr(ledger_refresh, "latest", lambda: {"ledger": newer, "sessions": None})
    ledgers._FRESH.clear()
    assert ledgers.ledger("unreleased")["head"] == newer["head"]
    assert client.get("/api/v1/verified/releases/unreleased").json()["chain_intact"]
    broken = json.loads(json.dumps(newer))
    broken["entries"][0]["summary"] = "edited by hand"  # the chain no longer holds
    monkeypatch.setattr(ledger_refresh, "latest", lambda: {"ledger": broken, "sessions": None})
    ledgers._FRESH.clear()
    assert ledgers.ledger("unreleased")["head"] == committed["head"]  # back to the committed one
    monkeypatch.setattr(ledger_refresh, "latest", lambda: None)
    assert ledgers.ledger("unreleased")["head"] == committed["head"]
    for bad in ({"version": "unreleased"}, {**newer, "window": {}}, {**newer, "entries": [{}]}):
        monkeypatch.setattr(
            ledger_refresh, "latest", lambda bad=bad: {"ledger": bad, "sessions": 7}
        )
        ledgers._FRESH.clear()
        assert ledgers.ledger("unreleased")["head"] == committed["head"]  # never a 500
        assert client.get("/api/v1/verified").status_code == 200


def test_two_fixes_on_one_issue_do_not_count_the_same_steps_twice():
    def run(i, kind, subject, **kw):
        e = _entry(i, kind=kind, subject=subject, **kw)
        e["at"] = f"2026-10-19T{10 + i:02d}:00:00Z"
        return e

    fix = {"actor": "ai-fix", "actor_type": "agent", "agent": "Science Fix"}
    commit = {"actor": "Science Fix", "actor_type": "agent"}
    entries = [
        run(0, "issue-opened", "#13", url="issue-url"),
        run(1, "agent-started", "#13", actor="ai-t", actor_type="agent", agent="Security Triage"),
        run(2, "agent-started", "#13", **fix),
        run(3, "commits", "!100", commits=[{"id": "a", "agent": "Science Fix"}], **commit),
        run(4, "merged", "!100"),
        run(5, "agent-started", "#13", actor="ai-t", actor_type="agent", agent="Security Triage"),
        run(6, "agent-started", "#13", **fix),
        run(7, "commits", "!106", commits=[{"id": "b", "agent": "Science Fix"}], **commit),
        run(8, "merged", "!106"),
    ]
    doc = _chained("unreleased", entries)
    doc["links"] = {"!100": ["#13"], "!106": ["#13"]}
    second, first = ledgers.loops(doc, {})
    assert (first["mr"], second["mr"]) == ("!100", "!106")
    assert first["agent_runs"] == 2 and second["agent_runs"] == 2  # not 4
    assert second["issue_url"] == "issue-url" and second["kind"] == "security"
