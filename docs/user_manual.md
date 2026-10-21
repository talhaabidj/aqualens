# User manual

This is a quick tour of AquaLens from the user’s point of view. The
audience is anyone who lands on the live deployment for the first time:
field teams, environmental analysts, and technical evaluators.

## 1. Land on the marketing page

Hit `/`. The page says who AquaLens is for (drinking-water utilities, reservoir and lake
managers, agencies reporting water quality) and why, then shows the running service's own
Earth Truth result live (reference scenes, physics checks, known issues and the NOAA lab
comparison), how the two pipelines work, and the six indices. The top nav has a theme toggle
and an *Open app* button. Every page works on a phone.

Switch themes with the toggle in the top-right. Both dark and light
variants are fully designed — light is not just an inverted dark.

## 2. Open the app

Click *Open app* or press `Ctrl K` (or `Cmd K` on macOS) and type "overview". On the first visit
a three-step welcome tour explains AquaLens (reopen it with *How it works*). The overview
answers "what needs attention?": how many water bodies you monitor (and how many supply
drinking water), how many are medium or high risk on their latest look, and the newest
satellite image. **Your water** shows each water body as its latest satellite picture with its
level, riskiest first; **Where to sample first** ranks them by the chance that a lab sample would
put them in a different risk level; the most recent assessments are beside it.

## 3. Start an assessment

Click *New assessment* (or *Assess a water body*, or `/monitor`). To assess a water body you
already monitor again, use *Assess again* on its page or on an assessment: it uses the window and
cloud limit saved in Settings. The page is split:

- **Left** — a full-bleed MapLibre map with a street / satellite /
  terrain basemap switcher. Pick an AOI three ways: type a place name
  into the search bar and press Enter (Nominatim), paste decimal
  coordinates as `lat, lng`, or click anywhere on the map to drop a
  pin. Tap a lake and AquaLens outlines it from the JRC Global Surface
  Water map; elsewhere it uses a square around the pin. The wizard shows
  the live area readout.
- **Right** — a three-step wizard:
  1. *Water*: confirm the name (filled from the place search, or for a traced lake its
     OpenStreetMap name; an outline left with only coordinates is named from OpenStreetMap when
     its assessment starts, "Near <place>" when the water itself has no name), switch on
     *Supplies drinking water* if it does; coordinates are under *Enter coordinates instead*.
     Outlines larger than 2,500 km² are refused.
  2. *Dates*: one click for the last 2 weeks, month or 3 months, or exact dates, and the most
     cloud allowed (defaults from Settings).
  3. *Check*: confirm, then *Start assessment*.

The assessment is created and the page routes to `/sessions/{id}` with
`status="processing"`. On a phone the map takes the top half of the screen, the form flows
underneath, and *Continue* stays pinned above the tab bar.

## 4. Watch the pipeline

The session detail page polls the backend every two seconds. While
the pipeline runs:

- A progress bar at the top walks through *Finding a clear image* → *Reading the water* →
  *Scoring the risk* → *Handing to the agents*.
- The page shows skeleton cards in the same layout as the final
  content, so there is no layout shift when the data arrives.
- Immediately after handover, the Agentic workflow card starts filling
  in live as Coordinator → Scout → (optional Historian) → Analyst →
  Reporter run.

When the run completes, the page shows the answer first and the evidence after it:

- **The result** — the Sentinel-2 picture of the water with the assessed outline, the risk level,
  the 0–100 score ring, the verdict in one sentence, how sure AquaLens is, and the date of the
  image. A correction after a science fix shows as one line that opens to the reason.
- **What it means for you** — swimming, pets, fishing and drinking, each with its verdict.
- **Around this image** and **How well the satellite saw it**, side by side.
- **How the score was worked out** (folded) — contributions, how to read the score, limitations.
- **Technical details** (folded), with the items below.
- **Drivers** — which indices pushed the score.
- **Index grid** and **index table** — six charts, one per index, and the numbers with
  copy-to-CSV.
- **Scene metadata** — provider, scene ID, capture date, cloud cover.
- **Agentic workflow** and the **evidence timeline** (empty initially).
- **Mini-map**, key metrics, the footprint receipt and open-data links in the right rail
  (below the content on a phone).

## 5. Add field evidence

Click *Add evidence* (or visit `/sessions/{id}/evidence`). The form is
mobile-first: pick a water colour and odour, toggle algae, type the
counts, optionally attach a photo, optionally tap *Use device GPS* to
fill coordinates. Submit.

Toasts confirm the submission. The risk model re-scores; Gemini
re-writes the narrative; the report regenerates. Back on the session
detail page the new numbers and prose appear after the next poll.

## 6. Read the Agentic workflow card

Below the indices you'll find **Agentic workflow** — a collapsible
timeline of the five Gemini agents that ran on this session:

- **Coordinator** plans the workflow.
- **Scout** records the Sentinel-2 scene the pipeline chose and, when
  the spot has no name, identifies the lake with Google Search.
- **Historian** gets prior assessments for this water body with trends
  and a Mann-Kendall significance test computed in code, and cites
  local reporting with Google Search grounding + URL Context. Writes a short note to per-water-body memory for next
  time.
- **Analyst** drafts the narrative, runs a self-critique pass, and
  rewrites once when the critique catches a violation. The trace
  shows draft v1 and v2 side by side.
- **Reporter** turns the narrative into a plain-English public summary
  card with clear guidance and limitations.

Each row expands to show its individual tool calls, arguments, and
results. If any agent failed, the failure is visible there too —
degraded behaviour is never silent.

## 7. Read the citizen summary card

At the top of the page, the **What this means for you** summary card
gives clear guidance for people and for pets/kids, plus a "what we
couldn't check" section and source links when external context was
used. Read in plain English — no remote-sensing jargon.

## 8. Export a report

On the session detail page click *Download PDF* or *Open report*. The
PDF mirrors the in-browser report view exactly — same risk card,
indices, scene metadata, evidence table, advisory disclaimer, and the
MIT license footer. When the agent layer ran, the PDF also includes
a short appendix listing the agents that contributed and any external
sources the Historian cited.

## 9. Track trends

Visit `/water-bodies/{id}` for one water body over time: the risk score per satellite scene
over the low / medium / high bands, and the list of satellite looks (repeat assessments of the
same scene collapse into one row, with their score range). From here you can watch the water
body for alerts (browser notifications, or email: confirm from your inbox, stop with one click in
any alert), mark it as a drinking-water source (it then ranks first for sampling and its alerts
stay on screen until dismissed), and download every assessment as CSV or GeoJSON.

## What you should NOT use AquaLens for

- Certified water-quality reports.
- Deciding whether drinking water is safe. That is a laboratory's job; AquaLens tells a
  utility where to look first.
- Toxin or pathogen detection.
- Real-time monitoring with sub-day latency.

The model is a *triage* tool: it tells you where to spend your sampling
budget first.
