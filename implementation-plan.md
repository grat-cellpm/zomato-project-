# Phase-Wise Implementation Plan

This plan breaks the AI-powered restaurant recommendation system into ordered phases. Each phase maps to [`context.md`](context.md) workflow steps and [`architecture.md`](architecture.md) components, with deliverables, tasks, acceptance criteria, and dependencies.

---

## Plan Overview

```mermaid
gantt
    title Implementation Phases (indicative)
    dateFormat YYYY-MM-DD
    section Foundation
    Phase 0 Project Setup           :p0, 2026-05-26, 2d
    Phase 1 Data Ingestion          :p1, after p0, 4d
    section Core
    Phase 2 Filter and Repository   :p2, after p1, 3d
    Phase 3 LLM Pipeline            :p3, after p2, 5d
    section Delivery
    Phase 4 Presentation UI         :p4, after p3, 3d
    Phase 5 API and Orchestration   :p5, after p3, 3d
    Phase 6 Hardening and Release   :p6, after p4 p5, 3d
```

| Phase | Name | Primary context step | Architecture focus |
|-------|------|----------------------|-------------------|
| **0** | Project foundation | — | Repo layout, models, config |
| **1** | Data ingestion | Data Ingestion | HF load, normalize, cache |
| **2** | Filter & repository | Integration (partial) | Deterministic candidate selection |
| **3** | LLM recommendation pipeline | Integration + Recommendation Engine | Prompt, LLM, parser, orchestrator |
| **4** | Presentation layer | User Input + Output Display | Streamlit/CLI + **Groq**-backed recommendations |
| **5** | API & application layer | End-to-end flow | FastAPI, validation, errors |
| **6** | Hardening & release | Success criteria | Tests, docs, demo readiness |

**Suggested stack (from architecture):** Python 3.11+, `datasets`, `pandas`, `pydantic`, `pytest`, FastAPI, Streamlit, **`groq` SDK** (default LLM — not OpenAI).

**Estimated total (solo developer):** ~3–4 weeks at moderate pace. Phases 4 and 5 can overlap after Phase 3 is complete.

---

## Phase 0: Project Foundation

**Goal:** Runnable project skeleton with shared models and configuration—no business logic yet.

### Deliverables

- [ ] Repository structure per [`architecture.md` §5](architecture.md#5-logical-module-structure-repository-layout)
- [ ] `requirements.txt` or `pyproject.toml` with pinned core dependencies
- [ ] `.env.example` documenting `GROQ_API_KEY`, `LLM_PROVIDER=groq`, `LLM_MODEL`, and data paths (no secrets committed)
- [ ] `.gitignore` (`data/processed/`, `.env`, `__pycache__`, virtualenv)
- [ ] `config/settings.py` using `pydantic-settings`
- [ ] `models/restaurant.py` — `RestaurantRecord`
- [ ] `models/preferences.py` — `UserPreferences` with enums for `budget`
- [ ] `README.md` stub with setup commands

### Tasks

| # | Task | Notes |
|---|------|--------|
| 0.1 | Initialize Python package layout (`data/`, `services/`, `models/`, `config/`, `tests/`) | Match architecture module tree |
| 0.2 | Define `RestaurantRecord` and `UserPreferences` Pydantic models | Align with canonical JSON in architecture §3.1 |
| 0.3 | Implement `settings`: dataset path, budget thresholds, `LLM_TOP_K`, `LLM_MAX_CANDIDATES` | Environment-driven per architecture §8 |
| 0.4 | Add structured logging helper | Prepare for filter counts, LLM latency |
| 0.5 | Verify `pytest` runs with empty test suite | CI-ready from day one |

### Acceptance criteria

- `python -m pytest` exits successfully (0 tests or placeholder pass).
- Settings load from `.env` without hardcoded API keys.
- Models validate sample preference and restaurant payloads.

### Dependencies

- None (start here).

---

## Phase 1: Data Ingestion

**Goal:** Load the Hugging Face dataset, normalize to internal schema, persist a local snapshot, and expose a repository for reads.

**Maps to:** [`context.md` — Data Ingestion](context.md#1-data-ingestion)

### Deliverables

- [ ] `data/ingestion.py` — dataset loader + normalizer + budget classifier
- [ ] CLI: `python -m data.ingestion` (or `scripts/ingest.py`)
- [ ] Processed artifact: `data/processed/restaurants.parquet` (gitignored)
- [ ] `data/repository.py` — load all records into memory (MVP)
- [ ] Unit tests: `tests/test_ingestion.py`

### Tasks

| # | Task | Notes |
|---|------|--------|
| 1.1 | Install `datasets`; load `ManikaSaini/zomato-restaurant-recommendation` | [HF dataset URL](https://huggingface.co/datasets/ManikaSaini/zomato-restaurant-recommendation) |
| 1.2 | Inspect raw columns; document mapping in code comments | Schema mapper |
| 1.3 | Implement normalizer: name, city/location, cuisines (split), rating, cost | Handle nulls and type coercion |
| 1.4 | Assign stable `id` per row (index or hash of name+address) | Required for LLM whitelist |
| 1.5 | Implement budget tier: low / medium / high via percentiles or fixed thresholds | Configurable in `settings` |
| 1.6 | Derive `highlights` from text columns if present; else empty list | Optional filter dimension |
| 1.7 | Write Parquet/JSON snapshot; skip re-download if cache exists | Architecture §7.2 MVP storage |
| 1.8 | `RestaurantRepository.load()` + `get_by_id()` + `get_all()` | In-memory list for MVP |

### Acceptance criteria

- Ingestion completes offline after first run (cache hit on second run).
- ≥ 95% of rows have non-empty `name`, `city`, and parseable `rating`.
- Sample records match `RestaurantRecord` schema.
- Repository returns record count > 0 on startup.

### Dependencies

- Phase 0 complete.

### Risks & mitigations

| Risk | Mitigation |
|------|------------|
| Column names differ from docs | Log raw schema on first load; adjust mapper |
| HF download fails | Clear error; document manual cache path |

---

## Phase 2: Filter Service & Pre-LLM Selection

**Goal:** Deterministic filtering from user preferences to a bounded candidate list—no LLM yet.

**Maps to:** [`context.md` — Integration Layer (filtering)](context.md#3-integration-layer) (partial)

### Deliverables

- [ ] `services/filter.py` — `filter_restaurants(preferences) -> list[RestaurantRecord]`
- [ ] Preference validation (location required, budget enum, etc.)
- [ ] Pre-LLM cap and sort (rating desc, max `LLM_MAX_CANDIDATES`)
- [ ] `tests/test_filter.py`

### Tasks

| # | Task | Notes |
|---|------|--------|
| 2.1 | Location filter: case-insensitive `city` / `location` match | Optional fuzzy later |
| 2.2 | Budget filter: `budget_tier == preferences.budget` | |
| 2.3 | Cuisine filter: intersection with user cuisine list | |
| 2.4 | Min rating: `rating >= min_rating` | |
| 2.5 | Additional preferences: keyword match on `highlights` / description | Graceful if highlights empty |
| 2.6 | Return empty list with reason metadata when no matches | **No LLM on empty** (architecture principle) |
| 2.7 | Sort and slice to `LLM_MAX_CANDIDATES` | Controls prompt size |

### Acceptance criteria

- Given fixture preferences, filter returns only matching cities and budgets.
- Zero-match case returns `[]` without side effects.
- Filter tests cover each dimension independently and combined.
- Candidate list length ≤ `LLM_MAX_CANDIDATES`.

### Dependencies

- Phase 1 complete (repository populated).

---

## Phase 3: LLM Recommendation Pipeline

**Goal:** End-to-end core logic: prompt → LLM → parse → merge—callable without UI.

**Maps to:** [`context.md` — Integration Layer + Recommendation Engine](context.md#3-integration-layer)

### Deliverables

- [ ] `services/prompt.py` — system + user messages, JSON schema in instructions
- [ ] `services/llm.py` — pluggable provider adapter (**Groq** default, `mock` for tests)
- [ ] `services/parser.py` — JSON parse + ID whitelist validation
- [ ] `services/recommender.py` — orchestrator
- [ ] `RecommendationResponse` DTO (summary, recommendations[], meta)
- [ ] `tests/test_prompt.py`, `tests/test_parser.py`, `tests/test_recommender.py` (mock LLM)

### Tasks

| # | Task | Notes |
|---|------|--------|
| 3.1 | Design prompt template: constraints, preferences JSON, candidate block | Architecture §3.3 |
| 3.2 | Request LLM output schema: `summary`, `recommendations[{restaurant_id, rank, explanation}]` | Structured I/O |
| 3.3 | Implement LLM adapter with **Groq** as default provider (`GroqClient`) | Low temperature 0.2–0.5; `mock` for tests |
| 3.4 | Retry once on rate limit / timeout | Architecture §9.3 |
| 3.5 | Parser: strip invalid `restaurant_id`; sort by `rank` | Hallucination control |
| 3.6 | Merge parser output with repository → final cards (name, cuisine, rating, cost, explanation) | |
| 3.7 | `Recommender.recommend(preferences)` wires filter → prompt → LLM → merge | |
| 3.8 | Degraded mode (optional): template explanations if LLM fails | Architecture §9.3 |
| 3.9 | Mock LLM fixture for integration test | No API key in CI |

### Acceptance criteria

- Mocked pipeline returns exactly `top_k` items when enough candidates exist.
- Invalid LLM restaurant IDs are dropped, not shown to user.
- Every output restaurant exists in filtered candidate set.
- Explanations are non-empty strings for successful LLM calls.
- Optional summary field populated when model complies.

### Dependencies

- Phase 2 complete.
- Valid **`GROQ_API_KEY`** (and `LLM_PROVIDER=groq`) for manual smoke test (not required for unit tests).

### Manual smoke test checklist

- [ ] Preferences for a known city return ranked results
- [ ] Explanations mention user-stated cuisine or budget
- [ ] Empty filter returns error object, not LLM call

---

## Phase 4: Presentation Layer (User Input & Output)

**Goal:** User can enter preferences and see recommendation cards without writing code. Live AI ranking and explanations are powered by **Groq** (not OpenAI).

**Maps to:** [`context.md` — User Input + Output Display](context.md#2-user-input)

### LLM: Groq (required for Phase 4 demo)

| Item | Value |
|------|--------|
| **Provider** | Groq (`LLM_PROVIDER=groq`) |
| **SDK** | `groq` Python package |
| **API key** | `GROQ_API_KEY` in `.env` ([Groq Console](https://console.groq.com/)) |
| **Suggested model** | `llama-3.3-70b-versatile` (or `llama-3.1-8b-instant` for faster UI) |
| **Tests / CI** | `LLM_PROVIDER=mock` — no Groq calls in automated tests |

The UI does not call OpenAI. It calls `Recommender.recommend()`, which uses the Groq adapter from Phase 3. Ensure `services/llm.py` implements `GroqClient` and `.env.example` defaults to `groq`.

### Deliverables

- [ ] `ui/app.py` — Streamlit app (recommended for MVP)
- [ ] Form fields: location, budget, cuisines (multi), min rating, additional prefs
- [ ] Result view: cards with name, cuisine, rating, cost, explanation + summary
- [ ] Empty-state and error messages in UI (including missing `GROQ_API_KEY`)
- [ ] `.env.example` updated: `LLM_PROVIDER=groq`, `GROQ_API_KEY`, `LLM_MODEL=llama-3.3-70b-versatile`
- [ ] Optional: `cli.py` for terminal demo

### Tasks

| # | Task | Notes |
|---|------|--------|
| 4.1 | Build preference form with validation mirroring `UserPreferences` | |
| 4.2 | On submit, call `Recommender.recommend()` | Uses **Groq** when `LLM_PROVIDER=groq` |
| 4.3 | Render loading state during Groq API call | Show spinner; typical latency &lt; few seconds |
| 4.4 | Display `summary` banner and ranked cards | Context output requirements |
| 4.5 | Show friendly message when filter returns no matches | |
| 4.6 | Basic styling: readable typography, spacing | UX per context |
| 4.7 | Surface Groq/config errors in UI | Missing key, 502, degraded banner per `edge-cases.md` |
| 4.8 | README: Groq setup steps for Streamlit demo | Console link, model choice, `streamlit run ui/app.py` |

### Acceptance criteria

- Non-technical user can complete flow in Streamlit without CLI.
- All five required display fields visible per recommendation.
- Invalid form input blocked with inline hints.
- With valid `GROQ_API_KEY`, recommendations and explanations come from **Groq**.
- Demo path documented in README (`streamlit run ui/app.py`).

### Dependencies

- Phase 3 complete (including **Groq** adapter in `services/llm.py`).
- Groq API key for manual UI testing.

**Note:** Phase 4 can start in parallel with Phase 5 once `Recommender` is stable.

---

## Phase 5: API & Application Layer

**Goal:** HTTP API exposing the pipeline for multiple clients and consistent validation/errors.

**Maps to:** [`architecture.md` §4, §6](architecture.md#4-end-to-end-request-flow)

### Deliverables

- [ ] `api/routes.py` — FastAPI app
- [ ] `POST /api/v1/recommendations`
- [ ] `GET /health` and `GET /ready` (dataset loaded)
- [ ] HTTP status codes: 400, 404, 502, 503 per architecture
- [ ] Wire Streamlit to API (optional refactor) or keep direct call for MVP

### Tasks

| # | Task | Notes |
|---|------|--------|
| 5.1 | FastAPI app factory; CORS if web frontend added later | |
| 5.2 | Request/response models match architecture §6 JSON | |
| 5.3 | Validator delegates to same `UserPreferences` model | Single source of truth |
| 5.4 | Orchestrator endpoint calls `Recommender.recommend()` | |
| 5.5 | Map empty filter → 404 with message body | |
| 5.6 | Map LLM failure → 502; unloaded dataset → 503 | |
| 5.7 | Log request id, filter count, latency | Architecture §9.2 |
| 5.8 | API test with `TestClient` + mock LLM | |

### Acceptance criteria

- `curl` POST returns 200 with valid JSON for known-good preferences.
- 404 when no restaurants match; 400 on bad budget enum.
- `/ready` returns 503 until repository loaded post-ingestion.
- OpenAPI docs auto-generated at `/docs`.

### Dependencies

- Phase 3 complete (Phase 4 optional for API-only demos).

---

## Phase 6: Hardening, Testing & Release

**Goal:** Meet [`context.md` success criteria](context.md#success-criteria-derived) and [`architecture.md` §15](architecture.md#15-success-criteria-architecture-verification).

### Deliverables

- [x] Full `README.md`: setup, ingest, env vars, run UI/API, test commands
- [x] Test coverage for ingestion, filter, parser, recommender (mocked)
- [x] Optional gated E2E test with real LLM (`pytest -m e2e`)
- [x] `docs/demo-script.md` or README section for evaluators
- [x] Final review against problem statement checklist

### Tasks

| # | Task | Notes |
|---|------|--------|
| 6.1 | Run full test suite; fix regressions | |
| 6.2 | Sanitize free-text preferences before prompt (injection) | Architecture §9.4 |
| 6.3 | Verify no restaurant in UI/API outside dataset ids | Grounding audit |
| 6.4 | Performance check: ingestion once; typical request < 30s with LLM | |
| 6.5 | Document known limitations and future extensions | Link architecture §13 |
| 6.6 | Tag release / demo checkpoint in git (if using version control) | |

### Final acceptance checklist (project complete)

| # | Criterion | Source |
|---|-----------|--------|
| 1 | User specifies location, budget, cuisine, rating, extras | context.md |
| 2 | Recommendations from Hugging Face dataset only | context.md + architecture |
| 3 | LLM ranks and explains; optional summary | context.md |
| 4 | Output shows name, cuisine, rating, cost, explanation | context.md |
| 5 | Empty filters do not invoke fabricated listings | architecture §15 |
| 6 | Groq LLM provider swappable via adapter (`mock` for tests) | architecture §3.4 |
| 7 | README enables new developer to run end-to-end | implementation plan |

### Dependencies

- Phases 4 and 5 complete (minimum: Phase 4 **or** 5 for user-facing demo).

---

## Cross-Phase: Testing Matrix

| Phase | Test focus | Command / marker |
|-------|------------|------------------|
| 0 | Model validation | `pytest tests/test_models.py` |
| 1 | Normalizer, budget tiers | `pytest tests/test_ingestion.py` |
| 2 | Filter dimensions, empty result | `pytest tests/test_filter.py` |
| 3 | Prompt snapshot, parser, mock pipeline | `pytest tests/test_recommender.py` |
| 5 | API contracts | `pytest tests/test_api.py` |
| 6 | Optional real Groq E2E | `pytest -m e2e` (manual `GROQ_API_KEY`) |

---

## Dependency Graph

```mermaid
flowchart TD
    P0[Phase 0: Foundation]
    P1[Phase 1: Ingestion]
    P2[Phase 2: Filter]
    P3[Phase 3: LLM Pipeline]
    P4[Phase 4: UI]
    P5[Phase 5: API]
    P6[Phase 6: Release]

    P0 --> P1 --> P2 --> P3
    P3 --> P4
    P3 --> P5
    P4 --> P6
    P5 --> P6
```

---

## Optional Phase 7: Future Extensions (Post-MVP)

Not required for initial delivery; listed for continuity with [`architecture.md` §13](architecture.md#13-future-extensions-out-of-scope-for-mvp).

| Item | Effort hint |
|------|-------------|
| SQLite/PostgreSQL + indexes | 3–5 days |
| Docker + health deployment | 2 days |
| User auth + saved preferences | 5+ days |
| Redis recommendation cache | 2 days |
| React frontend replacing Streamlit | 5+ days |
| Feedback loop on recommendations | 3+ days |

---

## Quick Start for Implementers

**Week 1:** Phase 0 → Phase 1 → Phase 2 (data + filter working in tests).

**Week 2:** Phase 3 (LLM pipeline + mock tests); manual smoke with **Groq** API key.

**Week 3:** Phase 4 + Phase 5 in parallel (Streamlit UI on Groq + API).

**Week 4:** Phase 6 polish, demo, documentation.

**First runnable milestone (internal demo):** End of Phase 3 via CLI calling `Recommender.recommend()`.

**User-facing milestone:** End of Phase 4 (Streamlit) or Phase 5 (API + any client).

---

## Document References

| Document | Role in this plan |
|----------|-------------------|
| [`context.md`](context.md) | Product workflow, preferences, success criteria |
| [`architecture.md`](architecture.md) | Components, APIs, data model, principles |
| [`docs/problemstatement.txt`](docs/problemstatement.txt) | Original requirements |
