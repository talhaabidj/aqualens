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
