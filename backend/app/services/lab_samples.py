"""Own lab data beside the satellite series.

A utility already measures chlorophyll-a in a laboratory at its intake. Put beside AquaLens's
estimate for the same days, those samples say how the satellite does on *this* water, which is
what the adoption literature says managers need before they trust a remote product. This module
parses what is uploaded and pairs each sample with the nearest satellite look.

Match-up rule, the one the NOAA and GLORIA evaluations use: a completed assessment whose scene was
taken within one day of the sample (before or after) and that has a chlorophyll estimate. Bands
are the WHO (2021) alert levels for chlorophyll-a: below 12 µg/L, 12 to 24, 24 and above.
Everything here is a pure function over rows; the endpoints add storage and limits.
"""

from __future__ import annotations

import csv
import io
import statistics
from datetime import UTC, datetime, timedelta
from typing import Any

from app.models.lab_sample import LabSample
from app.models.session import MonitoringSession, SessionStatus

MAX_SAMPLES_PER_UPLOAD = 500
MAX_SAMPLES_PER_WATER_BODY = 5000
MAX_CHLA_UG_L = 5000.0
WINDOW = timedelta(days=1)
WHO_LEVEL_1, WHO_LEVEL_2 = 12.0, 24.0
COLUMNS = ("sampled_at", "chla_ug_l", "latitude", "longitude", "station", "source")


class LabSampleError(ValueError):
    """What is wrong with an uploaded sample, in words for the person who uploaded it."""


def who_band(chla: float) -> str:
    if chla >= WHO_LEVEL_2:
        return "alert level 2"
    if chla >= WHO_LEVEL_1:
        return "alert level 1"
    return "below alert level 1"


def _when(value: str, row: int) -> datetime:
    text = (value or "").strip().replace("Z", "+00:00")
    try:
        when = datetime.fromisoformat(text)
    except ValueError:
        raise LabSampleError(
            f"row {row}: sampled_at must be a date (YYYY-MM-DD) or ISO time"
        ) from None
    if when.tzinfo is None:
        when = when.replace(tzinfo=UTC)
    if when > datetime.now(UTC) + timedelta(days=1):
        raise LabSampleError(f"row {row}: sampled_at is in the future")
    return when


def _number(value: str | None, row: int, name: str, low: float, high: float) -> float | None:
    if value is None or str(value).strip() == "":
        return None
    try:
        number = float(str(value).strip())
    except ValueError:
        raise LabSampleError(f"row {row}: {name} must be a number") from None
    if not low <= number <= high:
        raise LabSampleError(f"row {row}: {name} must be between {low:g} and {high:g}")
    return number


def parse_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Validated sample dicts from JSON rows or CSV rows (both keyed by COLUMNS)."""
    if len(rows) > MAX_SAMPLES_PER_UPLOAD:
        raise LabSampleError(f"at most {MAX_SAMPLES_PER_UPLOAD} samples per upload")
    out = []
    for i, raw in enumerate(rows, start=1):
        chla = _number(raw.get("chla_ug_l"), i, "chla_ug_l", 0.0, MAX_CHLA_UG_L)
        if chla is None:
            raise LabSampleError(f"row {i}: chla_ug_l is required")
        out.append(
            {
                "sampled_at": _when(str(raw.get("sampled_at") or ""), i),
                "chla_ug_l": chla,
                "latitude": _number(raw.get("latitude"), i, "latitude", -90.0, 90.0),
                "longitude": _number(raw.get("longitude"), i, "longitude", -180.0, 180.0),
                "station": (str(raw.get("station") or "").strip() or None),
                "source": (str(raw.get("source") or "").strip() or None),
            }
        )
    for s in out:
        for key in ("station", "source"):
            if s[key] and len(s[key]) > 120:
                raise LabSampleError(f"{key} is longer than 120 characters")
    return out


def parse_csv(text: str) -> list[dict[str, Any]]:
    """Samples from CSV with a header row: sampled_at, chla_ug_l[, latitude, longitude, station,
    source]; the GEMS export's column names (sample_date, value) are accepted too."""
    if len(text) > 2_000_000:
        raise LabSampleError("the CSV is larger than 2 MB")
    reader = csv.DictReader(io.StringIO(text.lstrip("﻿")))
    if not reader.fieldnames:
        raise LabSampleError("the CSV has no header row")
    names = {n.strip().lower(): n for n in reader.fieldnames}
    alias = {
        "sampled_at": ("sampled_at", "sample_date", "date"),
        "chla_ug_l": ("chla_ug_l", "value", "chlorophyll_a"),
    }
    rows = []
    for raw in reader:
        row: dict[str, Any] = {}
        for column in COLUMNS:
            for candidate in alias.get(column, (column,)):
                if candidate in names:
                    row[column] = raw.get(names[candidate])
                    break
        rows.append(row)
    if not rows:
        raise LabSampleError("the CSV has no rows")
    return parse_rows(rows)


def signature(sampled_at: datetime, chla_ug_l: float, station: str | None) -> tuple:
    """What makes two rows the same sample: the moment (UTC), the value and the station. A file
    uploaded twice, or two exports that overlap, adds nothing."""
    when = (sampled_at if sampled_at.tzinfo else sampled_at.replace(tzinfo=UTC)).astimezone(UTC)
    return (when.isoformat(), round(float(chla_ug_l), 3), (station or "").strip().lower())


def new_rows(rows: list[dict[str, Any]], existing: list[LabSample]) -> tuple[list[dict], int]:
    """The rows not already stored and not repeated within the upload, and how many were skipped."""
    seen = {signature(s.sampled_at, s.chla_ug_l, s.station) for s in existing}
    fresh: list[dict[str, Any]] = []
    for row in rows:
        key = signature(row["sampled_at"], row["chla_ug_l"], row.get("station"))
        if key in seen:
            continue
        seen.add(key)
        fresh.append(row)
    return fresh, len(rows) - len(fresh)


def match_ups(samples: list[LabSample], sessions: list[MonitoringSession]) -> dict[str, Any]:
    """Each sample paired with the nearest satellite look within a day that has a chlorophyll
    estimate; the WHO band of each side; and the summary a reader needs."""
    looks = [
        s
        for s in sessions
        if s.status == SessionStatus.COMPLETE
        and s.scene_capture_date is not None
        and (s.quality or {}).get("chla_ug_l") is not None
    ]
    pairs = []
    for sample in sorted(samples, key=lambda s: s.sampled_at):
        when = (
            sample.sampled_at if sample.sampled_at.tzinfo else sample.sampled_at.replace(tzinfo=UTC)
        )
        best = None
        for look in looks:
            scene = look.scene_capture_date
            assert scene is not None
            scene = scene if scene.tzinfo else scene.replace(tzinfo=UTC)
            gap = abs(scene - when)
            if gap <= WINDOW and (best is None or gap < best[0]):
                best = (gap, look)
        if best is None:
            pairs.append(
                {
                    "sample_id": str(sample.id),
                    "sampled_at": sample.sampled_at.isoformat(),
                    "lab": sample.chla_ug_l,
                    "station": sample.station,
                    "satellite": None,
                    "session_id": None,
                    "days_apart": None,
                    "lab_band": who_band(sample.chla_ug_l),
                    "satellite_band": None,
                    "same_band": None,
                }
            )
            continue
        gap, look = best
        satellite = float((look.quality or {})["chla_ug_l"])
        pairs.append(
            {
                "sample_id": str(sample.id),
                "sampled_at": sample.sampled_at.isoformat(),
                "lab": sample.chla_ug_l,
                "station": sample.station,
                "satellite": satellite,
                "session_id": str(look.id),
                "days_apart": round(gap.total_seconds() / 86400, 2),
                "lab_band": who_band(sample.chla_ug_l),
                "satellite_band": who_band(satellite),
                "same_band": who_band(sample.chla_ug_l) == who_band(satellite),
            }
        )
    paired = [p for p in pairs if p["satellite"] is not None]
    same = sum(1 for p in paired if p["same_band"])
    diffs = [p["satellite"] - p["lab"] for p in paired]
    return {
        "samples": len(samples),
        "paired": len(paired),
        "same_band": same,
        "same_band_share": round(same / len(paired), 3) if paired else None,
        "median_difference_ug_l": round(statistics.median(diffs), 1) if diffs else None,
        "window_days": WINDOW.days,
        "pairs": pairs,
    }
