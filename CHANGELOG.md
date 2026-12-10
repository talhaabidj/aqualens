# Changelog

## Unreleased

- **Live on Render and Vercel.** The API and its Postgres run on Render, the web app on Vercel
  (https://aqualens-hosted.vercel.app), deployed by the manual `deploy-hosted` job: it asks Render to
  build the pipeline's commit, uploads the web app with the Vercel CLI, waits until both serve that
  commit and runs the production checks (health, Earth Truth on the deployed build, models). The daily
  `production-health` check reads the same URLs. The May deployment stays online, unchanged.
- **Where the algae is.** Each result carries a per-pixel chlorophyll map on its picture and the share of
  the scored water at or above WHO alert levels 1 and 2; from 10 % at level 1 the result page and the
  PDF add one line, whatever the level: patches reach the alert level, avoid green or scummy areas.
- **A utility's own lab samples beside the satellite.** Upload JSON or a CSV (operator); each sample is
  paired with the satellite look within a day and the page says how often the two agree on the WHO band.
- **A line of your own, and the lakes you watch.** An alert when a lake's chlorophyll estimate or score
  crosses a line you set; a change to a confirmed watcher's line waits for its own confirmation link.
  Settings lists the lakes this browser watches, and every email links to every lake the address watches.
- **What the next sample is likely to be, measured.** Carrying the last look forward was right 29 % of
  the time on NOAA's survey (a lab's own last result 49 %), so AquaLens shows that guess with its rate
  and fits no forecast model.
- **Trust on every result and a page for the lifecycle.** A trust strip says how the science, the data
  provider and the AI models were checked; /verified/lifecycle shows every DevSecOps stage from CI
  records; no duplicate assessment without a newer satellite image.
- **Fixes from live QA (26–27 Oct).** The API allowed the wrong web origin; per-client limits counted
  proxy addresses instead of clients (they now read Cloudflare's `CF-Connecting-IP`); a chlorophyll
  estimate of 11.5 µg/L read "≈ 12" beside "below 12"; the lifecycle page called production
  undeployed; a pipeline that measured nothing was published as "0 g".

- **AquaLens now checks its data provider every day.** Upstream Watch checks a written contract on the
  scene it reads for each lake: the processing baseline matches ESA's metadata, the offset is the one
  AquaLens applies, the image files mark their empty pixels, no empty pixel reached a score, one copy
  per satellite pass, and whether scale and offset are published. A broken clause files one
  `provider-contract` issue with the evidence, whether AquaLens is affected, and a facts-only draft for
  the provider; Upstream Analyst reviews it and a person decides. /verified shows the clauses
  ([docs/provider_contract.md](docs/provider_contract.md)).

- **The landing page shows the water near the visitor.** The four lakes under the headline were the
  newest anywhere, so a visitor in Lahore saw Lake Titicaca. With the visitor's location they are
  now the nearest lakes this service watches, each with how far away it is, and an offer to assess
  one when none is within 300 km. The page never asks on its own: if the visitor already allowed
  location for AquaLens it is read at once, otherwise a "Show water near me" button asks. Distances
  are computed in the browser; the position is never sent anywhere.

- **One more outage outside a job is retried.** MR 108's pipeline failed when the runner could not pull
  GitLab's own helper image ("unauthorized"), reported as `runner_configuration_error`, which the
  retry list did not include. It does now.

- **What /verified and the inbox show now follows the work by itself.** A strict test pass found
  figures that went stale without a person; each is fixed at its cause:
  - the "since v1.1.0" ledger and the agents' footprint are rebuilt every day by a new
    `ledger-refresh` job, and /verified serves the newest build after checking its hash chain
    (the committed files are the fallback);
  - a timeline names a security fix as one, not as a science fix;
  - the inbox reads whether a security fix MR has merged, not only that one was opened;
  - a pipeline that ran none of the measured jobs (a documentation change) still reports the energy
    of every job it ran, modelled from the last measured power, and keeps the energy baseline;
  - the drivers panel keeps an answer whose only gap is final (no clear Landsat view once its
    window has passed) instead of searching Landsat again on every visit (3.4 s each);
  - the local ledger check retries a network timeout, as CI does.

- **An unused dependency, and its High finding, removed.** Security Triage traced the `fflate` 0.7.3
  finding (#13) to `@vercel/og`, which nothing in the frontend imports; its chain pins `fflate`
  exactly, so `pnpm update` could not move it. `@vercel/og` is removed (with `satori` and `fflate`);
  the frontend installs from the frozen lockfile, typechecks, tests and builds as before.
- **The fix flows read the newest note, not the first one they find.** On #13 Science Fix Proposal
  answered an old triage note although a newer one was there, and proposed nothing. The acting
  flows now read every page of notes, judge "most recent" by date, and use the note a go-ahead
  links when it links one.
- **Development run 3, on a real security finding.** docs/assisted_loop.md records #13 step by step:
  Security Watch filed 17 Critical and 95 High findings, Security Triage traced most of them to a
  stale lockfile, and two assignments and a merge removed it (MR 100); the 12 placeholders and false
  positives were recorded as decisions (MR 106); an unused dependency went too (MR 104). The README links
  it as the third "check it yourself" item.

- **Security decisions are recorded where a person can make them.** This project's roles cannot
  dismiss findings in GitLab's vulnerability report (`admin_vulnerability` is not granted), so the
  Security loop's dismissal step could not happen. A finding Security Triage shows cannot be
  exploited here is now recorded in `ci/security-decisions.toml` (finding ids, kind, reason, where
  it was decided), written by the same fix flows and merged by a person, like the licence
  exceptions. Security Watch lists decided findings apart, with their reason; the scanners keep
  reporting everything.
- **Outages outside a job no longer fail it.** A main pipeline failed when GitLab's registry
  answered 502 while pulling the runner's helper image for `pip-audit`, and the inbox stopped on a
  read timeout. Jobs now retry (twice) on runner, API, scheduler and data-integrity failures,
  never on a failing script; the inbox and Security Watch client retries a timeout or a 5xx on a
  GET or PUT, never a POST (GitLab may have acted on it). The deprecated retry reason in the Impact
  Framework job is gone.
- **What the lifecycle agents cost, measured.** Every agent run in the approval ledgers is matched
  to its Duo session; the session's checkpoints give each model call with its tokens (input, cache
  writes and reads, output), and its `duo_workflow` pipeline gives the runner time
  (`app/green/agents.py`, data in `app/green/data/agent_sessions.json`). Under SCI for AI the energy
  is estimated per call (Google's median prompt) and per output token (EcoLogits), and the higher is
  published. 131 sessions since 5 October: 635 calls, 47 M tokens, about 0.54 kg CO₂e. One science
  fix: 17 to 69 g (#9 to MR 94: 45 calls, 69 g, 34–113). /verified shows the figure on each fix's
  timeline; docs/green.md explains the method and shows that the rejected first proposal on #9 was
  that fix's most expensive step.

- **Security findings get the same Assisted loop as the science.** GitLab's vulnerability report
  for main held 17 Critical and 95 High findings that nobody had triaged. `security-watch` (after
  every merge to main, daily, or on demand) keeps one issue labelled `security` with the open
  Critical and High findings, grouped by source (a lockfile, an image, source files), and starts
  Security Triage, a new advisory flow, through the flows API when it files it. Security Triage
  reads the files behind each source and posts what is exploitable here and what is noise, with
  the fix or the dismissal for each. The go-aheads are the science loop's: assign the issue to
  Science Fix Proposal, then to Science Fix, for a draft MR; a person dismisses in the
  vulnerability report what cannot be exploited. Both acting flows now take a security triage
  (a maintainer's go-ahead, from CODEOWNERS) and can delete a file. The go-ahead inbox lists the
  security issue with its next step.
- **Refusals on record.** The README and the step-by-step page list each time a check said no: the
  science gate refused the agents' MR 42 and MR 53 eight times until a science owner
  signed off, Science Fix Proposal refused to write a fix without a go-ahead, and three proposals
  were not approved.
- The Duo platform page gave the wrong reason for not using approval steps inside flows: the
  resume API is merged; a mention-started custom flow fails after Approve (gitlab-org/gitlab#632998).
- **The pipeline footprint, every job and current.** `green-report` now also counts the jobs Eco CI
  does not wrap (modelled from the power it measured on the same pipeline) and reports both
  figures. The README and docs/green.md said 0.100 g per pipeline (14 October); today it is 0.339 g
  measured and 0.604 g counting every job, because the pipeline verifies far more (e2e suites,
  Earth Truth with lab truth, the ledger, brief and inbox). Main now runs backend, frontend,
  Earth Truth and e2e only when their inputs changed, as merge requests do (release merges, tags
  and manual runs still run everything): replayed on 60 main pipelines, 24 % of the measured
  carbon (95 % interval per pipeline 17–36 %). The energy alarm no longer fires on growth under
  25 J: of its 65 alarms since 13 October, the 14 this removes were all Earth Truth flicker.

- **The work since the last release is on /verified too.** An approval ledger can now be built for
  the commits after the last tag (`approval_ledger.py build --version unreleased`), and
  `backend/ledgers/unreleased.json` is served as "Since v1.1.0, not released", first on /verified
  and at `/verified/releases/unreleased`, with the same SHA-256 chain check. The release rule shows
  as pending until a release exists. The native go-aheads of #9 (status change, assignments, ready,
  sign-off, gate, merge of MR 94) are drawn from it.
- **The go-ahead inbox lists everything open.** It read only issues labelled `earth-truth` and the
  science merge requests, so the science question #12 was missing; it now pages through every open
  issue and merge request, names the kind of each (evidence, release, science question, issue) and
  its next action. Science Triage now also starts on an issue labelled `science`.
- **A checklist is no longer logged as the owner's action.** The decision brief wrote its go-aheads
  as a task list, and GitLab records a change to a task list as an edit by the description's author;
  the brief now marks them ✅ and ⬜. The README and the Upstream Watch footprint label no longer
  state a fixed number of watched lakes.
- **CI reads of GitLab respect its rate limits.** The approval-ledger check and the go-ahead inbox
  share a token and run together after a merge; both stopped on HTTP 429 when verifying two ledgers
  (about 1,000 reads). They now wait as long as GitLab asks (`Retry-After`, `RateLimit-Reset`, at
  most two minutes, up to eight times) and pause when `RateLimit-Remaining` runs low.

- **Every backend process a person needs has a page.** `/verified` shows the service checking
  itself: today's Upstream Watch on the newest clear Sentinel-2 scene of each watched lake (read
  from the public GitLab job, cached for an hour), with the failing check in words and links to the
  evidence issue and the go-ahead inbox; this week's assessments against the week before; and
  whether the Gemini models are still served (`GET /api/v1/verified/live`, the same checks the daily
  production check runs). Settings gains organisation API keys for the operator: issue (the key is
  shown once), list and revoke. The email-alert confirm and unsubscribe pages now look like the rest
  of AquaLens, in light and dark.

- **Each science fix, drawn from its approval ledger.** `/verified` shows the latest science fix of
  the release as it travelled through GitLab: the lifecycle stages it touched, the hours from the
  evidence issue to the merge and from the merge to the release, the go-aheads a person gave and the
  agent runs, then every step with a link to it; earlier fixes are listed with the same numbers. For
  v1.1.0: #7 to MR 68 in 9.8 hours, 7 go-aheads, 7 agent runs, released 30 minutes after the merge. The
  API accepts the new ledger kinds (status change, assignment).
- **A README a judge can check in a minute.** It opens with four links that need no login (a failure
  the satellite watch caught, one fix from evidence to release, what waits for a person, the science on
  every change), then the before and after, the loop, and a compact go-ahead table; 4,081 words became
  about 1,500. Settings, failure modes, tests, the footprint and the deployment moved, unchanged, to
  [docs/operations.md](docs/operations.md). The decision brief asks for a restatement only when a
  change moves public scores.

- **A sampling budget, checked against the lab.** The sample-first backtest now asks how many lab
  samples a day each order needs to catch the survey day's worst station on 8 days in 10: on NOAA, 2
  in AquaLens's order against 6 in a random order (4 fewer, 95 % CI 2–4, about US$544 a survey day
  at US$136 an ELISA test); out of sample on GLORIA, 3 against 5 (2 fewer, 0–3, not established).
  Sampling until the first alert-level result saves little, and the reports say so. Shown on
  /verified.
- **Decision brief and go-ahead inbox.** Each science merge request carries a brief in its
  description, refreshed by its pipeline: the Earth Truth verdict, which public reference scores move
  against the approved values, the lab-truth numbers next to main's, and the go-aheads given and still
  missing. A `go-ahead-inbox` issue, refreshed daily and after every merge, lists everything open that
  waits for a person and the action that moves it on. Both only read, and write descriptions, never
  comments.
- **Go-aheads are ordinary GitLab actions.** Moving an Earth Truth evidence issue to *In progress*
  starts Science Triage; assigning the issue to Science Fix Proposal, then to Science Fix, is the
  go-ahead on the plan and on the proposal; marking a science merge request ready starts Drift
  Explainer; assigning the release issue to Release Scribe opens the release merge request. These
  use GitLab's 19.x flow triggers (work item status changed, merge request marked ready), which fire
  only for people. A comment that mentions the flow still works. Acting flows accept an assignment
  in their GO-AHEAD CHECK; `catalog_enable.py` sets trigger conditions and updates triggers in
  place, so every flow keeps its service account; the approval ledger records status changes and
  assignments, and counts approvals, as go-aheads; the Duo policy allows only these human triggers.
- **Evidence arrives analysed and visible.** Upstream Watch puts the true-colour picture of each
  failing lake into its evidence issue (uploaded to the project) and starts Upstream Analyst, which
  only posts a note, through GitLab's flows API; a person still decides what happens next.

- **New artwork and the app pages redesigned to match the landing page:** all 40 glyphs and the
  spot illustrations were redrawn in one soft 3D style (saturated gradient tiles, glossy objects,
  no outlines, soft shadows), painted from one set of shared gradients so they look the same in
  light and dark. Every app page now opens with the same header (glyph, title, one line, actions)
  and groups its content in the same cards, with glyphs for rain, water temperature, land, how
  sure, the score and the technical details in place of library icons. Fixed: the 12-month view
  had an invisible loading state, the land-use legend overflowed its tile on wide screens, and the
  white text on the red "High" chip was below the contrast minimum.

- **Landing page, planned as one product with its update:** the open-data ticker sits right under
  the hero again; then how it works, the engine every assessment runs (the deterministic core and
  the five Gemini agents, with a light that travels node to node), a real assessment from the live
  service in a browser frame, everything in AquaLens grouped by what you do (See, Understand, Act,
  Trust) with the 1.1 additions marked in place, the 1.1 headline (science that checks itself),
  who it is for, and the call to action. A set of 28 drawn glyphs (one style with the
  illustrations, per-theme tiles) replaces every icon in the page's content. Fixes a lake named by
  its coordinates showing as "—" on the landing page.

- **Redesigned web app** after a full visual and accessibility QA (every page at three sizes, both
  themes): each page leads with the answer and keeps the detail one click away (an assessment went
  from 1,261 words on screen to 469, `/verified` from 3,149 to 748, the landing page from 1,373 to
  717). Every assessment and water body shows its own Sentinel-2 picture with the outline in the
  colour of its level; a drawn illustration set replaces icons-in-boxes for onboarding, empty and
  error states and everyday uses; one name per idea (assessment, water body, new assessment);
  12 px minimum text and one type family (the display serif was never loaded); page transitions
  and motion that never hide content; a three-step welcome tour and illustrated empty states.
  New: *Assess again* on a water body (there was no way to re-assess one), search and plain
  filters on the assessment list, water bodies in the `Ctrl K` palette, one-click date ranges.
  Fixed: Settings' default window and cloud limit were saved but never used; a hydration error on
  Settings; layout shift on the dashboard (0.142) and release page (0.108); unlabelled evidence
  fields, slider names and other axe findings; light-mode contrast of risk colours; two broken
  author and source links (404).

- **Fixes from a full-product QA run:** an outline larger than 2,500 km², one that crosses itself or
  one with no area is refused (a continent-sized request was accepted and read imagery for minutes);
  a window that starts in the future or is longer than 366 days is refused, and a refused request no
  longer leaves its water body behind; a PDF that cannot be written no longer fails an assessment
  that is already scored; a failed assessment says in plain words what happened and what to try,
  not an exception name; a summary written for another risk level (for example before a restatement)
  is replaced by the summary for the current level, so the headline never contradicts the level;
  `/verified/releases/v1.1.0` (the tag) works as well as `1.1.0`; planner weights must be 0–100.
- **Satellite pictures:** every assessment carries a true-colour picture of its water, cut from the
  Sentinel-2 scene it used (`scene_image`).

- **Where to sample first, checked:** both lab reports now test the ranking a water manager acts
  on. On survey days with at least three stations and one at the alert level, the station AquaLens
  scores highest was the lab's worst one on 55 % of NOAA days (random 16 %) and 35 % of GLORIA days
  out of sample (random 21 %), with 95 % intervals; `/verified` shows both beside the random pick.
- **Staging:** `deploy-staging` deploys the release images inside the pipeline (PostGIS,
  migrations, API, web app), runs the production checks and one live Sentinel-2 assessment against
  them, and records the GitLab `staging` environment. A pipeline on `main` with the `staging` input
  (started from the web form or the API) stages it without a release. First run: Earth Truth passed
  on the deployed build and the live assessment completed in 5 s on a 16 October 2026 scene.

- **Approval ledger:** every release lists each decision a person made and each step an agent took,
  read from GitLab and chained with SHA-256, checked against four rules (a person merged everything,
  every agent commit came after a science owner's go-ahead, the science gate passed, a person
  released). The release pipeline adds it to the evidence bundle and stops on a broken rule;
  `/verified` shows it, and CI checks published ledgers against GitLab. v1.1.0: 63 merge requests,
  53 agent runs, 9 agent commits, all four rules hold.
- **Out-of-sample lab truth:** AquaLens against 559 lab chlorophyll-a samples from lakes and rivers
  in 11 countries (GLORIA, CC BY 4.0), none of which any threshold was chosen on; Lake Erie is left
  out. Rank correlation 0.66 (95 % CI 0.60–0.72; NOAA 0.81); 222 of 255 alert-level samples flagged,
  169 of 304 below it flagged too. Clear lakes are the weak spot (Europe 0.21, Oceania 0.27, median
  lab chlorophyll 2–4 µg/L). NOAA results are now also shown year by year (0.69–0.94).
- **Quality:** an end-to-end test that sets up, launches and reads an assessment with the keyboard
  alone and checks every control shows focus; Lighthouse budgets in CI (largest contentful paint
  ≤ 2.5 s, layout shift ≤ 0.1 on the landing page, dashboard, `/verified` and an assessment). The
  assessment page is lighter (3.85 MB to 1.17 MB, largest contentful paint 2.39 s to 1.64 s), and
  fade-in animations respect the system's reduce-motion setting.
- **Monitor:** a daily production health check on the schedule (health, web, Earth Truth on the
  deployed build), recorded per run.
- **Production incidents:** the daily check also asks whether the configured Gemini models are
  still served (`/api/v1/health/models`), and a failing check opens one `production-incident` issue
  with its evidence (later failures and the recovery are noted on it; a person closes it).
- **Release evidence:** the bundle now also holds the NOAA and GLORIA lab truth, the benchmark, the
  reference scenes' lock file and the approved expectations.
- **Science, informative:** each index reports a robust spread (median absolute deviation) and an
  effective sample size beside its median; a repeat assessment of the same lake and scene reads no
  imagery (content-addressed scene cache).
- **Water near me:** the dashboard lists the monitored water bodies closest to you, with their
  latest look; the location stays in the browser.
- **For researchers:** `notebooks/science_reproduced.ipynb` re-runs Earth Truth, NOAA and GLORIA
  offline from the frozen data (executed in the test suite).
- **Footprint, second method:** EcoLogits estimates the recorded Gemini calls at 0.07–0.42 Wh per
  assessment against 0.72 Wh from Google's per-prompt figure, which the receipt keeps.
- **Security:** a Content-Security-Policy, HSTS and Cross-Origin-Opener-Policy on the web app (MR 73).

## v1.1.0 (science version 1.1.0)

- **Science:** the 2022 Sentinel-2 offset is corrected, cloud is never scored, bands are aligned by geolocation, and the water test uses the standard green/near-infrared NDWI. The risk level follows the WHO chlorophyll alert levels: against 213 NOAA lab samples the level matches the lab's band 58 % of the time (33 % before) and catches all 3 toxic samples (122 of 143 alert-level samples; 20 of 70 below it flagged too). Confidence is reported beside every score, and too little clear water gives no score. Earth Truth: 20 reference scenes, 87 checks, 0 failures. Past assessments are restated on deploy.
- **Evidence tooling:** Upstream Watch now records scene diagnostics for each lake (index medians, confidence reasons, the raw B08/B11 floor over water, the offset applied and the share of water it clips to 0) and shows them in the evidence issue (MR 68, #7). No public score or risk level moves: Earth Truth passes on all 20 reference scenes with exit 0 and 0 invariant failures. The Winam Gulf live check from #7 is unchanged.
- **Product:** the confidence card; 12 months from space; land use around the water; a GEMS/Water export for SDG 6.3.2 Level 2; GeoJSON export; email alerts (double opt-in); an installable app that keeps its last data offline; organisation API keys; the sampling planner and drinking-water sources; NOAA lab truth; `/verified`; STAC and CSV exports; watch alerts; footprint receipts.
- **Platform:** nine GitLab Duo flows that propose and then wait for a go-ahead (Science Fix and Release Scribe act only on a go-ahead to their proposal flow; the rest are advisory), manual `release`, `deploy-production` and re-baseline jobs, two agents (Science Reviewer, Water Analyst), a closed flow sandbox and a policy check on agent tools and go-aheads, Duo Code Review, an MCP server, OpenTelemetry, the Science Gate kit and a second adopter, a daily Upstream Watch, and CI that fails only when something is broken.
- **Review fixes:** no level or score for an unscored look anywhere; API keys need an operator key; the MCP endpoint off the event loop with a batch cap; rate-limited live trend reads; email links only from the configured URL; an allowlist for Duo tools.
- **Skills:** five project skills every flow reads with `AGENTS.md`.
- **Security:** 35 known dependency vulnerabilities fixed; pip-audit in CI; every dependency at its latest compatible version (Next.js 16, Tailwind CSS 4, SQLAlchemy 2.1, numpy 2.5, …); pnpm lockfile policy (release age, publishing trust); operator key and rate limits.
- Full notes: `release-notes/v1.1.0.md`.

## v1.0.0

- May 2026 release (science version 1.0.0).
