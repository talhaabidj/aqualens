# Architecture

AquaLens is a small monorepo with three pieces: a FastAPI backend, a
Next.js frontend, and a Postgres + PostGIS database. Production runs on Render (API and
Postgres) and Vercel (web app) ([`deploy/hosted/`](../deploy/hosted/README.md)); a Google Cloud Run
layout is written but has not run ([`deploy/gcp/`](../deploy/gcp/README.md)). Every piece also runs
locally with `docker compose`.

```mermaid
flowchart LR
  subgraph Browser
    UI[Next.js / React app]
  end
  subgraph Backend
    API[FastAPI]
    PIPE[Agent pipeline]
  end
  subgraph External
    PC[Microsoft Planetary Computer<br/>Sentinel-2 L2A STAC]
    GEM[Gemini 3.5 Flash Lite]
  end
  subgraph Storage
    DB[(Postgres + PostGIS)]
    DISK[(Local disk · reports + uploads)]
  end

  UI -- REST --> API
  API --> DB
  API -- BackgroundTasks --> PIPE
  PIPE -- STAC search + COG read --> PC
  PIPE -- narrative --> GEM
  PIPE --> DB
  PIPE --> DISK
  UI -- /uploads, /reports --> DISK
```

## Backend modules

| Module | Responsibility |
| --- | --- |
| `app.core.config` | Pydantic-settings env loader. |
| `app.core.database` | SQLAlchemy engine, session factory. |
| `app.core.tasks` | `JobRunner` protocol + `InProcessJobRunner` wrapping `BackgroundTasks`. |
| `app.models.*` | SQLModel tables for water bodies, sessions, indices, evidence, risk assessments, reports. |
| `app.schemas.*` | Pydantic v2 request/response DTOs. |
| `app.services.satellite.*` | Provider protocol + Planetary Computer impl + offline sample impl + factory. |
| `app.services.indices` | Pure numpy band math for six indices. |
| `app.services.risk_model` | Deterministic weighted score, level, urgency. |
| `app.services.reasoning` | Gemini narrative (3.5 Flash Lite by default) with strict JSON schema. |
| `app.services.evidence_handler` | EXIF-stripping photo uploads. |
| `app.services.report_generator` | Jinja2 + WeasyPrint PDF rendering. |
| `app.services.pipeline` | Orchestrates the agent graph end-to-end. |
| `app.api.v1.endpoints.*` | Public REST handlers. |
| `app.utils.*` | GeoJSON helpers, matplotlib chart SVGs, WeasyPrint wrapper. |

## Frontend modules

| Module | Responsibility |
| --- | --- |
| `app/(marketing)/*` | Landing, methodology, limitations, about, changelog. |
| `app/(app)/*` | Dashboard, monitor, sessions, water bodies, settings. |
| `components/ui/*` | shadcn primitives tuned to brand tokens. |
| `components/chrome/*` | Top nav, sidebar, command palette, theme toggle, footer. |
| `components/marketing/*` | Hero, workflow scrollytell, agent-surface deep dive, indices showcase, citations marquee, CTA. |
| `components/map/*` | MapLibre wrapper, basemap switcher, place / coordinate search, mini-map preview. |
| `components/session/*` | New-session wizard, risk badge, risk card, index grid/table, scene metadata, processing skeleton, agent trace, analysis summary, session card. |
| `components/evidence/*` | Field evidence form, evidence list. |
| `components/report/*` | PDF download button. |
| `lib/*` | API client, types, query client, design tokens, env, format, geo, SEO. |
| `hooks/*` | TanStack Query hooks for sessions, water bodies, evidence. |

## Agent pipeline

```mermaid
sequenceDiagram
  autonumber
  participant UI as Frontend
  participant API as FastAPI
  participant PIPE as Pipeline
  participant PC as Planetary Computer
  participant DB as Postgres
  participant GEM as Gemini

  UI->>API: POST /sessions {polygon, window}
  API->>DB: insert MonitoringSession (status=pending)
  API->>PIPE: BackgroundTasks.run_full(session_id)
  API-->>UI: 201 Created
  PIPE->>PC: STAC search + asset signing + COG read
  PIPE->>PIPE: compute_all() → 6 indices
  PIPE->>DB: persist indices
  PIPE->>PIPE: score_risk() (deterministic, untouched by LLM)
  alt AQUALENS_AGENTIC_MODE=true (production default)
    PIPE->>GEM: Coordinator plan (thinking mode)
    PIPE->>GEM: Scout (place name, Google Search)
    PIPE->>GEM: Historian (search grounding + URL context + code exec)
    PIPE->>GEM: Analyst (draft → critique → optional rewrite)
    PIPE->>GEM: Reporter (structured citizen summary)
    GEM-->>PIPE: ReasoningBundle + CitizenSummary + agent trace
    PIPE->>DB: insert AgentTrace + write Historian notes to agent_memory
  else AQUALENS_AGENTIC_MODE=false or AQUALENS_FAKE_GEMINI=true
    PIPE->>GEM: single-call narrative request (schema-enforced JSON)
    GEM-->>PIPE: {recommendation, reasoning, limitations}
  end
  PIPE->>DB: upsert RiskAssessment (linked to AgentTrace when present)
  PIPE->>DB: render HTML + WeasyPrint → Report
  PIPE->>DB: status=complete
  UI->>API: GET /sessions/{id} (polling)
  API-->>UI: full detail
```

## Agent layer

The agent layer is a separate package (`backend/app/services/agent/`)
that runs only when both `AQUALENS_AGENTIC_MODE=true` and a Gemini
API key are configured. It plugs into `services/pipeline.py` at the
narrative step and persists two things alongside the existing
`RiskAssessment` row:

- **`agent_traces`** — JSONB log of the Coordinator plan, every
  sub-agent's tool calls, token usage, and latency. One row per
  session.
- **`agent_memory`** — Historian-written distilled observations
  scoped per water body. Each row carries a 768-dim
  `gemini-embedding-2` vector so future Historian runs can recall
  semantically related notes, not just the most recent ones. On
  Postgres a `pgvector(768)` mirror column + HNSW cosine index makes
  this fast; on SQLite the Python similarity path runs the same
  ranking in user space.

```mermaid
flowchart LR
    subgraph PLAN["Plan"]
      COORD["Coordinator<br/><i>thinking mode</i><br/>plans the workflow"]
    end
    subgraph GATHER["Gather"]
      direction TB
      SCOUT["Scout<br/>records the pipeline's scene<br/>+ names the place (Google Search)"]
      HIST["Historian<br/>trends + Mann-Kendall computed in code<br/>+ Google Search + URL Context"]
    end
    subgraph WRITE["Write"]
      direction TB
      AN["Analyst<br/>draft → critique → rewrite"]
      RP["Reporter<br/>plain-English citizen summary"]
    end

    COORD --> SCOUT
    COORD --> HIST
    SCOUT --> AN
    HIST --> AN
    AN --> RP
    HIST <-->|gemini-embedding-2<br/>pgvector HNSW| MEM[(agent_memory)]
    PLAN -.->|JSONB| TR[(agent_traces)]
    GATHER -.->|JSONB| TR
    WRITE -.->|JSONB| TR

    classDef plan   fill:#0b3b66,stroke:#60a5fa,color:#dbeafe,stroke-width:1.5px;
    classDef gather fill:#0b4f55,stroke:#22d3ee,color:#cffafe,stroke-width:1.5px;
    classDef write  fill:#3b1f5a,stroke:#a78bfa,color:#ede9fe,stroke-width:1.5px;
    classDef data   fill:#3b2a1f,stroke:#fbbf24,color:#fef3c7,stroke-width:1.5px;
    class COORD plan
    class SCOUT,HIST gather
    class AN,RP write
    class MEM,TR data
```

### Cross-session memory loop

The same Historian agent both *reads* prior memory at the start of a
new session and *writes* a fresh distilled observation at the end.
That continuity is what lets the agent layer genuinely manage
multi-step work over time instead of acting as a stateless chatbot.

```mermaid
sequenceDiagram
  autonumber
  participant S1 as Session N (past)
  participant DB as agent_memory<br/>(pgvector HNSW)
  participant S2 as Session N+1 (today)
  participant HIST as Historian agent

  S1->>HIST: completes, e.g. NDCI ↑ 40 % over 60 days
  HIST->>DB: write_persistent_note("escalation: bloom suspected", embed)
  Note over DB: 768-d gemini-embedding-2 vector stored<br/>and indexed with HNSW cosine
  S2->>HIST: new session begins for the same water body
  HIST->>DB: semantic_recall_notes(query about the current state)
  DB-->>HIST: top-k prior notes by cosine similarity
  HIST->>HIST: weaves prior context into the briefing
  HIST->>DB: write_persistent_note(...) for next time
```

Full per-agent specs, tool inventories, and failure-handling rules
live in [`docs/agent_layer.md`](agent_layer.md).

## Data flow guarantees

- The deterministic risk score is computed before any LLM call. The LLM
  cannot move a session up or down a risk band.
- Imagery is streamed; AquaLens never persists raw GeoTIFFs. Only the
  derived numeric indices and provider metadata land in the database.
- Photos uploaded with evidence are stripped of EXIF (including any
  embedded GPS) before being written to disk.
- Every report contains the advisory disclaimer in two places (top
  banner and footer); the same text appears on the in-browser report
  view.

## System in detail

```mermaid
flowchart TB
    subgraph Client[Browser]
        direction TB
        UI[Next.js 16 app router<br/>Tailwind 4 · TS strict]
        TRACE[Agentic Workflow card<br/>live SWR polling]
        PDFBTN[Download PDF]
    end

    subgraph Backend[FastAPI 0.115 · SQLModel · Alembic]
        direction TB
        API[/api/v1 router/]
        PIPE[Pipeline 1<br/>deterministic core]
        ORCH[Pipeline 2 orchestrator<br/>Coordinator → Scout → Historian → Analyst → Reporter]
        REPORT[WeasyPrint + Jinja2<br/>branded PDF]
    end

    subgraph Data[Persistence]
        PG[(PostgreSQL 16 + PostGIS<br/>monitoring_sessions · water_bodies<br/>spectral_indices · risk_assessments)]
        TR[(agent_traces<br/>JSONB tool-call log)]
        MEM[(agent_memory<br/>pgvector 768 · HNSW cosine)]
        DISK[/uploads + reports on disk/]
    end

    subgraph External[External providers]
        STAC[Microsoft Planetary Computer<br/>Sentinel-2 L2A STAC]
        GEMINI[Gemini API<br/>3.5 Flash Lite · embeddings]
    end

    UI --> API
    TRACE --> API
    PDFBTN --> API
    API --> PIPE
    PIPE --> ORCH
    PIPE --> PG
    ORCH --> TR
    ORCH --> MEM
    PIPE --> STAC
    ORCH --> GEMINI
    API --> REPORT
    REPORT --> DISK

    classDef client fill:#0f172a,stroke:#38bdf8,color:#e0f2fe,stroke-width:1.3px;
    classDef backend fill:#0e3c2f,stroke:#34d399,color:#d1fae5,stroke-width:1.3px;
    classDef data fill:#1e1b4b,stroke:#a78bfa,color:#ede9fe,stroke-width:1.3px;
    classDef ext fill:#3a2a0c,stroke:#fbbf24,color:#fef3c7,stroke-width:1.3px;
    class UI,TRACE,PDFBTN client;
    class API,PIPE,ORCH,REPORT backend;
    class PG,TR,MEM,DISK data;
    class STAC,GEMINI ext;
```

## Session lifecycle

```mermaid
sequenceDiagram
    autonumber
    actor U as User
    participant FE as Next.js frontend
    participant API as FastAPI /sessions
    participant PIPE as Deterministic core
    participant ORCH as Agent orchestrator
    participant GEM as Gemini
    participant DB as Postgres

    U->>FE: Pick AOI + window + cloud ceiling
    FE->>API: POST /sessions
    API->>DB: Insert session (status=processing)
    API-->>FE: 201 session
    API->>PIPE: BackgroundTask: run_full

    PIPE->>PIPE: STAC search · COG read · index math
    PIPE->>DB: Persist indices + risk row
    PIPE->>ORCH: run_orchestrator(...) when AOI is water
    ORCH->>GEM: Coordinator plan
    ORCH->>GEM: Scout (place name, Google Search)
    opt history exists
        ORCH->>GEM: Historian (search · memory · code exec)
    end
    ORCH->>GEM: Analyst draft → critique → rewrite
    ORCH->>GEM: Reporter structured citizen summary
    ORCH->>DB: Persist agent_traces (incremental)
    PIPE->>DB: status=complete + risk.field_brief = reporter

    loop while status != complete
        FE->>API: GET /sessions/{id}
        API-->>FE: status_message + partial trace
    end
    FE->>API: GET /sessions/{id}/report
    API-->>FE: WeasyPrint PDF
```

## Data model

```mermaid
erDiagram
    WATER_BODIES ||--o{ MONITORING_SESSIONS : has
    WATER_BODIES ||--o{ WATCH_SUBSCRIPTIONS : watched_by
    WATER_BODIES ||--o{ AGENT_MEMORY : remembers
    MONITORING_SESSIONS ||--o{ SPECTRAL_INDICES : produces
    MONITORING_SESSIONS ||--o| RISK_ASSESSMENTS : has
    MONITORING_SESSIONS ||--o{ FIELD_EVIDENCE : has
    MONITORING_SESSIONS ||--o| REPORTS : has
    MONITORING_SESSIONS ||--o| AGENT_TRACES : has
    MONITORING_SESSIONS ||--o| ASSESSMENT_FOOTPRINTS : costs
    MONITORING_SESSIONS ||--o{ RESTATEMENTS : restated_by
    RISK_ASSESSMENTS ||--o| AGENT_TRACES : linked_to

    WATER_BODIES {
        UUID id PK
        string name
        json geometry
        json centroid
        float area_km2
        string source
        bool drinking_water_source
    }
    MONITORING_SESSIONS {
        UUID id PK
        UUID water_body_id FK
        date start_date
        date end_date
        string status
        string scene_id
        datetime scene_capture_date
        float water_fraction
        string aoi_type
    }
    RISK_ASSESSMENTS {
        UUID id PK
        UUID session_id FK
        float score
        string level
        string urgency
        string recommendation
        json contributors
        string science_version
        UUID explanation_from FK
    }
    RESTATEMENTS {
        UUID id PK
        UUID session_id FK
        string from_version
        string to_version
        float old_score
        float new_score
        string old_level
        string new_level
        string reason
        string release_url
    }
    ASSESSMENT_FOOTPRINTS {
        UUID session_id FK
        float co2e_g
        float energy_wh
        float water_ml
        string region
        string method_version
        json receipt
    }
    WATCH_SUBSCRIPTIONS {
        UUID id PK
        UUID water_body_id FK
        string endpoint
        string last_level
    }
    LLM_RESPONSE_CACHE {
        string key UK
        string agent
        string model
        json response
        int hits
        datetime expires_at
    }
```

Spectral indices, field evidence, reports, agent traces and agent memory are described in
[Backend modules](#backend-modules) and [Agent layer](#agent-layer). Migrations live in
`backend/alembic/versions/` and run with `alembic upgrade head`.
