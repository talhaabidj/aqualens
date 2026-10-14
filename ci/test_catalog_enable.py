"""Unit tests for ci/catalog_enable.py (offline; GraphQL is faked)."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import catalog_enable as ce  # noqa: E402

MAPPING = {
    "flows": {
        "flows/science-triage.yml": {
            "catalog_id": "gid://item/1",
            "latest_sync": {"catalog_version": "1.2.0"},
        },
        "flows/science-fix.yml": {
            "catalog_id": "gid://item/2",
            "latest_sync": {"catalog_version": "1.0.0"},
        },
        "flows/unlisted.yml": {"catalog_id": "gid://item/3"},
    }
}
TRIGGERS = {
    "science-triage.yml": {"triggers": ["mention", "assign"]},
    "science-fix.yml": {"triggers": ["mention"]},
}


def test_plan_creates_missing_consumers_and_skips_unlisted():
    actions = ce.plan(MAPPING, TRIGGERS, {})
    assert [(a.kind, a.file) for a in actions] == [
        ("create", "science-fix.yml"),
        ("create", "science-triage.yml"),
    ]
    assert actions[1].triggers == ("assign", "mention")
    assert actions[1].version == "1.2.0"


def test_plan_pins_when_triggers_match_and_recreates_when_they_differ():
    existing = {
        "gid://item/1": {
            "id": "c1",
            "flowTrigger": {"eventTypes": [1, 0]},
        },  # assign + mention: matches
        "gid://item/2": {"id": "c2", "flowTrigger": None},  # created without trigger: must recreate
    }
    kinds = {a.file: a.kind for a in ce.plan(MAPPING, TRIGGERS, existing)}
    assert kinds == {"science-triage.yml": "pin", "science-fix.yml": "recreate"}


def test_apply_calls_create_with_triggers_and_deletes_before_recreate():
    calls = []

    def fake_gql(query, variables):
        calls.append(
            (query.split("(")[0].split()[-1] if "mutation" in query else "query", variables)
        )
        if "ConsumerCreate" in query:
            return {
                "aiCatalogItemConsumerCreate": {
                    "errors": [],
                    "itemConsumer": {"flowTrigger": {"user": {"username": "ai-x"}}},
                }
            }
        if "ConsumerDelete" in query:
            return {"aiCatalogItemConsumerDelete": {"errors": []}}
        return {"aiCatalogItemConsumerUpdate": {"errors": []}}

    existing = {"gid://item/2": {"id": "c2", "flowTrigger": None}}
    actions = ce.plan(MAPPING, TRIGGERS, existing)
    log = ce.apply(actions, "42", fake_gql, existing)
    created = [v for _, v in calls if "i" in v]
    assert {tuple(v["i"]["triggerTypes"]) for v in created} == {("mention",), ("assign", "mention")}
    assert all(v["i"]["target"] == {"projectId": "gid://gitlab/Project/42"} for v in created)
    assert any(
        "c2" == v.get("id") for _, v in calls
    ), "old consumer must be deleted before recreating"
    assert any("service_account=ai-x" in line for line in log)


def test_apply_raises_on_graphql_errors():
    def failing(query, variables):
        return {"aiCatalogItemConsumerCreate": {"errors": ["nope"]}}

    with pytest.raises(RuntimeError, match="nope"):
        ce.apply(ce.plan(MAPPING, TRIGGERS, {}), "42", failing, {})


def test_repository_trigger_config_is_valid():
    _, triggers = ce.load_plan_inputs(mapping_path=Path("/nonexistent"))
    flows_dir = Path(__file__).resolve().parents[1] / "flows"
    assert set(triggers) == {
        p.name for p in flows_dir.glob("*.yml")
    }, "every flow file needs a trigger entry"


def test_pin_uses_the_typed_pinned_version_argument():
    # GitLab 19.0 typed the pin as AiCatalogPinnedVersion; the deprecated String prefix is rejected.
    assert "$v: AiCatalogPinnedVersion!" in ce.M_PIN
    assert "pinnedVersion: $v" in ce.M_PIN and "pinnedVersionPrefix" not in ce.M_PIN


def test_agents_are_enabled_without_triggers_and_pinned_when_present():
    mapping = {
        "agents": {
            "agents/science-reviewer.yml": {
                "catalog_id": "gid://item/9",
                "latest_sync": {"catalog_version": "1.0.0"},
            }
        }
    }
    [create] = ce.plan(mapping, {}, {})
    assert (create.kind, create.file, create.triggers) == ("create", "science-reviewer.yml", ())
    [pin] = ce.plan(mapping, {}, {"gid://item/9": {"id": "c9", "flowTrigger": None}})
    assert pin.kind == "pin"

    sent = []
    ce.apply([create], "1", lambda q, v: sent.append(v) or {"aiCatalogItemConsumerCreate": {}}, {})
    assert "triggerTypes" not in sent[0]["i"]
