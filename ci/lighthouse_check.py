"""Budgets for the Lighthouse reports written by ci/lighthouse.sh (desktop preset, CI stack).

Every page must keep largest contentful paint at or under 2.5 s and cumulative layout shift at or
under 0.1, the "good" thresholds of Google's Core Web Vitals. Total blocking time and the category
scores are reported, not enforced. Writes ``summary.md`` and ``metrics.txt`` (GitLab metrics report)
beside the reports and exits 1 when a page breaks a budget.

Usage: python ci/lighthouse_check.py [reports/lighthouse]
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

LCP_MS = 2500.0
CLS = 0.1


def read(path: Path) -> dict[str, Any]:
    lhr = json.loads(path.read_text())

    def value(audit: str) -> float:
        return float(lhr["audits"][audit]["numericValue"])

    def score(category: str) -> int | None:
        found = lhr.get("categories", {}).get(category)
        return None if not found or found.get("score") is None else round(found["score"] * 100)

    return {
        "page": path.stem,
        "lcp_ms": value("largest-contentful-paint"),
        "cls": value("cumulative-layout-shift"),
        "tbt_ms": value("total-blocking-time"),
        "performance": score("performance"),
        "accessibility": score("accessibility"),
        "best_practices": score("best-practices"),
    }


def broken(rows: list[dict[str, Any]]) -> list[str]:
    out = []
    for r in rows:
        if r["lcp_ms"] > LCP_MS:
            out.append(f"{r['page']}: LCP {r['lcp_ms'] / 1000:.2f} s > 2.5 s")
        if r["cls"] > CLS:
            out.append(f"{r['page']}: CLS {r['cls']:.3f} > 0.1")
    return out


def summary(rows: list[dict[str, Any]], problems: list[str]) -> str:
    lines = [
        "### Lighthouse (desktop preset, CI stack)",
        "",
        "| Page | LCP | CLS | TBT | Performance | Accessibility | Best practices |",
        "|---|---|---|---|---|---|---|",
        *(
            f"| {r['page']} | {r['lcp_ms'] / 1000:.2f} s | {r['cls']:.3f} | {r['tbt_ms']:.0f} ms | "
            f"{r['performance']} | {r['accessibility']} | {r['best_practices']} |"
            for r in rows
        ),
        "",
        (
            f"**Budget broken:** {'; '.join(problems)}"
            if problems
            else "Every page within budget (LCP ≤ 2.5 s, CLS ≤ 0.1)."
        ),
    ]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    folder = Path((argv or sys.argv[1:] or ["reports/lighthouse"])[0])
    files = sorted(folder.glob("*.json"))
    if not files:
        print("no Lighthouse reports; nothing to check")
        return 0
    rows = [read(f) for f in files]
    problems = broken(rows)
    text = summary(rows, problems)
    (folder / "summary.md").write_text(text)
    (folder / "metrics.txt").write_text(
        "".join(
            f"lighthouse_{r['page']}_lcp_ms {r['lcp_ms']:.0f}\n"
            f"lighthouse_{r['page']}_cls {r['cls']:.3f}\n"
            f"lighthouse_{r['page']}_performance {r['performance']}\n"
            for r in rows
        )
    )
    print(text)
    return 1 if problems else 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
