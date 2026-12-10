# AquaLens and its own footprint

AquaLens watches lakes for harmful algal blooms. A water monitor should know what it costs the
planet to run, so every assessment carries a measured carbon, water and energy receipt, the
service publishes those receipts in aggregate, and every CI pipeline reports its own energy. This
page is the evidence: what we measure, how, what we changed, and what each change saved, with the
assessment and pipeline IDs behind every number.

## Results

### Per assessment (functional unit R = one water-quality assessment)

Same water body (Lake Erie, western basin), same 30-day window and cloud limit, real Sentinel-2
imagery and real Gemini calls. Medians with the 90 % interval from the Monte Carlo receipt.

| | Before | After, fresh explanation | After, nothing changed since last look |
|---|---|---|---|
| Gemini calls | 12 | **4** | **0** |
| Tokens | 63,057 | **11,597** (−82 %) | **0** |
| Carbon | 0.80 g CO₂e (0.18–3.74) | **0.28 g** (0.07–1.22), −65 % | **0.016 g** (0.01–0.02), −98 % |
| Water | 3.13 mL (0.84–11.95) | **1.06 mL** (0.30–3.92) | **0.025 mL** |
| Energy | 2.94 Wh (0.74–12.42) | **0.99 Wh** (0.26–4.03) | **0.022 Wh** |
| Risk score | 0.2915, low | 0.2915, low | 0.2915, low |

Before: assessment `db7d8943`. After, fresh: `02744127`. After, repeat: `43da474a` (explanation
reused from `73e3f47d`). The score is identical in every run: none of these changes touch the
science (see [Guardrails](#guardrails)).

### Per CI pipeline (R = one pipeline run on main)

Eco CI v5.3.0 on GitLab's hosted `saas-linux-small-amd64` runners, grid 579 g/kWh (us-east1, an
upper bound: see [Grid intensity](#grid-intensity)).

| | Before (3 pipelines) | After | After, when dependencies change |
|---|---|---|---|
| Carbon | 0.284 g CO₂e (0.272–0.289) | **0.100 g** (−65 %) | 0.135 g |
| Energy | 0.380 Wh (0.365–0.388) | **0.135 Wh** (−64 %) | 0.182 Wh |
| Runner time | 686–698 s | **379 s** (−45 %) | 452 s |

Before: main pipelines 2945535856, 2945559460, 2945657290. After: main pipeline 2946150610, a
normal run. When dependencies change, the CI image is rebuilt first (0.040 g, 84 s): main pipeline
2946084608. Merge request pipelines now run only the jobs whose inputs changed, so
most cost less again: a backend-only change ran 5 of 8 jobs (pipeline 2946088192), and this
documentation change ran one 13-second job (pipeline 2946145386) where the old pipeline ran
everything for about 690 seconds.

**Today the pipeline costs more, because it verifies more.** On main pipeline 2962840099
(19 October) the four measured jobs came to **0.339 g** (0.457 Wh): above the 0.284 g "before",
because since 14 October e2e gained the keyboard, Lighthouse and accessibility suites (about 105 J →
780–870 J), Earth Truth gained lab truth and six more scenes, and the pipeline gained the approval
ledger, the decision brief and the go-ahead inbox. Counting the nine other finished jobs too,
modelled from the measured jobs' power (3.13 W), it was **0.604 g** (0.89 Wh; three short jobs
finish after the report and are not counted); the modelled
part is an upper estimate for jobs that mostly wait on the GitLab API (the inbox, the ledger
check). The full-boundary figure is in every `green-report` from now on (`sci_g_full`, metric
`pipeline_sci_full_gco2e`).

## How it is measured

### The assessment receipt

Each assessment is measured while it runs and stores a receipt
([`backend/app/green/`](../backend/app/green/)):

- **Software Carbon Intensity**, ISO/IEC 21031:2024: SCI = (E × I + M) / R, with R = one assessment,
  following the Green Software Foundation's SCI for AI (consumer view) for the model calls.
- **E, the API's own compute**: measured process CPU time and wall time, converted with Cloud Carbon
  Footprint's per-vCPU and memory power coefficients and Google's fleet PUE.
- **E, the imagery bytes**: what the assessment pulled from the data provider, charged with the
  Sustainable Web Design Model v4 per-GB energy for data centres and networks (operational and
  embodied) on the model's global grid. The bytes are what the API decodes from the provider's files
  (an upper bound of the compressed transfer) plus one header read per file; a scene cut served from
  the cache costs nothing. Since 25 October (method 1.1.0).
- **E, the Gemini calls**: counted from the agent trace, per model. Google does not disclose
  per-call energy, so each call is charged Google's published median Gemini prompt (0.24 Wh,
  0.26 mL water, arXiv 2508.15734), with the range widened upwards because AquaLens prompts carry
  more context than a median chat prompt. Token counts are recorded alongside so anyone can rescale.
- **I**: Google Cloud's 2025 location-based grid intensity for the deployment region (us-west1,
  98 g/kWh); for the provider side, 125–450 g/kWh.
- **M, embodied**: a time-and-resource share of server manufacturing (Boavizta/CCF style).
- **Uncertainty**: every coefficient is a range or distribution; 10,000 seeded Monte Carlo draws give
  the median and 90 % interval. Seeds are per assessment, so a receipt is reproducible.

| Coefficient | Value | Source |
|---|---|---|
| CPU, busy / idle | 3.5–4.5 / 0.6–0.8 W per vCPU | Cloud Carbon Footprint (GCP, SPECpower) |
| Memory | 0.31–0.47 W per GB | Cloud Carbon Footprint |
| PUE | 1.08–1.11 | Google 2025 Environmental Report (fleet 1.09) |
| Grid, API | 98 g/kWh ±15 % | Google Cloud region carbon data 2025 (us-west1) |
| Gemini energy per call | median 0.24 Wh (0.06–1.0) | Google 2025, arXiv 2508.15734 |
| Gemini water per call | median 0.26 mL (0.10–1.0) | Google 2025, arXiv 2508.15734 |
| Gemini grid | 125–450 g/kWh | implied by Google 2025, to a fossil-heavier grid |
| Data-centre water (API) | 0.5–1.8 L/kWh | typical hyperscale WUE (The Green Grid) |
| Embodied | 0.4–1.0 g per vCPU-hour | Boavizta / CCF time-and-resource share |
| Imagery bytes, energy | 0.057–0.228 kWh/GB (data centre 0.055 + network 0.059, ×0.5–2) | Sustainable Web Design Model v4 |
| Imagery bytes, embodied | 0.0125–0.05 kWh/GB (0.012 + 0.013, ×0.5–2) | Sustainable Web Design Model v4 |
| Imagery bytes, grid | 494 g/kWh ±15 % (global, Ember) | SWDM v4: the provider's region and route are not known |

Gemini is 95–98 % of a fresh assessment's carbon; the API's own compute is under 1 %; the imagery
bytes of a 1.3 km square are about 10–30 mg (3–10 %), and 0 on a cache hit.

### The pipeline

The four jobs that do most of the work (backend, frontend, Earth Truth, e2e) are wrapped with
[Eco CI](https://github.com/green-coding-solutions/eco-ci-energy-estimation) (Green Coding
Solutions), which estimates energy from measured CPU utilisation on a SPECpower model of the
runner. The `green-report` job turns their measurements into SCI per pipeline run and publishes it
as a GitLab metrics report on every pipeline ([`ci/green_report.py`](../ci/green_report.py)). It
then counts every other finished job of the pipeline too: their run time from the GitLab API × the
median power and embodied rate Eco CI measured on that pipeline, labelled as modelled. Jobs that
finish after the report (the report itself, the Impact Framework recompute, a scan still running)
are listed as not counted.

### Grid intensity

The runner grid is Google Cloud's 2025 location-based intensity for us-east1, **579.44 g CO₂e/kWh**
([region-carbon-info, 2025](https://github.com/GoogleCloudPlatform/region-carbon-info/blob/main/data/yearly/2025.csv);
575.77 in 2024). GitLab runs its hosted x86-64 Linux runners in us-east1 and us-east5
([GitLab docs](https://docs.gitlab.com/ci/runners/hosted_runners/linux/)); us-east5 (Columbus) is
**343.48 g/kWh** in the same data. A job cannot find out which region it ran in: hosted runner jobs
cannot reach the VM's metadata server (tested in
[MR 165](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/165):
the request timed out), so every job is charged at the us-east1 figure: an upper bound, up to 1.69 times the carbon of a job that ran in
us-east5. Eco CI's log prints this as "City: CONSTANT". The before/after reductions are ratios on the
same grid, so they hold whichever region ran the jobs; the absolute grams are at most what is shown.
The deployed service's receipts use the deployment region instead (us-west1, 97.85 g/kWh in 2025).

### The same number, recomputed with Impact Framework

Every pipeline also writes its measurements as a [Green Software Foundation Impact
Framework](https://if.greensoftware.foundation/) manifest (`reports/green/impact.yml`: one component per
measured job with its energy, the grid intensity and its embodied carbon). The `impact-framework` job runs
the official `if-run` (version pinned, dependencies resolved as of a fixed date) with its builtins Divide,
Multiply, Sum and Sci, and compares the result with the SCI above. They agree to within 0.5 % or the job
shows a warning. On main pipeline 2958024490: Impact Framework 0.201281 g, reported 0.20128 g. Anyone can
rerun it from the job artifacts:

```bash
npm install -g @grnsft/if@1.1.1 && if-run --manifest impact.yml --output impact-out
```

### The Gemini calls, by a second method

Gemini is most of an assessment's footprint, and its per-call figure rests on Google's published
median prompt. [`ci/llm_energy_crosscheck.py`](../ci/llm_energy_crosscheck.py) estimates the same
calls with **EcoLogits 0.11.2** (GenAI Impact, life-cycle based, from each call's model, output
tokens and latency): 80 recorded calls of 25 measured assessments
([`green-data/llm-calls-2026-10.json`](green-data/llm-calls-2026-10.json)).

| Model | Calls | EcoLogits per call (median, low–high) | Google per prompt |
|---|---|---|---|
| gemini-3.5-flash-lite | 76 | 0.019–0.119 Wh | 0.24 Wh (0.06–1.0) |
| gemini-2.5-flash | 2 | 0.304–0.501 Wh | 0.24 Wh (0.06–1.0) |
| gemini-flash-lite-latest | 2 | 0.065–0.082 Wh | 0.24 Wh (0.06–1.0) |

Per assessment (median 3 calls) EcoLogits gives **0.07–0.42 Wh**, against 0.72 Wh (0.18–3.00) from
Google's figure. The receipt keeps Google's figure, so the published footprint is the higher of the
two methods: likely an overstatement for the lite model, which does most of the work, and close for
the full model. EcoLogits warns that these Gemini architectures are not published, so its own
precision is lower.

## What we changed

### Model: call Gemini less, and send it less

| Change | Merge request | Effect, measured |
|---|---|---|
| **Deterministic-first Historian.** History, linear trends, a Mann-Kendall trend test and recalled notes are computed in code and handed to the Historian as one compact context, instead of being fetched by tool calls one metric at a time. | MR 12 | 12 → 5 calls, 63,057 → 13,054 tokens (−79 %); the Historian's input fell from 52,794 to 3,741 tokens. It also got *better*: before, it spent 8 calls and still fell back to "no briefing"; after, it returns a briefing with a significance-tested trend. |
| **Reuse the explanation when nothing changed.** The score is deterministic; only its narrative costs model calls. A SHA-256 key over everything the narrative is written from (scene, score and contributors, index statistics, field evidence, science version) lets an identical re-assessment reuse the earlier explanation with no call. Only genuine model explanations are reused, never fallbacks or runs where an agent failed. | MR 14 | 6 calls, 0.428 g → **0 calls, 0.016 g** (−96 %) on an identical re-run. The page says so and links to the source assessment. |
| **Compact prompts.** Every agent sent its system instruction pretty-printed, on every turn. | MR 16 | Fixed prompts 6,859 → 4,868 tokens (−29 %, Gemini `count_tokens`); a real assessment 13,662 → 12,212 tokens (−11 %). |
| **Plan once per situation.** The Coordinator's playbook depends only on whether the lake has history and whether field evidence was submitted, so it now receives exactly that, and an identical request is answered from a response cache (SHA-256 of model, prompt, input and schema; 7-day TTL). The other agents read earlier model output or a growing history, so their requests never repeat and are not cached. | MR 19 | 5 → 4 calls, 0.337 g → 0.282 g per fresh assessment (−16 %): `c8bb4fbe` → `02744127`. |
| **No agents without clear water.** When a look has too little clear water to score (a mostly-land outline, or water under cloud), the multi-agent layer is skipped and one short narrative call explains the result. | (existing) | 1 call instead of the agent chain for unscored looks. |
| **Right-sized models.** Coordinator and Analyst on `gemini-2.5-flash`; Scout, Historian, Reporter and Field Liaison on `gemini-3.5-flash-lite` (since then Field Liaison is retired, and from 21 Oct every agent runs on Flash Lite). | MR 9 | Not measured separately: the receipt charges every call the same, since per-model energy is not disclosed. |

The receipt charges Gemini per call, so the compact-prompt saving shows up in tokens, not grams:
we do not credit it with carbon we cannot attribute.

### Pipeline: stop repeating setup

A per-command breakdown of the old pipeline showed most of its runner time was setup repeated on
every run, not verification. MR 15 removed it:

| Repeated work | Seconds per pipeline | Change |
|---|---|---|
| `apt-get` of GDAL and Cairo dev packages in three jobs, unused (rasterio, pyproj and Shapely wheels bundle GDAL, PROJ and GEOS) | ~110 | Prebuilt Python CI image ([`ci/images/python.Dockerfile`](../ci/images/python.Dockerfile)), rebuilt only when dependencies change |
| `pip install` of the pinned dependencies, three times | ~80 | in the image; e2e installs with uv from a cache |
| e2e rebuilding the Next.js app the frontend job had just built | ~60 | e2e reuses the frontend build artifact |
| e2e downloading Chromium (image 1.49.1 vs lockfile 1.60.0) | 25 | Playwright image matching the lockfile |
| `next build` repeating the typecheck and lint the job had just run | 10 | skipped only in that job |

Also: merge request pipelines run only the jobs whose inputs changed (`rules:changes`), superseded
pipelines are cancelled, and scheduled monitoring pipelines no longer re-run the test suite.

Per job: backend 130–156 s → 57–64 s, Earth Truth 95–109 s → 27 s, e2e 269–285 s → 121–131 s.

### Pipeline: verify on main only what changed

A merge request pipeline already ran only the jobs whose inputs changed; the pipeline on main, after
the merge, still ran all of them. Now backend, frontend, Earth Truth and e2e run on main only when
their inputs changed, as in a merge request; a release merge, a tag, a schedule's monitoring and a
pipeline started by hand still run everything (the release evidence needs their reports). The
licence gate is scoped the same way, and backend and frontend run whenever dependencies change, so
the gate always has their licence lists (it now fails without them instead of checking nothing).
A main pipeline is no longer cancelled by the next push, so no change goes unverified. The
security scanners keep running on every main pipeline: they feed the vulnerability report.

Replayed on the last 60 successful main pipelines (each one's files changed against the commit
before, and the energy each job measured): the four jobs whose inputs had not changed were
**24 % of the measured carbon** (2.99 of 12.58 g); per pipeline the mean saving is **26 %**
(95 % bootstrap interval 17–36 %). 25 of the 60 would have skipped at least one job: frontend 19
times, backend and Earth Truth 16, e2e 10. The other 35 changed code every job reads.

### Architecture: do work once

| Change | Effect, measured |
|---|---|
| **Render each PDF report once per version of what it shows.** It was re-rendered with WeasyPrint on every download. It is now cached under a SHA-256 of the renderer (code, template, logo) and every row the report reads, so a new template, a restatement or new field evidence still renders a fresh one; the key is also the ETag, so a browser holding the current version gets a 304 and no body. | Local stack, 7 assessments: first download 0.57 s median (0.50–0.71 s), every later one 0.009 s (−98 %). |
| **Read windows, not tiles.** Every band is a cloud-optimised GeoTIFF read by HTTP range requests for the area's blocks only (`GDAL_DISABLE_READDIR_ON_OPEN`, merged ranges, HTTP/2). The seven files of one scene are **1,291.9 MB** (S2B 2026-10-21, tile T43SCT, sizes read from the provider on 25 October); a 1.3 km reference square decodes **81–165 KB** (median 138 KB over the 20 reference cuts), a 150 m lab-station square 2.2 KB, about 82 KB per km². Since 25 October the receipt charges those bytes (SWDM v4), so the choice is measured, not asserted: on the model's figures a window of a quarter of a megabyte is 10–30 mg, the whole scene would be 50–200 g, more than a hundred fresh assessments. | Measured from the frozen cuts and the provider's file sizes; the per-assessment figure is in every receipt (`provider_bytes`, `transfer_co2e_g`). |
| **Concurrent band reads and a satellite-search cache.** The six bands of a scene are read in parallel, and identical STAC searches are answered from a one-hour cache. | Cold band reads of one scene, 6 sites × 2 rounds in alternating order: median 7.96 s → 5.64 s (p90 9.36 → 7.26 s). The search cache was not measured separately. |

## The web pages

Lighthouse runs on four pages of the CI stack in the `e2e` job (landing, dashboard, `/verified`,
an assessment) and, since 25 October, `ci/lighthouse_check.py` turns each page's total byte weight into
grams per first view with the **Sustainable Web Design Model v4** (data centre, network and user
device segments, operational and embodied, 0.300 kWh/GB in all, on the model's global grid of
494 g/kWh; nothing cached, every ratio 1). A page over **1.0 MB** on a first visit fails the job, as
an LCP over 2.5 s does. On main at the last run (job 17441269351, Lighthouse 13.5.0): landing 0.86 MB,
dashboard 0.75 MB, `/verified` 0.84 MB, assessment 0.89 MB, so **0.11–0.13 g per first view**; return
visits are mostly cached. The figures are published as GitLab metrics (`lighthouse_<page>_bytes`,
`lighthouse_<page>_co2e_mg_per_view`) on every e2e run.

## The lifecycle agents

The agents that run AquaLens's lifecycle (Science Triage, the fix flows, Drift Explainer, Duo Code
Review and the others) have a footprint too, and it belongs on this page. Following the Green
Software Foundation's [SCI for AI](https://greensoftware.foundation/standards/sci-ai/) (consumer
view: inference and orchestration; for an agentic workload the functional unit is one workflow
execution), [`backend/app/green/agents.py`](../backend/app/green/agents.py) reads every agent run in
the approval ledgers, opens its Duo session's checkpoints and counts each model reply with its
usage. The runner is the `duo_workflow` pipeline that hosted the session, matched by start time,
one pipeline per session (155 of 161 sessions matched).

- **Calls and tokens are counted**, not estimated: 161 sessions from 5 to 19 October, 814 model
  calls, 58 million tokens (15.4 M uncached input, 20.6 M cache writes, 20.2 M cache reads, 1.5 M
  output),
  `claude-sonnet-5-5` throughout. The data: [`agent_sessions.json`](../backend/app/green/data/agent_sessions.json).
- **Energy, two methods, the higher published** (as for the Gemini calls): per call, Google's
  median prompt (0.24 Wh, 0.06–1.0 Wh); per output token, EcoLogits 0.11.2 for the model, with the
  session's wall time as its latency. Agent calls carry contexts of tens of thousands of tokens, so
  EcoLogits is about twenty times higher here, and it is the one published.
- **Grid, runner, water:** the provider grid range used for Gemini (125–450 g/kWh); the runner at
  the power Eco CI measured on the same runner type (2.5–4.0 W) on us-east1 (579 g/kWh); water as
  the published energy × 0.5–1.8 L/kWh. 10,000 Monte Carlo draws, median and 90 % interval; every
  range is drawn once per fix (EcoLogits' too), so adding sessions never narrows the interval.

| Science fix | Agent runs | Model calls | Energy | Carbon | Water |
|---|---|---|---|---|---|
| [#9](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/9) → [MR 94](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/94) | 7 | 45 | 242 Wh | **69 g** (34–113) | 0.27 L |
| [#7](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/7) → [MR 68](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/68) | 7 | 45 | 196 Wh | **56 g** (28–92) | 0.22 L |
| [#5](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/5) → [MR 58](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/58) | 4 | 29 | 126 Wh | **36 g** (17–59) | 0.14 L |
| [#3](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/3) → [MR 53](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/53) | 4 | 29 | 100 Wh | **29 g** (14–47) | 0.11 L |
| [#1](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/1) → [MR 42](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/42) | 4 | 27 | 60 Wh | **17 g** (9–28) | 0.07 L |
| Security: [#13](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/13) → [MR 100](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/100) | 5 | 44 | 67 Wh | **20 g** (10–31) | 0.08 L |
| Security: [#13](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/work_items/13) → [MR 106](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/106) | 6 | 55 | 74 Wh | **21 g** (10–35) | 0.08 L |

Every lifecycle session together: about **2.2 kWh (1.8–2.7), 0.63 kg CO₂e** (0.32–1.04 kg) and 2.5 L
of water from 5 to 19 October; Duo Code Review is 106 of the 161 sessions. The model calls are 98 % of a fix's
footprint, the runner the rest: a figure that counts only CI would miss almost all of it. One science
fix costs about as much as 200–250 assessments (0.28 g each).

**What a go-ahead saves.** On #9 the first proposal was not approved. Writing it (an exact diff,
57,000 output tokens) cost 23 g, the most expensive step of the fix. Had it gone ahead, applying it,
explaining it and reviewing it would have cost about 10 g more (Science Fix 6 g, Drift Explainer
1.9 g, Duo Code Review 2.1 g, plus a pipeline), and then a revert. With a person deciding each step,
a wrong change costs a proposal, not a merge request. The proposal is also where the next saving is:
it writes complete diffs, and the revised one was 66,000 output tokens.

The loop timeline on /verified shows each fix's figure; the `ledger-refresh` job collects the
sessions again every day, so new fixes appear without a commit.

## Making it visible

- **On every assessment:** a footprint card with carbon (and its 90 % interval), water, energy, the
  Gemini / compute / hardware / imagery-transfer split, the call and token counts, and the bytes read from
  the imagery provider ("253 KB read from the imagery provider, not a whole scene"; "No imagery read" when
  the scene cut came from the cache). When an explanation was reused, it says "No Gemini call" and
  links to the assessment it came from (MR 11, MR 14).
- **On `/verified`, publicly:** the typical assessment's footprint, its spread, totals for every
  assessment the service has run, and a bar per recent assessment, so a change in cost shows as a
  step (MR 13).
- **On every pipeline:** the `green-report` SCI table and a metrics report on the merge request.

## Guardrails

- **The science does not move.** Every change above sits after scoring. Earth Truth re-runs the
  production science on its real Sentinel-2 reference scenes (14 when these changes were made,
  20 now); its output was identical before and after each change, and the assessments above kept
  the same score (0.2915).
- **Savings are locked in.** A prompt budget ([`backend/app/green/prompt_budget.json`](../backend/app/green/prompt_budget.json))
  caps each agent's fixed prompt. The test suite fails if a prompt grows past its cap, and also if
  one shrinks more than 5 % below it without the cap being lowered, so a saving cannot be quietly
  spent later. Raising a cap is a reviewed decision.
- **A regression raises an alarm.** `green-report` compares each job's energy with the median of the
  same job over its last 10 default-branch runs (each report carries the history forward) and lists
  the change; one earlier run was too noisy a baseline (on 21 October a single 62.6 J Earth Truth
  reading, against a median near 80 J, made the next ordinary run an alarm). A job that grew by more
  than 30 % turns the report into a warning (exit 3, allowed to fail): Eco CI estimates move with
  runner load, so a person looks instead of a merge being blocked by noise. Jobs under 20 J are not
  compared, and growth under 25 J is not an alarm. Replayed over 220 reports (13 to 19 October), the
  alarm fired 65 times: 51 were real growth, chiefly e2e as its suites were added, and the 14 the 25
  J floor removes were all the short Earth Truth job moving by 11 to 23 J.
- **It caught our own change.** On 23 October the data provider contract ([MR 158](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/158))
  made `upstream-watch` read ESA's metadata, three band headers and the catalogue for each lake, one
  after another. Its first scheduled run used 90.7 J against the median of 51.3 J (+76.7 %), and
  `green-report` [raised the alarm](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/jobs/17410321853). [MR 163](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/merge_requests/163) reads
  those sources in parallel and once per scene (the contract's own reads: 42.1 s → 16.1 s, median of 3
  interleaved rounds on the same 9 scenes); the next run used **65.3 J**, +23.5 % on the median and under
  the alarm ([report](https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/jobs/17413370108); median 52.9 J by then), with the same findings. The remaining
  growth is the price of the check: about 12 J a day.
- **Degraded output is never reused.** Explanation reuse ignores the offline narrator, failed
  sessions, agent runs with any error (a Historian that falls back to its stock text is recorded
  as one), and fallback narratives. The response cache stores only schema-valid Coordinator plans.

## Limits

- Gemini's energy per call is not disclosed; we use Google's own published median prompt, widened.
  The interval is wide because of that, and it is the dominant term.
- The per-call model does not scale with tokens, so token reductions are reported as tokens only.
- Repeated identical runs vary: the same inputs took 4–7 calls and 10,000–21,000 tokens across runs
  (the Historian may write a note, and Gemini outages trigger failover to other models). The
  before/after pairs above were run back to back.
- Receipts assume deployment in us-west1. The measurements above came from the local Docker stack;
  the compute term they affect is under 1 % of the total.
- Eco CI estimates energy from CPU utilisation, not a power meter, and measures job scripts, not
  image pulls (the prebuilt image adds about 8 s of pull time per job, included in runner time).
- Not done: a runner in a low-carbon region (not available to our role on the hosted platform), and
  test-impact selection (the backend suite now takes 36 s, so little remains to gain).

## Handprint, reported separately

AquaLens exists to give early warning of harmful algal blooms for water bodies nobody samples
often, using free satellite data. That benefit cannot offset the footprint above, so it is not
netted against it, and we do not claim avoided emissions or avoided trips. The service's purpose
is environmental; its footprint is reported on its own terms.

## Reproduce

```bash
# Receipt of any assessment (footprint field), and the service-wide digest
curl -s localhost:8000/api/v1/sessions/<id> | jq .footprint
curl -s localhost:8000/api/v1/verified | jq .footprint

# Prompt budget and footprint tests
cd backend && python -m pytest -q tests/test_prompt_budget.py tests/test_footprint.py tests/test_explanation_cache.py

# Earth Truth: the science is unchanged
cd backend && python -m app.science.golden verify && python -m app.science.earth_truth check
```

Pipeline numbers are in each pipeline's `green-report` job (`reports/green/summary.md`).
