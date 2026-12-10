"""Budgets for the Lighthouse reports written by ci/lighthouse.sh (desktop preset, CI stack).

Every page must keep largest contentful paint at or under 2.5 s and cumulative layout shift at or
under 0.1, the "good" thresholds of Google's Core Web Vitals, and transfer at most 1.0 MB on a first
visit (Lighthouse's total byte weight). Each page's carbon per first view is reported with the
Sustainable Web Design Model v4 (data centre, network and user device, operational and embodied, on
the model's global grid). Total blocking time and the category scores are reported, not enforced.
Writes ``summary.md`` and ``metrics.txt`` (GitLab metrics report)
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
TOTAL_BYTES = 1_000_000
# Sustainable Web Design Model v4 (sustainablewebdesign.org): kWh per GB for data centres (0.055
# operational + 0.012 embodied), networks (0.059 + 0.013) and user devices (0.080 + 0.081), on the
# global grid of 494 g CO2e/kWh (Ember). A first visit: nothing cached, every ratio 1.
SWDM_KWH_PER_GB = 0.055 + 0.012 + 0.059 + 0.013 + 0.080 + 0.081
SWDM_GRID_G_PER_KWH = 494.0


def co2e_mg_per_view(total_bytes: float) -> float:
    return total_bytes / 1e9 * SWDM_KWH_PER_GB * SWDM_GRID_G_PER_KWH * 1000.0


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
        "bytes": value("total-byte-weight"),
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
        if r["bytes"] > TOTAL_BYTES:
            out.append(f"{r['page']}: {r['bytes'] / 1e6:.2f} MB transferred > 1.0 MB")
    return out


def summary(rows: list[dict[str, Any]], problems: list[str]) -> str:
    lines = [
        "### Lighthouse (desktop preset, CI stack)",
        "",
        "| Page | LCP | CLS | TBT | Transfer | CO2e per first view (SWDM v4) | Performance | Accessibility | Best practices |",
        "|---|---|---|---|---|---|---|---|---|",
        *(
            f"| {r['page']} | {r['lcp_ms'] / 1000:.2f} s | {r['cls']:.3f} | {r['tbt_ms']:.0f} ms | "
            f"{r['bytes'] / 1e6:.2f} MB | {co2e_mg_per_view(r['bytes']):.0f} mg | "
            f"{r['performance']} | {r['accessibility']} | {r['best_practices']} |"
            for r in rows
        ),
        "",
        (
            f"**Budget broken:** {'; '.join(problems)}"
            if problems
            else "Every page within budget (LCP ≤ 2.5 s, CLS ≤ 0.1, transfer ≤ 1.0 MB)."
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
            f"lighthouse_{r['page']}_bytes {r['bytes']:.0f}\n"
            f"lighthouse_{r['page']}_co2e_mg_per_view {co2e_mg_per_view(r['bytes']):.1f}\n"
            for r in rows
        )
    )
    print(text)
    return 1 if problems else 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
