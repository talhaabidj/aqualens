"""Golden cases, approved expectations and invariants for any scoring code (stdlib only).

A *case* is a JSON file of inputs. The adopter's *scorer* turns inputs into outputs (a flat dict of
numbers and strings). *Expectations* are the outputs a person approved, with an absolute tolerance
per numeric output. *Invariants* are checks a reviewer cannot fake: properties the outputs must
have whatever the code does (a probability lies in [0, 1], more rain never lowers a flood index).

Exit codes, the same as AquaLens Earth Truth:

- 0  every invariant holds and every output is within tolerance of its approved value;
- 1  an invariant fails (the science is broken);
- 4  invariants hold but approved values moved: expected on a change that is meant to move scores,
     which then needs a governed re-baseline and a named owner's sign-off.

O(C) scorer calls for C cases; no network.
"""

from __future__ import annotations

import importlib
import json
import math
import tomllib
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

EXIT_PASS, EXIT_BROKEN, EXIT_MOVED = 0, 1, 4
DEFAULT_TOLERANCE = 0.01


@dataclass(frozen=True, slots=True)
class Check:
    """One invariant result."""

    name: str
    passed: bool
    value: float
    limit: float
    detail: str = ""


@dataclass(slots=True)
class CaseResult:
    case: str
    outputs: dict[str, Any]
    checks: list[Check] = field(default_factory=list)
    moved: list[str] = field(default_factory=list)

    @property
    def broken(self) -> bool:
        return any(not c.passed for c in self.checks)


@dataclass(frozen=True, slots=True)
class Config:
    """``science-gate.toml`` in the adopter's repository."""

    root: Path
    scorer: str
    cases: str
    expectations: Path
    invariants: str | None = None
    tolerance: dict[str, float] = field(default_factory=dict)

    @classmethod
    def load(cls, path: Path) -> Config:
        raw = tomllib.loads(path.read_text())
        root = path.resolve().parent
        return cls(
            root=root,
            scorer=raw["scorer"],
            cases=raw.get("cases", "truth/cases/*.json"),
            expectations=root / raw.get("expectations", "truth/expectations.json"),
            invariants=raw.get("invariants"),
            tolerance={k: float(v) for k, v in raw.get("tolerance", {}).items()},
        )


def load_callable(spec: str) -> Callable[..., Any]:
    """``"package.module:function"`` -> the function."""
    module, _, name = spec.partition(":")
    return getattr(importlib.import_module(module), name)  # type: ignore[no-any-return]


def run(config: Config) -> list[CaseResult]:
    """Score every case and run the invariants."""
    scorer = load_callable(config.scorer)
    invariants = load_callable(config.invariants) if config.invariants else None
    results = []
    for path in sorted(config.root.glob(config.cases)):
        inputs = json.loads(path.read_text())
        outputs = dict(scorer(inputs))
        checks = [Check(*c) if not isinstance(c, Check) else c for c in invariants(inputs, outputs)] if invariants else []  # fmt: skip
        results.append(CaseResult(path.stem, outputs, checks))
    if not results:
        raise FileNotFoundError(f"no golden cases match {config.cases!r} under {config.root}")
    return results


def compare(result: CaseResult, expected: dict[str, Any] | None, tolerance: dict[str, float]) -> list[str]:
    """Outputs that moved beyond tolerance from their approved value ("name: old -> new")."""
    if expected is None:
        return ["no approved expectation for this case"]
    moved = []
    for key in sorted(set(expected) | set(result.outputs)):
        old, new = expected.get(key), result.outputs.get(key)
        if isinstance(old, int | float) and isinstance(new, int | float):
            if not math.isclose(old, new, abs_tol=tolerance.get(key, DEFAULT_TOLERANCE) + 1e-12):
                moved.append(f"{key}: {old} -> {new}")
        elif old != new:
            moved.append(f"{key}: {old} -> {new}")
    return moved


def check(config: Config) -> tuple[int, dict[str, Any]]:
    """Run, compare with the approved expectations, and return (exit code, report)."""
    results = run(config)
    approved = json.loads(config.expectations.read_text()) if config.expectations.exists() else {}
    for r in results:
        r.moved = compare(r, approved.get("cases", {}).get(r.case), config.tolerance)
    broken = [r.case for r in results if r.broken]
    moved = [r.case for r in results if r.moved]
    code = EXIT_BROKEN if broken else EXIT_MOVED if moved else EXIT_PASS
    report = {
        "summary": {
            "cases": len(results),
            "broken": broken,
            "moved": moved,
            "status": {EXIT_PASS: "pass", EXIT_BROKEN: "fail", EXIT_MOVED: "moved"}[code],
            "exit_code": code,
        },
        "cases": {
            r.case: {"outputs": r.outputs, "checks": [asdict(c) for c in r.checks], "moved": r.moved}
            for r in results
        },
    }
    return code, report


def baseline(config: Config) -> dict[str, Any]:
    """Approve the current outputs: write them as the expectations (a governed, reviewed step)."""
    results = run(config)
    if any(r.broken for r in results):
        raise ValueError("an invariant fails: fix the science before approving its outputs")
    approved = {"cases": {r.case: r.outputs for r in results}, "tolerance": config.tolerance}
    config.expectations.parent.mkdir(parents=True, exist_ok=True)
    config.expectations.write_text(json.dumps(approved, indent=2, sort_keys=True) + "\n")
    return approved


def markdown(report: dict[str, Any]) -> str:
    """The before/after table a reviewer reads in the merge request."""
    s = report["summary"]
    verdict = {
        "pass": "✅ every invariant holds; no approved value moved",
        "moved": "🟡 invariants hold; approved values moved: a governed re-baseline is due",
        "fail": "❌ an invariant fails",
    }[s["status"]]
    lines = [f"### Science gate\n\n**{verdict}** ({s['cases']} golden cases)\n",
             "| case | invariants | moved |", "|---|---|---|"]  # fmt: skip
    for case, r in report["cases"].items():
        failed = [c["name"] for c in r["checks"] if not c["passed"]]
        inv = "❌ " + ", ".join(failed) if failed else f"✅ {len(r['checks'])}"
        lines.append(f"| {case} | {inv} | {'; '.join(r['moved']) or '—'} |")
    return "\n".join(lines) + "\n"
