"""A water body's satellite trend: one clear look per month, scored with the production science.

Each month takes its clearest Sentinel-2 L2A scene with a clear view of the water (cloud mask,
confidence), scores it with the same hazard as an assessment, and reports the score, level,
estimated chlorophyll-a and confidence. Months with no clear view are reported as gaps, never
filled.

Why Sentinel-2 L2A and not HLS (Harmonized Landsat Sentinel-2): HLS reflectance is bandpass- and
BRDF-adjusted to match Landsat, and Landsat has no red-edge band. AquaLens's chlorophyll hazard is
calibrated on Sentinel-2 L2A (NDCI with B05, checked against NOAA lab samples), so a trend from the
same product is directly comparable with every assessment; an HLS trend would not be.

Summary, from the months that were seen:
- **persistence**: share of months at or above WHO alert level 1 (12 µg/L chlorophyll-a);
- **direction**: the seasonal Theil-Sen slope of the score (Hirsch, Slack & Smith 1982): the median
  of slopes between the *same calendar month* in different years, in points per year, so a bloom
  season is not mistaken for a trend. It needs looks of one month in at least two years (ask for
  13-24 months); "rising" or "falling" beyond ±5 points per year, else "stable".

Past months never change, so their looks are cached in memory per process; the current month is
cached for an hour (new scenes arrive every few days). Months are read
concurrently (I/O-bound). Cost: per month one STAC search and, for the chosen scene, one SCL read
plus six band reads; O(M²) for the slope over M months (M ≤ 24).
"""

from __future__ import annotations

import logging
import time
from collections import OrderedDict
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime, timedelta
from statistics import median
from threading import BoundedSemaphore, Lock
from typing import Any

from app.services import confidence, hazard
from app.services.indices import compute_all
from app.services.risk_model import score_risk

LOGGER = logging.getLogger(__name__)

MAX_MONTHS = 24
CANDIDATES_PER_MONTH = 6
MONTH_CLOUD_MAX = 40.0
TREND_POINTS_PER_YEAR = 5.0

_CACHE: OrderedDict[tuple[str, date], MonthLook | None] = OrderedDict()
_CACHE_MAX = 4096
# The current month can still gain a scene, so its look is kept for an hour only.
CURRENT_MONTH_TTL_S = 3600.0
_CURRENT: dict[tuple[str, date], tuple[float, MonthLook | None]] = {}
_LOCK = Lock()
# Months being read right now: a second request for the same month waits for the first one.
_IN_FLIGHT: dict[tuple[str, date], Future[tuple[MonthLook | None, bool]]] = {}
# Live month reads at once in this process, across every trend request. Each read holds a month's
# band stack; measured on Lake Taihu, four parallel reads peak at about 350 MiB above the process
# and two at about 200 MiB, so memory no longer grows with the number of visitors.
MONTH_READS = 2
_READS = BoundedSemaphore(MONTH_READS)


@dataclass(frozen=True, slots=True)
class MonthLook:
    month: date
    scene_date: date
    scene_id: str
    score: float
    level: str
    chla_ug_l: float | None
    confidence: str


def month_windows(end: date, months: int) -> list[tuple[date, date]]:
    """The last ``months`` calendar months up to ``end``'s month, oldest first: (first, last day)."""
    out = []
    year, month = end.year, end.month
    for _ in range(months):
        first = date(year, month, 1)
        nxt = date(year + (month == 12), month % 12 + 1, 1)
        out.append((first, min(nxt - timedelta(days=1), end)))
        year, month = (year - 1, 12) if month == 1 else (year, month - 1)
    return out[::-1]


def theil_sen(points: list[tuple[float, float]]) -> float | None:
    """Median of the pairwise slopes (x distinct); None with fewer than two points."""
    slopes = [
        (y2 - y1) / (x2 - x1)
        for i, (x1, y1) in enumerate(points)
        for x2, y2 in points[i + 1 :]
        if x2 != x1
    ]
    return median(slopes) if slopes else None


def seasonal_theil_sen(points: list[tuple[date, float]]) -> float | None:
    """Median slope (per year) between looks of the same calendar month in different years."""
    slopes = [
        (y2 - y1) / (d2.year - d1.year)
        for i, (d1, y1) in enumerate(points)
        for d2, y2 in points[i + 1 :]
        if d1.month == d2.month and d1.year != d2.year
    ]
    return median(slopes) if slopes else None


def summarise(looks: list[MonthLook | None]) -> dict[str, Any]:
    seen = [(i, look) for i, look in enumerate(looks) if look is not None]
    if not seen:
        return {"months_seen": 0, "months": len(looks), "persistence": None, "peak_month": None,
                "slope_per_year": None, "direction": None, "direction_note": "no clear look"}  # fmt: skip
    alert = hazard.WHO_CHLA_BANDS_UG_L[0]
    above = sum(1 for _, look in seen if (look.chla_ug_l or 0.0) >= alert)
    slope = seasonal_theil_sen([(look.month, look.score) for _, look in seen])
    direction = (
        None if slope is None
        else "rising" if slope > TREND_POINTS_PER_YEAR
        else "falling" if slope < -TREND_POINTS_PER_YEAR
        else "stable"
    )  # fmt: skip
    peak = max((look for _, look in seen), key=lambda look: look.score)
    return {
        "months_seen": len(seen),
        "months": len(looks),
        "persistence": round(above / len(seen), 3),
        "peak_month": peak.month.isoformat(),
        "slope_per_year": None if slope is None else round(slope, 1),
        "direction": direction,
        "direction_note": (
            None
            if slope is not None
            else "A trend needs the same month in two different years (13-24 months of looks)."
        ),
    }


def month_look(
    geometry: dict[str, Any], first: date, last: date
) -> MonthLook | None:  # pragma: no cover - network
    """The clearest scene of the month with a clear view of the water, scored; None if none."""
    import planetary_computer
    from pystac_client import Client

    from app.core.config import get_settings
    from app.services.satellite.base import NoClearViewError
    from app.services.satellite.planetary_provider import bandstack_from_cut, read_cut

    client = Client.open(get_settings().pc_stac_url)
    items = list(
        client.search(
            collections=["sentinel-2-l2a"],
            intersects=geometry,
            datetime=f"{first.isoformat()}/{last.isoformat()}",
            query={"eo:cloud_cover": {"lt": MONTH_CLOUD_MAX}},
            sortby=[{"field": "properties.eo:cloud_cover", "direction": "asc"}],
            max_items=CANDIDATES_PER_MONTH,
        ).items()
    )
    for item in items:
        try:
            stack = bandstack_from_cut(read_cut(planetary_computer.sign(item), geometry))
        except NoClearViewError:
            continue
        bundle = compute_all(stack)
        quality = confidence.assess(stack, bundle)
        if quality.insufficient:
            continue
        risk = score_risk(bundle.aggregates)
        return MonthLook(
            month=first,
            scene_date=item.datetime.date() if item.datetime else first,
            scene_id=item.id,
            score=round(risk.score * 100, 1),
            level=risk.level.value,
            chla_ug_l=quality.chla_ug_l,
            confidence=quality.level,
        )
    return None


def release_memory() -> None:
    """Hand the arrays a trend freed back to the OS (glibc keeps freed blocks; measured: about
    120 MiB still resident after a trend until ``malloc_trim``). A no-op where there is no glibc."""
    import ctypes
    import gc
    from contextlib import suppress

    gc.collect()
    with suppress(OSError, AttributeError):
        ctypes.CDLL("libc.so.6").malloc_trim(0)


def _no_live_imagery(geometry: dict[str, Any], first: date, last: date) -> MonthLook | None:
    return None


def _cached(key: str, first: date) -> tuple[bool, MonthLook | None]:
    """(hit, look) from the caches; the caller holds ``_LOCK``."""
    if (key, first) in _CACHE:
        return True, _CACHE[(key, first)]
    entry = _CURRENT.get((key, first))
    if entry and time.monotonic() - entry[0] < CURRENT_MONTH_TTL_S:
        return True, entry[1]
    _CURRENT.pop((key, first), None)
    return False, None


def uncached_months(key: str, months: int = 12, today: date | None = None) -> int:
    """How many of the requested months are not cached yet, i.e. would read live imagery."""
    months = max(1, min(months, MAX_MONTHS))
    windows = month_windows(today or datetime.now(UTC).date(), months)
    with _LOCK:
        return sum(not _cached(key, first)[0] for first, _ in windows)


def trend(
    key: str,
    geometry: dict[str, Any],
    months: int = 12,
    today: date | None = None,
    look: Callable[[dict[str, Any], date, date], MonthLook | None] | None = None,
) -> dict[str, Any]:
    """Monthly looks (oldest first, gaps as None) and their summary. ``key`` identifies the area."""
    if look is None:
        from app.core.config import get_settings

        # Offline (demo / CI) deployments have no live imagery: every month is an honest gap.
        # month_look is resolved at call time, so it can be replaced in tests.
        offline = get_settings().aqualens_use_sample_provider
        look = _no_live_imagery if offline else month_look
    months = max(1, min(months, MAX_MONTHS))
    today = today or datetime.now(UTC).date()
    windows = month_windows(today, months)
    current = windows[-1][0]

    live_reads: list[date] = []  # months this call read live (append is atomic across threads)

    def read(first: date, last: date) -> tuple[MonthLook | None, bool]:
        """The month's look and whether it is final (False: a transient error left a gap)."""
        try:
            with _READS:
                live_reads.append(first)
                return look(geometry, first, last), True
        except Exception as exc:  # one unreachable month is a gap, not a failure
            LOGGER.warning("trend month %s for %s unavailable: %s", first, key, exc)
            return None, False

    def one(window: tuple[date, date]) -> tuple[MonthLook | None, bool]:
        first, last = window
        with _LOCK:
            hit, cached = _cached(key, first)
            if hit:
                return cached, True
            running = _IN_FLIGHT.get((key, first))
            if running is None:
                mine: Future[tuple[MonthLook | None, bool]] = Future()
                _IN_FLIGHT[(key, first)] = mine
        if running is not None:
            return running.result()
        result: MonthLook | None = None
        final = False
        try:
            result, final = read(first, last)
            if final:
                with _LOCK:
                    if first == current:  # it may still gain a scene: keep it for an hour
                        _CURRENT[(key, first)] = (time.monotonic(), result)
                    else:  # a finished month never changes
                        _CACHE[(key, first)] = result
                        while len(_CACHE) > _CACHE_MAX:
                            _CACHE.popitem(last=False)
            return result, final
        finally:
            with _LOCK:
                _IN_FLIGHT.pop((key, first), None)
            mine.set_result((result, final))  # never leave a waiting request hanging

    with ThreadPoolExecutor(max_workers=4) as pool:
        read_months = list(pool.map(one, windows))
    if live_reads and look is month_look:  # a view served from the caches freed nothing
        release_memory()
    looks = [lk for lk, _ in read_months]
    return {
        "complete": all(final for _, final in read_months),
        "months": [
            {"month": w[0].isoformat(), "look": asdict(lk) if lk else None}
            for w, lk in zip(windows, looks, strict=True)
        ],
        "summary": summarise(looks),
        "method": "Sentinel-2 L2A, clearest clear-view scene per month, AquaLens production science",
    }
