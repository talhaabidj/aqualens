<div align="center">

<img src="assets/logo-animated.svg" width="720" alt="AquaLens" />

**Satellite screening for drinking-water utilities and reservoir managers: which water to sample first, from science that checks itself.**

[![License: MIT](https://img.shields.io/badge/license-MIT-facc15.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776ab.svg)](https://python.org)
[![Next.js 16](https://img.shields.io/badge/next.js-16-000000.svg)](https://nextjs.org)
[![GitLab Duo Agent Platform](https://img.shields.io/badge/GitLab%20Duo-Agent%20Platform-fc6d26.svg)](flows/)

[User manual](docs/user_manual.md) · [Run and operate](docs/operations.md) · [Architecture](docs/architecture.md) · [Duo platform](docs/duo_platform.md) · [Step by step](docs/assisted_loop.md) · [Risk model](docs/risk_model.md) · [Footprint](docs/green.md) · [Outside Check](docs/outside_check.md) · [Science Gate kit](kit/README.md) · [Deploy](deploy/gcp/README.md) · [Render + Vercel](deploy/hosted/README.md)

</div>

**Our tests were green. Every water-risk score since 2022 was wrong.** ESA had added 1000 to every
Sentinel-2 value, and nothing in the pipeline looked at the real world ([#1](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/1)).
Now every science change is checked against real satellite scenes and lab samples, and the data provider
is checked every day. On 23 October that check confirmed a second silent change: Planetary Computer's
files stopped marking empty pixels (from April; every file since June). We had reported it to
Microsoft that morning
([#513](https://github.com/microsoft/PlanetaryComputer/issues/513)); the watch's first run found it on
its own ([#14](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/14)). **Judging? [One page, 60 seconds](JUDGES.md).**

**GitLab "Life After Code" entry, Path B · Assisted** (opted in to Most Environmentally Impactful).
The original project is [AquaLens on GitHub](https://github.com/talhaabidj/aqualens) (MIT, May 2026,
frozen at `4f20005`; its May deployment stays online, unchanged, as the "before"). Everything below was built on
GitLab on or after 5 October 2026: agents and flows do the work after the code is written, and a
person gives the go-ahead at every stage with an ordinary GitLab action.

**Live:** [aqualens-hosted.vercel.app](https://aqualens-hosted.vercel.app) (web app, Vercel) ·
[API](https://aqualens-api-z0pt.onrender.com/docs) (Render, with its Postgres) ·
[how it is looked after](https://aqualens-hosted.vercel.app/verified/lifecycle) ·
[verified science](https://aqualens-hosted.vercel.app/verified). Free tiers: the API sleeps after
15 minutes without visitors, so a first request can take about a minute.

> **Advisory only.** AquaLens does not certify water safety, detect toxins, or replace laboratory
> testing. It tells field teams *where to sample first*.

## Check it yourself: no login, 60 seconds

1. **A failure the satellite watch caught, taken to a fix with clicks.** Upstream Watch runs the
   production science every day on the newest Sentinel-2 scene of each watched lake. It flagged Winam Gulf
   on [#9](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/9). An advisory agent classified it; moving the issue to **In progress**
   started triage; assigning it to the proposal flow (one proposal rejected, one revised) and then to
   Science Fix produced [MR 94](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/94); marking it **ready** started Drift Explainer;
   Duo reviewed; the science gate passed; merged. 45 minutes, every go-ahead linked
   ([step by step](docs/assisted_loop.md#development-run-2-native-go-aheads-19-october-2026)).
2. **The data provider changed its files; the watch found it on its own.** Since 17 April 2026
   Planetary Computer's new Sentinel-2 files no longer mark their empty pixels (every file since 5 June).
   A one-off audit found it and the owner reported it to Microsoft
   ([microsoft/PlanetaryComputer#513](https://github.com/microsoft/PlanetaryComputer/issues/513), 07:55 UTC).
   The check then became a written [contract with the provider](docs/provider_contract.md) that Upstream
   Watch runs on every lake it reads. Its first scheduled run found the same change on its own
   ([#14](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/14), 10 of 10 lakes; AquaLens not affected); Upstream Analyst
   [checked each statement](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/14#note_4074799197); the owner's
   [decision](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/14#note_4074803220) is recorded in
   [MR 160](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/160), and the next run listed it as known
   ([one page](JUDGES.md#assisted-in-60-seconds-the-data-provider-loop-23-october-2026-utc)).
3. **One science fix from evidence to release, every go-ahead linked.** [#7](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/7)
   → triage, proposal, a rejected proposal, a revised one → [MR 68](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/68)
   (Drift Explainer before/after, Duo Code Review, re-baseline, sign-off, science gate) →
   [release v1.1.0](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/releases/v1.1.0) with its evidence bundle and approval ledger.
   9.8 hours, 7 go-aheads, 7 agent runs ([step by step](docs/assisted_loop.md#development-run)).
4. **The owner's own run, on a real vulnerability.** Security Watch had 3 Critical and 65 High
   findings open on [#13](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/13). Seven go-aheads by the owner on 22 October: Security Triage
   sorted real from noise; the proposal flow wrote two recorded decisions; Science Fix committed them
   in [MR 150](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/150); the owner had `undici` raised to the fixed version; Duo reviewed; merged.
   Now 1 Critical and 56 High, all in Debian base packages with no fix published yet, kept open on
   #13 ([every go-ahead, linked](docs/assisted_loop.md#reference-run-the-owners-go-aheads-on-a-security-finding-22-october-2026)).
5. **What waits for a person.** The [go-ahead inbox](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/11)
   lists every open item and the action that moves it on; each science merge request carries a
   decision brief (Earth Truth verdict, scores that move, lab truth, go-aheads still missing), as on
   [MR 90](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/90).
   The checks also say no: the science gate refused the agents' merge requests [MR 42](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/jobs/17180510951)
   and [MR 53](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/jobs/17182882480) 8 times until a science owner signed off, Science Fix Proposal
   [refused to write a fix](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/10#note_4040010655) without a go-ahead, and 3 proposals were
   [not approved](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/9#note_4040736714) ([all of them](docs/assisted_loop.md#refusals-on-record)).
6. **The science, checked on every change.** [Pipelines on main](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/pipelines?ref=main):
   Earth Truth (20 real scenes, 87 physics checks), NOAA and GLORIA lab truth and the benchmark run
   on every science merge request and show in its metrics; [lab truth, false alarms
   included](docs/risk_model.md); [the science reproduced offline](notebooks/science_reproduced.ipynb).

## Before and after

| | Before (May 2026, GitHub) | After (GitLab) |
|---|---|---|
| Is the science right? | synthetic unit tests, green while every post-2022 score was inflated; run today, the May code fails 28 of 86 physics checks | **Earth Truth** in CI: production science on 20 real scenes, 87 physics checks |
| Does the score mean anything? | in the lab's WHO band 33 % of the time; 7 of 143 alert-level samples flagged (the May code, [run today](docs/risk_model.md)) | **58 %; 122 of 143 flagged** (NOAA, 213 lab samples); false alarms stated (20 of 70); out of sample on 559 GLORIA samples from 11 countries, ρ 0.66, weaker on clear lakes |
| Where should we sample first? | not checked | the top-scored station was the lab's worst on **55 % of survey days** (random 16 %); catching the worst station on 8 days in 10 takes **2 lab samples a day instead of 6**, about US$544 saved a survey day at an ELISA test's price (3 instead of 5 out of sample, not established) |
| A data provider changes its format | invisible | Upstream Watch files evidence with pictures; agents classify, diagnose and propose; a person approves each step |
| A science fix lands | scores change silently | governed re-baseline, manual **science gate**, **public restatement** of every past result |
| Who approved what? | not recorded | an **approval ledger** per release, hashed and checked against GitLab: v1.1.0 has 63 merge requests, 53 agent runs, 9 agent commits, all four rules hold; the work since then has its own ledger, rebuilt from GitLab every day and shown on `/verified` |
| Release, security, operations | manual, unscanned, a free host that slept | release with notes, SBOMs and evidence bundle; SAST, secrets, dependency and container scans, licence gate; staging deploy with live checks; production on Render and Vercel, deployed by a manual job that waits until both serve the exact commit and then runs the production checks; a daily production check that opens an incident |
| Footprint | unmeasured | SCI receipt on every assessment (0.80 → 0.28 g CO₂e); every pipeline measured (0.284 → 0.100 g after the setup cuts; 0.34 g today with far more verification, 0.60 g counting every job), main now re-runs only what changed (−24 % on 60 replayed pipelines); the lifecycle agents measured too (one science fix: 17–69 g, one security fix: about 20 g, counted from each Duo session); recomputed by the GSF Impact Framework |

## The loop

```mermaid
flowchart LR
    W[Upstream Watch<br/>daily, live Sentinel-2] --> I[Evidence issue<br/>pictures + Upstream Analyst]
    I -->|you: move to In progress| T[Science Triage]
    T -->|you: assign to Proposal| P[Science Fix Proposal<br/>exact diff + tests]
    P -->|you: assign to Science Fix| F[Science Fix<br/>draft MR]
    F -->|you: mark ready| V[Pipeline: Earth Truth, NOAA, GLORIA<br/>Drift Explainer · Duo review · decision brief]
    V -->|you: sign off, run the gate, merge| G[Restatement<br/>of every past result]
    G -->|you: assign, merge, run release| R[Release v1.x<br/>evidence + approval ledger]
    R -->|you: run deploy| D[Deploy · monitor]
    D -.-> W
```

Agents investigate, explain and write fixes; they never decide a score and cannot merge, approve,
relabel or delete. Seven of the nine flows only post a note; the two that change the repository
apply, unchanged, a proposal a person approved after reading it. GitLab fires these triggers only for
people. Every flow's tools and triggers: [docs/duo_platform.md](docs/duo_platform.md).

## A go-ahead at every stage

| Stage | Agent or CI proposes | Your go-ahead | Evidence |
|---|---|---|---|
| **Plan** | Upstream Watch files evidence with pictures; the Outside Check files evidence on other projects' Sentinel-2 readers ([how](docs/outside_check.md)); Upstream Analyst classifies it (advisory) | Move the issue to **In progress**, or close it | [#7](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/7), [#9](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/9) |
| **Create** | Science Triage diagnoses; Science Fix Proposal writes the exact diff; Science Fix commits it | **Assign** the issue to the proposal flow, then to Science Fix | [#7 → MR 68](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/68) |
| **Verify** | Tests, Earth Truth, NOAA and GLORIA lab truth, benchmark; Drift Explainer before/after; decision brief | **Mark the MR ready**; read the brief | [before/after on MR 68](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/68#note_4034098013) |
| **Secure** | SAST, secrets, dependency and container scans, licence gate; Security Watch files the open Critical and High findings as one issue, Security Triage (advisory) says what is exploitable and proposes the fix or the decision to record; Duo Code Review | Assign the issue to the proposal flow, then to Science Fix, for a fix or for a recorded decision on what cannot be exploited; merge it; add Duo Code Review | [review on MR 68](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/68#note_4034101308) |
| **Package** | Candidate images by commit SHA, SBOMs, evidence bundle | Read the scans and the bundle | [pipeline 2958005786](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/pipelines/2958005786) |
| **Release** | Release Scribe Proposal writes the notes; Release Scribe opens the release MR | **Assign** the release issue; merge; run `release` | [v1.1.0](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/releases/v1.1.0) |
| **Configure** | CI, flow triggers, the flow sandbox and the deployment change only through MRs checked by the Duo policy | Merge the MR; run `catalog-sync` and `catalog-enable` | [catalog-1.5.1](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/pipelines/2961863530) |
| **Monitor** | Upstream Watch daily; staging deploy with live checks inside CI; `deploy-hosted` deploys production and checks it (health, Earth Truth on the deployed build, models; [first run](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/jobs/17475359670)); the daily `production-health` check opens an incident when production drifts | Keep, roll back or ask for triage | [staging deploy](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/jobs/17262042386) |
| **Govern** | The go-ahead guard on every merge request pipeline matches each agent commit to the person's go-ahead that started it, and names the requester ([how](docs/duo_platform.md#the-go-ahead-guard)); every number an agent wrote on an issue is traced to a record no model wrote, 85 % found, the rest listed ([how](docs/agent_notes.md)); governed re-baseline, science gate, public restatement, approval ledger per release | Add `science-signoff`, run `science-gate`, merge | [ledger v1.1.0](backend/ledgers/v1.1.0.json), [gate](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/jobs/17252484106) |

Every row in full, with every link: [docs/duo_platform.md](docs/duo_platform.md#a-go-ahead-at-every-stage).

## Who it is for

**Who pays for a wrong lake.** On 2 August 2014 a cyanobacteria bloom reached the Lake Erie intake
that supplies Toledo, Ohio, and more than 400,000 people were told not to drink their tap water
([Circle of Blue](https://circleofblue.org/2014/world/toledo-issues-emergency-warning-residents-drink-water);
[NRDC](https://www.nrdc.org/stories/toledos-blooming-algae-crisis)). A study for the International Joint
Commission put the 2014 event's lost economic benefits at about $65 million
([Bingham, Sinha and Lupi, 2015](https://www.ijc.org/en/shark-algae-eats-money-lake-erie)).
At Utah Lake in 2017, satellite detection of a bloom was valued at about $370,000 of avoided illness in one
event ([Stroming et al., 2020](https://pmc.ncbi.nlm.nih.gov/articles/PMC7446750/)). Lab samples are precise
but few: only 56 % of the water bodies monitored worldwide have good ambient quality, only 3 % of the data
behind that figure came from the poorer half of UN member states, and "by 2030, the health and livelihoods
of 4.8 billion people could be at risk if current water quality monitoring is not improved"
([UN-Water, SDG 6.3.2 report 2024](https://www.unwater.org/sites/default/files/2024-08/SDG6_Indicator_Report_632_Progress-on-Ambient-Water-Quality_2024_EN_0.pdf)).
A satellite sees every lake every few days. AquaLens is the screening layer in between, for
**drinking-water utilities** (sources ranked first for sampling,
alerts that stay on screen), **reservoir and lake managers** (a sampling planner that spends a
limited lab budget where a sample would change the answer) and **agencies reporting water quality**
(open data for lakes nobody samples, and an SDG 6.3.2 export).

**Who pays.** The public tier is free: anyone can check a lake. Utilities and reservoir operators would pay
for the portfolio, the sampling planner, alerts, the API and the verified-release evidence; public bodies
and NGOs for SDG 6.3.2 reporting; any team that publishes a number from data for the
[Science Gate kit](kit/README.md) with support. Market anchors: GybeMaps from $39 a month; EOMAP's eoapp AQUA
by subscription; EPA's CyAN covers the contiguous United States only. No customer is claimed; one real
user's voice is the next thing this needs.

## What it does

- **Assess any lake or reservoir** from a search, coordinates or a tap: the newest clear Sentinel-2
  scene, six indices, a deterministic 0–100 score on the WHO chlorophyll alert levels, and a plain
  answer for swimming, pets, fishing and drinking, with the satellite picture of the water.
- **Say how sure it is**: cloud, glint and shoreline, a 90 % range, and no score at all when too
  little clear water was seen.
- **Show the year and the surroundings**: twelve months from space, rain, water temperature and the
  land within 1 km.
- **Plan sampling, watch, export**: where to sample first, browser and email alerts, STAC, CSV,
  GeoJSON and SDG 6.3.2 rows, an API with keys, and a read-only [MCP server](docs/mcp.md).
- **Check itself in public**: `/verified` shows the running build's Earth Truth, the lab truth, every
  restatement, the footprint and each release's fixes and approvals.
- **Show how it is looked after**: `/verified/lifecycle` shows every lifecycle stage's last run, what
  waits for a person, the incidents on record and the pipelines' footprint, built once a day from
  GitLab's own records (`ci/lifecycle_report.py`).

A deterministic core decides every number; five Gemini agents choose context and write the brief,
can never move the risk band, and each has a deterministic fallback
([architecture](docs/architecture.md), [agents](docs/agent_layer.md)).

## Quick start

```bash
cp .env.example .env          # add GOOGLE_API_KEY; everything else has a working default
docker compose up --build
```

The web app is at <http://localhost:3000>, the API at <http://localhost:8000> (OpenAPI at `/docs`).
Settings, failure modes, tests, footprint and deployment: [docs/operations.md](docs/operations.md).

## License

Source code and documentation are licensed under [MIT](LICENSE). Third-party notices in [NOTICE.md](NOTICE.md).
Sentinel-2 imagery © European Union, contains modified Copernicus Sentinel data accessed via the Microsoft Planetary Computer.

**Talha Abid**, GitLab [@talhaabidj1](https://gitlab.com/talhaabidj1) · GitHub [@talhaabidj](https://github.com/talhaabidj)
