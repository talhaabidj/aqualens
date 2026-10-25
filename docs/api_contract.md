# API contract

The full OpenAPI 3 spec is auto-generated and served at `/openapi.json`
with interactive docs at `/docs`. This page is a hand-curated summary of
the public surface under `/api/v1`.

## Conventions

- All requests and responses use JSON unless noted.
- Datetimes are ISO 8601 UTC strings (`2026-05-13T08:00:00Z`).
- Dates are ISO calendar dates (`2026-05-13`).
- UUIDs are version 4.
- Errors follow FastAPI's default shape: `{ "detail": "..." }` for
  string errors, or a list of validation errors keyed by `loc`, `msg`,
  and `type`.

## Endpoint index

Every route under `/api/v1`; `backend/tests/test_api_docs.py` fails when a route is missing here. **Operator**
means the call needs `Authorization: Bearer <AQUALENS_ADMIN_TOKEN>` when a key is configured;
**Limited** means it counts against the per-client and service-wide hourly limits (429 with
`Retry-After` when exceeded). The sections after this table give full payloads for the core routes.

| Verb | Path | Notes |
|---|---|---|
| `GET` | `/health` | Liveness probe. |
| `GET` | `/health/science` | Confidence levels of the assessments of the last 7 days against the 7 before; `degraded` when insufficient looks (too little clear water to score) jump. The daily production check fails on it. |
| `GET` | `/health/ai-budget` | Whether a new public assessment gets the AI explanation today: `AQUALENS_GEMINI_CALLS_PER_DAY` (null when unlimited), the Gemini calls used since the quota day began (midnight Pacific time, when Google resets daily limits), `ai_explanation_available` and `resets_at`. Runs started with the operator key or an API key are not limited by it; past it, public runs get the same science and score with the standard explanation and no model call. |
| `GET` | `/health/models` | Whether the configured Gemini models are still served (`retired` when one is gone, asked at most once an hour). The daily production check fails on it. |
| `GET` | `/water-bodies` | List saved water bodies, newest first (`limit` up to 500, `offset`). `X-Total-Count` gives the number in all. |
| `POST` | `/water-bodies` | Create from a GeoJSON polygon; optional `drinking_water_source`. |
| `GET` | `/water-bodies/{id}` | One water body with centroid and area. |
| `PATCH` | `/water-bodies/{id}` | **Operator.** Rename, re-describe, or set `drinking_water_source`. |
| `DELETE` | `/water-bodies/{id}` | **Operator.** Deletes the water body and its whole history. |
| `POST` | `/water-bodies/bulk-delete` | **Operator.** All-or-nothing multi-delete. |
| `GET` | `/surface-water/snap` | Trace the water body at `lon`, `lat` from the JRC Global Surface Water map. |
| `POST` | `/sessions` | **Limited.** Start an assessment; it runs in the background. The outline must not cross itself and must cover 0.001–2,500 km²; the window must not start in the future or be longer than 366 days (422 otherwise, and nothing is created). |
| `GET` | `/sessions` | Newest first, optionally `water_body_id` (`limit` up to 500, `offset`; `X-Total-Count` gives the number in all). `latest=true` lists only each water body's newest completed assessment. Each item has `scene_image`: a true-colour picture of the water from the scene used (Planetary Computer renders it on request; `bbox` places the outline on it). |
| `GET` | `/sessions/{id}` | Full detail: status, indices, risk, summary, evidence, restatements, footprint, `scene_image`. A failed assessment's `status_message` says in plain words what happened and what to try. |
| `DELETE` | `/sessions/{id}` | Remove a **failed** run (409 for anything else: completed assessments stay on record). |
| `GET` | `/sessions/{id}/indices` · `/risk` · `/drivers` | The six indices, the risk row, what drove the score. |
| `GET` `POST` | `/sessions/{id}/evidence` | List / submit field evidence (**Limited**). A verified observation re-scores the session; see [Field evidence](#field-evidence). |
| `POST` | `/sessions/{id}/evidence/{id}/confirm` | Count an unverified observation in the score and re-score (**Operator**). |
| `DELETE` | `/sessions/{id}/evidence/{id}` | Remove an observation and its photo; re-scores if it counted (**Operator**). |
| `GET` | `/sessions/{id}/trace` | The agent trace (404 when the agent layer was off). |
| `GET` | `/sessions/{id}/report` | The PDF report, rendered once per version of what it shows (ETag; 304 when unchanged). |
| `GET` | `/planner` | Where to sample first: value-of-information ranking; uncertainty calibrated against NOAA lab samples (`assumptions.calibration`). |
| `POST` | `/planner` | The same ranking with your own weights per water body. |
| `GET` | `/watch/config` | Whether push and email alerts are available, and the public key browsers need. |
| `POST` | `/water-bodies/{id}/watch` · `/unwatch` | Subscribe or unsubscribe a browser push endpoint. |
| `POST` | `/water-bodies/{id}/watch-email` | Start an email sign-up (`{"email"}`, one plain address); sends one confirmation email; 202 whatever the address's state. 503 unless SMTP and `AQUALENS_PUBLIC_API_URL` are configured: links are never built from the request's host. Both `watch` and `watch-email` accept an optional `threshold` `{metric: "score" | "chla", value}`: an alert when the score (0-100) or the chlorophyll estimate (µg/L) crosses that line, in either direction, once per crossing, next to the level-change alert. |
| `GET` · `POST` | `/watch/email/confirm?token=` | Confirmation page; the POST confirms (mail scanners only GET). |
| `GET` · `POST` | `/watch/email/unsubscribe?watch=&sig=` | Unsubscribe page; the POST (also RFC 8058 one-click) deletes the address. |
| `GET` | `/watch/email/manage?watch=&sig=` | Every lake an address watches by email, each with its stop link (an HTML page reached from the signed link in any of its emails; a wrong link shows nothing). |
| `GET` | `/verified` | This build's Earth Truth result, NOAA lab truth (with a year-by-year breakdown), GLORIA out-of-sample lab truth by region, restatements, footprint digest, the approval ledger of each release in brief, data sources. |
| `GET` | `/verified/live` | The service checking itself: today's Upstream Watch result on live Sentinel-2 scenes (read from the public GitLab job, cached an hour; `upstream` is null when GitLab cannot be read), this week's assessments against the week before (as `/health/science`), and the Gemini model check (as `/health/models`). `upstream.provider` is the data provider contract on the same scenes (see `docs/provider_contract.md`; null for reports from before it existed). |
| `GET` | `/verified/lifecycle` | How the service is looked after: every lifecycle stage's last run with its facts and links, what waits for a person, the incidents on record and the last pipelines' footprint, from the daily `lifecycle-report` CI job (GitLab's own records, cached an hour; 503 until the first report exists). |
| `GET` | `/verified/releases/{version}` | One release's approval ledger: every decision a person made and every step an agent took, each with its GitLab API path and SHA-256 chain (`ETag`; 404 for an unknown release). `unreleased` is the work merged since the last release. |
| `GET` | `/restatements` | Published restatements, newest first. |
| `GET` | `/stac` · `/stac/items` · `/stac/items/{id}` | Completed assessments as a STAC 1.1 collection and items. |
| `GET` | `/exports/assessments.csv` | Completed assessments as CSV (optionally `water_body_id`). |
| `GET` | `/exports/assessments.geojson` | The same as a GeoJSON FeatureCollection for GIS tools (`water_body_id`, `latest=true` for one feature per water body). |
| `GET` | `/exports/gems.csv` | GEMS/Water-style long rows of Earth-observation indicators (SDG 6.3.2 Level 2). |
| `GET` | `/water-bodies/{id}/trend` | One clear look per month (`months` 1–24), scored with the production science; gaps stay gaps. A view with uncached months reads live imagery and is **Limited** separately (`AQUALENS_LIVE_READS_*`); `complete: false` (and `Cache-Control: no-store`) when a month failed transiently. |
| `GET` `POST` | `/water-bodies/{id}/lab-samples` | A utility's own lab chlorophyll-a samples at this water body: list (public), upload as JSON rows or a CSV with a header (**Operator**; every row checked, a bad row refuses the upload; a row already stored, same moment, value and station, is skipped and counted). |
| `DELETE` | `/water-bodies/{id}/lab-samples/{id}` | Remove one sample (**Operator**). |
| `GET` | `/water-bodies/{id}/lab-match` | Each lab sample beside the satellite look within a day of it, the WHO band of each side, and how often they agreed. |
| `GET` | `/water-bodies/{id}/forecast` | What the next sample is likely to be: the last look carried forward, with how often that guess was right on the NOAA survey and against this water body's own lab samples. No model is fitted. |
| `GET` `POST` | `/api-keys` | **Operator**, and 503 when no operator key is configured. List keys, or issue one (shown once) with its own hourly assessment quota. |
| `DELETE` | `/api-keys/{id}` | **Operator**, 503 without an operator key. Revoke a key. |
| `POST` | `/mcp` | Read-only MCP endpoint (JSON-RPC, at most 20 messages per batch); see `docs/mcp.md`. |

## Health

```
GET /api/v1/health
```

Returns `{ "status": "ok" }`. Always 200.

## Water bodies

```
GET    /api/v1/water-bodies?limit=50&offset=0
POST   /api/v1/water-bodies
GET    /api/v1/water-bodies/{id}
PATCH  /api/v1/water-bodies/{id}
DELETE /api/v1/water-bodies/{id}
POST   /api/v1/water-bodies/bulk-delete
```

`POST` payload:

```json
{
  "name": "Lake Como",
  "description": "Sub-alpine lake in Lombardy.",
  "geometry": {
    "type": "Polygon",
    "coordinates": [[[9.20, 45.95], [9.30, 45.95], [9.30, 46.02], [9.20, 46.02], [9.20, 45.95]]]
  },
  "source": "user_drawn"
}
```

Response includes the computed centroid and area:

```json
{
  "id": "…",
  "name": "Lake Como",
  "geometry": { "type": "Polygon", "coordinates": "…" },
  "centroid": { "type": "Point", "coordinates": [9.25, 45.985] },
  "area_km2": 9.3,
  "source": "user_drawn",
  "created_at": "…",
  "updated_at": "…"
}
```

`POST /water-bodies/bulk-delete` accepts:

```json
{
  "ids": ["uuid-1", "uuid-2", "uuid-3"]
}
```

The operation is transactional and all-or-nothing. If any id is
missing, the API returns 404 and deletes nothing.

## Monitoring sessions

```
POST   /api/v1/sessions
GET    /api/v1/sessions?water_body_id={id}&limit=20&offset=0
GET    /api/v1/sessions/{id}
GET    /api/v1/sessions/{id}/indices
GET    /api/v1/sessions/{id}/risk
GET    /api/v1/sessions/{id}/trace        -> AgentTrace, 404 if absent
GET    /api/v1/sessions/{id}/report       -> application/pdf
```

`/trace` is produced by the multi-agent layer. It returns 404 for
sessions without a trace (including sessions run with
`AQUALENS_AGENTIC_MODE=false` or `AQUALENS_FAKE_GEMINI=true`). The
Reporter's summary is part of `GET /sessions/{id}` (`citizen_summary`).
The retired Field Liaison brief has no endpoint of its own; the raw
`field_brief` column is still returned inside the risk payload (for runs
from before the Reporter it holds the old brief, for later runs the
Reporter's summary).

`POST /sessions` accepts either an existing water body or a new one in
the same payload:

```json
{
  "water_body_id": "00000000-0000-0000-0000-000000000001",
  "start_date": "2026-04-13",
  "end_date": "2026-05-13",
  "max_cloud_cover": 30
}
```

or:

```json
{
  "new_water_body": {
    "name": "Custom AOI",
    "geometry": { "type": "Polygon", "coordinates": [...] }
  },
  "max_cloud_cover": 30
}
```

A `new_water_body` whose outline matches one already on the service (intersection over union of
at least 0.9, as a second tap on the same lake gives) joins that water body instead of creating a
copy; its name and drinking-water flag stay as they are.

The session is returned immediately with `status="pending"`, then
transitions through `processing` to `complete` (or `failed`). The
frontend polls `/sessions/{id}` every two seconds while processing.

The detail payload includes the embedded water body, all six computed
indices, every field-evidence row, and the latest risk assessment.

## Field evidence

```
POST /api/v1/sessions/{id}/evidence   (multipart/form-data)
GET  /api/v1/sessions/{id}/evidence
```

`POST` accepts either:

- A single `payload` form field containing a JSON-serialised
  `EvidenceCreate` object, plus an optional `photo` file part.
- Or each evidence field as its own form key (handy for HTML forms
  without JavaScript).

`EvidenceCreate` shape:

```json
{
  "water_color": "green",
  "odor": "rotten",
  "algae_present": true,
  "dead_fish_count": 5,
  "rainfall_mm": 18.0,
  "complaints_count": 2,
  "notes": "Visible scum on the north shore.",
  "latitude": 45.99,
  "longitude": 9.25,
  "reporter_name": "Field Team A"
}
```

Every observation is kept and listed, with `verified` saying whether it counts in the score. It is
verified when it is sent with the operator key or an organisation API key (`X-API-Key`), or when
the operator confirms it later (`POST .../confirm`); on a deployment without an operator key every
observation counts. Only a verified observation schedules a background re-scoring job, so
anonymous posts cannot raise a public score. Reads of `/sessions/{id}` and `/sessions/{id}/risk`
reflect the new assessment within a few hundred milliseconds.

## Reports

```
GET /api/v1/sessions/{id}/report
```

Renders the PDF once per version of what it shows: the file is cached under a SHA-256 of the
renderer (code, template, logo) and every row the report reads, so a restatement, new field
evidence or a new template renders a fresh one. The key is the `ETag`; a request with a matching
`If-None-Match` (strong, weak or `*`) gets 304 with no body. Otherwise it returns `application/pdf` with
`Content-Disposition: attachment; filename=aqualens-analysis-YYYYMMDD.pdf`.

## Static files

Uploaded evidence photos are served at `/uploads/{session_id}/{file}`
directly by FastAPI's static-file mount.

## Errors

| Status | Meaning |
| --- | --- |
| 400 | Malformed request body. |
| 404 | Resource not found. |
| 422 | Validation failure (Pydantic). |
| 500 | Unexpected backend error. |
| 503 | An external dependency (Planetary Computer, Gemini) is unreachable. |
