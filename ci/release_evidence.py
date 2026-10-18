"""Assemble a release's evidence bundle from the artifacts of the pipeline that approved it.

The bundle (uploaded to the project's generic package registry and linked from the release) holds:

- ``release-notes.md``: the human-approved notes from the Release Scribe merge request, followed by
  a verification section generated here from this pipeline's results (never written by a model);
- the Earth Truth report (``summary.md``, ``report.json``), the licence-gate report, the container
  scan and every CycloneDX SBOM the analyzers produced, and the image digests;
- the approval ledger (``approval-ledger.json``, ci/approval_ledger.py): every decision a person made
  and every step an agent took for this release, each chained to GitLab objects by SHA-256;
- the lab truth of this build (NOAA in western Lake Erie and GLORIA out of sample), the science
  benchmark, and the frozen reference scenes' lock file (each cut's SHA-256) with the approved
  expectations, so the science that was released can be re-checked offline;
- ``manifest.json``: SHA-256 of every file, so the bundle can be checked after download.

Missing inputs are reported as missing in the notes, never invented. Time complexity O(total bytes).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
from collections import Counter
from pathlib import Path

ARTIFACTS = {
    "earth-truth-summary.md": "reports/earth-truth/summary.md",
    "earth-truth-report.json": "reports/earth-truth/report.json",
    "licences.md": "reports/licences.md",
    "container-scanning.json": "gl-container-scanning-report.json",
    "api-image-digest.txt": "api-digest.txt",
    "web-image-digest.txt": "web-digest.txt",
    "approval-ledger.json": "reports/approval-ledger.json",
    "noaa-lab-truth.md": "reports/noaa/summary.md",
    "noaa-lab-truth.json": "reports/noaa/report.json",
    "gloria-lab-truth.md": "reports/gloria/summary.md",
    "gloria-lab-truth.json": "reports/gloria/report.json",
    "benchmark.md": "reports/benchmark/summary.md",
    "reference-scenes.lock.json": "backend/truth/sites.lock.json",
    "expectations.json": "backend/truth/expectations.json",
    "known-violations.json": "backend/truth/known_violations.json",
}


def _first_line(path: Path) -> str:
    return path.read_text().strip().splitlines()[0] if path.exists() else "missing"


def _vulnerabilities(path: Path) -> str:
    if not path.exists():
        return "container scan report missing"
    found = json.loads(path.read_text()).get("vulnerabilities", [])
    if not found:
        return "no known vulnerabilities"
    counts = Counter(v.get("severity", "Unknown") for v in found)
    order = ["Critical", "High", "Medium", "Low", "Info", "Unknown"]
    return ", ".join(f"{counts[s]} {s.lower()}" for s in order if counts.get(s))


def _licences(path: Path) -> str:
    if not path.exists():
        return "licence report missing"
    lines = path.read_text().splitlines()
    return next(
        (line for line in lines if "components checked" in line), "licence report unreadable"
    )


def _earth_truth(path: Path) -> str:
    if not path.exists():
        return "Earth Truth report missing"
    summary = json.loads(path.read_text()).get("summary", {})
    return (
        f"{summary.get('sites', '?')} reference scenes, status **{summary.get('status', '?')}**, "
        f"{len(summary.get('new_violations', []))} new and "
        f"{len(summary.get('known_violations', []))} known violations, "
        f"{summary.get('sites_with_regressions', '?')} sites with unexpected score changes"
    )


def _ledger(path: Path) -> str:
    if not path.exists():
        return "approval ledger missing"
    doc = json.loads(path.read_text())
    c = doc["counts"]
    statuses = Counter(r["status"] for r in doc["rules"])
    rules = ", ".join(f"{n} {s}" for s, n in sorted(statuses.items()))
    return (
        f"{c['merge_requests']} merge requests, {c['person_entries']} entries by people and "
        f"{c['agent_entries']} by agents; rules: {rules}; head `{doc['head'][:16]}`"
    )


def _lab(path: Path, name: str) -> str:
    if not path.exists():
        return f"{name} report missing"
    o = json.loads(path.read_text()).get("summary", {}).get("overall")
    if not o or "n" not in o:
        return f"{name} report unreadable"
    rho = (
        f"rank correlation {o['spearman_rho']}"
        if "spearman_rho" in o
        else "too few for a correlation"
    )
    r = o.get("risk_level") or {}
    keys = (
        "of_those_flagged_medium_or_high",
        "alert_level_1_or_above",
        "of_those_flagged_medium_or_high_anyway",
        "below_alert_level_1",
    )
    flags = (
        f"; {r['of_those_flagged_medium_or_high']} of {r['alert_level_1_or_above']} alert-level samples "
        f"flagged, {r['of_those_flagged_medium_or_high_anyway']} of {r['below_alert_level_1']} below it"
        if all(k in r for k in keys)
        else ""
    )
    return f"{o['n']} match-ups, {rho}{flags}"


def verification(root: Path, version: str) -> str:
    pipeline = os.environ.get("CI_PIPELINE_URL", "(local run)")
    sha = os.environ.get("CI_COMMIT_SHA", "(unknown)")
    licence_line = _licences(root / "reports/licences.md")
    sboms = sorted(p.name for p in root.glob("**/gl-sbom-*.cdx.json"))
    return "\n".join(
        [
            "",
            "## Verification (generated by the release pipeline)",
            "",
            f"- Version {version}, commit `{sha[:12]}`, pipeline {pipeline}",
            f"- Earth Truth: {_earth_truth(root / 'reports/earth-truth/report.json')}",
            f"- Licences: {licence_line}",
            f"- Approval ledger: {_ledger(root / 'reports/approval-ledger.json')}",
            f"- Lab truth, NOAA (western Lake Erie): {_lab(root / 'reports/noaa/report.json', 'NOAA')}",
            f"- Lab truth, GLORIA (out of sample): {_lab(root / 'reports/gloria/report.json', 'GLORIA')}",
            f"- Pipeline footprint (SCI, Eco CI): the green-report job of {pipeline}",
            f"- API image: `{_first_line(root / 'api-digest.txt')}`",
            f"- Web image: `{_first_line(root / 'web-digest.txt')}`",
            f"- Container scan (API image): {_vulnerabilities(root / 'gl-container-scanning-report.json')}",
            f"- SBOMs (CycloneDX): {', '.join(sboms) if sboms else 'none produced'}",
            "",
        ]
    )


def build(root: Path, version: str, notes: Path, out: Path) -> dict[str, str]:
    out.mkdir(parents=True, exist_ok=True)
    text = (
        notes.read_text()
        if notes.exists()
        else f"# AquaLens v{version}\n\n(release notes missing)\n"
    )
    (out / "release-notes.md").write_text(text.rstrip() + "\n" + verification(root, version))
    for name, rel in ARTIFACTS.items():
        if (root / rel).exists():
            shutil.copyfile(root / rel, out / name)
    for sbom in root.glob("**/gl-sbom-*.cdx.json"):
        if out not in sbom.parents:
            shutil.copyfile(sbom, out / sbom.name)
    manifest = {
        p.name: hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(out.iterdir())
        if p.is_file() and p.name != "manifest.json"
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--version", required=True)
    parser.add_argument("--notes", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=Path("evidence"))
    parser.add_argument("--root", type=Path, default=Path("."))
    args = parser.parse_args(argv)
    manifest = build(args.root, args.version, args.notes, args.out)
    print((args.out / "release-notes.md").read_text())
    print(f"{len(manifest)} files in the evidence bundle")
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
