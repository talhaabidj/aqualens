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


def test_in_ci_the_mapping_comes_from_the_default_branch():
    """catalog-sync commits the new item ids after the tag, so the tag's copy is stale."""
    import io

    seen = {}

    class Response(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    def opener(request, timeout):
        seen["url"], seen["token"] = request.full_url, request.get_header("Private-token")
        return Response(b'{"flows": {"flows/a.yml": {"catalog_id": "gid://x/1"}}}')

    env = {"CI_API_V4_URL": "https://g/api/v4", "CI_PROJECT_ID": "7", "CI_DEFAULT_BRANCH": "main",
           "GITLAB_TOKEN": "t"}  # fmt: skip
    mapping = ce.mapping_from_branch(env, opener=opener)
    assert mapping == {"flows": {"flows/a.yml": {"catalog_id": "gid://x/1"}}}
    assert seen == {
        "url": "https://g/api/v4/projects/7/repository/files/.ai-catalog-mapping.json/raw?ref=main",
        "token": "t",
    }
    assert ce.mapping_from_branch({"CI_PROJECT_ID": "7"}) is None  # outside CI: the local file


STATUS = {"work_item": {"action": ["status_changed"], "status.name": ["In progress"]}}
TRIAGE_BY_STATUS = {"triggers": ["mention", "work_item"], "conditions": STATUS}
STATUS_FILTER = {
    "work_item": {
        "match": "all",
        "rules": [
            {"field": "action", "operator": "in", "value": ["status_changed"]},
            {"field": "status.name", "operator": "in", "value": ["In progress"]},
        ],
    }
}


def test_conditions_become_the_gitlab_filter():
    assert ce.trigger_filter(TRIAGE_BY_STATUS) == STATUS_FILTER
    assert ce.trigger_filter({"triggers": ["mention"]}) == {}


def test_plan_updates_a_trigger_in_place_when_types_or_conditions_differ():
    triggers = {
        "science-triage.yml": TRIAGE_BY_STATUS,
        "science-fix.yml": {"triggers": ["mention"]},
    }
    existing = {
        "gid://item/1": {"id": "c1", "flowTrigger": {"id": "t1", "eventTypes": [0], "filter": {}}},
        "gid://item/2": {"id": "c2", "flowTrigger": {"id": "t2", "eventTypes": [0], "filter": {}}},
    }
    kinds = {a.file: a.kind for a in ce.plan(MAPPING, triggers, existing)}
    assert kinds == {"science-triage.yml": "update", "science-fix.yml": "pin"}
    existing["gid://item/1"]["flowTrigger"].update(eventTypes=[7, 0], filter=STATUS_FILTER)
    kinds = {a.file: a.kind for a in ce.plan(MAPPING, triggers, existing)}
    assert kinds["science-triage.yml"] == "pin"


def test_apply_updates_the_trigger_without_deleting_the_consumer_and_pins():
    calls = []

    def fake_gql(query, variables):
        calls.append((query, variables))
        if "aiFlowTriggerUpdate" in query:
            return {"aiFlowTriggerUpdate": {"errors": []}}
        return {"aiCatalogItemConsumerUpdate": {"errors": []}}

    triggers = {"science-triage.yml": TRIAGE_BY_STATUS}
    existing = {
        "gid://item/1": {"id": "c1", "flowTrigger": {"id": "t1", "eventTypes": [0], "filter": {}}}
    }
    log = ce.apply(ce.plan(MAPPING, triggers, existing), "42", fake_gql, existing)
    [update] = [v["i"] for q, v in calls if "aiFlowTriggerUpdate" in q]
    assert update == {"id": "t1", "eventTypes": [0, 7], "filter": STATUS_FILTER}
    assert not any("ConsumerDelete" in q for q, _ in calls), "the service account must stay"
    assert any("pin: science-triage.yml -> 1.2.0" in line for line in log)


def test_create_passes_only_create_types_then_sets_the_rest_on_the_trigger():
    calls = []

    def fake_gql(query, variables):
        calls.append((query, variables))
        if "ConsumerCreate" in query:
            return {
                "aiCatalogItemConsumerCreate": {
                    "errors": [],
                    "itemConsumer": {"flowTrigger": {"id": "t9", "user": {"username": "ai-t"}}},
                }
            }
        return {"aiFlowTriggerUpdate": {"errors": []}}

    ce.apply(ce.plan(MAPPING, {"science-triage.yml": TRIAGE_BY_STATUS}, {}), "42", fake_gql, {})
    [create] = [v["i"] for q, v in calls if "ConsumerCreate" in q]
    assert create["triggerTypes"] == ["mention"]
    [update] = [v["i"] for q, v in calls if "aiFlowTriggerUpdate" in q]
    assert update["id"] == "t9" and update["eventTypes"] == [0, 7]


def test_conditions_are_checked_against_what_gitlab_can_filter(tmp_path):
    bad_field = tmp_path / "a.toml"
    bad_field.write_text(
        '[flows."x.yml"]\ntriggers = ["work_item"]\n'
        'conditions = { work_item = { labels = ["science"] } }\n'
    )
    with pytest.raises(ValueError, match="cannot filter work_item"):
        ce.load_plan_inputs(mapping_path=Path("/nonexistent"), triggers_path=bad_field)
    not_a_trigger = tmp_path / "b.toml"
    not_a_trigger.write_text(
        '[flows."x.yml"]\ntriggers = ["mention"]\n'
        'conditions = { merge_request = { action = ["approved"] } }\n'
    )
    with pytest.raises(ValueError, match="not one of its triggers"):
        ce.load_plan_inputs(mapping_path=Path("/nonexistent"), triggers_path=not_a_trigger)


def test_a_status_or_merge_request_trigger_needs_conditions(tmp_path):
    bare = tmp_path / "c.toml"
    bare.write_text('[flows."x.yml"]\ntriggers = ["mention", "merge_request"]\n')
    with pytest.raises(ValueError, match="merge_request trigger needs conditions"):
        ce.load_plan_inputs(mapping_path=Path("/nonexistent"), triggers_path=bare)


def test_an_action_gitlab_does_not_have_is_refused(tmp_path):
    # Marking a merge request ready is the merge_request_ready trigger, not a merge_request action.
    ready = tmp_path / "d.toml"
    ready.write_text(
        '[flows."x.yml"]\ntriggers = ["merge_request"]\n'
        'conditions = { merge_request = { action = ["ready"] } }\n'
    )
    with pytest.raises(ValueError, match=r"no merge_request action \['ready'\]"):
        ce.load_plan_inputs(mapping_path=Path("/nonexistent"), triggers_path=ready)
