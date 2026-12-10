"""Science Gate kit: truth check, baseline, gate decision and CLI, on a toy scorer."""

from __future__ import annotations

import json
import sys
import textwrap
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from science_gate_kit import __main__ as cli  # noqa: E402
from science_gate_kit import gate, truth  # noqa: E402


@pytest.fixture
def project(tmp_path, monkeypatch):
    """A toy adopter: score = 2 * x, invariant score >= 0."""
    (tmp_path / "toy").mkdir()
    (tmp_path / "toy" / "__init__.py").write_text("")
    (tmp_path / "toy" / "model.py").write_text(textwrap.dedent('''
        FACTOR = 2.0
        def score(inputs):
            return {"score": FACTOR * inputs["x"], "label": "high" if inputs["x"] > 5 else "low"}
        def invariants(inputs, outputs):
            return [("non_negative", outputs["score"] >= 0, outputs["score"], 0.0, "score >= 0")]
    '''))
    (tmp_path / "cases").mkdir()
    for name, x in (("a", 1.0), ("b", 7.0)):
        (tmp_path / "cases" / f"{name}.json").write_text(json.dumps({"x": x}))
    (tmp_path / "science-gate.toml").write_text(textwrap.dedent('''
        scorer = "toy.model:score"
        invariants = "toy.model:invariants"
        cases = "cases/*.json"
        expectations = "expectations.json"
        [tolerance]
        score = 0.1
    '''))
    monkeypatch.syspath_prepend(str(tmp_path))
    for mod in [m for m in sys.modules if m == "toy" or m.startswith("toy.")]:
        del sys.modules[mod]
    return tmp_path


def _config(project: Path) -> truth.Config:
    return truth.Config.load(project / "science-gate.toml")


def test_baseline_then_check_passes(project):
    truth.baseline(_config(project))
    code, report = truth.check(_config(project))
    assert code == truth.EXIT_PASS and report["summary"]["status"] == "pass"
    assert report["summary"]["cases"] == 2


def test_a_change_that_moves_scores_exits_4_and_names_what_moved(project):
    truth.baseline(_config(project))
    import toy.model

    toy.model.FACTOR = 2.5
    code, report = truth.check(_config(project))
    assert code == truth.EXIT_MOVED and report["summary"]["moved"] == ["a", "b"]
    assert report["cases"]["a"]["moved"] == ["score: 2.0 -> 2.5"]


def test_within_tolerance_is_not_a_move(project):
    truth.baseline(_config(project))
    import toy.model

    toy.model.FACTOR = 2.0 + 0.05 / 7.0  # case b moves by 0.05 < 0.1
    assert truth.check(_config(project))[0] == truth.EXIT_PASS


def test_a_broken_invariant_exits_1_and_refuses_a_baseline(project):
    import toy.model

    toy.model.FACTOR = -1.0
    code, report = truth.check(_config(project))
    assert code == truth.EXIT_BROKEN and set(report["summary"]["broken"]) == {"a", "b"}
    with pytest.raises(ValueError, match="invariant fails"):
        truth.baseline(_config(project))


def test_markdown_states_the_verdict(project):
    truth.baseline(_config(project))
    text = truth.markdown(truth.check(_config(project))[1])
    assert "every invariant holds" in text and "| a | ✅ 1 | — |" in text


def test_cli_check_writes_report_and_summary(project, tmp_path):
    truth.baseline(_config(project))
    out = tmp_path / "reports"
    assert cli.main(["check", "--config", str(project / "science-gate.toml"), "--report-dir", str(out)]) == 0
    assert json.loads((out / "report.json").read_text())["summary"]["status"] == "pass"
    assert (out / "summary.md").exists()


OWNERS = "[Science] @alice @bob\nmodel/\n"
AGENT = "service_account_group_1_abc@noreply.gitlab.com"


def test_owners_come_from_the_configured_section():
    assert gate.owners(OWNERS, "Science") == {"alice", "bob"}
    assert gate.owners(OWNERS, "Hydrology") == set()


def test_a_label_counts_only_when_added_after_the_latest_push():
    events = [
        {"action": "add", "label": {"name": "science-signoff"}, "user": {"username": "alice"},
         "created_at": "2026-10-15T10:05:00Z"},
    ]  # fmt: skip
    assert gate.signed_off_by(events, "science-signoff", "2026-10-15T10:00:00Z") == ["alice"]
    assert gate.signed_off_by(events, "science-signoff", "2026-10-15T10:10:00Z") == []


@pytest.mark.parametrize(
    ("author", "approvers", "signers", "agent", "ok"),
    [
        ("alice", [], [], False, True),  # an owner's own human change
        ("alice", [], [], True, False),  # agent-written: needs an explicit sign-off
        ("alice", [], ["alice"], True, True),  # the owner signs off the agent's commits
        ("mallory", ["mallory"], [], False, False),  # not an owner
        ("mallory", ["bob"], [], False, True),
    ],
)
def test_gate_decision(author, approvers, signers, agent, ok):
    assert gate.decide({"alice", "bob"}, author, approvers, signers, agent, "science-signoff")[0] is ok


@pytest.mark.parametrize(("status", "ok"), [("pass", True), ("moved", False), ("fail", False)])
def test_gate_main_requires_a_sign_off_and_a_settled_truth_check(status, ok, tmp_path):
    report = tmp_path / "report.json"
    report.write_text(json.dumps({"summary": {"status": status}}))
    codeowners = tmp_path / "CODEOWNERS"
    codeowners.write_text(OWNERS)

    def fake_get(url, token):
        if url.endswith("/approvals"):
            return {"approved_by": []}
        if "/commits" in url:
            return [{"author_email": AGENT}]
        if url.endswith("/versions"):
            return [{"created_at": "2026-10-15T10:00:00Z"}]
        if "/resource_label_events" in url:
            return [{"action": "add", "label": {"name": "science-signoff"},
                     "user": {"username": "alice"}, "created_at": "2026-10-15T10:05:00Z"}]  # fmt: skip
        return {"author": {"username": "alice"}}

    env = {"CI_API_V4_URL": "https://g/api/v4", "CI_PROJECT_ID": "1", "CI_MERGE_REQUEST_IID": "9",
           "SCIENCE_GATE_REPORT": str(report), "SCIENCE_GATE_CODEOWNERS": str(codeowners)}  # fmt: skip
    assert (gate.main(env, get=fake_get) == 0) is ok
