# AGENTS.md — rules for every agent working on AquaLens

This file is read by GitLab Duo agents and flows, and by coding assistants used on this
repository. Humans follow it too.

## What AquaLens is
AquaLens screens lakes, reservoirs and rivers for water-quality risk from Sentinel-2 satellite
imagery. It produces a deterministic 0–100 advisory score per area. People and agencies act on
these numbers, so **the science is the product**: a change that moves a score is a public-facing
change, even when every unit test passes.

## The science rules (non-negotiable)
1. **Deterministic sensing first, agents second.** Agents may investigate, explain, propose and
   write code. Agents never decide a score, a risk level or an alert.
2. **Never edit the approved science state.** Agents must not modify `backend/truth/expectations.json`,
   `backend/truth/known_violations.json` (agents may only *report* resolved entries for a human to remove),
   `backend/truth/sites.toml`, `backend/truth/sites.lock.json`, `backend/truth/golden/**`, or the
   thresholds in `backend/app/science/invariants.py`. Re-baselining expectations is a governed
   human decision made in a dedicated merge request. The public science version
   (`backend/app/science/version.py`) is bumped only by a human at science sign-off, because a bump
   triggers public restatements of past assessments; agents state the proposed bump in the MR.
3. **Every science change carries its evidence.** A merge request that changes anything under
   `backend/app/services/` (indices, hazard, confidence, risk model, satellite provider) or `backend/app/science/` must
   include the Earth Truth before/after table (`python -m app.science.earth_truth check`) and state
   in plain words which public scores move and why.
4. **Physics before code.** If an Earth Truth invariant fails, find the physical cause (data format,
   units, masking, geometry) before changing code. Quote the numbers. Never loosen an invariant to
   make it pass.
5. **Say what you don't know.** If the evidence is insufficient, write that in the issue or merge
   request and ask a human. Never invent numbers, sources, test results or pipeline outcomes.
6. **Propose, then wait for a go-ahead (Assisted).** Before you change anything (a branch, a commit,
   a merge request, release notes, a restatement), post the proposal: what, why, the evidence links
   and the exact diff or text, then stop. You act only on a go-ahead by a science owner (or, for
   releases, a maintainer) listed in `.gitlab/CODEOWNERS`, given after your proposal: the issue
   assigned to you, or a comment that mentions you and contains `go-ahead`. Do exactly what the
   approved proposal says; if the code moved
   since, ask for a new proposal. A note that only reads and explains starts with
   "Advisory: no action taken." and never moves the loop forward on its own.

## Repository map
- `backend/app/services/` — production science (provider, indices, risk model) and API services.
- `backend/app/science/` — Earth Truth: reference scenes, invariants, harness (verification only).
- `backend/truth/` — reference sites, pinned scenes, approved expectations (governed).
- `frontend/` — Next.js app.
- `.gitlab-ci.yml` — CI/CD; every job is energy-measured with Eco CI.

## Commands (from `backend/`)
- Tests: `pytest -q` (SQLite, no network).
- Lint/format: `ruff check . && black --check .`
- Earth Truth: `python -m app.science.golden verify && python -m app.science.earth_truth check`

## Engineering conventions
- Python 3.11+, typed functions, pure functions for science, numpy vectorised, no per-pixel Python
  loops. State the time complexity of new algorithms in the docstring.
- Small, reviewable merge requests; one concern each; tests in the same merge request.
- Conventional Commits (`feat:`, `fix:`, `ci:`, `docs:` …) with a DCO sign-off line
  (`git commit -s`). No co-author trailers.
- No secrets in code, logs or artefacts; configuration via environment variables.
- Third-party code must be under an OSI-approved licence; record it in `NOTICE.md`.
