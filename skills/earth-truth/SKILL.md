---
name: earth-truth
description: Read and quote AquaLens Earth Truth reports (reference scenes, physics invariants, approved values, exit codes) without inventing numbers. Use when a task mentions Earth Truth, an earth-truth job, report.json, expectations.json, an invariant or a score that moved.
metadata:
  slash-command: enabled
---

# Earth Truth

Earth Truth runs the production science on 20 frozen Sentinel-2 L2A reference scenes
(`backend/truth/golden/`, listed in `backend/truth/sites.toml`) and checks two things:

1. **Physics invariants** (`backend/app/science/invariants.py`): dark water in NIR (p10 ≤ 0.03) and
   SWIR (p50 ≤ 0.03), reflectance in range, land controls not classified as water, no cloud pixel
   scored, the water test keeps at least 60 % of SCL water, glint lowers confidence, and the same
   calm site looks the same across ESA processing baselines.
2. **Approved values** (`backend/truth/expectations.json`): each site's outputs (score, level,
   indices, confidence) within the tolerances in that file.

## Where the results are
- Merge request or main pipeline, job `earth-truth`: `reports/earth-truth/report.json` and
  `summary.md`. Default branch: `/api/v4/projects/<id>/jobs/artifacts/main/raw/reports/earth-truth/report.json?job=earth-truth`.
- `report.json` → `summary.status` (`pass`, `known`, `moved`, `fail`), `summary.new_violations`,
  `summary.known_violations`, and per site: outputs, regressions against the approved values,
  invariant results with value and limit, processing baseline.

## Exit codes
| Code | Status | Meaning | What happens |
|---|---|---|---|
| 0 | pass | physics holds, approved values match | nothing to do |
| 1 | fail | a new physics violation | pipeline fails; triage the cause |
| 3 | known | only violations tracked in `backend/truth/known_violations.json` | warning |
| 4 | moved | physics holds but approved values moved | warning on a merge request, failure on main; needs a governed re-baseline |

## Rules
- Quote numbers exactly as the report gives them: site, output, before (approved), after, limit.
- "moved" is expected on a science merge request until its re-baseline; it is never fixed by editing
  `expectations.json` by hand. The `earth-truth-rebaseline` manual job, started by a science owner,
  regenerates it with `python -m app.science.earth_truth baseline`.
- Never edit anything under `backend/truth/` or the thresholds in `invariants.py`, and never propose
  loosening an invariant to make it pass.
- If a number is not in the report, write "not measured".
