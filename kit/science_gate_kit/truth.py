"""Golden cases, approved expectations and invariants for any scoring code (stdlib only).

A *case* is a JSON file of inputs. The adopter's *scorer* turns inputs into outputs (a flat dict of
finite numbers, strings and booleans). *Expectations* are the outputs a person approved, with an absolute tolerance
per numeric output. *Invariants* are domain-specific checks: properties the outputs must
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
import tempfile
import tomllib
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from fractions import Fraction
from pathlib import Path
from typing import Any

EXIT_PASS, EXIT_BROKEN, EXIT_MOVED = 0, 1, 4
DEFAULT_TOLERANCE = 0.01


def _number(value: Any) -> bool:
    return (isinstance(value, int) and not isinstance(value, bool)) or (
        isinstance(value, float) and math.isfinite(value)
    )


def _unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """Reject ambiguous objects in one pass over their keys."""
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key {key!r}")
        result[key] = value
    return result


def _finite(token: str) -> float:
    value = float(token)
    if not math.isfinite(value):
        raise ValueError(f"expected a finite number, got {token}")
    return value


def _read(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(
            path.read_text(encoding="utf-8"),
            object_pairs_hook=_unique,
            parse_constant=_finite,
            parse_float=_finite,
        )
    except ValueError as exc:
        raise ValueError(f"{path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"{path}: expected a JSON object")
    return data


def write_atomic(path: Path, text: str) -> None:
    """Replace a single file only after writing and closing it successfully. O(bytes)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    pending: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8", delete=False) as tmp:
            pending = Path(tmp.name)
            tmp.write(text)
        pending.replace(path)
    finally:
        if pending is not None:
            pending.unlink(missing_ok=True)


def _validate_outputs(case: str, outputs: Any) -> None:
    """Validate the flat output contract in O(number of fields)."""
    if not isinstance(outputs, dict) or not outputs:
        raise ValueError(f"{case}: expected a nonempty output object")
    for key, value in outputs.items():
        if not isinstance(key, str) or not (isinstance(value, (str, bool)) or _number(value)):
            raise ValueError(f"{case}: {key!r} must be a finite number, string or boolean")


@dataclass(frozen=True, slots=True)
class Check:
    """One invariant result."""

    name: str
    passed: bool
    value: float
    limit: float
    detail: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.passed, bool):
            raise ValueError(f"{self.name}: passed must be a boolean")
        if not _number(self.value) or not _number(self.limit):
            raise ValueError(f"{self.name}: value and limit must be finite numbers")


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
        raw = tomllib.loads(path.read_text(encoding="utf-8"))
        tolerance = raw.get("tolerance", {})
        if not isinstance(tolerance, dict):
            raise ValueError("tolerance must be a table")
        for key, value in tolerance.items():
            if not _number(value) or value < 0:
                raise ValueError(f"tolerance for {key!r} must be finite and nonnegative")
        root = path.resolve().parent
        return cls(
            root=root,
            scorer=raw["scorer"],
            cases=raw.get("cases", "truth/cases/*.json"),
            expectations=root / raw.get("expectations", "truth/expectations.json"),
            invariants=raw.get("invariants"),
            tolerance=tolerance,
        )


def load_callable(spec: str) -> Callable[..., Any]:
    """``"package.module:function"`` -> the function."""
    module, _, name = spec.partition(":")
    return getattr(importlib.import_module(module), name)  # type: ignore[no-any-return]


def run(config: Config) -> list[CaseResult]:
    """Sort C paths in O(C log C), then score each input once."""
    scorer = load_callable(config.scorer)
    invariants = load_callable(config.invariants) if config.invariants else None
    results = []
    seen: set[str] = set()
    for path in sorted(config.root.glob(config.cases)):
        if path.resolve() == config.expectations.resolve():
            raise ValueError("expectations must be outside the case glob")
        if path.stem in seen:
            raise ValueError(f"duplicate case name {path.stem!r}")
        seen.add(path.stem)
        inputs = _read(path)
        outputs = scorer(inputs)
        _validate_outputs(path.stem, outputs)
        checks = []
        if invariants:
            for item in invariants(inputs, outputs.copy()):
                checks.append(item if isinstance(item, Check) else Check(*item))
        results.append(CaseResult(path.stem, outputs, checks))
    if not results:
        raise FileNotFoundError(f"no golden cases match {config.cases!r} under {config.root}")
    return results


def compare(result: CaseResult, expected: dict[str, Any] | None, tolerance: dict[str, float]) -> list[str]:
    """Compare K keys in deterministic order, O(K log K) for bounded-size numbers."""
    if expected is None:
        return ["no approved expectation for this case"]
    moved = []
    for key in sorted(set(expected) | set(result.outputs)):
        old, new = expected.get(key), result.outputs.get(key)
        if isinstance(old, bool) != isinstance(new, bool):
            changed = True
        elif old == new:
            continue
        elif _number(old) and _number(new):
            # Compare decimal representations exactly at the inclusive boundary.
            delta = abs(Fraction(str(old)) - Fraction(str(new)))
            changed = delta > Fraction(str(tolerance.get(key, DEFAULT_TOLERANCE)))
        else:
            changed = True
        if changed:
            moved.append(f"{key}: {old} -> {new}")
    return moved


def check(config: Config) -> tuple[int, dict[str, Any]]:
    """Run, compare with the approved expectations, and return (exit code, report)."""
    results = run(config)
    approved = _read(config.expectations).get("cases") if config.expectations.exists() else {}
    if not isinstance(approved, dict):
        raise ValueError("expectations must contain a cases object")
    for case, outputs in approved.items():
        _validate_outputs(case, outputs)
    removed = sorted(approved.keys() - {r.case for r in results})
    for r in results:
        r.moved = compare(r, approved.get(r.case), config.tolerance)
    broken = [r.case for r in results if r.broken]
    moved = [r.case for r in results if r.moved]
    code = EXIT_BROKEN if broken else EXIT_MOVED if moved or removed else EXIT_PASS
    report = {
        "summary": {
            "cases": len(results),
            "broken": broken,
            "moved": moved,
            "removed": removed,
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
    """Write candidate expectations for a separate human review."""
    results = run(config)
    if any(r.broken for r in results):
        raise ValueError("an invariant fails: fix the science before approving its outputs")
    approved = {"cases": {r.case: r.outputs for r in results}, "tolerance": config.tolerance}
    write_atomic(config.expectations, json.dumps(approved, indent=2, sort_keys=True, allow_nan=False) + "\n")
    return approved


def _cell(text: str) -> str:
    return " ".join(text.splitlines()).replace("|", "&#124;").replace("<", "&lt;")


def markdown(report: dict[str, Any]) -> str:
    """The before/after table a reviewer reads in the merge request."""
    s = report["summary"]
    verdict = {
        "pass": "✅ every invariant holds; no approved value moved",
        "moved": "🟡 invariants hold but cases or values changed. Review the differences",
        "fail": "❌ an invariant fails",
    }[s["status"]]
    lines = [f"### Science gate\n\n**{verdict}** ({s['cases']} golden cases)\n",
             "| case | invariants | moved |", "|---|---|---|"]  # fmt: skip
    for case, r in report["cases"].items():
        failed = [c["name"] for c in r["checks"] if not c["passed"]]
        inv = "❌ " + ", ".join(failed) if failed else f"✅ {len(r['checks'])}"
        changes = "; ".join(r["moved"]) or "—"
        lines.append(f"| {_cell(case)} | {_cell(inv)} | {_cell(changes)} |")
    for case in s.get("removed", []):
        lines.append(f"| {_cell(case)} | — | case removed |")
    return "\n".join(lines) + "\n"
