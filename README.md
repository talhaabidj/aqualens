<div align="center">

<img src="assets/logo-animated.svg" width="720" alt="AquaLens" />

**Satellite screening for drinking-water utilities and reservoir managers: which water to sample first, from science that checks itself.**

[![License: MIT](https://img.shields.io/badge/license-MIT-facc15.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776ab.svg)](https://python.org)
[![Next.js 16](https://img.shields.io/badge/next.js-16-000000.svg)](https://nextjs.org)
[![GitLab Duo Agent Platform](https://img.shields.io/badge/GitLab%20Duo-Agent%20Platform-fc6d26.svg)](flows/)

[User manual](docs/user_manual.md) · [Architecture](docs/architecture.md) · [Agent layer](docs/agent_layer.md) · [Duo platform](docs/duo_platform.md) · [MCP](docs/mcp.md) · [Science Gate kit](kit/README.md) · [Risk model](docs/risk_model.md) · [Spectral indices](docs/spectral_indices.md) · [API](docs/api_contract.md) · [Footprint](docs/green.md) · [Deploy](deploy/gcp/README.md)

</div>

**GitLab "Life After Code" hackathon entry: Path B · Assisted** (Bring Your Own; opted in to Most
Environmentally Impactful). Agents and flows propose and then wait: a person gives the go-ahead at
every stage, as the [go-ahead table](#a-go-ahead-at-every-stage) shows. No flow can merge, approve,
relabel or delete, and no science change merges without the science owner's sign-off.

The original project is [AquaLens on GitHub](https://github.com/talhaabidj/aqualens) (MIT, May 2026,
frozen at `4f20005`). Everything in the GitLab lifecycle below (Earth Truth, NOAA lab truth, the Duo
flows and agents, the science gate, restatements, the CI/CD stages) was built on or after
5 October 2026.

**Start here:**
[the development run](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/blob/main/docs/assisted_loop.md#development-run) (one live issue taken from
satellite evidence to a release, every step linked) ·
[release v1.1.0](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/releases/v1.1.0) with its evidence bundle ·
[the go-ahead table](#a-go-ahead-at-every-stage) ·
[pipelines on main](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/pipelines?ref=main) ·
[lab truth and its false alarms](docs/risk_model.md) ·
[the science, reproduced offline](notebooks/science_reproduced.ipynb).

> **Advisory only.** AquaLens does not certify water safety, detect toxins, or replace laboratory testing. It is a triage tool that tells field teams *where to sample first*.

| | Before (May 2026, GitHub) | After (GitLab, v1.1.0) |
|---|---|---|
| Is the science right? | synthetic unit tests, green while every post-2022 score was inflated | **Earth Truth**: production science on 20 real scenes, 87 physics checks in CI; **NOAA lab truth** on 213 samples; **GLORIA lab truth** out of sample on 559 samples from 11 countries |
| Does the score mean anything? | level in the lab's WHO band 33 %; 1 of 143 alert-level samples flagged | **58 %; 122 of 143 flagged**; false alarms stated (20 of 70) |
| A data provider changes its format | invisible | **Upstream Watch** files evidence; **Science Triage → Science Fix → Drift Explainer** propose; the owner approves each step |
| A science fix lands | scores change silently | governed re-baseline, **science-gate**, **public restatement** of every past result |
| Release and security | manual, unscanned | release with notes, SBOMs and evidence bundle; SAST, secrets, dependency/container scans, licence gate, pip-audit |
| Does it hold elsewhere? | unknown | **GLORIA, out of sample**: 559 lab samples from lakes and rivers in 11 countries, ρ 0.66 (NOAA 0.81); weaker on clear lakes, published as it came out |
| Where should we sample first? | not checked | on survey days with several stations, the station AquaLens scores highest was the lab's worst one on **55 % of days** (NOAA, random pick 16 %) and **35 %** out of sample (GLORIA, random 21 %); catching it on 8 days in 10 takes **2 lab samples a day instead of 6** (NOAA, about US$544 saved a survey day; 3 instead of 5 out of sample) |
| Who approved what? | not recorded | **approval ledger** per release: v1.1.0 has 63 merge requests, 53 agent runs and 9 agent commits, every go-ahead linked and hashed; all four rules hold |
| In production | a free host that slept | daily production check (health, Earth Truth on the deployed build, science health, Gemini models) that opens an incident issue; Lighthouse budgets in CI; assessment page 3.85 → 1.17 MB |
| Footprint | unmeasured | SCI receipt on every assessment (0.80 → 0.28 g CO₂e) and every pipeline (0.284 → 0.100 g), recomputed by the GSF Impact Framework within 0.5 % |

### A go-ahead at every stage

| Stage | Agent or CI proposes | Your go-ahead | Evidence |
|---|---|---|---|
| **Plan** | Upstream Watch (a schedule you turn on, or a pipeline you run) checks live scenes and files an evidence issue. Upstream Analyst (advisory) classifies it as soon as it is filed. | Upstream Analyst is started on every new evidence issue through the flows API and posts its classification (advisory). You read both, then move the issue to **In progress** to start Science Triage, or close it. | Development run: [#7](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/7), [Upstream Analyst](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/7#note_4032352601). [`upstream-watch`](.gitlab-ci.yml), [Upstream Analyst](flows/upstream-analyst.yml). Earlier: [job](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/jobs/17179550433) → [#1](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/1) |
| **Create** | Science Triage (advisory) posts the diagnosis and plan. Science Fix Proposal (advisory) posts the exact diff and tests. | You **assign the issue to Science Fix Proposal** to have the plan written as an exact diff, then **assign it to Science Fix** to have that diff committed and a draft MR opened (or comment `go-ahead on triage <link>` / `go-ahead on proposal <link>`). | Development run: [triage](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/7#note_4032373011) → [proposal not approved](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/7#note_4032470614) → [revised](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/7#note_4032507660) → [!68](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/68). [Science Fix Proposal](flows/science-fix-proposal.yml), [Science Fix](flows/science-fix.yml). Earlier, one-step design: [triage](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/1#note_4014649128) → [!42](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/42) |
| **Verify** | The MR pipeline runs the tests, Earth Truth (20 scenes, 87 checks), NOAA lab truth and the benchmark. Drift Explainer (advisory) explains the before/after when the MR is marked ready. | You read the pipeline, then **mark the draft MR ready**: Drift Explainer posts the before/after. | Development run: [before/after on !68](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/68#note_4034098013). [verify stage](.gitlab-ci.yml), [Drift Explainer](flows/drift-explainer.yml). Earlier: [before/after on !42](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/42#note_4014813119) |
| **Secure** | SAST, secret detection, dependency and container scanning, pip-audit, licence and lockfile gates. Duo Code Review (advisory) when you add it as a reviewer. | You fix or dismiss each finding. A failing gate blocks the merge. | Development run: [Duo Code Review on !68](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/68#note_4034101308). [secure stage](.gitlab-ci.yml), [licence gate](ci/licence_gate.py). Earlier: Duo Code Review [on !53](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/53) found a misregistration, filed as [#5](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/5) |
| **Package** | After a release merge: candidate images tagged by commit SHA, scanned, with SBOMs and the evidence bundle. | You read the scans and the bundle. Nothing is tagged or deployed before the release and deploy go-aheads. | Development run: [pipeline 2958005786](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/pipelines/2958005786). [package jobs](.gitlab-ci.yml). Earlier: [pipeline 2948323373](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/pipelines/2948323373) |
| **Release** | Release Scribe Proposal (advisory) posts the notes and changelog. Release Scribe opens the release MR after your go-ahead. | You **assign the release issue to Release Scribe** (or comment `go-ahead on proposal <link>`), then you merge the release MR, run the manual `release` job, and run the manual `deploy-production` job. | Development run: [#8](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/8) → [!69](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/69) → [v1.1.0](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/releases/v1.1.0). Staging, development run: [deploy-staging](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/jobs/17262042386) on the [`staging` environment](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/environments/41638527) (Earth Truth on the deployed build, one live Sentinel-2 assessment). [Release Scribe Proposal](flows/release-scribe-proposal.yml), [Release Scribe](flows/release-scribe.yml), [`release` and `deploy-production`](.gitlab-ci.yml). Earlier: [!51](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/51) |
| **Configure** | Changes to CI, flow triggers, the flow sandbox or the deployment arrive as merge requests, checked by the Duo policy. | You approve and merge the MR. GitLab reads the sandbox config from the default branch only. | Development run: [catalog-1.4.0](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/pipelines/2956854553). [agent-config.yml](.gitlab/duo/agent-config.yml), [triggers.toml](flows/triggers.toml), [deploy/gcp](deploy/gcp/) |
| **Monitor** | monitor-production checks health and the physics on the deployed build, and production-health repeats that every day. Upstream Watch reports live-imagery failures as issues. Outcome Reporter (advisory) summarises when asked. | You decide the action: roll back, ask for triage, or close the issue. | Development run: [outcome on #7](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/7#note_4034152888), [#9](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/9). [monitor-production](.gitlab-ci.yml), [Outcome Reporter](flows/outcome-reporter.yml). Earlier: [#1](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/1) |
| **Govern** | The Earth Truth tool re-baselines the approved values when a science owner starts it. The science gate checks for the owner's sign-off after the latest push and a settled Earth Truth result. Restatement Writer (advisory) drafts the public notice when asked. Each release's approval ledger lists every go-ahead and every agent step behind it, chained with SHA-256 and checked against GitLab. | You run the manual `earth-truth-rebaseline` job, add `science-signoff`, run the manual `science-gate` job and merge. You approve the restatement text. | Development run: [re-baseline job](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/jobs/17252484107), [science-gate](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/jobs/17252484106). [science gate](ci/science_gate.py), [re-baseline](ci/commit_rebaseline.py), [AGENTS.md](AGENTS.md), [approval ledger v1.1.0](backend/ledgers/v1.1.0.json) ([how](docs/assisted_loop.md#approval-ledger)). Earlier: [science-gate on !58](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/jobs/17186031299) |

Every go-ahead is something a person does in GitLab: a status change, an assignment, marking a merge request ready, an approval, a comment, a label, a merge or a manual job. [`ci/duo_policy.py`](ci/duo_policy.py) fails CI if a flow could change the repository before one, if a trigger is not a human action, or if a job that releases or deploys is not manual. The [development run](docs/assisted_loop.md#development-run) took one real issue from live evidence to release v1.1.0 on 16 and 17 October, from the owner's account during development. The [reference run](docs/assisted_loop.md) records each go-ahead of one full loop. Earlier runs (13 and 14 October) used a one-step design, in which the reply approving a triage plan also started the commit, and were run from the owner's account during development.

---

## Who it is for

On 2 August 2014 a cyanobacteria bloom surrounded the Lake Erie intake that supplies Toledo, Ohio;
microcystin got through treatment and more than 400,000 people were told not to drink their tap
water until 4 August ([Circle of Blue](https://circleofblue.org/2014/world/toledo-issues-emergency-warning-residents-drink-water)).
Lab samples are precise but sparse; satellites see every lake every few days. AquaLens is the
screening layer in between:

- **Drinking-water utilities** watch every source reservoir from space. A water body flagged as a
  drinking-water source ranks first for sampling, and its alerts stay on screen until dismissed.
- **Reservoir and lake managers** spend a limited lab budget where it counts: the sampling planner
  ranks water bodies by the chance that a lab sample would put them in a different risk band than
  the satellite did (value of information; its uncertainty is measured against NOAA lab samples).
- **Agencies reporting water quality** get coverage for lakes nobody samples, as open data (STAC and
  CSV). In the 2024 UN-Water report on SDG 6.3.2, only 3 % of the data came from the poorer half of
  UN member states ([UNEP GEMS/Water](https://gemstat.org/2024-sdg-632/)).

A screening tool is only useful if its science stays right. That is what the rest of this
repository is about.



## Life after code: AquaLens Earth Truth

AquaLens shipped in May 2026 with every test green. Its science was still wrong. In January 2022
ESA changed how Sentinel-2 surface reflectance is encoded (processing baseline 04.00 adds a
+1000 offset to every pixel), AquaLens never subtracted it, and its synthetic-data tests could not
notice. The same calm part of Lake Erie reads 0.008 near-infrared reflectance in a 2021 scene and
0.107 in a 2025 scene; clear water should be dark (< 0.03). Every post-2022 score is inflated.

This repository is what keeps a satellite model correct after the code is written, on GitLab:

- **Earth Truth** re-runs the production science on 20 real Sentinel-2 scenes from five
  continents (large and small lakes, a drinking-water reservoir, a river, broken cloud, sun glint,
  both sides of ESA's 2022 change, land and city controls; frozen with SHA-256) and runs 87 physics
  checks that no reviewer or model can argue with: clear water is dark, cloud is never scored, the
  water test agrees with ESA's own scene classification, a glinting scene is never shown with full
  confidence. Known failures are listed, with their reason, in `backend/truth/known_violations.json`;
  the list can only shrink without a person.
- **NOAA lab truth** checks the science against water samples analysed in a lab: 213 western Lake
  Erie samples from NOAA GLERL / CIGLR (2016–2022) matched to a clear Sentinel-2 overpass on the sample day or the day before or after.
  AquaLens's NDCI ranks chlorophyll-a well (Spearman ρ = 0.81, 95 % CI 0.75–0.86). Its risk level
  now follows the WHO alert levels for chlorophyll, and against those lab samples it lands in the
  lab's own WHO band 58 % of the time (33 % before), flags 122 of the 143 samples at alert level 1
  or above (1 before), and flags all 3 samples above the EPA microcystin limit (1 before). The
  cost: 20 of the 70 samples below alert level 1 are flagged too (0 before). The chlorophyll
  estimate still reads low (median −5.4 µg/L); it is labelled experimental wherever it is shown ([`app/science/noaa.py`](backend/app/science/noaa.py), [risk model](docs/risk_model.md)).
- **GLORIA lab truth** repeats the check out of sample: 559 lab chlorophyll-a samples from lakes and
  rivers in 11 countries (GLORIA, CC BY 4.0; Lake Erie left out), none of which any AquaLens choice
  was made on. The ranking holds but is weaker (ρ = 0.66, 95 % CI 0.60–0.72); 222 of 255 alert-level
  samples are flagged and 169 of 304 below it are flagged too. Clear lakes are the weak spot (Europe
  ρ = 0.21, Oceania 0.27, median lab chlorophyll 2–4 µg/L), published as it came out
  ([`app/science/gloria.py`](backend/app/science/gloria.py)).
- **Where to sample first, checked.** AquaLens's promise to a water manager is a ranking: sample
  here first. On the 28 NOAA survey days with at least three stations and one at the alert level,
  the station AquaLens scores highest was the one the lab found worst on 55 % of days (95 % CI
  37–73 %; a random station 16 %) and at the alert level on 93 % (random 71 %). Out of sample (40
  GLORIA days) the worst station is picked on 35 % of days (22–50 %; random 21 %), and the
  alert-level hit, 92 %, is barely above a random pick's 85 % because most stations on those days
  were already above it. As a budget: to catch the day's worst station on 8 days in 10, AquaLens's
  order needs 2 samples a day on NOAA against 6 in a random order (4 fewer, 95 % CI 2–4, about
  US$544 a survey day at US$136 an ELISA test), and 3 against 5 out of sample (2 fewer, 0–3, so not
  established there) ([`app/science/sampling_backtest.py`](backend/app/science/sampling_backtest.py)).
- **Governance** ([`AGENTS.md`](AGENTS.md)): agents investigate, explain and write fixes; they
  never decide a score. A change that moves the science waits at a manual `science-gate` job until a
  science owner (`CODEOWNERS`) signs it off after the latest push, and the gate refuses until the
  governed re-baseline has landed. When a fix moves published scores, every past assessment is
  re-scored and the change is published as a restatement on [`/verified`](frontend/app/(marketing)/verified/page.tsx)
  and on the assessment itself. Each release has an [approval ledger](docs/assisted_loop.md#approval-ledger):
  every decision a person made and every step an agent took, read from GitLab, chained with SHA-256
  and checked against four rules (a person merged everything; every agent commit came after a
  science owner's go-ahead; the science gate passed; a person released). v1.1.0: 63 merge
  requests, 53 agent runs, 9 agent commits, all four rules hold.
- **GitLab Duo Agent Platform** ([`flows/`](flows/), [`agents/`](agents/), published to the AI
  Catalog): nine flows, two agents for Duo Chat (the Science Reviewer explains why a score moved;
  the Water Analyst tells a water manager what to sample first), Duo Code Review, and a read-only
  [AquaLens MCP server](docs/mcp.md) so Duo can quote real assessments. Seven flows are advisory
  (Science Triage, Science Fix Proposal, Drift Explainer, Release Scribe Proposal, Restatement
  Writer, Upstream Analyst, Outcome Reporter): they read and post one note. Science Fix and Release
  Scribe change the repository, and only after a person's go-ahead on the matching proposal. Every
  flow except Upstream Analyst (advisory, started by Upstream Watch on new evidence) is started by
  a person's action, each has its own minimal toolset, and none can merge, approve or edit
  the truth files ([step by step](docs/assisted_loop.md)). Five project [skills](skills/) give every
  flow the same Earth Truth, governance, Sentinel-2, restatement and footprint knowledge.
- **The [Science Gate kit](kit/)** makes this governance reusable: one CI/CD component gives any
  scientific score golden cases, invariants and owner sign-off. A second adopter in a different
  domain, an NDVI drought index ([`adopters/ndvi-drought`](adopters/ndvi-drought)), runs on it.

Each lifecycle stage, what proposes it, the go-ahead it waits for and its evidence are in the
[go-ahead table](#a-go-ahead-at-every-stage); [docs/duo_platform.md](docs/duo_platform.md) lists every
flow's tools and triggers.

---

## What you can do with it

- **Assess any lake or reservoir.** Search a place, paste coordinates, or tap the map; AquaLens
  traces the shoreline from the JRC Global Surface Water map, reads the newest Sentinel-2 scene with
  a clear view of the water, removes cloud, computes six indices away from the shore and a
  deterministic 0–100 score on the WHO chlorophyll alert levels, and writes a plain-language brief
  per activity (swimming, pets, fishing, drinking).
- **See how sure it is.** Every score comes with a confidence (cloud, glint, shoreline, a 90 %
  range) and an experimental chlorophyll-a estimate. With too little clear water there is no score,
  only "not enough clear water", and no alert.
- **See the year and the surroundings.** One clear satellite look per month for a year (bloom
  seasons, persistence above the WHO alert level), and the share of fields and towns within 1 km
  (ESA WorldCover), beside rain and water temperature.
- **Know where to sample first.** The planner ranks water bodies by the chance that a lab sample
  would land in a different risk band than the satellite did; drinking-water sources weigh double.
  Its uncertainty (24.2 points at the look, 0.99 more per day) is measured against NOAA lab samples.
- **Watch a water body.** A browser alert or an email (double opt-in, one-click unsubscribe) when
  its risk level changes or a science fix restates it.
- **Take it to the field.** AquaLens installs to a phone or desktop. Pages opened before keep their
  last data without a connection, and say so; a page never opened shows an offline page.
- **Use the data.** Every assessment is a STAC item, a CSV row and a GeoJSON feature, linked to its source scene and
  the science version that produced it, plus GEMS/Water-style rows of Earth-observation indicators
  for SDG 6.3.2 Level 2 reporting. Organisations get their own API key and quota; assistants can
  query AquaLens over [MCP](docs/mcp.md).
- **Check the science.** [`/verified`](frontend/app/(marketing)/verified/page.tsx) shows the running
  service's own Earth Truth result, the NOAA lab comparison, restatements and its measured footprint.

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

Diagrams of the system, the session lifecycle and the data model: [`docs/architecture.md`](docs/architecture.md).
The agents, their tools and their cost controls: [`docs/agent_layer.md`](docs/agent_layer.md).

## Repository layout

```text
backend/app/services/   production science (provider, indices, risk model), pipeline, agents, planner, alerts
backend/app/science/    Earth Truth harness, invariants, NOAA lab truth, Upstream Watch, science version
backend/app/green/      footprint receipt per assessment, prompt budget
backend/truth/          frozen reference scenes, expectations, known violations (governed)
frontend/               Next.js 15 app: landing, /verified, dashboard, monitor, assessments
flows/                  GitLab Duo Agent Platform flows (AI Catalog) and their triggers
ci/                     licence gate, science gate, release evidence, catalog sync (with tests)
deploy/                 Cloud Run (keyless) and the PostGIS image
docs/                   architecture, agents, risk model, indices, API, user manual, footprint, history
```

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

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `GOOGLE_API_KEY` | none | Gemini for the agent layer. One key, never rotated. |
| `AQUALENS_AGENTIC_MODE` | `true` | Run the agent layer; off means the deterministic narrator only. |
| `AQUALENS_FAKE_GEMINI` | `0` | No model calls at all (CI, offline demos). |
| `AQUALENS_ADMIN_TOKEN` | none | Operator key for deleting or editing shared water bodies. Unset leaves them open; a public deployment must set it. |
| `AQUALENS_ASSESSMENTS_PER_IP_PER_HOUR` · `AQUALENS_ASSESSMENTS_PER_HOUR` | `6` · `60` | Rate limits for new assessments and evidence. |
| `AQUALENS_VAPID_PRIVATE_KEY` | none | Signs browser alerts for watched water bodies; unset disables them. |
| `AQUALENS_SMTP_HOST` (+ `_PORT`, `_USER`, `_PASSWORD`, `_STARTTLS`, `AQUALENS_MAIL_FROM`) | none | Email alerts for watched water bodies, double opt-in with one-click unsubscribe; unset disables them. |
| `AQUALENS_PUBLIC_API_URL` | none | Public API base for the links in emails (unset: the URL the sign-up came in on). |
| `AQUALENS_LLM_CACHE_TTL_HOURS` | `168` | How long an identical model request reuses its stored answer. |
| `GEMINI_MODEL` · `GEMINI_MODEL_LITE` | `gemini-2.5-flash` · `gemini-3.5-flash-lite` | Models for reasoning agents and light agents. |

Every setting, with its description: [`backend/app/core/config.py`](backend/app/core/config.py) and
[`.env.example`](.env.example). Every endpoint: [`docs/api_contract.md`](docs/api_contract.md).

---

## Failure modes &amp; fallbacks

Every layer has a deterministic safety net so a session always produces a usable brief:

| Failure | Fallback |
|---|---|
| Gemini quota / 429 (one key, never rotated) | Back off and retry, then the next model in `GEMINI_FALLBACK_MODELS`, then the deterministic narrator; the assessment always completes, labelled `deterministic-narrator`. |
| Coordinator parse error | Baseline plan: Scout + Analyst + Reporter (Historian when history exists). |
| Scout place lookup fails | Keep the water body name the user picked. |
| Historian failure | Analyst runs without the briefing; memory write is skipped. |
| Analyst failure | Deterministic narrator from `app.services.reasoning._fake_bundle`. |
| Reporter failure | Deterministic citizen summary from `app.services.citizen_summary`. |
| AOI classified as land or mixed | The agent chain is skipped; one short narrative call explains the result. UI shows a *Not water* badge and the citizen summary explains why. |
| Cloud over the water | Cloud, shadow and cirrus are never scored; the newest scene with a clear view of the water is used instead. If none in the window has one, the assessment says so instead of scoring cloud. |
| Too little clear water (< 0.5 ha) | No score and no level: the assessment says "not enough clear water to score", sends no alert, and ranks first for a field sample. |
| WeasyPrint render error | API returns 500 with the original message. A cached PDF is never stale: its key covers the renderer and every row it shows, so any change renders a new one. |

All failures are recorded in the per-session trace — degraded behaviour is never silent.

---

## Tests and quality gates

| Gate | Command | Size |
|---|---|---|
| Backend | `cd backend && pytest -q && ruff check . && black --check . && mypy` | 390+ tests, SQLite, no network |
| Frontend | `cd frontend && pnpm typecheck && pnpm lint && pnpm stylelint && pnpm test` | 60 unit tests; Playwright e2e with axe WCAG 2.1 AA |
| End to end | `pnpm e2e` (Playwright against the built app) | runs in CI |
| Earth Truth | `cd backend && python -m app.science.golden verify && python -m app.science.earth_truth check` | 20 real scenes, 87 checks |
| NOAA lab truth | `python -m app.science.noaa check` | 213 lab match-ups |
| CI tooling | `pytest -q ci/ kit/tests adopters/ndvi-drought/tests` | licence gate, science gate, release evidence, Science Gate kit and its adopter |
| Dependencies | `pip-audit` | no known vulnerabilities (35 fixed in October 2026) |

GitLab CI runs every gate on each merge request, scoped to what changed, and measures its own energy
with Eco CI.

---

## Footprint

Every assessment stores a measured carbon, water and energy receipt (ISO/IEC 21031 SCI, with a 90 %
interval), shown on the session page and aggregated on `/verified`; every CI pipeline reports its
own energy through Eco CI. Measured on the same lake and window, a fresh assessment went from
0.80 g to 0.28 g CO₂e (12 to 4 Gemini calls), an unchanged re-assessment costs 0.016 g (no model
call), and a main pipeline from 0.284 g to 0.100 g. Method, coefficients, every change and its
evidence: [`docs/green.md`](docs/green.md).

---

## Deployment

Production runs on Google Cloud Run, set up as code and deployed by the pipeline after a manual
approval, with no stored cloud keys (Workload Identity Federation): [`deploy/gcp/README.md`](deploy/gcp/README.md).
Before that approval, `deploy-staging` deploys the same images inside the pipeline (PostGIS,
migrations, API and web app), runs the production checks against them and one real assessment on
live Sentinel-2 imagery, and records it as the GitLab `staging` environment
([`deploy/staging/deploy.sh`](deploy/staging/deploy.sh)). First run, on `main` at e383c6e2
([job](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/jobs/17262042386)): migrations, health and web app answered, Earth Truth passed on the
deployed build with no new violations, and the live assessment of Lake Nasser completed in 5 s on
the 16 October 2026 Sentinel-2 scene (medium confidence, low risk level, score 0.30 out of 100). Staging has no Gemini key, so the
narrative is the deterministic one and the Gemini model check reads "not checked".
The May 2026 deployment (Vercel, Render, Supabase) and the original GitHub Actions workflow are kept,
unchanged, as the "before" of this project in [`docs/history/`](docs/history/).

---

## License

Source code and documentation are licensed under [MIT](LICENSE). Third-party notices in [NOTICE.md](NOTICE.md).

Sentinel-2 imagery © European Union, contains modified Copernicus Sentinel data accessed via the Microsoft Planetary Computer.

## Author

**Talha Abid**, GitLab [@talhaabidj1](https://gitlab.com/talhaabidj1) · GitHub [@talhaabidj](https://github.com/talhaabidj)
