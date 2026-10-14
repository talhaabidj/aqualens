"""Seed a deployment with real demo assessments through its public API.

Each demo lake is traced from the JRC Global Surface Water map at a point known to be open water,
saved as a water body (three of them flagged as drinking-water sources), and assessed once per
monthly window with the real pipeline: live Sentinel-2 scenes, the production science, the agent
layer. Nothing is invented; a window with no usable scene is reported and its failed session
removed, so the demo shows real results only.

Idempotent: an existing water body with the same name is reused, and a window that already has a
completed assessment is skipped.

    python -m app.demo --api http://localhost:8000
    python -m app.demo --api https://<api-host> --lakes "Rawal Lake" --windows 2026-09

On a deployment with an operator key, set AQUALENS_ADMIN_TOKEN: flagging a drinking-water source is
an edit to a shared water body.

Standard library only. Time: about one to two minutes per assessment, run one after another.
"""

from __future__ import annotations

import argparse
import calendar
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import date

# Points inside open water: the Earth Truth reference sites (backend/truth/sites.toml).
# Drinking water: Toledo draws from Lake Erie's western basin, Rawal Lake supplies Rawalpindi,
# and Lake Taihu supplies Wuxi.


@dataclass(frozen=True)
class Lake:
    name: str
    lat: float
    lon: float
    drinking_water: bool


LAKES = (
    Lake("Lake Erie, western basin", 41.750, -83.250, True),
    Lake("Rawal Lake", 33.700, 73.125, True),
    Lake("Lake Taihu", 31.200, 120.200, True),
    Lake("Winam Gulf, Lake Victoria", -0.250, 34.600, False),
    Lake("Manchar Lake", 26.420, 67.670, False),
    Lake("Lake Atitlán", 14.700, -91.190, False),
    Lake("Lake Titicaca, Puno Bay", -15.830, -69.980, False),
)


def _request(api: str, method: str, path: str, body: dict | None = None) -> object:
    data = json.dumps(body).encode() if body is not None else None
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    token = os.environ.get("AQUALENS_ADMIN_TOKEN")
    if token and method != "GET":  # flagging drinking-water sources needs the operator key
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(api.rstrip("/") + path, data=data, method=method, headers=headers)
    # The URL is the operator's own --api origin (http or https), never user input from a request.
    with urllib.request.urlopen(req, timeout=120) as resp:
        raw = resp.read()
    return json.loads(raw) if raw else None


def month_windows(months: list[str], today: date) -> list[tuple[date, date]]:
    """'2026-08' -> (2026-08-01, 2026-08-31); the current month ends today."""
    out = []
    for m in months:
        year, month = (int(x) for x in m.split("-"))
        start = date(year, month, 1)
        end = date(year, month, calendar.monthrange(year, month)[1])
        if start > today:
            continue
        out.append((start, min(end, today)))
    return out


def default_months(today: date, n: int = 4) -> list[str]:
    months = []
    y, m = today.year, today.month
    for _ in range(n):
        months.append(f"{y:04d}-{m:02d}")
        y, m = (y, m - 1) if m > 1 else (y - 1, 12)
    return sorted(months)


def water_body(api: str, lake: Lake, existing: dict[str, dict]) -> dict:
    if lake.name in existing:
        wb = existing[lake.name]
        if wb.get("drinking_water_source") != lake.drinking_water:
            flag = {"drinking_water_source": lake.drinking_water}
            wb = _request(api, "PATCH", f"/api/v1/water-bodies/{wb['id']}", flag)
        return wb
    query = urllib.parse.urlencode({"lon": f"{lake.lon:.5f}", "lat": f"{lake.lat:.5f}"})
    snap = _request(api, "GET", f"/api/v1/surface-water/snap?{query}")
    return _request(
        api,
        "POST",
        "/api/v1/water-bodies",
        {
            "name": lake.name,
            "geometry": snap["geometry"],
            "source": "jrc_gsw_snap",
            "drinking_water_source": lake.drinking_water,
        },
    )


def assess(api: str, wb_id: str, start: date, end: date, cloud: float, poll_s: float) -> dict:
    sess = _request(
        api,
        "POST",
        "/api/v1/sessions",
        {
            "water_body_id": wb_id,
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
            "max_cloud_cover": cloud,
        },
    )
    deadline = time.monotonic() + 15 * 60
    while time.monotonic() < deadline:
        time.sleep(poll_s)
        sess = _request(api, "GET", f"/api/v1/sessions/{sess['id']}")
        if sess["status"] in ("complete", "failed"):
            return sess
    return sess


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(line_buffering=True)  # progress shows up live in logs
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--api", required=True, help="API origin, e.g. http://localhost:8000")
    parser.add_argument("--lakes", nargs="*", help="Only these lake names (default: all)")
    parser.add_argument("--windows", nargs="*", help="Months as YYYY-MM (default: last four)")
    parser.add_argument("--poll", type=float, default=5.0, help="Seconds between status checks")
    args = parser.parse_args(argv)

    today = date.today()
    windows = month_windows(args.windows or default_months(today), today)
    lakes = [lk for lk in LAKES if not args.lakes or lk.name in args.lakes]
    existing = {
        wb["name"]: wb for wb in _request(args.api, "GET", "/api/v1/water-bodies?limit=500")
    }

    done = failed = skipped = 0
    for lake in lakes:
        try:
            wb = water_body(args.api, lake, existing)
        except urllib.error.HTTPError as exc:
            print(f"{lake.name}: could not trace or save the lake ({exc.code})")
            failed += len(windows)
            continue
        history = _request(args.api, "GET", f"/api/v1/sessions?water_body_id={wb['id']}&limit=100")
        have = {(s["start_date"], s["end_date"]) for s in history if s["status"] == "complete"}
        for start, end in windows:
            if (start.isoformat(), end.isoformat()) in have:
                skipped += 1
                continue
            result = None
            for cloud in (30.0, 60.0):
                result = assess(args.api, wb["id"], start, end, cloud, args.poll)
                if result["status"] == "complete":
                    break
                _request(args.api, "DELETE", f"/api/v1/sessions/{result['id']}")
            if result and result["status"] == "complete":
                risk = result.get("risk") or {}
                scene = (result.get("scene_capture_date") or "?")[:10]
                score = round((risk.get("score") or 0) * 100)
                print(
                    f"{lake.name} {start:%Y-%m}: scene {scene}, score {score} ({risk.get('level')})"
                )
                done += 1
            else:
                msg = (result or {}).get("status_message") or "no result"
                print(f"{lake.name} {start:%Y-%m}: no usable scene ({msg[:120]})")
                failed += 1
    print(f"assessed {done}, already there {skipped}, without a usable scene {failed}")
    return 0 if done or skipped else 1


if __name__ == "__main__":
    sys.exit(main())
