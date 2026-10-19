"""Tests for ci/licence_gate.py and ci/licences_python.py."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import licence_gate as lg  # noqa: E402
import licences_python as lp  # noqa: E402

EXCEPTIONS = Path(__file__).resolve().parent / "licence-exceptions.toml"


@pytest.mark.parametrize(
    ("expression", "ok"),
    [
        ("MIT", True),
        ("MIT License", True),
        ("Apache Software License OR MIT License", True),
        ("(MIT OR Apache-2.0)", True),
        ("MIT AND ISC", True),
        ("Mozilla Public License 2.0 (MPL 2.0)", True),
        ("SIL OPEN FONT LICENSE", True),
        ("GPL-2.0-or-later OR CC-BY-4.0", True),
        ("CC-BY-4.0", False),
        ("MIT AND CC-BY-4.0", False),
        ("Unknown", False),
        ("", False),
    ],
)
def test_osi_expressions(expression, ok):
    assert lg.is_osi(expression) is ok


def test_normalise_maps_every_term():
    assert lg.normalise("BSD License OR Apache Software License") == "BSD-3-Clause OR Apache-2.0"
    assert lg.normalise("3-Clause BSD License") == "BSD-3-Clause"


def _write(tmp_path, py, npm):
    (tmp_path / "py.json").write_text(json.dumps(py))
    (tmp_path / "npm.json").write_text(json.dumps(npm))
    return [tmp_path / "py.json", tmp_path / "npm.json"]


def test_gate_passes_with_reviewed_exceptions_and_fails_otherwise(tmp_path):
    py = [
        {"name": "planetary-computer", "version": "1.0.0", "license": "LICENSE-TEXT", "source": "x"}
    ]
    npm = {
        "MIT": [{"name": "react", "versions": ["19.2.6"]}],
        "CC-BY-4.0": [{"name": "caniuse-lite", "versions": ["1"]}],
    }
    out = tmp_path / "report.md"
    args = ["--exceptions", str(EXCEPTIONS), "--out", str(out)]
    assert lg.main([*map(str, _write(tmp_path, py, npm)), *args]) == 0
    text = out.read_text()
    assert "3 third-party components checked (1 Python, 2 npm): **pass**" in text
    assert "`npm:caniuse-lite` (CC-BY-4.0)" in text

    npm["WTFPL"] = [{"name": "odd-package", "versions": ["0.1"]}]
    assert lg.main([*map(str, _write(tmp_path, py, npm)), *args]) == 1
    assert "`npm:odd-package` 0.1: WTFPL" in out.read_text()


def test_a_gate_that_could_check_nothing_fails(tmp_path, capsys):
    # The licence lists come from the backend and frontend jobs; without them nothing was checked.
    args = ["--exceptions", str(EXCEPTIONS), "--out", str(tmp_path / "r.md")]
    assert lg.main([str(tmp_path / "licences-python.json"), *args]) == 2
    assert "licence lists missing" in capsys.readouterr().err


class _Meta:
    def __init__(self, fields, classifiers=()):
        self._f, self._c = fields, list(classifiers)

    def get(self, key, default=None):
        return self._f.get(key, default)

    def get_all(self, key):
        return self._c if key == "Classifier" else None


class _Dist:
    def __init__(self, fields, classifiers=()):
        self.metadata = _Meta({"Name": "pkg", "Version": "1", **fields}, classifiers)


def test_python_collector_prefers_expression_then_classifiers_then_field():
    assert lp.describe(_Dist({"License-Expression": "MIT", "License": "BSD"}))["license"] == "MIT"
    classified = _Dist(
        {}, ["License :: OSI Approved :: MIT License", "Programming Language :: Python"]
    )
    assert lp.describe(classified) == {
        "name": "pkg",
        "version": "1",
        "license": "MIT License",
        "source": "classifier",
    }
    assert lp.describe(_Dist({"License": "BSD-3-Clause"}))["source"] == "license-field"
    assert (
        lp.describe(_Dist({"License": "Permission is granted\n...long text"}))["license"]
        == "LICENSE-TEXT"
    )
    assert lp.describe(_Dist({}))["license"] == "UNKNOWN"
