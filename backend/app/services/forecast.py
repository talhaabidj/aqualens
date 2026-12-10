"""What the next sample is likely to be, said with its measured reliability.

AquaLens does not fit a forecast model. The only honest statement about next week is persistence:
the last clear look, carried forward, with how often that guess was right where it was checked
(app.science.forecast_backtest on the NOAA survey) and, where this water body has lab samples of
its own, how often it was right here. Both rates sit beside the guess, never behind it.
"""

from __future__ import annotations

import math
from datetime import timedelta
from typing import Any

from app.models.lab_sample import LabSample
from app.models.session import MonitoringSession
from app.science.forecast_backtest import MAX_GAP, MIN_GAP
from app.services.lab_samples import who_band

BAND_WORD = {
    "below alert level 1": "below the WHO alert levels",
    "alert level 1": "at WHO alert level 1",
    "alert level 2": "at WHO alert level 2",
}


def latest_look(sessions: list[MonitoringSession]) -> MonitoringSession | None:
    """The newest completed look that carries a chlorophyll estimate."""
    looks = [
        s
        for s in sessions
        if s.scene_capture_date is not None and (s.quality or {}).get("chla_ug_l") is not None
    ]
    return max(looks, key=lambda s: s.scene_capture_date, default=None)  # type: ignore[arg-type]


def own_check(samples: list[LabSample], sessions: list[MonitoringSession]) -> dict[str, Any]:
    """Persistence checked on this water body's own lab samples: for each sample, the newest look
    MIN_GAP to MAX_GAP days before it; a hit when the look's WHO band is the sample's."""
    looks = sorted(
        (
            s
            for s in sessions
            if s.scene_capture_date is not None and (s.quality or {}).get("chla_ug_l") is not None
        ),
        key=lambda s: s.scene_capture_date,  # type: ignore[arg-type, return-value]
    )
    pairs = hits = 0
    for sample in samples:
        before = [
            s
            for s in looks
            if timedelta(days=MIN_GAP)
            <= sample.sampled_at - s.scene_capture_date  # type: ignore[operator]
            <= timedelta(days=MAX_GAP)
        ]
        if not before:
            continue
        look = before[-1]
        pairs += 1
        hits += who_band(float((look.quality or {})["chla_ug_l"])) == who_band(sample.chla_ug_l)
    return {"pairs": pairs, "hits": hits, "rate": round(hits / pairs, 3) if pairs else None}


def chla_text(value: float) -> str:
    """Tenths, rounded down, without a trailing ".0": the figure stays on the same side of the
    12 and 24 µg/L lines as the band named beside it (11.5 is not "about 12" and "below 12")."""
    tenths = math.floor(value * 10 + 1e-9) / 10
    return f"{tenths:.0f}" if tenths.is_integer() else f"{tenths:.1f}"


def statement(
    look: MonitoringSession | None, check: dict[str, Any] | None, own: dict[str, Any]
) -> str:
    """One or two sentences a reader can act on, with the reliability in the same breath."""
    if look is None:
        return "No forecast: there is no completed look with a chlorophyll estimate yet."
    chla = float((look.quality or {})["chla_ug_l"])
    band = BAND_WORD[who_band(chla)]
    when = look.scene_capture_date.date().isoformat()  # type: ignore[union-attr]
    text = (
        f"If nothing changes, the next sample is most likely {band} "
        f"(about {chla_text(chla)} µg/L at the last look, {when})."
    )
    p = (check or {}).get("persistence") or {}
    lp = (check or {}).get("lab_persistence") or {}
    if p.get("rate") is not None and lp.get("rate") is not None:
        text += (
            f" That guess was right {p['rate'] * 100:.0f} % of the time on NOAA's Lake Erie survey;"
            f" a lab's own last result, {lp['rate'] * 100:.0f} %."
        )
    if own["pairs"]:
        text += (
            f" Here, it was right {own['hits']} of {own['pairs']} times against your own samples."
        )
    return text


def forecast(
    samples: list[LabSample], sessions: list[MonitoringSession], check: dict[str, Any] | None
) -> dict[str, Any]:
    look = latest_look(sessions)
    own = own_check(samples, sessions)
    latest = None
    if look is not None:
        chla = float((look.quality or {})["chla_ug_l"])
        latest = {
            "session_id": look.id,
            "captured_at": look.scene_capture_date,
            "chla_ug_l": chla,
            "band": who_band(chla),
        }
    return {
        "latest": latest,
        "statement": statement(look, check, own),
        "check": check,
        "own": own,
        "window_days": [MIN_GAP, MAX_GAP],
    }
