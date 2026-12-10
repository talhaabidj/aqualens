# Agent layer

AquaLens v1.0.0 ships a multi-agent layer over its deterministic
numeric pipeline. The numbers (six spectral indices, the weighted
risk score, the urgency band) are unchanged and remain authoritative.
The agents only **choose the inputs** the deterministic core consumes
and **write the prose** that wraps the numbers — they cannot move the
risk band.

This document is the deep-dive companion to `docs/architecture.md`.
For an at-a-glance view see the README's "Agent layer" section.

---

## Why agents at all

Two reasons:

1. **Gemini-native depth where it helps.** Function calling, multi-turn
   tool loops, Google Search grounding, URL Context, thinking mode,
   structured output and embeddings are each used by the agent whose
   job needs them. Anything that can be computed exactly (history,
   trends, significance tests, the score itself) is computed in code
   first and handed to the agents, so model calls go to reasoning and
   writing only.
2. **Multi-session memory.** The Historian's `agent_memory` table
   persists distilled observations per water body. The next time we
   monitor the same lake, the Historian reads what we learned last
   time — the literal "manages multi-step tasks over time" criterion
   from the Agentic Workflows track.

Everything is feature-flagged behind `AQUALENS_AGENTIC_MODE`. The
deterministic single-call narrative path (`services/reasoning.py`)
remains as the fallback for `AQUALENS_FAKE_GEMINI=1` and CI.

---

## Topology

```
                ┌──────────────────────────────────────────┐
                │ Coordinator  (Gemini, thinkingConfig)    │
                │ plans which sub-agents run + budgets     │
                └─────────────────┬────────────────────────┘
                                  │
        ┌──────────────┬──────────┴──────────┬──────────────────┐
        ▼              ▼                     ▼                  ▼
  ┌──────────┐   ┌────────────┐        ┌──────────┐      ┌─────────────┐
  │ Scout    │   │ Historian  │        │ Analyst  │      │ Reporter    │
  │          │   │            │        │          │      │             │
  │ scene +  │   │ trends in  │        │ draft +  │      │ structured  │
  │ place    │   │ code +     │        │ critique │      │ schema      │
  │ name via │   │ Search +   │        │ + rewrite│      │ + citations │
  │ Search   │   │ URL Ctx +  │        │          │      │             │
  │          │   │ memory     │        │          │      │             │
  └──────────┘   └────────────┘        └──────────┘      └─────────────┘
```

---

## Agent specs

### Coordinator
- **Gemini features:** thinking mode (`thinking_budget=2048`),
  structured output (`response_schema=CoordinatorPlan`).
- **Input:** the water body plus two booleans, `has_prior_sessions` and
  `has_field_evidence` — exactly what its playbook depends on.
- **Job:** picks the sub-agent execution plan and per-step budgets.
  The orchestrator then enforces the product invariant: Scout, Analyst,
  and Reporter always run for water AOIs; Historian runs when prior
  in-product history exists for that water body.
- **Response cache:** an identical request (same model, prompt, input
  and schema) is answered from `llm_response_cache` for 7 days
  (`AQUALENS_LLM_CACHE_TTL_HOURS`), with no model call; the trace marks
  the reuse.
- **File:** `backend/app/services/agent/orchestrator.py`.

### Scout
- **Job:** records the scene the deterministic pipeline already chose
  (freshest Sentinel-2 L2A scene over the area within the cloud limit),
  so scene selection stays reproducible.
- **Gemini features:** Google Search grounding, used only when the spot
  on the map has no usable name: the Scout asks Gemini to identify the
  water body from its centroid and context.
- **Not used in production:** `scout.py` also contains a scene-discovery
  tool loop (`list_recent_scenes`, `inspect_scene`, `look_at_thumbnail`
  with Gemini vision). The orchestrator does not call it: re-discovering
  a scene the pipeline already scored would add calls without changing
  the result.
- **File:** `backend/app/services/agent/scout.py`.

### Historian
- **Deterministic first:** prior assessments, per-metric linear trends,
  a tie-corrected Mann-Kendall significance test and recalled notes are
  computed in code (`history_tools.historian_context`) and passed in as
  one compact context. The model reasons over them; it does not fetch or
  compute them.
- **Gemini features:** function calling, Google Search grounding,
  URL Context, structured output.
- **Python tools:** `semantic_recall_notes` (embeddings),
  `write_persistent_note` (memory write).
- **Gemini-native tools:** `google_search`, `url_context` (on models
  that can combine them with function calling; otherwise it runs
  without them).
- **Fallback:** if no schema-valid briefing comes back, a stock briefing
  is used and the run is recorded as an error, so explanation reuse
  never picks that assessment.
- **File:** `backend/app/services/agent/historian.py`.

### Analyst
- **Gemini features:** function calling, structured output, self-
  critique loop. Three Gemini calls maximum (draft → critique →
  optional rewrite).
- **Output:** a `ReasoningBundle` (same shape the deterministic
  narrator produces) plus `evidence_focus` consumed by Reporter.
- **File:** `backend/app/services/agent/analyst.py`.

### Reporter
- **Gemini features:** structured output (`response_schema=CitizenSummary`).
- **Output:** citizen-facing summary card fields (`tone`, `headline`,
  `bottom_line`, safety guidance, limitations, citations).
- **Deterministic fallback:** when Gemini errors the agent falls back
  to `app.services.citizen_summary.build_citizen_summary`, so the UI
  and PDF always have a stable public summary.
- **File:** `backend/app/services/agent/reporter.py`.

---

## Trace + memory

Two tables, both added in Alembic migration `0003_agent_layer`.

| Table | Purpose | Lifespan |
|---|---|---|
| `agent_traces` | One row per session. Stores the Coordinator's plan plus every sub-agent's tool calls, token usage, and latency as JSONB. | Per session. Powers the Agent Trace UI card and the PDF appendix. |
| `agent_memory` | Per-water-body distilled notes written by the Historian. Each row carries a 768-dim `gemini-embedding-2` vector so `semantic_recall_notes` can rank by similarity, not just recency. | Persistent across sessions. Soft-archived past 50 active notes per water body. |

Postgres deployments get a `pgvector(768)` mirror column plus an HNSW
index for fast cosine similarity. SQLite (used in tests) stores the
embedding as JSON and computes similarity in user-space — same code
path, just slower at scale.

---

## Cost controls

Gemini is 95–98 % of an assessment's footprint, so the layer is built to
call it as little as possible:

- **Explanation reuse:** when an assessment's scene, score, indices and
  evidence match an earlier one under the same science version, its
  explanation is reused and no model is called
  (`app.services.explanation_cache`).
- **Coordinator response cache:** identical plan requests are answered
  from `llm_response_cache` (`app.services.agent.response_cache`).
- **No agents on land:** a mostly-land area skips the agent chain.
- **Compact prompts with a budget:** prompts are compact JSON, and
  `tests/test_prompt_budget.py` fails if an agent's fixed prompt grows
  past `app/green/prompt_budget.json`.

Measured effects and method: [`docs/green.md`](green.md).

---

## Failure handling

The pipeline must always produce a `RiskAssessment` row. The agent
layer is wrapped so any failure falls back gracefully:

| Failure | Fallback |
|---|---|
| Coordinator Gemini error | Default plan (Scout + Analyst + Reporter, with Historian included when prior history exists). |
| Historian failure | Skipped — Analyst runs without context. |
| Analyst failure | Deterministic narrative from `app.services.reasoning._fake_bundle`. |
| Reporter failure | Deterministic summary from `app.services.citizen_summary`. |
| Whole agent layer failure | Pipeline catches it and uses the single-call `reasoning.generate_reasoning()` path. |

All failures land in the trace as `agent.error` so the UI can show
them — degraded behaviour is visible, not silent.

---

## Tests

Each agent and the orchestrator are tested with a fake-Gemini
fixture that replaces `google.genai.types` at the `sys.modules`
seam, so the suite runs offline. Coverage:

- `tests/test_agent_runtime.py` — TraceRecorder + tool-loop runner.
- `tests/test_agent_tools.py` — STAC, history, memory, embeddings.
- `tests/test_agent_scout.py` — happy path + structured-output fallback.
- `tests/test_agent_historian.py` — DB tools + grounding citations
  surface into the trace.
- `tests/test_agent_analyst.py` — three paths (clean, rewrite,
  critique failure).
- `tests/test_citizen_summary.py` — reporter payload validation +
  deterministic tone guardrails.
- `tests/test_agent_orchestrator.py` — end-to-end agent run.

Backend test suite passes in CI (`pytest`), and style gates remain
enforced by `ruff` + `black`.

---

## Feature flag matrix

| `AQUALENS_AGENTIC_MODE` | `AQUALENS_FAKE_GEMINI` | API key set | Behaviour |
|---|---|---|---|
| true | false | yes | Full multi-agent flow; trace + reporter summary persisted. |
| true | true | * | Deterministic narrator; no agent calls. |
| false | false | yes | Deterministic narrator; no agent calls. |
| any | * | no | Deterministic narrator; no agent calls. |

CI runs both deterministic and agent-aware paths depending on job type
(unit/API/e2e) and uses test-safe Gemini settings for deterministic
reproducibility.
