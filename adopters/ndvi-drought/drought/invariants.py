"""Checks a reviewer cannot fake: properties every drought score must have."""

from __future__ import annotations

import math
from typing import Any

from drought.vci import score

SEVERITY = {"none": 0, "mild": 1, "moderate": 2, "severe": 3, "extreme": 4, "no data": -1}


def check(inputs: dict[str, Any], outputs: dict[str, Any]) -> list[tuple[str, bool, float, float, str]]:
    out = []
    v = outputs["vci_median"]
    out.append(("vci_in_range", math.isnan(v) or 0.0 <= v <= 100.0, v, 100.0, "median VCI lies in [0, 100]"))
    greener = dict(inputs, ndvi=[n + 0.05 for n in inputs["ndvi"]])
    after = score(greener)
    worse = SEVERITY[after["class"]] > SEVERITY[outputs["class"]]
    out.append(("greener_never_drier", not worse, float(SEVERITY[after["class"]]),
                float(SEVERITY[outputs["class"]]), "+0.05 NDVI everywhere never raises the drought class"))  # fmt: skip
    best = score(dict(inputs, ndvi=list(inputs["ndvi_max"])))
    ok = best["class"] in {"none", "no data"}
    out.append(("record_greenness_is_no_drought", ok, best["vci_median"], 40.0,
                "NDVI at its multi-year maximum is never drought"))  # fmt: skip
    return out
