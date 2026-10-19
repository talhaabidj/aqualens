"""Tests for ci/duo_policy.py: the repository holds the policy, and each breach is caught."""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import duo_policy as dp  # noqa: E402


@pytest.fixture
def repo(tmp_path, monkeypatch):
    """A copy of the policed files, with the module pointed at it."""
    shutil.copytree(dp.FLOWS, tmp_path / "flows")
    shutil.copytree(dp.AGENTS, tmp_path / "agents")
    (tmp_path / "duo").mkdir()
    shutil.copy(dp.AGENT_CONFIG, tmp_path / "duo" / dp.AGENT_CONFIG.name)
    shutil.copy(dp.DOC, tmp_path / dp.DOC.name)
    shutil.copy(dp.README, tmp_path / "README.md")
    shutil.copy(dp.CI_FILE, tmp_path / "ci.yml")
    monkeypatch.setattr(dp, "README", tmp_path / "README.md")
    monkeypatch.setattr(dp, "CI_FILE", tmp_path / "ci.yml")
    monkeypatch.setattr(dp, "FLOWS", tmp_path / "flows")
    monkeypatch.setattr(dp, "TRIGGERS", tmp_path / "flows" / "triggers.toml")
    monkeypatch.setattr(dp, "AGENTS", tmp_path / "agents")
    monkeypatch.setattr(dp, "AGENT_CONFIG", tmp_path / "duo" / dp.AGENT_CONFIG.name)
    monkeypatch.setattr(dp, "DOC", tmp_path / dp.DOC.name)
    return tmp_path


def _edit(path: Path, old: str, new: str) -> None:
    text = path.read_text()
    assert old in text, old
    path.write_text(text.replace(old, new, 1))


def test_the_repository_holds_the_policy(capsys):
    assert dp.main(["check"]) == 0
    assert "0 problem(s)" in capsys.readouterr().out


def test_a_flow_that_could_merge_or_run_commands_is_caught(repo):
    flow = repo / "flows" / "drift-explainer.yml"
    _edit(flow, "        - create_merge_request_note\n",
          "        - create_merge_request_note\n        - merge_merge_request\n        - run_command\n")  # fmt: skip
    found = dp.problems()
    assert any("drift-explainer.yml: forbidden tools" in p and "run_command" in p for p in found)
    assert any("flow table is stale" in p for p in found)  # the docs no longer match either


def test_a_flow_started_by_a_machine_event_or_not_enabled_is_caught(repo):
    _edit(repo / "flows" / "triggers.toml", 'triggers = ["mention", "assign"]',
          'triggers = ["mention", "pipeline_hooks"]')  # fmt: skip
    (repo / "flows" / "extra.yml").write_text((repo / "flows" / "science-fix.yml").read_text())
    found = dp.problems()
    assert any("non-human triggers ['pipeline_hooks']" in p for p in found)
    assert any(p.startswith("extra.yml: not enabled") for p in found)


def test_a_trigger_for_a_missing_flow_is_caught(repo):
    (repo / "flows" / "upstream-analyst.yml").unlink()
    assert any("upstream-analyst.yml has no flow file" in p for p in dp.problems())


@pytest.mark.parametrize("agent", ["science-reviewer.yml", "water-analyst.yml"])
def test_every_agent_must_stay_read_only(repo, agent):
    _edit(
        repo / "agents" / agent, "  - gitlab_api_get", "  - gitlab_api_get\n  - create_issue_note"
    )
    assert any(
        f"agents/{agent}: not read-only or unreviewed ['create_issue_note']" in p
        for p in dp.problems()
    )


@pytest.mark.parametrize(
    ("config", "message"),
    [
        ("setup_script:\n  - pip install x\n", "keys not allowed here ['setup_script']"),
        ("image: python:3.13-slim\n", "keys not allowed here ['image']"),
        ("network_policy:\n  allowed_domains: [pypi.org]\n", "only GitLab and the Duo service"),
        (
            "network_policy:\n  include_recommended_allowed: true\n",
            "only GitLab and the Duo service",
        ),
        ("network_policy:\n  allow_all_unix_sockets: true\n", "Unix sockets must stay closed"),
    ],
)
def test_the_flow_sandbox_must_stay_closed(repo, config, message):
    (repo / "duo" / dp.AGENT_CONFIG.name).write_text(config)
    assert any(message in p for p in dp.problems())


def test_an_empty_agent_config_is_the_closed_default(repo):
    (repo / "duo" / dp.AGENT_CONFIG.name).write_text("")
    assert dp.problems() == []


def test_the_table_command_prints_the_documented_table(capsys):
    assert dp.main(["table"]) == 0
    printed = capsys.readouterr().out.strip()
    assert printed.startswith(dp.TABLE_HEAD) and printed in dp.DOC.read_text()


def test_the_check_command_fails_with_each_problem_listed(repo, capsys):
    (repo / "duo" / dp.AGENT_CONFIG.name).write_text("image: alpine\n")
    assert dp.main(["check"]) == 1
    captured = capsys.readouterr()
    assert "1 problem(s)" in captured.out and "✗ agent-config.yml" in captured.err


def test_tools_nobody_reviewed_are_caught_for_agents_and_flows(repo):
    agent = repo / "agents" / "water-analyst.yml"
    _edit(agent, "  - gitlab_api_get\n", "  - gitlab_api_get\n  - gitlab_api_post\n")
    _edit(repo / "flows" / "drift-explainer.yml", "        - gitlab_api_get\n",
          "        - gitlab_api_get\n        - set_work_item_status\n")  # fmt: skip
    found = dp.problems()
    assert any(
        "water-analyst.yml: not read-only or unreviewed ['gitlab_api_post']" in p for p in found
    )
    assert any("drift-explainer.yml: unreviewed tools ['set_work_item_status']" in p for p in found)


def test_a_broken_trigger_entry_or_sandbox_is_reported_not_a_crash(repo):
    _edit(
        repo / "flows" / "triggers.toml",
        'triggers = ["mention", "assign"]',
        'trigers = ["mention"]',
    )
    (repo / "duo" / dp.AGENT_CONFIG.name).write_text("network_policy:\n")
    assert any("entry has no triggers list" in p for p in dp.problems())


# ---------------------------------------------------------------- Assisted: a go-ahead before every action


def test_an_acting_flow_started_by_a_status_change_is_caught(repo):
    # A status change is a person's action, but the GO-AHEAD CHECK cannot tie it to a proposal.
    _edit(repo / "flows" / "triggers.toml", '[flows."science-fix.yml"]\ntriggers = ["mention", "assign"]',
          '[flows."science-fix.yml"]\ntriggers = ["mention", "work_item"]')  # fmt: skip
    assert any("science-fix.yml: fixer can act before a go-ahead (needs started only by a mention or "
               "an assignment)" in p for p in dp.problems())  # fmt: skip


def test_an_acting_flow_started_by_mention_or_assignment_passes(repo):
    assert not any("science-fix.yml" in p for p in dp.problems())


def test_a_status_or_merge_request_trigger_without_conditions_is_caught(repo):
    _edit(
        repo / "flows" / "triggers.toml",
        'conditions = { work_item = { action = ["status_changed"], "status.name" = ["In progress"] } }\n',
        "",
    )
    assert any(
        "science-triage.yml: a work_item trigger needs conditions" in p for p in dp.problems()
    )


def test_a_trigger_no_person_starts_is_caught(repo):
    _edit(repo / "flows" / "triggers.toml", '[flows."outcome-reporter.yml"]\ntriggers = ["mention"]',
          '[flows."outcome-reporter.yml"]\ntriggers = ["mention", "scheduled"]')  # fmt: skip
    assert any("outcome-reporter.yml: non-human triggers ['scheduled']" in p for p in dp.problems())


def test_an_acting_flow_without_its_go_ahead_check_is_caught(repo):
    _edit(repo / "flows" / "release-scribe.yml", "GO-AHEAD CHECK", "Before you start")
    found = dp.problems()
    assert any("release-scribe.yml: scribe can act before a go-ahead" in p and "GO-AHEAD CHECK" in p
               for p in found)  # fmt: skip


def test_an_acting_flow_without_a_proposal_that_asks_for_it_is_caught(repo):
    (repo / "flows" / "science-fix-proposal.yml").unlink()
    _edit(
        repo / "flows" / "triggers.toml", '[flows."science-fix-proposal.yml"]', '[flows."gone.yml"]'
    )
    found = dp.problems()
    assert any("science-fix.yml" in p and "a proposal flow that asks for "
               "'@ai-aqualens-science-fix-gitlab-ai-hackathon go-ahead'" in p for p in found)  # fmt: skip


def test_an_advisory_flow_that_gains_a_commit_tool_is_caught(repo):
    _edit(repo / "flows" / "upstream-analyst.yml", "        - create_issue_note\n",
          "        - create_issue_note\n        - create_commit\n")  # fmt: skip
    assert any(
        p.startswith("upstream-analyst.yml: analyst can act before a go-ahead")
        for p in dp.problems()
    )


def test_a_note_only_flow_must_say_it_is_advisory(repo):
    flow = repo / "flows" / "outcome-reporter.yml"
    flow.write_text(flow.read_text().replace("Advisory: no action taken.", "Summary:"))
    assert (
        "outcome-reporter.yml: a flow that only posts notes must say it is advisory"
        in dp.problems()
    )


def _approval_flow(sends_to: str) -> dict:
    return {
        "name": "AquaLens · Test",
        "definition": {
            "components": [
                {"name": "draft", "type": "AgentComponent", "toolset": ["get_issue", "create_issue_note"]},
                {"name": "ask", "type": "HumanInputComponent", "sends_response_to": sends_to,
                 "message_template": "Apply this?"},
                {"name": "apply", "type": "AgentComponent", "toolset": ["create_commit"]},
            ],
            "routers": [{"from": "draft", "to": "ask"}, {"from": "ask", "to": "apply"},
                        {"from": "apply", "to": "end"}],
            "flow": {"entry_point": "draft"},
        },
    }  # fmt: skip


def test_an_approval_step_before_the_commit_counts_as_the_go_ahead():
    assert dp.unapproved_actions(_approval_flow("draft")) == []
    no_gate = _approval_flow("draft")
    no_gate["definition"]["routers"] = [{"from": "draft", "to": "apply"}]
    assert dp.unapproved_actions(no_gate) == ["apply"]
    asks_for_input = _approval_flow("draft")
    asks_for_input["definition"]["components"][1]["interaction_type"] = "input"
    assert dp.unapproved_actions(asks_for_input) == ["apply"]  # a text box is not an approval


def test_an_approval_answer_sent_to_a_step_that_has_not_run_is_caught():
    """gitlab-org/gitlab#602355: Approve raises KeyError unless the answer goes back to a step that ran."""
    assert dp.misrouted_approvals(_approval_flow("draft")) == []
    assert dp.misrouted_approvals(_approval_flow("apply")) == ["ask"]
    assert dp.misrouted_approvals(_approval_flow("nowhere")) == ["ask"]


def test_service_accounts_follow_the_flow_name():
    assert (
        dp.service_account({"name": "AquaLens · Science Fix"})
        == "ai-aqualens-science-fix-gitlab-ai-hackathon"
    )


@pytest.mark.parametrize(
    ("job", "old", "new"),
    [
        ("release", "  extends: [.on_release_manual]\n  needs: [release-version, release-evidence]",
         "  extends: [.on_release]\n  needs: [release-version, release-evidence]"),
        ("deploy-production", "      changes: *release-notes\n      when: manual\n    - if: $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH && $CI_PIPELINE_SOURCE =~ /^(web|api)$/ && $GCP_PROJECT_ID",
         "      changes: *release-notes\n    - if: $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH && $CI_PIPELINE_SOURCE =~ /^(web|api)$/ && $GCP_PROJECT_ID"),
        ("catalog-sync", "    - if: $CI_COMMIT_TAG =~ /^catalog-/ && $CATALOG_SYNC_TOKEN\n      when: manual\n  allow_failure: false\n\ncatalog-enable",
         "    - if: $CI_COMMIT_TAG =~ /^catalog-/ && $CATALOG_SYNC_TOKEN\n  allow_failure: false\n\ncatalog-enable"),
    ],
)  # fmt: skip
def test_a_job_that_releases_or_deploys_without_a_person_is_caught(repo, job, old, new):
    assert dp.unmanual_release_jobs() == []
    _edit(repo / "ci.yml", old, new)
    assert dp.unmanual_release_jobs() == [job]
    assert f".gitlab-ci.yml: {job} releases or deploys without when: manual" in dp.problems()


def test_the_go_ahead_table_needs_every_stage_with_a_link(repo):
    readme = repo / "README.md"
    text = readme.read_text()
    row = next(line for line in text.splitlines() if line.startswith("| **Package** |"))
    readme.write_text(text.replace(row + "\n", ""))
    doc = repo / dp.DOC.name
    row = next(line for line in doc.read_text().splitlines() if line.startswith("| **Govern** |"))
    doc.write_text(doc.read_text().replace(row, row.split(" | ")[0] + " | a | b | no link here |"))
    found = dp.problems()
    assert "README.md: go-ahead table has no package row" in found
    assert "duo_platform.md: govern row has no link" in found


def test_a_flow_that_does_not_read_agents_md_or_the_skills_is_caught(repo):
    _edit(
        repo / "flows" / "drift-explainer.yml",
        '        - from: "context:inputs.workspace_agent_skills"\n          as: "workspace_agent_skills"\n          optional: true\n',
        "",
    )
    assert (
        "drift-explainer.yml: explainer does not read context:inputs.workspace_agent_skills (optional)"
        in dp.problems()
    )
