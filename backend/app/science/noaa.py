"""NOAA lab truth: does AquaLens's chlorophyll signal agree with water samples analysed in a lab?

Source: NOAA GLERL / CIGLR western Lake Erie harmful algal bloom monitoring, weekly samples at fixed
stations since 2012, archived at NCEI (collection doi:10.25921/11da-3x54; accessions in
``truth/noaa/provenance.json``). We use surface samples: extracted chlorophyll-a (µg/L) and
particulate microcystin (µg/L).

Match-up rule: a Sentinel-2 L2A scene from the day before, the day of or the day after the sample
(calendar days, so up to about two days apart) whose footprint contains the
station, and whose scene classification marks the 150 m square around the station as clear water
(≥ 60 % water class, no cloud, shadow or cirrus). Each match-up is frozen once as a SceneCut
(``truth/noaa/cuts/``), exactly like the Earth Truth reference scenes, so validation runs offline.

Evaluation runs the production science on every cut and reports, overall and per Sentinel-2
processing-baseline era (before 04.00, and 04.00 onwards with the reflectance offset):

- Spearman's rank correlation between AquaLens's NDCI and the lab chlorophyll-a, with a 95 %
  percentile bootstrap interval (2,000 resamples, fixed seed);
- how AquaLens's risk level relates to particulate microcystin at or above 8 µg/L, the US EPA
  recommended recreational criterion (2019).

This is a validation report, not a gate: a small n is reported as such, never padded.

Commands: ``build`` (normalise downloaded NCEI files), ``fetch`` (network, freeze match-ups),
``check`` (offline evaluation). Time complexity of ``check``: O(M·P + B·M log M) for M match-ups of
P pixels and B bootstrap resamples.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import sys
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any

import numpy as np

from app.science.golden import TRUTH_DIR
from app.science.quality import CLOUDY, SCL
from app.services.hazard import WHO_CHLA_BANDS_UG_L, chla_ug_l

if TYPE_CHECKING:
    from app.science.scene import SceneCut

NOAA_DIR = TRUTH_DIR / "noaa"
SAMPLES_FILE = NOAA_DIR / "samples.csv"
PROVENANCE_FILE = NOAA_DIR / "provenance.json"
CUTS_DIR = NOAA_DIR / "cuts"
STAC_URL = "https://planetarycomputer.microsoft.com/api/stac/v1"

EPA_MICROCYSTIN_UG_L = 8.0  # US EPA recreational criterion for microcystins (2019)
# Published NDCI -> chlorophyll-a quadratic (Mishra & Mishra 2012, Remote Sensing of Environment 117,
# 394-406), used as published: it is NOT fitted to these samples, so this is an independent test.
# WHO (2021) chlorophyll-a alert levels: drinking-water Alert Level 2 and recreational Alert Level 2.
OFFSET_BASELINE = (4, 0)  # Sentinel-2 processing baseline that introduced the +1000 DN offset
HALF_SIDE_DEG = 0.00068  # ≈ 75 m in latitude: a 150 m square around the station
WATER_CLASS, CLOUDY_CLASSES = int(SCL.WATER), tuple(int(c) for c in CLOUDY)
MIN_WATER_SHARE = 0.6
LEVEL_RANK = {"low": 0, "medium": 1, "high": 2}  # lines up with who_band: 0, 1, 2
BOOTSTRAP, SEED = 2000, 20260214

# Column names differ between NCEI vintages (2012–2019 descriptive headers, 2020+ snake_case).
COLUMNS = {
    "date": ("date",),
    "station": ("site", "station_name"),
    "depth": ("sample depth (category)", "sample_depth_category"),
    "lat": ("latitude (decimal deg)", "lat"),
    "lon": ("longitude (decimal deg)", "lon"),
    "chla": ("extracted chlorophyll a", "extracted_chla"),
    "microcystin": ("particulate microcystin", "particulate_microcystin"),
}


@dataclass(frozen=True, slots=True)
class Sample:
    date: date
    station: str
    lat: float
    lon: float
    chla: float | None  # µg/L
    microcystin: float | None  # µg/L; a "<x" result is stored as x/2 with the flag below
    microcystin_below_detection: bool
    accession: str


# ------------------------------------------------------------------------------ parsing
def parse_value(text: str) -> tuple[float | None, bool]:
    """A lab result: (value, below detection limit). "<0.1" -> (0.05, True); blank -> None."""
    text = (text or "").strip()
    if not text or text.lower() in {"na", "n/a", "nd", "-"}:
        return None, False
    if text.startswith("<"):
        return float(text[1:]) / 2.0, True
    try:
        return float(text), False
    except ValueError:
        return None, False


def _parse_date(text: str) -> date:
    for fmt in ("%m/%d/%Y", "%Y-%m-%d", "%m/%d/%y"):
        try:
            return datetime.strptime(text.strip(), fmt).date()
        except ValueError:
            continue
    raise ValueError(f"unrecognised date {text!r}")


def _column(header: list[str], names: tuple[str, ...]) -> int:
    lowered = [h.lower().strip() for h in header]
    for name in names:
        for i, h in enumerate(lowered):
            if h == name or h.startswith(name):
                return i
    raise KeyError(f"none of {names} in header")


def read_ncei_csv(text: str, accession: str) -> list[Sample]:
    """Surface samples with a station position from one NCEI results file."""
    rows = list(csv.reader(io.StringIO(text)))
    header, body = rows[0], [r for r in rows[1:] if any(cell.strip() for cell in r)]
    col = {key: _column(header, names) for key, names in COLUMNS.items()}
    samples = []
    for r in body:
        if r[col["depth"]].strip().lower() != "surface":
            continue
        lat, lon = parse_value(r[col["lat"]])[0], parse_value(r[col["lon"]])[0]
        if lat is None or lon is None:
            continue
        chla = parse_value(r[col["chla"]])[0]
        mc, mc_below = parse_value(r[col["microcystin"]])
        samples.append(
            Sample(
                _parse_date(r[col["date"]]),
                r[col["station"]].strip(),
                lat,
                lon,
                chla,
                mc,
                mc_below,
                accession,
            )
        )
    return samples


def write_samples(samples: list[Sample], path: Path = SAMPLES_FILE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = list(Sample.__dataclass_fields__)
    with path.open("w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        for s in sorted(samples, key=lambda s: (s.date, s.station)):
            writer.writerow({k: ("" if v is None else v) for k, v in asdict(s).items()})


def load_samples(path: Path = SAMPLES_FILE) -> list[Sample]:
    out = []
    with path.open() as fh:
        for r in csv.DictReader(fh):
            out.append(
                Sample(
                    date=date.fromisoformat(r["date"]),
                    station=r["station"],
                    lat=float(r["lat"]),
                    lon=float(r["lon"]),
                    chla=float(r["chla"]) if r["chla"] else None,
                    microcystin=float(r["microcystin"]) if r["microcystin"] else None,
                    microcystin_below_detection=r["microcystin_below_detection"] == "True",
                    accession=r["accession"],
                )
            )
    return out


# ------------------------------------------------------------------------------ statistics
def ranks(x: np.ndarray) -> np.ndarray:
    """1-based ranks with ties sharing their average rank."""
    _values, inverse, counts = np.unique(x, return_inverse=True, return_counts=True)
    ends = np.cumsum(counts)
    return np.asarray(((ends - counts + 1 + ends) / 2.0)[inverse])


def spearman(x: np.ndarray, y: np.ndarray) -> float:
    rx, ry = ranks(np.asarray(x, float)), ranks(np.asarray(y, float))
    rx, ry = rx - rx.mean(), ry - ry.mean()
    denom = float(np.sqrt((rx * rx).sum() * (ry * ry).sum()))
    return float((rx * ry).sum() / denom) if denom else float("nan")


def spearman_ci(
    x: np.ndarray, y: np.ndarray, *, resamples: int = BOOTSTRAP, seed: int = SEED
) -> tuple[float, float]:
    """95 % percentile bootstrap interval of Spearman's rho (pairs resampled together)."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(x), size=(resamples, len(x)))
    draws = np.array([spearman(x[i], y[i]) for i in idx])
    draws = draws[np.isfinite(draws)]
    if draws.size == 0:  # no variation in x or y: rho is undefined
        return float("nan"), float("nan")
    lo, hi = np.percentile(draws, [2.5, 97.5])
    return float(lo), float(hi)


def estimate_chla(ndci: np.ndarray) -> np.ndarray:
    """Chlorophyll-a (µg/L) from NDCI with the published Mishra & Mishra (2012) quadratic.

    The quadratic is U-shaped with its minimum (~4.5 µg/L) at NDCI = -b/2c ≈ -0.22; below that it
    would rise again, which is physically meaningless, so NDCI is held at the vertex there.
    """
    return np.asarray(chla_ug_l(ndci), float)


def who_band(chla: np.ndarray) -> np.ndarray:
    """0: below 12 µg/L, 1: 12-24 µg/L, 2: 24 µg/L or more (WHO 2021 alert levels)."""
    return np.asarray(np.digitize(np.asarray(chla, float), WHO_CHLA_BANDS_UG_L))


# ------------------------------------------------------------------------------ match-ups
def station_square(lat: float, lon: float) -> dict[str, Any]:
    d_lat = HALF_SIDE_DEG
    d_lon = HALF_SIDE_DEG / max(np.cos(np.radians(lat)), 1e-6)
    ring = [[lon - d_lon, lat - d_lat], [lon + d_lon, lat - d_lat], [lon + d_lon, lat + d_lat],
            [lon - d_lon, lat + d_lat], [lon - d_lon, lat - d_lat]]  # fmt: skip
    return {"type": "Polygon", "coordinates": [ring]}


def clear_water(scl: np.ndarray) -> bool:
    """The station window is open water seen through clear sky (Sentinel-2 SCL classes)."""
    valid = scl > 0
    if not valid.any() or np.isin(scl, CLOUDY_CLASSES).any():
        return False
    return float((scl[valid] == WATER_CLASS).mean()) >= MIN_WATER_SHARE


def baseline_era(baseline: str | None) -> str:
    try:
        major, minor = (int(p) for p in str(baseline).split(".")[:2])
    except ValueError:
        return "unknown"
    return "04.00 onwards (offset)" if (major, minor) >= OFFSET_BASELINE else "before 04.00"


def cut_name(sample: Sample) -> str:
    return f"{sample.date.isoformat()}_{sample.station}"


def _fetch_with_retry(
    fetch_cut: Callable[..., SceneCut],
    sign: Callable[[Any], Any],
    item: Any,
    s: Sample,
    attempts: int = 3,
) -> SceneCut | None:  # pragma: no cover
    """Network reads fail transiently; retry, then skip the sample rather than stop the run."""
    import time

    for attempt in range(1, attempts + 1):
        try:
            return fetch_cut(sign(item), station_square(s.lat, s.lon))
        except Exception as exc:  # any read failure is retried, then skipped
            print(f"  ! {cut_name(s)} {item.id}: {exc} (attempt {attempt})", file=sys.stderr)
            time.sleep(5 * attempt)
    return None


def fetch(
    samples: Iterable[Sample], since: date = date(2016, 6, 1)
) -> int:  # pragma: no cover - network
    """Freeze one clear-water SceneCut per (date, station) sample with an overpass on the sample
    day or the day before or after."""
    import planetary_computer
    from pystac_client import Client
    from shapely.geometry import Point, shape

    from app.science.fetch import fetch_cut

    client = Client.open(STAC_URL)
    by_date: dict[date, list[Sample]] = {}
    for s in samples:
        if s.date >= since and s.chla is not None:
            by_date.setdefault(s.date, []).append(s)
    saved = 0
    for day, group in sorted(by_date.items()):
        lons, lats = [s.lon for s in group], [s.lat for s in group]
        bbox = [min(lons) - 0.01, min(lats) - 0.01, max(lons) + 0.01, max(lats) + 0.01]
        window = f"{(day - timedelta(days=1)).isoformat()}/{(day + timedelta(days=1)).isoformat()}T23:59:59Z"
        items = list(
            client.search(collections=["sentinel-2-l2a"], bbox=bbox, datetime=window).items()
        )
        if not items:
            continue
        noon = datetime.combine(day, datetime.min.time()) + timedelta(hours=16)  # ~ local noon, UTC
        # Each item with its acquisition time (naive UTC), nearest to the sample day's noon first.
        stamped = sorted(
            ((it, it.datetime.replace(tzinfo=None)) for it in items if it.datetime is not None),
            key=lambda pair: abs((pair[1] - noon).total_seconds()),
        )
        for s in {(s.date, s.station): s for s in group}.values():
            base = CUTS_DIR / cut_name(s)
            if base.with_suffix(".npz").exists():
                continue
            for item, acquired in stamped:
                if not shape(item.geometry).contains(Point(s.lon, s.lat)):
                    continue
                cut = _fetch_with_retry(fetch_cut, planetary_computer.sign, item, s)
                if cut is None:
                    continue
                if not clear_water(cut.dn["SCL"]):
                    continue
                cut.meta = {"sample": {**asdict(s), "date": s.date.isoformat()},
                            "hours_from_sample_day_noon": round((acquired - noon).total_seconds() / 3600, 1)}  # fmt: skip
                cut.save(base)
                saved += 1
                print(
                    f"  {cut_name(s)}: {item.id} ({cut.properties.get('s2:processing_baseline')})"
                )
                break
    return saved


# ------------------------------------------------------------------------------ evaluation
@dataclass(frozen=True, slots=True)
class MatchUp:
    name: str
    item_id: str
    baseline: str | None
    era: str
    chla: float
    microcystin: float | None
    ndci: float
    score: float
    level: str


def evaluate(cuts_dir: Path | None = None) -> list[MatchUp]:
    """Run the production science on every frozen match-up."""
    cuts_dir = cuts_dir or CUTS_DIR
    from app.science.scene import SceneCut
    from app.services.indices import compute_all
    from app.services.risk_model import score_risk
    from app.services.satellite.planetary_provider import bandstack_from_cut

    out = []
    for npz in sorted(Path(cuts_dir).glob("*.npz")):
        cut = SceneCut.load(npz.with_suffix(""))
        sample = cut.meta["sample"]
        bundle = compute_all(bandstack_from_cut(cut))
        values = {a.name.value: a.value for a in bundle.aggregates}
        risk = score_risk(bundle.aggregates)
        baseline = cut.properties.get("s2:processing_baseline")
        out.append(
            MatchUp(
                npz.stem,
                cut.item_id,
                baseline,
                baseline_era(baseline),
                float(sample["chla"]),
                sample.get("microcystin"),
                float(values["NDCI"]),
                risk.score * 100.0,
                risk.level.value,
            )
        )
    return out


def summarise_block(rows: list[MatchUp]) -> dict[str, Any]:
    """Rank correlation, chlorophyll estimate, risk level and toxins for one group of match-ups."""
    n = len(rows)
    result: dict[str, Any] = {"n": n}
    if n >= 5:
        ndci, chla = np.array([m.ndci for m in rows]), np.array([m.chla for m in rows])
        rho = spearman(ndci, chla)
        if np.isfinite(rho):
            lo, hi = spearman_ci(ndci, chla)
            result |= {"spearman_rho": round(rho, 3), "ci95": [round(lo, 3), round(hi, 3)]}
        else:
            result["spearman_rho_undefined"] = "no variation in NDCI or chlorophyll-a"
    if n:
        lab = np.array([m.chla for m in rows])
        est = estimate_chla(np.array([m.ndci for m in rows]))
        result["chla_estimate"] = {
            "median_abs_error_ug_l": round(float(np.median(np.abs(est - lab))), 2),
            "median_bias_ug_l": round(float(np.median(est - lab)), 2),
            "who_band_agreement": round(float(np.mean(who_band(est) == who_band(lab))), 3),
        }
        # The public risk level against the lab's WHO band: what a reader of a score sees,
        # including the cost (samples below the alert level that are flagged anyway).
        level = np.array([LEVEL_RANK[m.level] for m in rows])
        band = who_band(lab)
        alert, flagged = band >= 1, level >= 1
        caught = int((flagged & alert).sum())
        result["risk_level"] = {
            "who_band_agreement": round(float(np.mean(level == band)), 3),
            "alert_level_1_or_above": int(alert.sum()),
            "of_those_flagged_medium_or_high": caught,
            "below_alert_level_1": int((~alert).sum()),
            "of_those_flagged_medium_or_high_anyway": int((flagged & ~alert).sum()),
            # Bloom detection against WHO alert level 1 (12 µg/L chlorophyll-a in the lab):
            # precision = flagged samples that were at the alert level; recall = alert-level
            # samples that were flagged. None when there is nothing to divide by.
            "alert_precision": round(caught / int(flagged.sum()), 3) if flagged.any() else None,
            "alert_recall": round(caught / int(alert.sum()), 3) if alert.any() else None,
        }
    toxic = [m for m in rows if m.microcystin is not None and m.microcystin >= EPA_MICROCYSTIN_UG_L]
    result["microcystin_at_or_above_epa"] = len(toxic)
    result["of_those_flagged_medium_or_high"] = sum(m.level in {"medium", "high"} for m in toxic)
    return result


def summarise(matchups: list[MatchUp]) -> dict[str, Any]:
    from app.science import forecast_backtest, sampling_backtest  # they read this module's MatchUp

    block = summarise_block
    eras = sorted({m.era for m in matchups})
    years = sorted({m.name[:4] for m in matchups})  # match-up names start with the sample date
    return {
        "overall": block(matchups),
        "by_era": {era: block([m for m in matchups if m.era == era]) for era in eras},
        # Year by year, so a reader can see whether the agreement holds over time.
        "by_year": {y: block([m for m in matchups if m.name.startswith(y)]) for y in years},
        # Whether the station AquaLens scores highest is where the lab found the worst water.
        "sample_first": sampling_backtest.backtest(matchups),
        # Whether the last look says anything about the next sample at the same station.
        "forecast": forecast_backtest.backtest(matchups),
        "epa_microcystin_ug_l": EPA_MICROCYSTIN_UG_L,
        "bootstrap": {"resamples": BOOTSTRAP, "seed": SEED},
    }


def sampling_line(summary: dict[str, Any]) -> str:
    from app.science import sampling_backtest

    return sampling_backtest.markdown("NOAA", summary.get("sample_first") or {"days": 0})


def _pct(x: float | None) -> str:
    return "n/a" if x is None else f"{x:.0%}"


def markdown(summary: dict[str, Any]) -> str:
    def row(label: str, b: dict[str, Any]) -> str:
        if "spearman_rho" in b:
            rho = f"{b['spearman_rho']:+.2f} ({b['ci95'][0]:+.2f} to {b['ci95'][1]:+.2f})"
        elif "spearman_rho_undefined" in b:
            rho = "undefined (no variation)"
        else:
            rho = "n too small"
        flagged = f"{b['of_those_flagged_medium_or_high']} of {b['microcystin_at_or_above_epa']}"
        return f"| {label} | {b['n']} | {rho} | {flagged} |"

    lines = [
        "### NOAA lab truth (western Lake Erie)",
        "",
        "AquaLens NDCI vs lab chlorophyll-a from a scene on the sample day or the day before or after, "
        "clear-water match-ups only.",
        "",
        "| Sentinel-2 baseline | Match-ups | Spearman rho (95 % CI) | Toxic samples (microcystin ≥ 8 µg/L) flagged medium/high |",
        "|---|---|---|---|",
        row("all", summary["overall"]),
        *[row(era, b) for era, b in summary["by_era"].items()],
        "",
        "Chlorophyll-a estimated with the published Mishra & Mishra (2012) NDCI formula (not fitted to "
        "these samples) against the lab value; WHO (2021) bands: below 12, 12-24, 24 µg/L or more.",
        "",
        "| Sentinel-2 baseline | Median absolute error | Median bias | Same WHO band as the lab |",
        "|---|---|---|---|",
        *[
            f"| {label} | {b['chla_estimate']['median_abs_error_ug_l']} µg/L | "
            f"{b['chla_estimate']['median_bias_ug_l']:+} µg/L | "
            f"{b['chla_estimate']['who_band_agreement']:.0%} |"
            for label, b in [("all", summary["overall"]), *summary["by_era"].items()]
            if "chla_estimate" in b
        ],
        "",
        "The public risk level (low, medium, high) against the lab's WHO band, and what it flags:",
        "",
        "| Sentinel-2 baseline | Level in the lab's WHO band | Lab at alert level 1+ flagged | "
        "Lab below alert level 1 flagged anyway | Alert precision | Alert recall |",
        "|---|---|---|---|---|---|",
        *[
            f"| {label} | {r['who_band_agreement']:.0%} | "
            f"{r['of_those_flagged_medium_or_high']} of {r['alert_level_1_or_above']} | "
            f"{r['of_those_flagged_medium_or_high_anyway']} of {r['below_alert_level_1']} | "
            f"{_pct(r['alert_precision'])} | {_pct(r['alert_recall'])} |"
            for label, b in [("all", summary["overall"]), *summary["by_era"].items()]
            if (r := b.get("risk_level"))
        ],
        "",
        sampling_line(summary),
        "Source: NOAA GLERL/CIGLR western Lake Erie HABs monitoring, NCEI (doi:10.25921/11da-3x54). "
        "EPA recreational criterion for microcystins: 8 µg/L (2019).",
    ]
    return "\n".join(lines) + "\n"


# ------------------------------------------------------------------------------ CLI
def build(source: Path) -> list[Sample]:
    """Normalise every downloaded NCEI results file under ``source/<accession>/``."""
    samples: list[Sample] = []
    provenance: dict[str, Any] = {
        "collection": "NOAA GLERL/CIGLR western Lake Erie HABs water quality monitoring",
        "doi": "10.25921/11da-3x54",
        "licence": "US Government work (public domain)",
        "accessions": {},
    }
    for path in sorted(source.glob("*/*results*.csv")):
        accession = path.parent.name
        raw = path.read_bytes()
        samples += read_ncei_csv(raw.decode("utf-8", errors="replace"), accession)
        provenance["accessions"].setdefault(
            accession,
            {"url": f"https://www.ncei.noaa.gov/archive/accession/{accession}", "files": {}},
        )
        provenance["accessions"][accession]["files"][path.name] = hashlib.sha256(raw).hexdigest()
    write_samples(samples, SAMPLES_FILE)
    PROVENANCE_FILE.write_text(json.dumps(provenance, indent=2, sort_keys=True) + "\n")
    return samples


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    b = sub.add_parser("build")
    b.add_argument("--source", type=Path, required=True)
    sub.add_parser("fetch")
    c = sub.add_parser("check")
    c.add_argument("--report-dir", type=Path, default=Path("reports/noaa"))
    args = parser.parse_args(argv)

    if args.command == "build":
        print(f"{len(build(args.source))} surface samples written to {SAMPLES_FILE}")
    elif args.command == "fetch":  # pragma: no cover - network
        print(f"{fetch(load_samples())} new match-ups frozen in {CUTS_DIR}")
    else:
        matchups = evaluate()
        summary = summarise(matchups)
        args.report_dir.mkdir(parents=True, exist_ok=True)
        (args.report_dir / "report.json").write_text(
            json.dumps({"summary": summary, "matchups": [asdict(m) for m in matchups]}, indent=2)
            + "\n"
        )
        text = markdown(summary)
        (args.report_dir / "summary.md").write_text(text)
        overall = summary["overall"]
        (args.report_dir / "metrics.txt").write_text(
            f"noaa_matchups {overall['n']}\n"
            + (
                f"noaa_spearman_rho {overall['spearman_rho']}\n"
                if "spearman_rho" in overall
                else ""
            )
        )
        print(text)
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
