"""What the running service proves about its own science (the public ``/verified`` page).

On first use the API runs the Earth Truth harness (:mod:`app.science.earth_truth`) against the
reference scenes bundled with the build: the *production* conversion, indices and risk model on
real Sentinel-2 cuts, checked against physics invariants, the approved expectations and the
governed known-violations list. No network, a few milliseconds per scene, deterministic for a
given build, so the result is computed once per process.
"""

from __future__ import annotations

import math
import os
import threading
import time
from datetime import UTC, datetime
from functools import lru_cache
from typing import Any

from app import __version__
from app.science import earth_truth as et
from app.science import version as science_version

# Every external input the public result depends on, with its licence (shown on the page).
DATA_SOURCES: tuple[dict[str, str], ...] = (
    {
        "name": "Copernicus Sentinel-2 L2A",
        "role": "Surface reflectance for every assessment (10-20 m, ~5-day revisit)",
        "licence": "Copernicus free, full and open data policy",
        "url": "https://planetarycomputer.microsoft.com/dataset/sentinel-2-l2a",
    },
    {
        "name": "JRC Global Surface Water v1.3",
        "role": "Water outlines when you tap a lake (1984-2020 Landsat water occurrence)",
        "licence": "Copernicus programme, free of charge without restriction (Pekel et al., 2016)",
        "url": "https://planetarycomputer.microsoft.com/dataset/jrc-gsw",
    },
    {
        "name": "Landsat 8/9 Collection 2 Level-2",
        "role": "Water surface temperature around each image",
        "licence": "Courtesy of the U.S. Geological Survey; public domain",
        "url": "https://planetarycomputer.microsoft.com/dataset/landsat-c2-l2",
    },
    {
        "name": "ESA WorldCover 2021 v200",
        "role": "Cropland and built-up land around the water (10 m)",
        "licence": "CC BY 4.0",
        "url": "https://planetarycomputer.microsoft.com/dataset/esa-worldcover",
    },
    {
        "name": "NASA POWER",
        "role": "Daily rainfall before each image",
        "licence": "NASA Langley Research Center POWER Project; free and open",
        "url": "https://power.larc.nasa.gov/",
    },
    {
        "name": "Microsoft Planetary Computer",
        "role": "STAC catalogue and cloud-optimised access to the data above",
        "licence": "Per-dataset licences; no API key required",
        "url": "https://planetarycomputer.microsoft.com/",
    },
    {
        "name": "GLORIA (Lehmann et al. 2023)",
        "role": "Lab chlorophyll-a from lakes and rivers worldwide, for the out-of-sample check",
        "licence": "CC BY 4.0",
        "url": "https://doi.org/10.1594/PANGAEA.948492",
    },
    {
        "name": "NOAA GLERL / CIGLR western Lake Erie samples",
        "role": "Lab chlorophyll-a and microcystin for the lab check (NCEI archive)",
        "licence": "U.S. Government data, free to use",
        "url": "https://doi.org/10.25921/11da-3x54",
    },
    {
        "name": "OpenStreetMap via OpenFreeMap",
        "role": "Street base map and labels",
        "licence": "ODbL 1.0",
        "url": "https://openfreemap.org/",
    },
    {
        "name": "Sentinel-2 cloudless 2016 by EOX",
        "role": "Satellite base map",
        "licence": "CC BY 4.0",
        "url": "https://s2maps.eu/",
    },
    {
        "name": "Nominatim (OpenStreetMap)",
        "role": "Place search on the map; names for outlines, and lake outlines JRC does not have",
        "licence": "ODbL 1.0; OSMF usage policy",
        "url": "https://operations.osmfoundation.org/policies/nominatim/",
    },
)


def _clean(value: Any) -> Any:
    """JSON-safe copy: NaN (skipped checks) becomes None."""
    if isinstance(value, float):
        return None if math.isnan(value) else value
    if isinstance(value, dict):
        return {k: _clean(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_clean(v) for v in value]
    return value


@lru_cache(maxsize=1)
def lab_truth_snapshot() -> dict[str, Any] | None:
    """NOAA lab truth (app.science.noaa) on the bundled match-ups; cached for the process lifetime.

    None when no match-ups are bundled. About 3 s once per process.
    """
    from app.science import noaa, planner_calibration

    matchups = noaa.evaluate()
    if not matchups:
        return None
    dates = sorted(m.name[:10] for m in matchups)
    cal = planner_calibration.calibrate(matchups=matchups)
    calibration = {
        "sigma_at_look_points": cal["sigma_at_look_points"],
        "drift_points_per_day": cal["drift_points_per_day"],
        "look_n": cal["look"][planner_calibration.LOOK_ERA]["n"],
        "lab_pairs": cal["drift"]["pairs"],
        "component": cal["component"],
        "limits": cal["limits"],
    }
    summary = noaa.summarise(matchups)
    return _clean(
        {
            **summary,
            "first_sample": dates[0],
            "last_sample": dates[-1],
            "planner_calibration": calibration,
        }
    )


@lru_cache(maxsize=1)
def out_of_sample_snapshot() -> dict[str, Any] | None:
    """GLORIA lab truth (app.science.gloria): lakes and rivers worldwide that no AquaLens choice
    was made on; cached for the process lifetime. None when no match-ups are bundled."""
    from app.science import gloria

    # Both the frozen cuts and the sample list are needed; without either, /verified leaves the
    # block out instead of failing as a whole.
    if not gloria.CUTS_DIR.exists() or not gloria.SAMPLES_FILE.exists():
        return None
    matchups = gloria.evaluate()
    if not matchups:
        return None
    summary = gloria.summarise(matchups)
    return _clean(
        {
            **{
                k: summary[k]
                for k in (
                    "overall",
                    "by_era",
                    "by_year",
                    "by_region",
                    "samples_considered",
                    "sample_first",
                )
            },
            "countries": summary["countries"],
            "places": summary["places"],
            "first_sample": summary["first_sample"],
            "last_sample": summary["last_sample"],
            "source": "GLORIA (Lehmann et al. 2023, Scientific Data)",
            "url": f"https://doi.org/{gloria.DOI}",
            "licence": "CC BY 4.0",
        }
    )


@lru_cache(maxsize=1)
def earth_truth_snapshot() -> dict[str, Any]:
    """Run Earth Truth on the bundled reference scenes; cached for the process lifetime."""
    started = time.perf_counter()
    results, pair_checks = et.run()
    expectations = et.load_expectations()
    tolerance = {**et.DEFAULT_TOLERANCE, **expectations.get("tolerance", {})}
    for sid, res in results.items():
        res.regressions = et.compare(res, expectations["sites"].get(sid), tolerance)
    known = et.load_known_violations()
    report = et.build_report(results, pair_checks, known)
    runtime_ms = (time.perf_counter() - started) * 1000

    sites = []
    for sid, res in results.items():
        outputs = res.outputs()
        sites.append(
            {
                "id": sid,
                "name": res.site.name,
                "kind": res.site.kind,
                "lon": res.site.lon,
                "lat": res.site.lat,
                "item_id": res.item_id,
                "processing_baseline": res.baseline,
                "score": outputs["score"],
                "level": outputs["level"],
                "water_fraction": outputs["water_fraction"],
                "invariants": [
                    {
                        **r.as_dict(),
                        "known": et.violation_key(sid, r.name) in known,
                        "reason": known.get(et.violation_key(sid, r.name), {}).get("reason"),
                    }
                    for r in res.invariants
                ],
                "regressions": res.regressions,
            }
        )
    cross = [
        {
            **r.as_dict(),
            "known": et.violation_key("cross_baseline", r.name) in known,
            "reason": known.get(et.violation_key("cross_baseline", r.name), {}).get("reason"),
        }
        for r in pair_checks
    ]
    return _clean(
        {
            "status": report["summary"]["status"],
            "checked_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "runtime_ms": round(runtime_ms, 1),
            "summary": report["summary"],
            "sites": sites,
            "cross_baseline": cross,
        }
    )


# What the Dockerfile stamps when a build is not given its version and commit (local builds).
_UNSTAMPED = {"", "dev", "unknown"}


def build_info() -> dict[str, str | None]:
    version = os.environ.get("AQUALENS_VERSION", "")
    revision = os.environ.get("AQUALENS_REVISION", "")
    return {
        "version": __version__ if version in _UNSTAMPED else version,
        "revision": None if revision in _UNSTAMPED else revision,
        "science_version": science_version.SCIENCE_VERSION,
    }


_SNAPSHOTS = threading.Lock()


def snapshots() -> tuple[dict[str, Any], dict[str, Any] | None, dict[str, Any] | None]:
    """Earth Truth, NOAA and GLORIA results, computed once per process (about 10 s of CPU).

    One caller computes while the others wait, instead of every first request computing them at
    the same time; the API also starts this in the background when it starts (app.main).
    """
    with _SNAPSHOTS:
        return earth_truth_snapshot(), lab_truth_snapshot(), out_of_sample_snapshot()
