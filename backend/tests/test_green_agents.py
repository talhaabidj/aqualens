"""The lifecycle agents' footprint: calls and tokens from session checkpoints, runner time, SCI."""

from __future__ import annotations

import json
from pathlib import Path

from app.green import agents


def _reply(mid: str, inp: int, out: int, write: int = 0, read: int = 0) -> dict:
    return {
        "type": "ai",
        "id": mid,
        "content": "",
        "response_metadata": {"model_name": "claude-sonnet-5-5"},
        "usage_metadata": {
            "input_tokens": inp,
            "output_tokens": out,
            "total_tokens": inp + out,
            "input_token_details": {"cache_creation": write, "cache_read": read},
        },
    }


def _checkpoint(ts: str, *replies: dict) -> dict:
    return {
        "checkpoint": {
            "ts": ts,
            "channel_values": {"conversation_history": {"triage": [{"type": "human"}, *replies]}},
        }
    }


def test_each_reply_is_counted_once_across_checkpoints_with_its_token_classes():
    first = _reply("a", 11_552, 348, write=11_548)
    second = _reply("b", 14_000, 900, read=11_548, write=2_400)
    checkpoints = [
        _checkpoint("2026-10-19T08:39:19+00:00", first),
        _checkpoint("2026-10-19T08:41:03+00:00", first, second),  # the history repeats
    ]
    usage = agents.usage_of(checkpoints)
    assert usage["calls"] == 2
    assert usage["tokens"] == {
        "input": 4 + 52,
        "cache_write": 11_548 + 2_400,
        "cache_read": 11_548,
        "output": 1_248,
    }
    assert usage["models"] == {"claude-sonnet-5-5": 2}
    assert (usage["started_at"], usage["finished_at"]) == (
        "2026-10-19T08:39:19+00:00",
        "2026-10-19T08:41:03+00:00",
    )
    assert agents.usage_of([])["calls"] == 0


def test_each_session_gets_its_own_runner_pipeline():
    pipelines = [
        {"id": 1, "created_at": "2026-10-19T08:30:00Z"},  # too early for both
        {"id": 2, "created_at": "2026-10-19T08:38:40Z"},
        {"id": 3, "created_at": "2026-10-19T08:38:55Z"},
        {"id": 4, "created_at": "2026-10-19T08:39:40Z"},  # 21 s after the start: too late
    ]
    # Two sessions start together (a Drift Explainer and a Duo Code Review on one merge request).
    starts = {10: "2026-10-19T08:39:19+00:00", 11: "2026-10-19T08:39:20+00:00", 12: None}
    runners = agents.assign_runners(starts, pipelines)
    assert {sid: p["id"] for sid, p in runners.items()} == {10: 3, 11: 2}
    assert agents.assign_runners({13: "2026-10-19T09:30:00+00:00"}, pipelines) == {}


def _session(calls: int, runner: float | None = 100.0) -> dict:
    return {
        "calls": calls,
        "runner_seconds": runner,
        "tokens": {"input": 10, "cache_write": 1_000, "cache_read": 5_000, "output": 200},
    }


def test_the_footprint_is_mostly_the_model_and_scales_with_its_calls():
    one = agents.footprint([_session(10)], "fix")
    assert one["calls"] == 10 and one["sessions"] == 1
    assert one["co2e_g"]["p5"] < one["co2e_g"]["median"] < one["co2e_g"]["p95"]
    assert one["model_share"] > 0.9  # inference dominates, as for the assessments
    two = agents.footprint([_session(10), _session(10)], "fix")
    assert (
        abs(two["co2e_g"]["median"] - 2 * one["co2e_g"]["median"]) < 0.01 * two["co2e_g"]["median"]
    )
    assert two["tokens"]["cache_read"] == 10_000
    assert agents.footprint([_session(10)], "fix") == one  # reproducible per key
    idle = agents.footprint([_session(0, None)], "fix")
    assert idle["co2e_g"]["median"] == 0 and idle["model_share"] == 0.0


def test_sessions_are_found_by_the_ledger_entry_that_recorded_them(tmp_path: Path):
    data = {"sessions": [{"entry": "projects/1/issues/9/notes/7", "session": 5, **_session(3)}]}
    path = tmp_path / "agent_sessions.json"
    path.write_text(json.dumps(data))
    assert agents.load(path)["projects/1/issues/9/notes/7"]["session"] == 5
    assert agents.load(tmp_path / "missing.json") == {}


def test_the_ecologits_range_moves_together_for_every_session_of_a_fix():
    eco = {**_session(10), "ecologits_wh": [10.0, 30.0]}
    one = agents.footprint([eco], "fix")["methods_wh"]["per_output_token"]
    four = agents.footprint([eco] * 4, "fix")["methods_wh"]["per_output_token"]
    # Fully correlated: four sessions span four times the range, not a narrower one.
    assert abs(four["p95"] - four["p5"] - 4 * (one["p95"] - one["p5"])) < 0.01
