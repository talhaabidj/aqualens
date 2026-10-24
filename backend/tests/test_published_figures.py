"""Every figure the README, JUDGES.md and the risk model page publish about the science is recomputed
here from the frozen truth data (Earth Truth scenes, NOAA and GLORIA match-ups, the v1.1.0 ledger) and
compared with the text. A page that states a different number fails the backend job.

Why: on 24 October three "before" figures on the README were found to be wrong (they came from a
different measurement than the text claimed). A number that is published must be pinned to the data it
came from, and a change in the data must change the text or fail.

Each claim is a regular expression with one capture group per figure, the files it must appear in, and
the expected figures computed from the data. Whitespace in the pages is normalised first, so a sentence
wrapped over two lines still matches.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PAGES = {
    "README.md": ROOT / "README.md",
    "JUDGES.md": ROOT / "JUDGES.md",
    "docs/risk_model.md": ROOT / "docs" / "risk_model.md",
}


def _text(name: str) -> str:
    return " ".join(PAGES[name].read_text(encoding="utf-8").split())


def _pct(x: float) -> str:
    return str(round(100 * x))


@pytest.fixture(scope="module")
def figures() -> dict[str, tuple[str, ...]]:
    """The published figures, recomputed from the frozen data."""
    import json

    from app.science import earth_truth, gloria, noaa

    results, cross = earth_truth.run()
    checks = sum(len(r.invariants) for r in results.values()) + len(cross)

    rows = noaa.evaluate()
    summary = noaa.summarise(rows)
    risk = summary["overall"]["risk_level"]
    first = summary["sample_first"]
    budget = first["budget"]
    saved_usd = round((budget["random"] - budget["aqualens"]) * first["usd_per_sample"])

    g_rows = gloria.evaluate()
    g = gloria.summarise(g_rows)
    g_risk = g["overall"]["risk_level"]

    ledger = json.loads((ROOT / "backend" / "ledgers" / "v1.1.0.json").read_text(encoding="utf-8"))[
        "counts"
    ]

    return {
        "scenes": (str(len(results)),),
        "checks": (str(checks),),
        "noaa_n": (str(len(rows)),),
        "who_band_and_flagged": (
            _pct(risk["who_band_agreement"]),
            str(risk["of_those_flagged_medium_or_high"]),
            str(risk["alert_level_1_or_above"]),
        ),
        "false_alarms": (
            str(risk["of_those_flagged_medium_or_high_anyway"]),
            str(risk["below_alert_level_1"]),
        ),
        "precision_recall": (_pct(risk["alert_precision"]), _pct(risk["alert_recall"])),
        "worst_station": (
            _pct(first["top_pick_is_worst"]["rate"]),
            _pct(first["random_pick_is_worst"]),
        ),
        "budget": (str(budget["aqualens"]), str(budget["random"])),
        "saved_usd": (str(saved_usd),),
        "gloria_n": (str(len(g_rows)),),
        "gloria_countries": (str(len(g["countries"])),),
        "gloria_rho": (f"{g['overall']['spearman_rho']:.2f}",),
        "gloria_flagged": (
            str(g_risk["of_those_flagged_medium_or_high"]),
            str(g_risk["alert_level_1_or_above"]),
            str(g_risk["of_those_flagged_medium_or_high_anyway"]),
            str(g_risk["below_alert_level_1"]),
            _pct(g_risk["alert_precision"]),
            _pct(g_risk["alert_recall"]),
        ),
        "ledger": (
            str(ledger["merge_requests"]),
            str(ledger["agents_started"]),
            str(ledger["agent_commits"]),
        ),
    }


# (claim, pattern with one group per figure, pages it must appear in)
CLAIMS = [
    ("scenes", r"(\d+) real (?:Sentinel-2 )?scenes", ("README.md", "JUDGES.md")),
    ("checks", r"(?<!of )\b(\d+) physics checks", ("README.md", "JUDGES.md")),
    (
        "noaa_n",
        r"\((\d+) lab samples\)|\(NOAA, (\d+) lab samples\)|On (\d+) NOAA GLERL",
        ("README.md", "JUDGES.md", "docs/risk_model.md"),
    ),
    ("who_band_and_flagged", r"\*\*(\d+) %; (\d+) of (\d+) flagged\*\*", ("README.md",)),
    (
        "who_band_and_flagged",
        r"WHO band (\d+) % of the time \(\d+ % for the weighted indices alone\), (\d+) of (\d+) samples at alert level 1 or above are flagged",
        ("docs/risk_model.md",),
    ),
    ("false_alarms", r"false alarms stated \((\d+) of (\d+)\)", ("README.md",)),
    (
        "false_alarms",
        r"(\d+) of the (\d+) samples below alert level 1 are flagged medium or high",
        ("docs/risk_model.md",),
    ),
    ("precision_recall", r"that is (\d+) % precision and (\d+) % recall", ("docs/risk_model.md",)),
    ("worst_station", r"\*\*(\d+) % of survey days\*\* \(random (\d+) %\)", ("README.md",)),
    ("budget", r"\*\*(\d+) lab samples a day instead of (\d+)\*\*", ("README.md",)),
    ("saved_usd", r"about US\$(\d+) saved a survey day", ("README.md",)),
    (
        "gloria_n",
        r"(\d+) GLORIA (?:lab chlorophyll-a )?samples",
        ("README.md", "JUDGES.md", "docs/risk_model.md"),
    ),
    (
        "gloria_countries",
        r"GLORIA (?:lab chlorophyll-a )?samples from (?:lakes and rivers in )?(\d+) countries",
        ("README.md", "JUDGES.md", "docs/risk_model.md"),
    ),
    ("gloria_rho", r"\u03c1 (\d\.\d\d), weaker", ("README.md",)),
    ("gloria_rho", r"\(\u03c1 = (\d\.\d\d), 95 % CI", ("docs/risk_model.md",)),
    (
        "gloria_flagged",
        r"(\d+) of (\d+) samples at alert level 1 or above are flagged, and (\d+) of the (\d+) below it are flagged too \((\d+) % precision, (\d+) % recall\)",
        ("docs/risk_model.md",),
    ),
    (
        "ledger",
        r"(\d+) merge requests, (\d+) agent runs(?:,| and) (\d+) agent commits",
        ("README.md", "JUDGES.md"),
    ),
]


@pytest.mark.parametrize(
    ("claim", "pattern", "pages"), CLAIMS, ids=[f"{c}:{p[0]}" for c, _, p in CLAIMS]
)
def test_published_figure_matches_the_data(figures, claim, pattern, pages):
    expected = figures[claim]
    for page in pages:
        matches = list(re.finditer(pattern, _text(page)))
        assert matches, f"{page} no longer states the {claim} figure (pattern {pattern!r})"
        for m in matches:
            stated = tuple(g for g in m.groups() if g is not None)
            assert (
                stated == expected
            ), f"{page} states {stated} for {claim}; the data gives {expected}: {m.group(0)!r}"
