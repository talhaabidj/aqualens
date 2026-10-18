"""One real assessment on a deployed AquaLens: live Sentinel-2 imagery, the production science.

Creates a water body over Lake Nasser (Egypt; desert skies, so a clear scene within 45 days is
almost certain), starts an assessment and waits for it. It passes when the assessment completes with
a score and a confidence, or completes as "insufficient" with that reason; it fails when the
assessment fails or does not finish in time (a poll that fails is retried until then). Writes the
result as JSON.

Usage: python3 deploy/staging/smoke.py <api-url> [out.json]
"""

from __future__ import annotations

import json
import sys
import time
import urllib.request
from datetime import date, timedelta
from pathlib import Path
from typing import Any

# A 2 km square of open water in Lake Nasser.
LAKE = [[32.69, 22.89], [32.71, 22.89], [32.71, 22.91], [32.69, 22.91], [32.69, 22.89]]
TIMEOUT_S = 420


def call(method: str, url: str, body: dict[str, Any] | None = None) -> Any:
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(
        url, data=data, method=method, headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.load(response)


def main(api: str, out: Path | None = None) -> int:
    today = date.today()
    session = call(
        "POST",
        f"{api}/api/v1/sessions",
        {
            "new_water_body": {
                "name": "Staging check: Lake Nasser",
                "geometry": {"type": "Polygon", "coordinates": [LAKE]},
            },
            "start_date": (today - timedelta(days=45)).isoformat(),
            "end_date": today.isoformat(),
            "max_cloud_cover": 20,
        },
    )
    started = time.monotonic()
    detail: dict[str, Any] = session
    failed_polls = 0
    while time.monotonic() - started < TIMEOUT_S:
        try:
            detail = call("GET", f"{api}/api/v1/sessions/{session['id']}")
        except OSError as exc:  # a slow or dropped poll is retried until the deadline
            failed_polls += 1
            print(f"poll failed: {exc}", file=sys.stderr)
            time.sleep(5)
            continue
        if detail["status"] in ("complete", "failed"):
            break
        time.sleep(5)
    quality = detail.get("quality") or {}
    risk = detail.get("risk") or {}
    result = {
        "status": detail["status"],
        "seconds": round(time.monotonic() - started, 1),
        "scene_id": detail.get("scene_id"),
        "scene_capture_date": detail.get("scene_capture_date"),
        "confidence": quality.get("level"),
        "score": risk.get("score"),
        "level": risk.get("level"),
        "message": detail.get("status_message"),
        "failed_polls": failed_polls,
    }
    if out:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(result, indent=2) + "\n")
    print(f"live assessment: {json.dumps(result)}")
    complete = result["status"] == "complete"
    scored = result["score"] is not None or result["confidence"] == "insufficient"
    return 0 if complete and scored else 1


if __name__ == "__main__":  # pragma: no cover
    sys.exit(
        main(sys.argv[1].rstrip("/"), Path(sys.argv[2]) if len(sys.argv) > 2 else None)
    )
