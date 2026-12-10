"""GLORIA lab truth: AquaLens against lab chlorophyll-a from lakes and rivers worldwide.

Source: GLORIA, a global dataset of remote sensing reflectance and water quality from inland and
coastal waters (Lehmann et al. 2023, Scientific Data 10, 100; PANGAEA doi:10.1594/PANGAEA.948492,
CC BY 4.0). We use its laboratory chlorophyll-a (``Chla``, corrected for phaeopigments) with the
sample's position and time.

**Out of sample.** No threshold, weight or design choice in AquaLens was made on these samples.
The risk model's WHO bands and the sampling planner were checked against NOAA's western Lake Erie
samples (``app.science.noaa``), so every GLORIA sample from Lake Erie is left out. What this check
shows is published as it is, including where it is worse than NOAA.

Samples used: lakes and rivers (GLORIA water body types 1 and 4; estuaries, coastal ocean and
"other" are not inland waters), taken from 1 June 2016 (Sentinel-2 L2A on the Planetary Computer),
with a lab chlorophyll-a value. Match-up rule, the same as NOAA's: a Sentinel-2 L2A scene within
the day before, the day of or the day after the sample (calendar days, so up to about two days
apart) whose footprint contains it and whose scene classification marks the 150 m
square around it as clear water. Of several such scenes the one nearest the sample's own time is
used. Each match-up is frozen as a SceneCut (``truth/gloria/cuts/``), so the check runs offline.

The evaluation is NOAA's (``noaa.evaluate``/``noaa.summarise``) with an extra breakdown by region.
GLORIA has no toxin measurements, so the microcystin rows stay empty.

Commands: ``build`` (select samples from the downloaded GLORIA files), ``fetch`` (network, freeze
match-ups), ``check`` (offline evaluation). ``check`` is O(M·P + B·M log M) like NOAA's.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import sys
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np

from app.science import noaa, sampling_backtest
from app.science.golden import TRUTH_DIR

GLORIA_DIR = TRUTH_DIR / "gloria"
SAMPLES_FILE = GLORIA_DIR / "samples.csv"
PROVENANCE_FILE = GLORIA_DIR / "provenance.json"
CUTS_DIR = GLORIA_DIR / "cuts"

DOI = "10.1594/PANGAEA.948492"
INLAND = {
    "1": "lake",
    "4": "river",
}  # GLORIA Water_body_type: 1 lake, 2 estuary, 3 coastal, 4 river
SINCE = date(2016, 6, 1)
# Lake Erie (both basins), where NOAA's samples come from: left out so this check stays independent.
LAKE_ERIE = (41.35, 43.0, -83.7, -78.8)  # lat min, lat max, lon min, lon max

# Countries by region, for the per-region breakdown (ISO 3166-1 alpha-2, as GLORIA gives them).
REGIONS = {
    "Europe": "AT BE CH CZ DE DK EE ES FI FR GB GR HU IE IT LT LV NL NO PL PT RO SE SI SK",
    "North America": "CA MX US",
    "South America": "AR BO BR CL CO EC PE UY VE",
    "Africa": "EG ET KE MW MZ NG RW TZ UG ZA ZM ZW",
    "Asia": "BD CN ID IL IN IR JP KH KR LA MN MY PK SG TH TR VN",
    "Oceania": "AU NZ",
}
REGION_OF = {code: region for region, codes in REGIONS.items() for code in codes.split()}


@dataclass(frozen=True, slots=True)
class GloriaSample:
    gloria_id: str
    taken_at: datetime  # UTC
    site: str
    country: str
    water_body: str  # lake | river
    lat: float
    lon: float
    chla: float  # µg/L, corrected for phaeopigments
    dataset: str

    @property
    def date(self) -> date:
        return self.taken_at.date()


def _number(text: str) -> float | None:
    try:
        value = float(text)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(value) else value


def in_lake_erie(lat: float, lon: float) -> bool:
    lat_min, lat_max, lon_min, lon_max = LAKE_ERIE
    return lat_min <= lat <= lat_max and lon_min <= lon <= lon_max


def region(country: str) -> str:
    return REGION_OF.get(country.upper(), "Other")


def sample_time(stamp: str, lon: float) -> datetime:
    """The sample's UTC time; a date without a time is taken at local solar noon (it only picks
    between scenes inside the three-day window)."""
    try:
        return datetime.fromisoformat(stamp[:16])
    except ValueError:
        day = date.fromisoformat(stamp[:10])
        return datetime.combine(day, datetime.min.time()) + timedelta(hours=12 - lon / 15)


def select(rows: Iterable[dict[str, str]]) -> list[GloriaSample]:
    """Inland samples from the Sentinel-2 era with a lab chlorophyll-a value, outside Lake Erie."""
    out = []
    for r in rows:
        kind = INLAND.get((r.get("Water_body_type") or "").strip())
        chla = _number(r.get("Chla", ""))
        lat, lon = _number(r.get("Latitude", "")), _number(r.get("Longitude", ""))
        stamp = (r.get("Date_Time_UTC") or "").strip()
        if kind is None or chla is None or chla < 0 or lat is None or lon is None or not stamp:
            continue
        taken_at = sample_time(stamp, lon)
        if taken_at.date() < SINCE or in_lake_erie(lat, lon):
            continue
        out.append(
            GloriaSample(
                r["GLORIA_ID"].strip(),
                taken_at,
                (r.get("Site_name") or "").strip(),
                (r.get("Country_code") or "").strip().upper(),
                kind,
                lat,
                lon,
                chla,
                (r.get("Dataset_ID") or "").strip(),
            )
        )
    return sorted(out, key=lambda s: (s.taken_at, s.gloria_id))


def write_samples(samples: list[GloriaSample], path: Path = SAMPLES_FILE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(GloriaSample.__dataclass_fields__))
        writer.writeheader()
        for s in samples:
            writer.writerow({**asdict(s), "taken_at": s.taken_at.isoformat(timespec="minutes")})


def load_samples(path: Path = SAMPLES_FILE) -> list[GloriaSample]:
    with path.open() as fh:
        return [
            GloriaSample(
                r["gloria_id"],
                datetime.fromisoformat(r["taken_at"]),
                r["site"],
                r["country"],
                r["water_body"],
                float(r["lat"]),
                float(r["lon"]),
                float(r["chla"]),
                r["dataset"],
            )
            for r in csv.DictReader(fh)
        ]


def build(source: Path) -> list[GloriaSample]:
    """Select the samples from GLORIA's ``GLORIA_meta_and_lab.csv`` and record its provenance."""
    path = next(source.rglob("GLORIA_meta_and_lab.csv"))
    raw = path.read_bytes()
    samples = select(csv.DictReader(raw.decode("utf-8", errors="replace").splitlines()))
    write_samples(samples)
    provenance = {
        "dataset": "GLORIA (Lehmann et al. 2023, Scientific Data 10, 100)",
        "doi": DOI,
        "url": f"https://doi.org/{DOI}",
        "licence": "CC BY 4.0",
        "file": {path.name: hashlib.sha256(raw).hexdigest()},
        "selection": {
            "water_body_types": sorted(INLAND.values()),
            "since": SINCE.isoformat(),
            "chlorophyll": "Chla (corrected for phaeopigments); Chla_plus_phaeo is not used",
            "left_out": "Lake Erie, where the NOAA samples AquaLens was checked against come from",
        },
        "samples": len(samples),
    }
    PROVENANCE_FILE.write_text(json.dumps(provenance, indent=2, sort_keys=True) + "\n")
    return samples


def cut_name(sample: GloriaSample) -> str:
    return f"{sample.date.isoformat()}_{sample.gloria_id}"


def fetch(samples: Iterable[GloriaSample]) -> int:  # pragma: no cover - network
    """Freeze one clear-water SceneCut per sample with a Sentinel-2 overpass on the sample day or
    the day before or after."""
    import planetary_computer
    from pystac_client import Client
    from shapely.geometry import Point, shape

    from app.science.fetch import fetch_cut

    client = Client.open(noaa.STAC_URL)
    by_day: dict[date, list[GloriaSample]] = {}
    for s in samples:
        by_day.setdefault(s.date, []).append(s)
    saved = 0
    for day, group in sorted(by_day.items()):
        todo = [s for s in group if not (CUTS_DIR / cut_name(s)).with_suffix(".npz").exists()]
        # One catalogue search per site and day: samples of one survey lie close together.
        sites: dict[tuple[int, int], list[GloriaSample]] = {}
        for s in todo:
            sites.setdefault((round(s.lat), round(s.lon)), []).append(s)
        for near in sites.values():
            lons, lats = [s.lon for s in near], [s.lat for s in near]
            bbox = [min(lons) - 0.01, min(lats) - 0.01, max(lons) + 0.01, max(lats) + 0.01]
            window = f"{(day - timedelta(days=1)).isoformat()}/{(day + timedelta(days=1)).isoformat()}T23:59:59Z"
            try:
                items = list(
                    client.search(
                        collections=["sentinel-2-l2a"], bbox=bbox, datetime=window
                    ).items()
                )
            except Exception as exc:  # a catalogue hiccup skips this site-day; a rerun retries it
                print(f"  ! search {day} {bbox}: {exc}", file=sys.stderr)
                continue
            for s in near:
                stamped = sorted(
                    (
                        (it, it.datetime.replace(tzinfo=None))
                        for it in items
                        if it.datetime is not None
                        and shape(it.geometry).contains(Point(s.lon, s.lat))
                    ),
                    key=lambda pair: abs((pair[1] - s.taken_at).total_seconds()),
                )
                for item, acquired in stamped:
                    cut = noaa._fetch_with_retry(
                        fetch_cut, planetary_computer.sign, item, _as_noaa(s)
                    )
                    if cut is None or not noaa.clear_water(cut.dn["SCL"]):
                        continue
                    cut.meta = {
                        "sample": {**_sample_meta(s), "microcystin": None},
                        "hours_from_sample": round(
                            (acquired - s.taken_at).total_seconds() / 3600, 1
                        ),
                    }
                    cut.save(CUTS_DIR / cut_name(s))
                    saved += 1
                    print(f"  {cut_name(s)} ({s.country}, {s.site}): {item.id}", flush=True)
                    break
    return saved


def _sample_meta(s: GloriaSample) -> dict[str, Any]:
    return {**asdict(s), "taken_at": s.taken_at.isoformat(timespec="minutes")}


def _as_noaa(s: GloriaSample) -> noaa.Sample:
    """The NOAA record shape, for the shared fetch helper (station square, log lines)."""
    return noaa.Sample(s.date, s.gloria_id, s.lat, s.lon, s.chla, None, False, s.dataset)


# ------------------------------------------------------------------------------ evaluation
def evaluate(cuts_dir: Path | None = None) -> list[noaa.MatchUp]:
    """The production science on every frozen match-up (NOAA's evaluation, unchanged)."""
    return noaa.evaluate(cuts_dir or CUTS_DIR)


def summarise(
    matchups: list[noaa.MatchUp], samples: list[GloriaSample] | None = None
) -> dict[str, Any]:
    """NOAA's summary (overall and by processing baseline) plus a block per region, and how many
    samples, places and countries the match-ups come from."""
    by_id = {s.gloria_id: s for s in (samples if samples is not None else load_samples())}
    used = [by_id[m.name.split("_", 1)[1]] for m in matchups]
    summary = noaa.summarise(matchups)
    regions = sorted({region(s.country) for s in used})
    summary["by_region"] = {}
    for r in regions:
        rows = [m for m, s in zip(matchups, used, strict=True) if region(s.country) == r]
        # How much chlorophyll the lab found there: clear lakes give the satellite little signal.
        summary["by_region"][r] = {
            **noaa.summarise_block(rows),
            "median_lab_chla_ug_l": round(float(np.median([m.chla for m in rows])), 1),
        }

    # One survey = one site on one day.
    site_of = {m.name: (s.site or s.dataset) for m, s in zip(matchups, used, strict=True)}
    summary["sample_first"] = sampling_backtest.backtest(
        matchups, key=lambda m: (m.name[:10], site_of[m.name])
    )
    summary["samples_considered"] = len(by_id)
    summary["countries"] = sorted({s.country for s in used})
    summary["places"] = len({(s.site or s.dataset, s.country) for s in used})
    summary["first_sample"] = min((s.date for s in used), default=None)
    summary["last_sample"] = max((s.date for s in used), default=None)
    for key in ("first_sample", "last_sample"):
        if summary[key] is not None:
            summary[key] = summary[key].isoformat()
    return summary


def markdown(summary: dict[str, Any]) -> str:
    text = noaa.markdown(summary)
    text = text.replace(
        "### NOAA lab truth (western Lake Erie)", "### GLORIA lab truth (out of sample)"
    )
    text = text.split("Source: NOAA")[0]
    text = text.replace(
        noaa.sampling_line(summary), sampling_backtest.markdown("GLORIA", summary["sample_first"])
    )
    lines = [
        text.rstrip(),
        "",
        "| Region | Match-ups | Spearman rho (95 % CI) | Level in the lab's WHO band |",
        "|---|---|---|---|",
    ]
    for name, b in summary["by_region"].items():
        rho = (
            f"{b['spearman_rho']:+.2f} ({b['ci95'][0]:+.2f} to {b['ci95'][1]:+.2f})"
            if "spearman_rho" in b
            else "n too small"
        )
        level = b.get("risk_level", {}).get("who_band_agreement")
        lines.append(
            f"| {name} | {b['n']} | {rho} | {'n/a' if level is None else f'{level:.0%}'} |"
        )
    lines += [
        "",
        f"{summary['overall']['n']} match-ups from {summary['samples_considered']} lake and river "
        f"samples in {len(summary['countries'])} countries; no AquaLens threshold or weight was "
        "chosen on them, and Lake Erie is left out. GLORIA has no toxin measurements.",
        "",
        f"Source: GLORIA (Lehmann et al. 2023), PANGAEA doi:{DOI}, CC BY 4.0.",
    ]
    return "\n".join(lines) + "\n"


def check(report_dir: Path) -> dict[str, Any]:
    matchups = evaluate()
    summary = summarise(matchups)
    report_dir.mkdir(parents=True, exist_ok=True)
    (report_dir / "report.json").write_text(
        json.dumps({"summary": summary, "matchups": [asdict(m) for m in matchups]}, indent=2) + "\n"
    )
    text = markdown(summary)
    (report_dir / "summary.md").write_text(text)
    overall = summary["overall"]
    (report_dir / "metrics.txt").write_text(
        f"gloria_matchups {overall['n']}\n"
        + (f"gloria_spearman_rho {overall['spearman_rho']}\n" if "spearman_rho" in overall else "")
    )
    print(text)
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    b = sub.add_parser("build")
    b.add_argument("--source", type=Path, required=True)
    f = sub.add_parser("fetch")
    f.add_argument(
        "--year", type=int, help="only samples from this year (to fetch years in parallel)"
    )
    c = sub.add_parser("check")
    c.add_argument("--report-dir", type=Path, default=Path("reports/gloria"))
    args = parser.parse_args(argv)
    if args.command == "build":
        print(f"{len(build(args.source))} samples written to {SAMPLES_FILE}")
    elif args.command == "fetch":  # pragma: no cover - network
        samples = [s for s in load_samples() if args.year in (None, s.date.year)]
        print(f"{fetch(samples)} new match-ups frozen in {CUTS_DIR}")
    else:
        check(args.report_dir)
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
