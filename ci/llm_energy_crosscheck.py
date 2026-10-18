"""LLM energy by a second, independent method: EcoLogits beside Google's per-prompt figure.

AquaLens charges each Gemini call Google's published median prompt energy, 0.24 Wh (0.06-1.0 Wh;
Google 2025, arXiv 2508.15734), because Google discloses nothing per call. EcoLogits (GenAI Impact,
LCA-based, MPL-2.0) instead estimates each call from its model, its output tokens and its latency.
This script runs EcoLogits on the recorded calls of the measured assessments
(docs/green-data/llm-calls-2026-10.json) and prints both, per call and per assessment, so the
footprint's largest term is bracketed by two methods instead of resting on one.

Usage: pip install ecologits==0.11.2; python ci/llm_energy_crosscheck.py [calls.json] [out.md]
"""

from __future__ import annotations

import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

GOOGLE_WH = (0.06, 0.24, 1.0)  # low, median, high per prompt (Google 2025)
ECOLOGITS = "0.11.2"


def ecologits_wh(call: dict[str, Any]) -> tuple[float, float]:  # pragma: no cover - needs ecologits
    from ecologits.tracers.utils import llm_impacts

    impacts = llm_impacts(
        provider="google_genai",
        model_name=call["model"],
        output_token_count=int(call["tokens_out"]),
        request_latency=float(call["latency_s"]) or 1.0,
    )
    energy = impacts.energy.value  # kWh: a RangeValue (min, max) or a float
    low, high = (energy.min, energy.max) if hasattr(energy, "min") else (energy, energy)
    return low * 1000.0, high * 1000.0


def summarise(doc: dict[str, Any], estimate=ecologits_wh) -> str:
    per_model: dict[str, list[tuple[float, float]]] = defaultdict(list)
    per_assessment: list[tuple[int, float, float]] = []
    for a in doc["assessments"]:
        lows, highs = [], []
        for call in a["calls"]:
            low, high = estimate(call)
            per_model[call["model"]].append((low, high))
            lows.append(low)
            highs.append(high)
        per_assessment.append((len(a["calls"]), sum(lows), sum(highs)))
    lines = [
        f"### Gemini energy per call: EcoLogits {ECOLOGITS} beside Google's per-prompt figure",
        "",
        "| Model | Calls | EcoLogits per call (median of low–high) | Google per prompt |",
        "|---|---|---|---|",
    ]
    for model, ranges in sorted(per_model.items()):
        low = statistics.median(r[0] for r in ranges)
        high = statistics.median(r[1] for r in ranges)
        lines.append(
            f"| {model} | {len(ranges)} | {low:.3f}–{high:.3f} Wh | "
            f"{GOOGLE_WH[1]} Wh ({GOOGLE_WH[0]}–{GOOGLE_WH[2]}) |"
        )
    calls = [n for n, _, _ in per_assessment]
    eco_low = statistics.median(lo for _, lo, _ in per_assessment)
    eco_high = statistics.median(hi for _, _, hi in per_assessment)
    google = statistics.median(n * GOOGLE_WH[1] for n in calls)
    lines += [
        "",
        f"Per assessment ({len(per_assessment)} measured, median {statistics.median(calls):g} "
        f"calls): EcoLogits {eco_low:.2f}–{eco_high:.2f} Wh, Google's median "
        f"{google:.2f} Wh ({statistics.median(n * GOOGLE_WH[0] for n in calls):.2f}–"
        f"{statistics.median(n * GOOGLE_WH[2] for n in calls):.2f}).",
    ]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:  # pragma: no cover - needs ecologits
    args = argv if argv is not None else sys.argv[1:]
    src = Path(args[0] if args else "docs/green-data/llm-calls-2026-10.json")
    text = summarise(json.loads(src.read_text()))
    if len(args) > 1:
        Path(args[1]).write_text(text)
    print(text)
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
