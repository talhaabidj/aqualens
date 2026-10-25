"""The guards, tested by breaking them: a report of mutmut's run over ci/'s four checks.

``ci/duo_policy.py``, ``ci/goahead_guard.py``, ``ci/agent_notes.py`` and ``ci/main_health.py`` are the
code that stands between an agent and the repository. Their tests say they work; mutation testing says
how well the tests would notice if they stopped: mutmut (``ci/pyproject.toml``) rewrites each check one
small change at a time (an operator flipped, a constant moved, a branch removed) and runs the check's
tests against every mutant. A mutant the tests fail is **killed**; one they pass is **survived**, a
change the tests would let through.

This script reads mutmut's results (``mutmut results --all true``) and writes ``summary.md``,
``report.json`` and ``metrics.txt``. It fails (exit 1) when a check's killed share falls under its
floor, which is the share measured when the floor was set, less five points, so the tests may not
quietly get weaker. The survivors are listed by check, so a reader can see what the tests do not
catch; many are equivalent mutants or message wording, some are gaps.

Usage: python ci/mutation_report.py <results.txt> [report-dir]
"""

from __future__ import annotations

import json
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

# Killed share each check must keep: the first CI run (25 October 2026, job 17445956851) less 5 points.
FLOORS = {
    "duo_policy": 0.78,  # measured 83 % (590 of 715)
    "goahead_guard": 0.71,  # 77 % (338 of 441)
    "agent_notes": 0.51,  # 56 % (523 of 926; 177 mutants sit in network code no test reaches)
    "main_health": 0.56,  # 61 % (324 of 530)
}
LINE = re.compile(
    # Methods are named with the letter ǁ (xǁSourcesǁjob__mutmut_1): anything up to __mutmut_N is the name.
    r"^\s*(?P<module>[A-Za-z0-9_.]+?)\.(?P<mutant>x\S*?__mutmut_\d+): (?P<status>[\w ]+?)\s*$"
)


def parse(text: str) -> dict[str, dict[str, int]]:
    """Per module: counts by status (killed, survived, timeout, suspicious, skipped, no tests)."""
    counts: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for line in text.splitlines():
        m = LINE.match(line)
        if m:
            counts[m.group("module")][m.group("status").strip()] += 1
    return {k: dict(v) for k, v in counts.items()}


def survivors(text: str) -> dict[str, list[str]]:
    out: dict[str, list[str]] = defaultdict(list)
    for line in text.splitlines():
        m = LINE.match(line)
        if m and m.group("status").strip() == "survived":
            out[m.group("module")].append(m.group("mutant"))
    return dict(out)


def judge(counts: dict[str, dict[str, int]]) -> tuple[list[dict[str, Any]], list[str]]:
    rows, problems = [], []
    for module, by_status in sorted(counts.items()):
        total = sum(by_status.values())
        killed = by_status.get("killed", 0)
        share = killed / total if total else 0.0
        floor = FLOORS.get(module)
        rows.append(
            {
                "module": module,
                "total": total,
                "killed": killed,
                "survived": by_status.get("survived", 0),
                "timeout": by_status.get("timeout", 0),
                "other": total
                - killed
                - by_status.get("survived", 0)
                - by_status.get("timeout", 0),
                "killed_share": round(share, 3),
                "floor": floor,
            }
        )
        if floor is not None and share < floor:
            problems.append(
                f"{module}: {killed} of {total} killed ({100 * share:.0f} %) is under the floor of {100 * floor:.0f} %"
            )
    for module in FLOORS:
        if module not in counts:
            problems.append(f"{module}: no mutants were run")
    return rows, problems


def markdown(
    rows: list[dict[str, Any]], problems: list[str], by_module: dict[str, list[str]]
) -> str:
    total = sum(r["total"] for r in rows)
    killed = sum(r["killed"] for r in rows)
    lines = [
        "### The guards, tested by breaking them (mutmut)",
        "",
        f"**{killed} of {total} mutants killed** across the four checks. A killed mutant is a change to a "
        "check that its tests noticed; a survivor is one they would let through; a mutant with no tests sits on "
        "a line no test reaches, which is the same gap by another name.",
        "",
        "| Check | Mutants | Killed | Survived | Timeout | No tests / other | Killed share | Floor |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        floor = f"{100 * r['floor']:.0f} %" if r["floor"] is not None else "none"
        lines.append(
            f"| `{r['module']}` | {r['total']} | {r['killed']} | {r['survived']} | {r['timeout']} | "
            f"{r['other']} | {100 * r['killed_share']:.0f} % | {floor} |"
        )
    lines += [
        "",
        (
            "**Under the floor:** " + "; ".join(problems)
            if problems
            else "Every check holds its floor."
        ),
    ]
    lines += [
        "",
        "<details><summary>Survivors by check (what the tests do not catch)</summary>",
        "",
    ]
    for module, names in sorted(by_module.items()):
        lines.append(
            f"- `{module}` ({len(names)}): "
            + ", ".join(f"`{n}`" for n in names[:60])
            + (" …" if len(names) > 60 else "")
        )
    lines += ["", "</details>"]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    if not args:
        print(__doc__.split("Usage:")[-1].strip())
        return 2
    text = Path(args[0]).read_text(encoding="utf-8")
    out = Path(args[1]) if len(args) > 1 else Path("reports/mutation")
    out.mkdir(parents=True, exist_ok=True)
    counts = parse(text)
    rows, problems = judge(counts)
    by_module = survivors(text)
    (out / "report.json").write_text(
        json.dumps({"checks": rows, "problems": problems, "survivors": by_module}, indent=2) + "\n"
    )
    summary = markdown(rows, problems, by_module)
    (out / "summary.md").write_text(summary)
    (out / "metrics.txt").write_text(
        "".join(
            f"mutation_{r['module']}_killed {r['killed']}\nmutation_{r['module']}_total {r['total']}\n"
            for r in rows
        )
    )
    print(summary)
    return 1 if problems else 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
