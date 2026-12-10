# Running and operating AquaLens

How the product works, how to run it, every setting, what happens when something fails, the test
gates, the footprint and the deployment. The [README](../README.md) is the short version.

## How it works

Two pipelines. The **deterministic core** fetches the scene, computes the indices and the score:
pure, unit-tested numpy, and the only thing that decides a number. The **agent layer** (five Gemini
agents: Coordinator, Scout, Historian, Analyst, Reporter) chooses context, writes and self-critiques
the brief, and can never move the risk band; every agent has a deterministic fallback, and every call
is recorded in the per-session trace.

```mermaid
flowchart LR
    A[Pick area] --> B[Sentinel-2 L2A<br/>Planetary Computer] --> C[6 indices<br/>water mask] --> D[Score 0–100<br/>level · urgency]
    D --> E[Agent layer<br/>Coordinator → Scout → Historian → Analyst → Reporter]
    E --> F[Assessment page · PDF · STAC · alerts]
    D -.-> G[Earth Truth + NOAA lab truth<br/>on every change]
```

Diagrams of the system, the session lifecycle and the data model: [`docs/architecture.md`](architecture.md).
The agents, their tools and their cost controls: [`docs/agent_layer.md`](agent_layer.md).

## Quick start

```bash
cp .env.example .env          # add GOOGLE_API_KEY; everything else has a working default
docker compose up --build     # or scripts/run-docker.sh, which also stamps the build with its commit
```

The web app is at <http://localhost:3000> and the API at <http://localhost:8000> (OpenAPI at `/docs`).
The stack is built from the production images: PostgreSQL 16 + PostGIS + pgvector, a one-shot
migration job, then the API and the web app, each non-root on a read-only filesystem.

To fill it with real examples: `cd backend && python -m app.demo --api http://localhost:8000`.

Without Docker: `cd backend && pip install -e ".[dev]" && alembic upgrade head && uvicorn app.main:app --reload`,
then `cd frontend && pnpm install && pnpm dev`.

## Repository layout

```text
backend/app/services/   production science (provider, indices, risk model), pipeline, agents, planner, alerts
backend/app/science/    Earth Truth harness, invariants, NOAA lab truth, Upstream Watch, science version
backend/app/green/      footprint receipt per assessment, prompt budget
backend/truth/          frozen reference scenes, expectations, known violations (governed)
frontend/               Next.js 16 app: landing, /verified, dashboard, monitor, assessments
flows/                  GitLab Duo Agent Platform flows (AI Catalog) and their triggers
ci/                     licence gate, science gate, release evidence, catalog sync (with tests)
deploy/                 Cloud Run (keyless) and the PostGIS image
docs/                   architecture, agents, risk model, indices, API, user manual, footprint, history
```

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `GOOGLE_API_KEY` · `GOOGLE_API_KEY_FALLBACKS` | none | Gemini for the agent layer: the main key, then optional fallback keys (comma-separated, Secret Manager `aqualens-gemini-api-key-fallbacks`, blank by default) tried only while the keys before them are out of quota. |
| `AQUALENS_AGENTIC_MODE` | `true` | Run the agent layer; off means the deterministic narrator only. |
| `AQUALENS_FAKE_GEMINI` | `0` | No model calls at all (CI, offline demos). |
| `AQUALENS_ADMIN_TOKEN` | none | Operator key for deleting or editing shared water bodies. Unset leaves them open; a public deployment must set it. |
| `AQUALENS_ASSESSMENTS_PER_IP_PER_HOUR` · `AQUALENS_ASSESSMENTS_PER_HOUR` | `6` · `60` | Rate limits for new assessments and evidence. |
| `AQUALENS_GEMINI_CALLS_PER_DAY` | `0` (no limit); `deploy.sh` sets `350` unless the CI variable says otherwise | Gemini calls a day (Google's quota day, from midnight Pacific time) for assessments started without the operator key or an API key. Set it below the key's daily request quota so the operator's own runs keep a share (free tier, Flash Lite: 500 a day, so 350 leaves 150). Past it, public runs get the same science, score and confidence with the standard explanation and no model call; `/health/ai-budget` shows the state. |
| `AQUALENS_VAPID_PRIVATE_KEY` | none | Signs browser alerts for watched water bodies; unset disables them. |
| `AQUALENS_SMTP_HOST` (+ `_PORT`, `_USER`, `_PASSWORD`, `_STARTTLS`, `AQUALENS_MAIL_FROM`) | none | Email alerts for watched water bodies, double opt-in with one-click unsubscribe; unset disables them. |
| `AQUALENS_PUBLIC_API_URL` | none | Public API base for the links in emails (unset: the URL the sign-up came in on). |
| `AQUALENS_LLM_CACHE_TTL_HOURS` | `168` | How long an identical model request reuses its stored answer. |
| `GEMINI_MODEL` · `GEMINI_MODEL_LITE` | `gemini-3.5-flash-lite` · `gemini-3.5-flash-lite` | Since 21 Oct 2026 every agent uses Flash Lite: on the free tier it allows 15 requests a minute and 500 a day, against 5 and 20 for `gemini-2.5-flash`. `GEMINI_FALLBACK_MODELS` is the same single model, so a failed call falls back to the standard explanation, never to a model with a separate quota. |

Every setting, with its description: [`backend/app/core/config.py`](../backend/app/core/config.py) and
[`.env.example`](../.env.example). Every endpoint: [`docs/api_contract.md`](api_contract.md).

## Failure modes &amp; fallbacks

Every layer has a deterministic safety net so a session always produces a usable brief:

| Failure | Fallback |
|---|---|
| Gemini quota / 429 | Back off and retry; then each key in `GOOGLE_API_KEY_FALLBACKS` (optional, Secret Manager `aqualens-gemini-api-key-fallbacks`), tried only while the keys before it cool down; then the deterministic narrator. The assessment always completes, labelled `deterministic-narrator` when no model answered. |
| Coordinator parse error | Baseline plan: Scout + Analyst + Reporter (Historian when history exists). |
| Scout place lookup fails | Keep the water body name the user picked. |
| Historian failure | Analyst runs without the briefing; memory write is skipped. |
| Analyst failure | Deterministic narrator from `app.services.reasoning._fake_bundle`. |
| Reporter failure | Deterministic citizen summary from `app.services.citizen_summary`. |
| Outline part land (20 to 50 % water) or mostly land (< 20 %) | Only its water, away from the shore, is scored, so with enough clear water it gets the full agent chain and a verdict that says it covers only that water, with the outline's water share. A mostly-land outline with too little clear water gets a *Not water* summary, no verdict and no agents. |
| Cloud over the water | Cloud, shadow and cirrus are never scored; the newest scene with a clear view of the water is used instead. If none in the window has one, the assessment says so instead of scoring cloud. |
| Too little clear water (< 0.5 ha) | No score and no level: the assessment says "not enough clear water to score", sends no alert, and ranks first for a field sample. |
| WeasyPrint render error | API returns 500 with the original message. A cached PDF is never stale: its key covers the renderer and every row it shows, so any change renders a new one. |

All failures are recorded in the per-session trace — degraded behaviour is never silent.

## Tests and quality gates

| Gate | Command | Size |
|---|---|---|
| Backend | `cd backend && pytest -q && ruff check . && black --check . && mypy` | 480+ tests, SQLite, no network |
| Frontend | `cd frontend && pnpm typecheck && pnpm lint && pnpm stylelint && pnpm test` | 95+ unit tests; Playwright e2e with axe WCAG 2.1 AA, keyboard and Lighthouse budgets |
| End to end | `pnpm e2e` (Playwright against the built app) | runs in CI |
| Earth Truth | `cd backend && python -m app.science.golden verify && python -m app.science.earth_truth check` | 20 real scenes, 87 checks |
| NOAA lab truth | `python -m app.science.noaa check` | 213 lab match-ups |
| CI tooling | `pytest -q ci/ kit/tests adopters/ndvi-drought/tests` | licence gate, science gate, release evidence, Science Gate kit and its adopter |
| Sign-off | `python ci/dco_check.py` (merge requests) | every commit a person makes carries `Signed-off-by` (Developer Certificate of Origin 1.1); automation's commits are certified by the person who merges them |
| Dependencies | `pip-audit` | no known vulnerabilities (35 fixed in October 2026); also every morning, because advisories appear without a push |

GitLab CI runs every gate on each merge request, scoped to what changed, and measures its own energy
with Eco CI.

**When main fails.** A merge request pipeline runs only what the change touches, so main can fail on
something no open merge request runs (on 20 October, new advisories turned `pip-audit` red overnight
and twelve merge requests were merged on top of it before anyone noticed). Now a failed job on main or
on the daily schedule opens one issue labelled `main-failing`, listed first in the go-ahead inbox; every
merge request then fails its last job, `main-health`, unless it is the fix. ("Pipelines must succeed",
which would make GitLab refuse that merge, is a setting this project's role cannot change, so the red
job, the inbox and the merge helper are the stop.) The issue closes itself when the failed jobs pass on main again
(`ci/main_health.py`). Two limits: `main-health` runs only when a merge request's pipeline runs, so a
merge request whose pipeline went green before main failed is not checked again (the inbox says not to
merge anything else meanwhile), and one that failed the check stays red after main recovers until
`main-health` is retried or the branch is pushed again.

## Footprint

Every assessment stores a measured carbon, water and energy receipt (ISO/IEC 21031 SCI, with a 90 %
interval), shown on the session page and aggregated on `/verified`; every CI pipeline reports its
own energy through Eco CI. Measured on the same lake and window, a fresh assessment went from
0.80 g to 0.28 g CO₂e (12 to 4 Gemini calls), an unchanged re-assessment costs 0.016 g (no model
call), and a main pipeline from 0.284 g to 0.100 g. Method, coefficients, every change and its
evidence: [`docs/green.md`](green.md).

## Deployment

Production runs on free tiers since 26 October: the API and its Postgres on Render and the web app
on Vercel, deployed by the manual `deploy-hosted` job and checked daily by the production checks:
[`deploy/hosted/README.md`](../deploy/hosted/README.md). A Google Cloud Run layout is also written as
code, deployed by the pipeline after a manual approval with no stored cloud keys (Workload Identity
Federation), but has not run: [`deploy/gcp/README.md`](../deploy/gcp/README.md).
Before that approval, `deploy-staging` deploys the same images inside the pipeline (PostGIS,
migrations, API and web app), runs the production checks against them and one real assessment on
live Sentinel-2 imagery, and records it as the GitLab `staging` environment
([`deploy/staging/deploy.sh`](../deploy/staging/deploy.sh)). First run, on `main` at e383c6e2
([job](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/jobs/17262042386)): migrations, health and web app answered, Earth Truth passed on the
deployed build with no new violations, and the live assessment of Lake Nasser completed in 5 s on
the 16 October 2026 Sentinel-2 scene (medium confidence, low risk level, score 0.30 out of 100). Staging has no Gemini key, so the
narrative is the deterministic one and the Gemini model check reads "not checked".
The May 2026 deployment (Vercel, Render, Supabase) and the original GitHub Actions workflow are kept,
unchanged, as the "before" of this project in [`docs/history/`](history/).
