# If you are judging AquaLens (Path B · Assisted)

AquaLens screens lakes and reservoirs for water-quality risk from Sentinel-2 satellite imagery and tells
drinking-water utilities where to send a lab sample first. On GitLab, Duo agents look after it once the
code is written: they investigate, propose and write fixes, and **every change to the repository waits
for a person's go-ahead**, given with an ordinary GitLab action. Opted in to Most Environmentally Impactful. Every link
opens without logging in. **Live:** [aqualens-hosted.vercel.app](https://aqualens-hosted.vercel.app)
(the API on Render sleeps after 15 idle minutes; the first request may take a minute).

**Why it exists.** In May 2026 AquaLens's tests were green while every score since 2022 was wrong: ESA had
added 1000 to every Sentinel-2 value and nothing in the pipeline looked at the real world
([#1](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/1)). After
the code is written, the code is not the only thing that changes: the data provider and the water change too.

## Assisted in 60 seconds: the data provider loop, 23 October 2026 (UTC)

| Time | What happened | Who acted | Link |
|---|---|---|---|
| 07:55 | A one-off audit found that Planetary Computer's Sentinel-2 files stopped marking empty pixels (from 17 April; every file since 5 June). The owner reported it to Microsoft with a reproduction. | the owner | [microsoft/PlanetaryComputer#513](https://github.com/microsoft/PlanetaryComputer/issues/513) |
| 09:04 | The check was made permanent: a written contract with the provider, checked on every lake Upstream Watch reads. | merge request, Duo Code Review, science gate | [MR 158](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/158) |
| 09:17 | Its first scheduled run caught the same change on its own: the marker is missing on 10 of 10 lakes; AquaLens is not affected (it masks empty pixels itself, 10 of 10). | Upstream Watch (CI) | [#14](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/14), [job](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/jobs/17410321849) |
| 09:18 | Upstream Analyst checked every statement of the draft for the provider against the report, and noted that the run had no empty pixels to test the masking on. | Duo flow (advisory: one note) | [review](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/14#note_4074799197) |
| 09:19 | Decision: keep it reported upstream and record it. | the owner | [decision](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/14#note_4074803220) |
| 09:40 | The decision went into the governed decisions file. | merge request, science gate | [MR 160](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/160) |
| 11:07 | The next run listed the change as known and filed nothing more. | Upstream Watch (CI) | [job](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/jobs/17413370104) |

## Every loop on record

What started each loop is outside the code: a live satellite scene, a vulnerability report, a change at
the data provider. Each row links its step-by-step record.

| Loop | Started by | Go-aheads | Agents | Result |
|---|---|---|---|---|
| [Development run 1](docs/assisted_loop.md#development-run), 16–17 Oct | Upstream Watch: Winam Gulf fails a physics check ([#7](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/7)) | 7, one proposal rejected | Upstream Analyst, Science Triage, Science Fix Proposal, Science Fix, Drift Explainer, Release Scribe Proposal, Release Scribe | [MR 68](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/68) → [release v1.1.0](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/releases/v1.1.0) with its approval ledger |
| [Development run 2](docs/assisted_loop.md#development-run-2-native-go-aheads-19-october-2026), 19 Oct | Upstream Watch, two days of failures ([#9](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/9)) | native GitLab actions; one proposal rejected and revised | 7 agent runs in 45 minutes | [MR 94](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/94) |
| [Development run 3](docs/assisted_loop.md#development-run-3-a-security-finding-the-rules-own-example-19-october-2026), 19 Oct | Security Watch: 17 Critical, 95 High ([#13](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/13)) | 11 steps | Security Triage, Science Fix Proposal, Science Fix, Drift Explainer | MRs [100](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/100), [102](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/102), [104](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/104), [105](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/105), [106](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/106) |
| [The owner's reference run](docs/assisted_loop.md#reference-run-the-owners-go-aheads-on-a-security-finding-22-october-2026), 22 Oct | Security Watch: 3 Critical, 65 High (#13) | 7, all by the owner | Security Triage, Science Fix Proposal, Science Fix | [MR 150](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/150); 1 Critical and 56 High left, all in Debian base packages with no fix published |
| The data provider loop, 23 Oct (above) | a change at Planetary Computer | the owner's decision | Upstream Watch, Upstream Analyst | [MR 160](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/160); [#513](https://github.com/microsoft/PlanetaryComputer/issues/513) upstream |
| The Outside Check, 24 Oct | the same checks pointed at another project's Sentinel-2 reader: microsoft/Planetary-Explorer's `_sample_reflectance_at_point` at commit `cadb0b0`, run unmodified in a child process on real scenes, reads every band +0.100 above the ESA value on baseline 05.13 (9 of 9 readings) and equal on 03.00 (9 of 9), still on `main` ([#16](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/16), [how](docs/outside_check.md)) | a person's decision whether to report it upstream (pending) | Outside Check (CI), Upstream Analyst ([its review](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/16#note_4082644761): every number matches the job's report; the limits of the evidence stated) | evidence issue with a draft report derived from the numbers |
| [Development run 4](docs/assisted_loop.md#development-run-4-a-science-question-and-the-gaps-it-found-in-the-gate-23-october-2026), 23 Oct | a science question: a scene failing a physics check was still published as `high` confidence ([#12](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/12)) | owner's decision; 2 go-aheads, re-baseline, sign-off | Science Triage, Science Fix Proposal, Science Fix, Drift Explainer, Duo Code Review (6 reviews over MRs 169–171) | [MR 170](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/170): 101 of 758 lab match-ups high → medium, 62 medium → low, no score moves; the review closed two gaps in the gate itself ([MR 169](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/169), [MR 171](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/171)) |

The checks also say no: the science gate refused the agents' merge requests until a science owner signed
off, and Science Fix Proposal refused to write a fix without a go-ahead
([refusals on record](docs/assisted_loop.md#refusals-on-record)).

## Incidents on record

Six times something broke or went wrong around this project. Each was found by a check or by a person's
audit, never by a user; each is linked; each changed the system afterwards.

| When (UTC) | What went wrong | Found by | What was done | What changed afterwards |
|---|---|---|---|---|
| May 2026, found October | Every water-risk score since 2022 was wrong: ESA's +1000 DN offset was never subtracted and the unit tests were green ([#1](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/1)) | Earth Truth's first run on real scenes (17 physics violations), not any test in May | science 1.1.0: the offset rule, a governed re-baseline, a public restatement ([v1.1.0](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/releases/v1.1.0)) | Earth Truth and lab truth on every change; the provider contract; [Then versus now](docs/risk_model.md) measures the May code against today's checks (28 of 86 fail) |
| 20 Oct, overnight | New advisories turned `pip-audit` red on main and twelve merge requests were merged on top of it before anyone noticed ([record](docs/operations.md)) | the morning schedule, late | the advisories fixed; the gap named | `ci/main_health.py`: one `main-failing` issue, every other merge request's last job red until main is fixed; it first fired on 23 Oct ([#15](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/15): red at 14:28, closed by itself at 15:20 when main passed) |
| 23 Oct, 09:17 | The provider contract's first scheduled run used 76.7 % more energy than the job's median (90.7 J against 51.3 J): each lake read five sources one after another, two lakes read the same scene twice | `green-report`, the energy regression alarm, on [pipeline 2980360542](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/pipelines/2980360542) | [MR 163](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/163): sources read in parallel, once per scene; the saving measured in CI ([footprint](docs/green.md#guardrails)) | the alarm stays on every scheduled run |
| 23 Oct, 07:55 | Planetary Computer's new Sentinel-2 files stopped marking empty pixels (from April; every file since June) | the owner's one-off audit at 07:55; the provider contract's first run found it again on its own at 09:17 ([#14](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/14)) | reported upstream ([microsoft/PlanetaryComputer#513](https://github.com/microsoft/PlanetaryComputer/issues/513)); the decision recorded by [MR 160](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/160) | [the data provider loop](#assisted-in-60-seconds-the-data-provider-loop-23-october-2026-utc); the next run listed it as known |
| 19–23 Oct, platform | An approval step inside a flow fails when the session resumes ([gitlab-org/gitlab#632998](https://gitlab.com/gitlab-org/gitlab/-/issues/632998)) | the development runs | go-aheads moved out of flows into GitLab actions a reviewer already knows | the design in [docs/duo_platform.md](docs/duo_platform.md) |
| 27 Oct, 06:08 | The daily production check failed and opened an incident: the hosted API was asleep, and the first `/verified` after it woke took longer than the check's 60 s ([#17](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/17)) | the scheduled `production-health` job, on its first run against the hosted layout | the check re-run with the API awake, passed; #17 closed | `verify.sh` retries a timed-out request and states `up` in every health record; the lifecycle report waits for the daily jobs ([MR 216](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/216)) |

## The rules, and where each is met

| Requirement | Where |
|---|---|
| Uses GitLab Duo Agent Platform | 10 custom flows in [`flows/`](flows) and 2 custom agents in [`agents/`](agents), published to the AI Catalog by CI (tag `catalog-1.6.3`) and enabled with triggers ([`flows/triggers.toml`](flows/triggers.toml)); 5 skills in [`skills/`](skills); Duo Code Review on every merge request ([how they fit](docs/duo_platform.md)) |
| Public project, MIT licence detected | this project; [LICENSE](LICENSE) (About: "MIT License") |
| Original MIT project (Path B) | [AquaLens on GitHub](https://github.com/talhaabidj/aqualens), frozen at `4f20005` (May 2026) |
| Automation built and deployed after 5 October | everything in [`flows/`](flows), [`agents/`](agents), [`ci/`](ci), [`backend/app/science/`](backend/app/science), [`kit/`](kit), [`deploy/`](deploy) and `.gitlab-ci.yml`; history in [merge requests](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests?scope=all&state=merged) |
| Pipeline history shows the automation running | [pipelines](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/pipelines); agent sessions run as pipelines with source `duo_workflow` |
| Deployed project (Path B) | **Live since 26 October:** [aqualens-hosted.vercel.app](https://aqualens-hosted.vercel.app) (web app, Vercel) and [the API](https://aqualens-api-z0pt.onrender.com/docs) with its Postgres on Render, deployed by the manual `deploy-hosted` job ([`deploy/hosted`](deploy/hosted/README.md)); free tiers, not Google Cloud ([what is not shown](#what-is-not-shown-here-and-why)) |
| Third-party licences OSI-approved, DCO | licence gate in CI ([NOTICE.md](NOTICE.md)); every commit signed off, checked by the `dco` job |

## By judging criterion

### Technological implementation
- **The science is checked on every change, against the real world.** Earth Truth runs the production
  science on 20 real Sentinel-2 scenes with 87 physics checks; NOAA's Lake Erie survey (213 lab samples)
  and 559 GLORIA samples from 11 countries are scored in CI
  ([pipelines on main](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/pipelines?ref=main),
  [risk model](docs/risk_model.md)). The May code, taken from this history and run under the same
  checks, fails 28 of the 86 that apply ([job on main](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/jobs/17439606958)): the "before" is measured, not remembered.
- **Agents never decide a score.** A change that moves an approved value needs a governed re-baseline, a
  person's `science-signoff` after the latest push and a manual science gate; a published change restates
  every past result ([docs/duo_platform.md](docs/duo_platform.md)). `ci/duo_policy.py` fails CI if a flow
  could change the repository before a go-ahead, or if a release or deploy job is not manual.
- **Agents are judged by code, not by reading.** `ci/agent_notes.py` takes every number an agent wrote on an
  issue and looks for it in a record no model wrote (the CI-written description, the linked jobs' artifacts
  and logs, cited diffs, the files the note names as they stood). First run, 24 Oct: 79 notes, 1,158 numbers,
  990 backed (85 %), 168 listed with their context; none contradicts a record ([job](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/jobs/17440618056); [how, and what
  the unbacked ones are](docs/agent_notes.md)).
- **The checks are tested by breaking them.** mutmut rewrites the four checks that stand between an agent and
  the repository (`duo_policy`, `goahead_guard`, `agent_notes`, `main_health`) one small change at a time and
  runs their tests against every mutant: **2,612 mutants, 1,775 killed (68 %)**; 82 %, 77 %, 56 % and 61 % by
  check (agent_notes' network code has no test by design, 177 mutants). A check that falls under its floor
  fails the `mutation` job; every run lists the survivors ([job](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/jobs/17445956851),
  [how](docs/duo_platform.md#the-checks-tested-by-breaking-them)).
- **The world is watched every day.** Upstream Watch runs the production science on live imagery and checks
  the data provider contract ([docs/provider_contract.md](docs/provider_contract.md)); Security Watch files
  open findings; main-health turns a red main into one issue and closes it when main is green again (it did on 23 October:
  [#15](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/15), fixed by
  [MR 166](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/166)).
- **A go-ahead is checked, not trusted.** On every merge request pipeline the go-ahead guard matches each
  commit by a flow's service account to the person's go-ahead that started that flow, names the requester,
  and fails the job without one, turning the merge request red ([how](docs/duo_platform.md#the-go-ahead-guard); at this
  project's role GitLab cannot refuse the merge, so the person who merges stops).
- **Who approved what is a record, not a claim.** Each release carries an approval ledger, hash-chained and
  checked against GitLab's own records: v1.1.0 has 63 merge requests, 53 agent runs and 9 agent commits
  ([ledger](backend/ledgers/v1.1.0.json)).

### Design: one end-to-end workflow

```mermaid
flowchart LR
  W["The world changes<br/>(scene, provider, advisory)"] --> E["Watch files<br/>evidence"]
  E --> A["Agent analyses<br/>(advisory)"]
  A -->|"go-ahead"| P["Agent proposes<br/>the exact diff"]
  P -->|"go-ahead"| F["Agent commits<br/>the approved diff"]
  F --> V["CI: Earth Truth,<br/>lab truth, scans"]
  V -->|"sign-off + gate"| M["Person merges"]
  M -->|"run release"| R["Release with<br/>approval ledger"]
  R --> W
```

Every stage, the agent or check that proposes, the go-ahead and the evidence:
[A go-ahead at every stage](README.md#a-go-ahead-at-every-stage) (all nine rows, linked).

### Potential impact
- **Who, and what it costs them:** drinking-water utilities (Toledo, 2014: more than 400,000 people without
  tap water; about $65 M of lost economic benefits, Bingham, Sinha and Lupi 2015 for the IJC), reservoir and lake managers (a lab budget that goes where it counts: 2 samples
  a day instead of 6 on NOAA's survey), agencies reporting SDG 6.3.2 (only 3 % of the indicator's data comes from
  the poorer half of UN member states; "4.8 billion people could be at risk" by 2030 without better monitoring). Satellite
  detection has been valued at about $370,000 of avoided illness in one bloom (Utah Lake, 2017). Sources and
  who would pay: [README, Who it is for](README.md#who-it-is-for). No customer is claimed.
- **Does it work?** On NOAA's Lake Erie survey, 122 of 143 alert-level samples were flagged and 20 of 70
  false alarms are stated; the top-scored station was the lab's worst on 55 % of survey days (random: 16 %)
  ([README, before and after](README.md#before-and-after)). Out of sample the saving is not established,
  and we say so.
- **It finds faults beyond itself.** The same checks found a live regression at the data provider that
  every user of its Sentinel-2 files inherits, and it is reported
  ([#513](https://github.com/microsoft/PlanetaryComputer/issues/513)).
- **It carries over.** The checks are packaged for any code that publishes a number from data: the
  [Science Gate kit](kit/README.md) (golden cases, invariants, owner sign-off, one CI include), shown on a
  [drought index example](adopters/ndvi-drought).

### Innovation
The lifecycle is triggered by the world, not only by code:
1. **physics as a test**: deep water is dark in near-infrared, so a scene that says otherwise fails CI;
2. **lab truth as a gate**: real water samples score every science change;
3. **the data provider under contract**: its files are checked daily against what the science assumes;
4. **public restatement**: when a fix moves published numbers, every past result says so;
5. **agents never decide a number**: they explain, propose and commit what a person approved.

### Presentation
In the product itself, `/verified/lifecycle` shows every stage's last run, what waits for a person, the
incidents and the pipelines' footprint, built once a day from GitLab's records by
[`ci/lifecycle_report.py`](ci/lifecycle_report.py): [open it live](https://aqualens-hosted.vercel.app/verified/lifecycle).
Start here, then [Check it yourself](README.md#check-it-yourself-no-login-60-seconds) (every claim linked)
and [step by step](docs/assisted_loop.md) (every go-ahead linked). Live views of every evidence issue and
merge request: the [Judge dashboard](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/wikis/Judge-dashboard) (wiki, GLQL). What each agent read, decided and
wrote, with times: [Session replays](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/wikis/Session-replays) (rendered from the session API; the session pages
themselves open for members only).

## Special prizes

**Most Environmentally Impactful** ([docs/green.md](docs/green.md)), SCI (ISO/IEC 21031:2024):

| What | Before | After |
|---|---|---|
| Carbon per assessment (90 % interval, Monte Carlo receipt) | 0.80 g CO₂e (0.18–3.74) | **0.28 g** (0.07–1.22), −65 % |
| Carbon per CI pipeline, after the setup cuts | 0.284 g CO₂e | **0.100 g**, −65 % (today 0.34 g with far more verification; 0.60 g counting every job) |
| Verifying on main only what changed, replayed on the last 60 main pipelines | — | 24 % of the measured carbon; mean −26 % per pipeline (95 % bootstrap 17–36 %) |

- The same SCI is recomputed with Impact Framework in CI and agrees within 0.5 %.
- The grid is cited and bounded: Google Cloud 2025, us-east1 579.44 g/kWh, an upper bound because GitLab
  also runs jobs in us-east5 (343.48) ([grid intensity](docs/green.md#grid-intensity)).
- **A regression alarm that caught our own change**: the data provider contract made a job use 76.7 % more
  energy; `green-report` raised the alarm and
  [MR 163](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/163)
  brought it under the threshold ([guardrails](docs/green.md#guardrails)).
- The product itself serves the environment: it watches drinking-water sources.

**Most Creative**: see [Innovation](#innovation). **Most Stages Covered**: every stage has a run you can open
([the table](README.md#a-go-ahead-at-every-stage)), with one caveat. Monitor's runs are Upstream Watch (the
production science on live imagery every morning, filing issues such as [#9](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/9)) and a staging
deployment with live checks inside CI ([job](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/jobs/17262042386)); production
monitoring is the `deploy-hosted` job's checks after each deployment ([first run, 26 Oct](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/jobs/17475359670): health,
Earth Truth on the deployed build, models) and the daily `production-health` check, which opens an
incident when production drifts.

## What is not shown here, and why

- **Deployed on free tiers, not Google Cloud.** Production runs on Render (API and Postgres) and Vercel
  (web app), deployed by the manual `deploy-hosted` job; no Google Cloud bonus is claimed. The Cloud
  Run layout is written ([`deploy/gcp`](deploy/gcp/README.md)) and has not run. The free API sleeps
  after 15 idle minutes, and the free database expires 30 days after 26 October.
- **One person.** AquaLens is built by one person. The go-ahead guard names the requester and the person
  who gave the go-ahead on every agent commit; today they are the same person, and it says so. The go-aheads in the development runs were given from
  the owner's account during development; the reference run and the provider decision are the owner's own.
- **Advisory only.** AquaLens does not certify water safety or detect toxins.
- **No real user yet**, and Microsoft has not answered #513.
- **Out-of-sample sampling gain** is not established (GLORIA ρ is reported; the saving is not claimed).
