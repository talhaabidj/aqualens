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
