"""Golden reference scenes: pin, fetch and verify.

Usage (from ``backend/``)::

    python -m app.science.golden pin      # STAC search once → truth/sites.lock.json
    python -m app.science.golden fetch    # download pinned SceneCuts → truth/golden/
    python -m app.science.golden verify   # offline: every golden file matches its SHA-256

``pin`` and ``fetch`` need network (Microsoft Planetary Computer, no key).
``verify`` and everything in the test suite run offline.
"""

from __future__ import annotations

import argparse
import json
import sys
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

TRUTH_DIR = Path(__file__).resolve().parents[2] / "truth"
SITES_FILE = TRUTH_DIR / "sites.toml"
LOCK_FILE = TRUTH_DIR / "sites.lock.json"
GOLDEN_DIR = TRUTH_DIR / "golden"
STAC_URL = "https://planetarycomputer.microsoft.com/api/stac/v1"
HALF_SIDE_DEG = 0.006  # ~1.3 km square at mid-latitudes


@dataclass(frozen=True, slots=True)
class Site:
    id: str
    name: str
    lon: float
    lat: float
    window: str
    kind: str
    roles: tuple[str, ...]
    max_cloud: float = 10.0
    min_cloud: float = 0.0
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def geometry(self) -> dict[str, Any]:
        d = HALF_SIDE_DEG
        x, y = self.lon, self.lat
        ring = [[x - d, y - d], [x + d, y - d], [x + d, y + d], [x - d, y + d], [x - d, y - d]]
        return {"type": "Polygon", "coordinates": [ring]}


def load_sites(path: Path = SITES_FILE) -> list[Site]:
    raw = tomllib.loads(path.read_text())
    sites = []
    for s in raw["site"]:
        known = {"id", "name", "lon", "lat", "window", "kind", "roles", "max_cloud", "min_cloud"}
        sites.append(
            Site(
                id=s["id"],
                name=s["name"],
                lon=float(s["lon"]),
                lat=float(s["lat"]),
                window=s["window"],
                kind=s["kind"],
                roles=tuple(s.get("roles", ())),
                max_cloud=float(s.get("max_cloud", 10)),
                min_cloud=float(s.get("min_cloud", 0)),
                extra={k: v for k, v in s.items() if k not in known},
            )
        )
    ids = [s.id for s in sites]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate site ids in sites.toml")
    return sites


def load_lock(path: Path = LOCK_FILE) -> dict[str, dict[str, Any]]:
    return json.loads(path.read_text()) if path.exists() else {}


def _aoi_cloud_ok(item: Any, site: Site) -> bool:  # pragma: no cover - network
    """True when clouds cover the requested share of *this* AOI (SCL only).

    Scene-level cloud cover says nothing about a 1 km patch, so for the
    quality-mask test we read just the SCL window (one small range request)
    and keep the first scene whose AOI cloud/shadow share is in range.
    """
    import planetary_computer

    from app.science.fetch import fetch_cut
    from app.science.quality import SCL

    cut = fetch_cut(planetary_computer.sign(item), site.geometry, bands=("SCL",))
    scl = cut.dn["SCL"]
    cloudy = {SCL.CLOUD_MEDIUM, SCL.CLOUD_HIGH, SCL.THIN_CIRRUS, SCL.CLOUD_SHADOW}
    share = float(sum((scl == c).sum() for c in cloudy)) / max(scl.size, 1)
    lo, hi = float(site.extra["aoi_cloud_min"]), float(site.extra.get("aoi_cloud_max", 1.0))
    return lo <= share <= hi


def _pin(sites: list[Site]) -> dict[str, dict[str, Any]]:  # pragma: no cover - network
    from pystac_client import Client

    client = Client.open(STAC_URL)
    lock = load_lock()
    for site in sites:
        if site.id in lock:
            continue
        query = {"eo:cloud_cover": {"lt": site.max_cloud}}
        if site.min_cloud:
            query["eo:cloud_cover"]["gte"] = site.min_cloud
        wants_aoi_cloud = "aoi_cloud_min" in site.extra
        items = list(
            client.search(
                collections=["sentinel-2-l2a"],
                intersects=site.geometry,
                datetime=site.window,
                query=query,
                sortby=[{"field": "properties.eo:cloud_cover", "direction": "asc"}],
                max_items=40 if wants_aoi_cloud else 1,
            ).items()
        )
        if wants_aoi_cloud:
            items = [it for it in items if _aoi_cloud_ok(it, site)][:1]
        if not items:
            print(f"  ! {site.id}: no scene in {site.window}", file=sys.stderr)
            continue
        it = items[0]
        lock[site.id] = {
            "item_id": it.id,
            "datetime": it.properties.get("datetime"),
            "cloud_cover": it.properties.get("eo:cloud_cover"),
            "processing_baseline": it.properties.get("s2:processing_baseline"),
        }
        print(f"  pinned {site.id}: {it.id} cloud={lock[site.id]['cloud_cover']:.1f}")
    LOCK_FILE.write_text(json.dumps(lock, indent=2, sort_keys=True) + "\n")
    return lock


def _fetch(sites: list[Site]) -> None:  # pragma: no cover - network
    import planetary_computer
    from pystac_client import Client

    from app.science.fetch import fetch_cut

    client = Client.open(STAC_URL)
    lock = load_lock()
    for site in sites:
        pin = lock.get(site.id)
        if not pin:
            print(f"  ! {site.id}: not pinned", file=sys.stderr)
            continue
        base = GOLDEN_DIR / site.id
        if base.with_suffix(".npz").exists():
            continue
        item = next(client.search(collections=["sentinel-2-l2a"], ids=[pin["item_id"]]).items())
        cut = fetch_cut(planetary_computer.sign(item), site.geometry)
        cut.meta = {
            "site": site.id,
            "name": site.name,
            "kind": site.kind,
            "roles": list(site.roles),
        }
        cut.save(base)
        size = base.with_suffix(".npz").stat().st_size
        print(f"  fetched {site.id}: {item.id} ({size / 1024:.0f} KiB)")


def verify(golden_dir: Path = GOLDEN_DIR) -> list[str]:
    """Return a list of problems; empty means every golden file is intact."""
    from app.science.scene import SceneCut

    problems = []
    for sidecar in sorted(golden_dir.glob("*.json")):
        try:
            SceneCut.load(sidecar.with_suffix(""), verify=True)
        except Exception as exc:
            problems.append(f"{sidecar.stem}: {exc}")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.science.golden")
    parser.add_argument("command", choices=["pin", "fetch", "verify"])
    parser.add_argument("--site", action="append", help="limit to these site ids")
    args = parser.parse_args(argv)
    sites = load_sites()
    if args.site:
        sites = [s for s in sites if s.id in set(args.site)]
    if args.command == "pin":
        _pin(sites)
    elif args.command == "fetch":
        _fetch(sites)
    else:
        problems = verify()
        for p in problems:
            print(f"  ✗ {p}", file=sys.stderr)
        print(f"golden verify: {len(problems)} problem(s)")
        return 1 if problems else 0
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
