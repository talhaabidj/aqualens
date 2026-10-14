#!/usr/bin/env python3
"""Summarise what a release restated, from the public /api/v1/restatements endpoint.

Writes <report-dir>/summary.md and report.json for the deploy-production job artifact, which the
Outcome Reporter flow quotes on the original issue. Standard library only (runs in the
google/cloud-sdk image).

    python3 deploy/gcp/restatement_summary.py <api-url> <release-tag> <report-dir>
"""

from __future__ import annotations

import json
import sys
import urllib.request
from collections import Counter
from pathlib import Path


def fetch(api: str) -> list[dict]:
    with urllib.request.urlopen(f"{api.rstrip('/')}/api/v1/restatements?limit=500", timeout=60) as r:
        return json.load(r)


def markdown(rows: list[dict], tag: str) -> str:
    mine = [r for r in rows if (r.get("release_url") or "").endswith(f"/-/releases/{tag}")]
    moves = Counter(f"{r['old_level']} -> {r['new_level']}" for r in mine if r["old_level"] != r["new_level"])
    lines = [
        f"### Restatements in {tag}",
        "",
        f"{len(mine)} past public assessments were re-scored on the same scene with the new science.",
        f"{sum(moves.values())} changed risk level"
        + (": " + ", ".join(f"{k} ({v})" for k, v in sorted(moves.items())) if moves else "."),
    ]
    if mine:
        lines += ["", "| Session | Science | Score | Level |", "|---|---|---|---|"]
        for r in sorted(mine, key=lambda r: abs(r["new_score"] - r["old_score"]), reverse=True)[:20]:
            lines.append(
                f"| `{r['session_id'][:8]}` | {r['from_version']} -> {r['to_version']} | "
                f"{r['old_score'] * 100:.0f} -> {r['new_score'] * 100:.0f} | {r['old_level']} -> {r['new_level']} |"
            )
    return "\n".join(lines) + "\n"


def main(argv: list[str]) -> int:
    api, tag, out = argv[1], argv[2], Path(argv[3])
    rows = fetch(api)
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.json").write_text(json.dumps(rows, indent=2) + "\n")
    text = markdown(rows, tag)
    (out / "summary.md").write_text(text)
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
