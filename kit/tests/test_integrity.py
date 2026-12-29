"""Regression tests for silent passes and the CLI's on-disk contract."""

import json
import math
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from science_gate_kit import __main__ as cli  # noqa: E402
from science_gate_kit import truth  # noqa: E402


@pytest.fixture
def config(tmp_path, monkeypatch):
    module = tmp_path / "audit_score.py"
    module.write_text("def score(x): return x\n", encoding="utf-8")
    monkeypatch.syspath_prepend(str(tmp_path))
    monkeypatch.delitem(sys.modules, "audit_score", raising=False)
    cfg = tmp_path / "science-gate.toml"
    cfg.write_text('scorer = "audit_score:score"\n', encoding="utf-8")
    cases = tmp_path / "truth/cases"
    cases.mkdir(parents=True)
    for stem in ("rain", "sun"):
        (cases / f"{stem}.json").write_text('{"score": 1}', encoding="utf-8")
    return truth.Config.load(cfg)


def test_missing_case_requires_review(config):
    truth.baseline(config)
    (config.root / "truth/cases/rain.json").unlink()
    code, report = truth.check(config)
    assert code == 4
    assert report["summary"]["removed"] == ["rain"]
    assert "rain" in truth.markdown(report)


def test_duplicate_stems_are_ambiguous(config):
    from dataclasses import replace

    nested = config.root / "truth/cases/more"
    nested.mkdir()
    (nested / "sun.json").write_text('{"score": 0}')
    with pytest.raises(ValueError, match="duplicate"):
        truth.baseline(replace(config, cases="truth/cases/**/*.json"))
    assert not config.expectations.exists()


@pytest.mark.parametrize("old,new", [(1e10, 1e10 + 1), (True, 1), (2**60, 2**60 + 1)])
def test_only_absolute_tolerance_applies(old, new):
    assert truth.compare(truth.CaseResult("rain", {"x": new}), {"x": old}, {})


def test_tolerance_boundary_is_inclusive():
    assert not truth.compare(truth.CaseResult("rain", {"x": 1.1}), {"x": 1}, {"x": 0.1})
    assert truth.compare(truth.CaseResult("rain", {"x": 1e-15}), {"x": 0}, {"x": 0})


@pytest.mark.parametrize("value", ["nan", "inf", "-1", "true"])
def test_invalid_tolerance_fails(config, value):
    path = config.root / "science-gate.toml"
    path.write_text(path.read_text() + f"[tolerance]\nscore = {value}\n")
    with pytest.raises(ValueError, match="tolerance"):
        truth.Config.load(path)


@pytest.mark.parametrize("bad", ['{"x":NaN}', '{"x":1e500}', '{"x":1,"x":2}', "[]"])
def test_bad_inputs_do_not_replace_baseline(config, bad):
    truth.baseline(config)
    before = config.expectations.read_bytes()
    (config.root / "truth/cases/sun.json").write_text(bad)
    with pytest.raises(ValueError):
        truth.baseline(config)
    assert config.expectations.read_bytes() == before


def test_invalid_output_cannot_be_approved(config, monkeypatch):
    monkeypatch.setattr(truth, "load_callable", lambda _: lambda x: {"value": math.nan})
    with pytest.raises(ValueError, match="finite"):
        truth.baseline(config)


def test_invariant_requires_boolean():
    with pytest.raises(ValueError, match="boolean"):
        truth.Check("bound", "false", 2, 1)


def test_configuration_failure_replaces_previous_pass(config, capsys):
    truth.baseline(config)
    out = config.root / "reports"
    argv = ["check", "--config", str(config.root / "science-gate.toml"), "--report-dir", str(out)]
    original = sys.path.copy()
    assert cli.main(argv) == 0
    config.expectations.write_text("{")
    assert cli.main(argv) == 1
    assert sys.path == original
    assert json.loads((out / "report.json").read_text())["summary"]["status"] == "error"
    assert "Traceback" not in capsys.readouterr().err


def test_failed_replace_preserves_previous_file(config, monkeypatch):
    truth.baseline(config)
    before = config.expectations.read_bytes()
    (config.root / "truth/cases/sun.json").write_text('{"score": 2}')

    def fail(*args):
        raise OSError("interrupted")

    monkeypatch.setattr(Path, "replace", fail)
    with pytest.raises(OSError, match="interrupted"):
        truth.baseline(config)
    assert config.expectations.read_bytes() == before
    assert set(config.expectations.parent.iterdir()) == {config.expectations, config.root / "truth/cases"}


@pytest.mark.parametrize("outputs", [{}, {"bad": None}, {"x": [1]}, {2: 0.5}])
def test_unusable_scores_fail_closed(config, monkeypatch, outputs):
    monkeypatch.setattr(truth, "load_callable", lambda _: lambda x: outputs)
    with pytest.raises(ValueError):
        truth.baseline(config)
    assert not config.expectations.exists()


def test_invalid_expectation_fails(config):
    config.expectations.write_text('{"cases": {"rain": {"score": null}}}')
    with pytest.raises(ValueError, match="rain"):
        truth.check(config)


def test_overlapping_paths_preserve_inputs(config):
    from dataclasses import replace

    path = config.root / "truth/cases/sun.json"
    before = path.read_bytes()
    with pytest.raises(ValueError, match="outside"):
        truth.baseline(replace(config, expectations=path))
    assert path.read_bytes() == before


def test_markdown_keeps_multiline_values_in_one_row(config):
    truth.baseline(config)
    (config.root / "truth/cases/sun.json").write_text(json.dumps({"score": "r|s\n<tr>"}))
    code, report = truth.check(config)
    assert code == 4
    assert "r&#124;s &lt;tr>" in truth.markdown(report)


def test_baseline_cli_preserves_path(config):
    original = sys.path.copy()
    assert cli.main(["baseline", "--config", str(config.root / "science-gate.toml")]) == 0
    assert sys.path == original
    assert truth.check(config)[0] == 0
