"""The agents' fixed prompts stay within their budget, and the budget tracks every saving."""

from __future__ import annotations

from app.green import prompt_budget as pb


def test_every_agent_prompt_is_within_a_tight_budget():
    problems = pb.check(pb.measure(), pb.load_budget())
    assert not problems, "prompt budget (app/green/prompt_budget.json):\n" + "\n".join(problems)


def test_prompts_are_sent_as_compact_json():
    for name, text in pb.fixed_prompts().items():
        assert "\n" not in text and '": ' not in text, f"{name} prompt is pretty-printed"


def test_check_flags_growth_slack_and_drift():
    budget = {"a": 1000, "b": 1000, "c": 1000}
    assert pb.check({"a": 1000, "b": 960, "c": 1000}, budget) == []
    problems = pb.check({"a": 1001, "b": 900, "d": 10}, budget)
    assert problems == [
        "a: 1001 chars exceeds its budget of 1000 (+1)",
        "b: 900 chars is well under its budget of 1000; lower it",
        "c: budgeted but no longer exists (remove it)",
        "d: no budget (add it to prompt_budget.json at 10 chars)",
    ]
