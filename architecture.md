# System Architecture: AI-Powered Restaurant Recommendation System

This document defines the technical architecture for the Zomato-inspired recommendation service described in [`context.md`](context.md). It translates product requirements into concrete layers, components, data flows, and implementation guidance.

---

## 1. Architectural Goals

| Goal | How the architecture supports it |
|------|----------------------------------|
| **Grounded recommendations** | Restaurants always originate from the Hugging Face dataset; the LLM only ranks and explains pre-filtered candidates. |
| **Personalization** | User preferences drive deterministic filtering before LLM reasoning. |
| **Explainability** | Each result includes structured facts plus an LLM-generated rationale. |
| **Maintainability** | Clear separation: ingestion → storage → filter → prompt → LLM → presentation. |
| **Extensibility** | Swappable LLM provider, UI (CLI/web/API), and optional auth later without redesigning the core pipeline. |

### Design principles

1. **Dataset-first, LLM-second** — Never ask the LLM to invent restaurant listings.
2. **Fail closed on bad data** — Invalid or empty filter results surface clear user messages, not generic LLM filler.
3. **Bounded context** — Send only top-N filtered candidates to the LLM to control cost, latency, and hallucination risk.
4. **Structured in, structured out** — Prompts request JSON (or schema-validated) responses for reliable UI rendering.

---

## 2. High-Level Architecture

```mermaid
flowchart TB
    subgraph Client["Presentation Layer"]
        UI[Web UI / CLI / API Client]
    end

    subgraph App["Application Layer"]
        API[Recommendation API / Orchestrator]
        Val[Preference Validator]
        Orch[Pipeline Orchestrator]
    end

    subgraph Core["Core Services"]
        Filter[Restaurant Filter Service]
        Prompt[Prompt Builder]
        LLM[LLM Recommendation Service]
        Parser[Response Parser & Validator]
    end

    subgraph Data["Data Layer"]
        Cache[(In-Memory / File Cache)]
        Repo[Restaurant Repository]
        Raw[(Raw Dataset Snapshot)]
    end

    subgraph External["External"]
        HF[Hugging Face Dataset]
        LLM_API[Groq API]
    end

    UI --> API
    API --> Val --> Orch
    Orch --> Filter
    Filter --> Repo
    Repo --> Cache
    Cache --> Raw
    Raw -.->|initial load| HF
    Orch --> Prompt --> LLM --> LLM_API
    LLM --> Parser --> Orch
    Orch --> API --> UI
```

### Layer summary

| Layer | Responsibility |
|-------|----------------|
| **Presentation** | Collect preferences; render ranked results with explanations. |
| **Application** | Validate input, run the recommendation pipeline, handle errors. |
| **Core** | Filter dataset, build prompts, call LLM, parse ranked output. |
| **Data** | Load, normalize, cache, and query restaurant records. |
| **External** | Hugging Face (source data), **Groq API** (LLM ranking/explanation). |

---

## 3. Component Architecture

### 3.1 Data Ingestion Pipeline

**Purpose:** Load the Zomato dataset once (or on schedule), normalize fields, and make records queryable.

```mermaid
sequenceDiagram
    participant Job as Ingestion Job
    participant HF as Hugging Face
    participant Norm as Normalizer
    participant Store as Restaurant Store

    Job->>HF: load_dataset(...)
    HF-->>Job: raw rows
    Job->>Norm: map columns, clean types
    Norm->>Norm: derive budget tier, parse cuisines
    Norm->>Store: write processed records
```

| Component | Description |
|-----------|-------------|
| **Dataset Loader** | Uses `datasets` library to pull `ManikaSaini/zomato-restaurant-recommendation`. |
| **Schema Mapper** | Maps raw column names to internal canonical fields. |
| **Normalizer** | Cleans text, parses ratings/costs, splits multi-value cuisines, standardizes city names. |
| **Budget Classifier** | Maps numeric cost to `low` / `medium` / `high` using configurable percentiles or fixed thresholds. |
| **Ingestion Job** | CLI script or startup hook; runs on first deploy and optionally on refresh. |

**Canonical restaurant record (internal model):**

```json
{
  "id": "string",
  "name": "string",
  "location": "string",
  "city": "string",
  "cuisines": ["string"],
  "rating": 4.2,
  "cost_for_two": 800,
  "budget_tier": "medium",
  "address": "string",
  "highlights": ["family-friendly", "quick service"]
}
```

Fields like `highlights` may be derived from dataset text columns or left empty until enriched; the filter layer treats missing optional fields gracefully.

### 3.2 Restaurant Repository & Filter Service

**Purpose:** Deterministic narrowing of the dataset before any LLM call.

| Filter | Logic |
|--------|--------|
| **Location** | Case-insensitive match on `city` or `location` (fuzzy match optional). |
| **Budget** | Match `budget_tier` enum. |
| **Cuisine** | Any cuisine in user list intersects restaurant `cuisines`. |
| **Minimum rating** | `rating >= min_rating`. |
| **Additional preferences** | Keyword/tag match on `highlights` or description if available. |

**Output:** Ordered or unordered list of candidates (typically 20–50 rows) passed to the prompt builder. If count is zero, the pipeline stops and returns a user-facing message—no LLM call.

**Ranking pre-LLM (optional):** Sort by rating descending or by composite score (rating + budget fit) to prioritize what enters the LLM context window.

### 3.3 Integration Layer (Prompt Builder)

**Purpose:** Turn user preferences + filtered restaurants into a grounded, instruction-following prompt.

**Prompt structure:**

1. **System message** — Role, constraints (“only use provided restaurants”), output JSON schema.
2. **User context** — Serialized preferences.
3. **Candidate block** — Compact table or JSON array of restaurants (id, name, cuisine, rating, cost).
4. **Task** — Rank top K, explain each, optional one-paragraph summary.

**Example output schema (LLM contract):**

```json
{
  "summary": "string",
  "recommendations": [
    {
      "restaurant_id": "string",
      "rank": 1,
      "explanation": "string"
    }
  ]
}
```

The **Response Parser** merges LLM output with repository records to produce final display objects (name, cuisine, rating, cost, explanation).

### 3.4 LLM Recommendation Service

**Purpose:** Rank and explain; not discover new venues.

**Default provider: [Groq](https://console.groq.com/)** — fast inference for ranking and natural-language explanations. The Phase 4 Streamlit UI and production MVP call Groq via a pluggable adapter in `services/llm.py`; OpenAI and other providers remain optional alternates behind the same interface.

| Concern | Approach |
|---------|----------|
| **Provider** | **Groq** (default); pluggable adapter also supports `mock` (tests), and optionally OpenAI / Ollama. |
| **SDK** | Official `groq` Python package (`Groq` client, chat completions). |
| **Models** | e.g. `llama-3.3-70b-versatile` (quality), `llama-3.1-8b-instant` (speed) — set via `LLM_MODEL`. |
| **Temperature** | Low (0.2–0.5) for consistent ranking. |
| **Max tokens** | Sized for K recommendations × explanation length. |
| **Retries** | Retry once on rate limit / timeout; degraded mode on persistent failure. |
| **Validation** | Reject LLM ids not in candidate set; fill explanations only for valid ids. |

**Hallucination controls:**

- Whitelist restaurant IDs from the filter step.
- Post-validate every `restaurant_id` in the response.
- If the model returns invalid ids, drop them or re-prompt with a stricter system message.

### 3.5 Presentation Layer

**Purpose:** User-friendly display per [`context.md`](context.md).

**LLM in Phase 4:** The Streamlit (or CLI) presentation layer invokes `Recommender.recommend()`, which uses **Groq** for live ranking and explanations. Users need a valid `GROQ_API_KEY` (or `LLM_API_KEY` mapped in settings) in `.env`; CI and local tests use `LLM_PROVIDER=mock` without calling Groq.

**Per recommendation card:**

| Field | Source |
|-------|--------|
| Restaurant name | Repository |
| Cuisine | Repository |
| Rating | Repository |
| Estimated cost | Repository (`cost_for_two` or formatted range) |
| AI explanation | LLM |

**Recommended default:** Single-page web app (React/Vite or Streamlit) for fast demos; **CLI** for scripting and tests; optional **REST API** if multiple clients are needed.

---

## 4. End-to-End Request Flow

```mermaid
sequenceDiagram
    actor User
    participant UI as Presentation
    participant API as Orchestrator
    participant F as Filter Service
    participant P as Prompt Builder
    participant L as LLM Service
    participant R as Repository

    User->>UI: submit preferences
    UI->>API: POST /recommendations
    API->>API: validate preferences
    API->>F: filter(preferences)
    F->>R: query candidates
    R-->>F: restaurants[]
    alt no matches
        F-->>API: empty
        API-->>UI: 404 / friendly message
    else has matches
        F-->>API: candidates[]
        API->>P: build_prompt(prefs, candidates)
        P-->>API: messages[]
        API->>L: complete(messages)
        L-->>API: structured JSON
        API->>API: merge + validate ids
        API-->>UI: RecommendationResponse
        UI-->>User: top picks + explanations
    end
```

---

## 5. Logical Module Structure (Repository Layout)

Suggested package layout for a Python implementation (adaptable to other stacks):

```
zomato-project/
├── data/
│   ├── ingestion.py          # HF load + normalize
│   ├── repository.py         # query interface
│   └── processed/            # cached JSON/Parquet (gitignored)
├── services/
│   ├── filter.py             # preference → candidates
│   ├── prompt.py             # prompt templates
│   ├── llm.py                # Groq adapter (+ mock / optional providers)
│   └── recommender.py        # orchestrates filter → LLM → merge
├── api/
│   └── routes.py             # optional FastAPI endpoints
├── ui/
│   └── app.py                # Streamlit or static frontend
├── models/
│   ├── preferences.py        # UserPreferences pydantic model
│   └── restaurant.py         # RestaurantRecord
├── config/
│   └── settings.py           # env, thresholds, top_k
└── tests/
    ├── test_filter.py
    └── test_recommender.py
```

---

## 6. API Design (Optional REST Layer)

### `POST /api/v1/recommendations`

**Request body:**

```json
{
  "location": "Bangalore",
  "budget": "medium",
  "cuisines": ["Italian", "Chinese"],
  "min_rating": 4.0,
  "additional_preferences": ["family-friendly"],
  "top_k": 5
}
```

**Response (200):**

```json
{
  "summary": "These spots balance your budget and cuisine choices in Bangalore.",
  "recommendations": [
    {
      "rank": 1,
      "name": "Example Bistro",
      "cuisines": ["Italian"],
      "rating": 4.5,
      "estimated_cost": 600,
      "explanation": "Strong Italian menu within medium budget and family-friendly tags."
    }
  ],
  "meta": {
    "candidates_considered": 32,
    "filters_applied": ["location", "budget", "cuisine", "min_rating"]
  }
}
```

**Error responses:**

| Status | Condition |
|--------|-----------|
| `400` | Invalid preference enums or missing required fields |
| `404` | No restaurants match filters |
| `502` | LLM provider failure after retries |
| `503` | Dataset not loaded / ingestion incomplete |

---

## 7. Data Architecture

### 7.1 Source

- **Origin:** [Hugging Face — zomato-restaurant-recommendation](https://huggingface.co/datasets/ManikaSaini/zomato-restaurant-recommendation)
- **Load strategy:** Download at build/startup; persist processed snapshot locally for repeat runs without network dependency.

### 7.2 Storage options

| Phase | Storage | Rationale |
|-------|---------|-----------|
| **MVP** | In-memory list or JSON/Parquet file | Simple, fast for demo dataset size |
| **Growth** | SQLite or PostgreSQL | Indexed filters, metadata, ingestion versioning |

### 7.3 Indexing (if using a database)

Indexes on: `city`, `budget_tier`, `rating`, and full-text or GIN on `cuisines` array for fast filtering.

---

## 8. LLM Integration Architecture

```mermaid
flowchart LR
    subgraph Input
        Prefs[User Preferences]
        Cands[Filtered Candidates]
    end

    subgraph Prompt["Prompt Assembly"]
        Sys[System Instructions]
        Ctx[Candidate JSON Block]
    end

    subgraph LLM["LLM Provider Adapter"]
        Req[Chat Completion]
        Res[Raw Response]
    end

    subgraph Post["Post-Processing"]
        Parse[JSON Parse]
        Val[ID Whitelist Check]
        Merge[Enrich from Repository]
    end

    Prefs --> Sys
    Cands --> Ctx
    Sys --> Req
    Ctx --> Req
    Req --> Res --> Parse --> Val --> Merge
```

**Configuration (environment-driven):**

| Variable | Purpose |
|----------|---------|
| `LLM_PROVIDER` | **`groq`** (default) / `mock` (tests) / optional: `openai`, `ollama` |
| `LLM_MODEL` | Groq model id (e.g. `llama-3.3-70b-versatile`) |
| `GROQ_API_KEY` | Groq API secret (preferred; never committed) |
| `LLM_API_KEY` | Fallback secret name if not using `GROQ_API_KEY` |
| `LLM_MAX_CANDIDATES` | Cap rows sent in prompt (e.g. 30) |
| `LLM_TOP_K` | Final recommendations returned (e.g. 5) |
| `LLM_TEMPERATURE` | Sampling temperature (e.g. 0.3) |
| `LLM_ENABLE_DEGRADED` | Template explanations when Groq fails |

**Example `.env` (Phase 4 demo):**

```env
LLM_PROVIDER=groq
LLM_MODEL=llama-3.3-70b-versatile
GROQ_API_KEY=your_groq_key_here
```

---

## 9. Cross-Cutting Concerns

### 9.1 Configuration

Central `settings` module: dataset path, budget thresholds, default `top_k`, LLM parameters, log level.

### 9.2 Logging & observability

- Log filter counts, prompt token estimates, LLM latency, validation failures.
- Optional: trace id per recommendation request for debugging.

### 9.3 Error handling

| Stage | Failure | Behavior |
|-------|---------|----------|
| Ingestion | HF unreachable | Fail startup with clear message; use cached snapshot if present |
| Filter | No matches | Return structured empty state |
| LLM | Timeout / invalid JSON | Retry once; then return candidates with template explanations (degraded mode) or error |

### 9.4 Security

- API keys only via environment variables.
- No PII required for MVP (no auth).
- Sanitize user text before embedding in prompts (injection mitigation).

### 9.5 Performance

| Technique | Benefit |
|-----------|---------|
| Processed dataset cache | Avoid repeated HF downloads |
| Candidate cap before LLM | Lower latency and cost |
| Async LLM call (if API server) | Better concurrency under load |

---

## 10. Deployment Architecture

### 10.1 MVP (local / demo)

```mermaid
flowchart LR
    Dev[Developer Machine]
    subgraph Process
        App[Streamlit / FastAPI]
        Data[processed/restaurants.parquet]
    end
    Dev --> App
    App --> Data
    App --> LLM_API[Groq API]
```

- Run ingestion once → commit or gitignore processed artifact.
- Single process hosts UI + orchestration.

### 10.2 Production-oriented (future)

```mermaid
flowchart TB
    User[Users] --> CDN[Static Frontend]
    CDN --> GW[API Gateway]
    GW --> SVC[Recommendation Service]
    SVC --> DB[(PostgreSQL)]
    SVC --> LLM[Groq API]
    Cron[Scheduled Job] --> HF[Hugging Face]
    Cron --> DB
```

Extensions: containerize service (Docker), secrets manager, health checks (`/health`, `/ready`).

---

## 11. Testing Strategy

| Layer | Test type | Focus |
|-------|-----------|--------|
| Normalizer | Unit | Field mapping, budget tiers, cuisine parsing |
| Filter | Unit | Each preference dimension; empty result |
| Prompt | Snapshot | Stable prompt shape given fixtures |
| Parser | Unit | Invalid LLM ids stripped |
| Pipeline | Integration | Mock LLM → full response shape |
| E2E | Manual / CI | Real Groq smoke test (optional, gated; `LLM_PROVIDER=groq`) |

---

## 12. Mapping to Context Workflow

| [`context.md`](context.md) workflow step | Architecture component |
|-------------------------------------------|-------------------------|
| Data Ingestion | Ingestion Pipeline + Repository + cached store |
| User Input | Presentation Layer + `UserPreferences` model + Validator |
| Integration Layer | Filter Service + Prompt Builder |
| Recommendation Engine | LLM Service + Parser + Orchestrator |
| Output Display | API response DTO + UI cards |

---

## 13. Future Extensions (Out of Scope for MVP)

Aligned with open decisions in [`context.md`](context.md):

| Extension | Architectural impact |
|-----------|------------------------|
| User accounts | Add auth service; persist preference history |
| Real-time Zomato API | New adapter implementing same `RestaurantRepository` interface |
| Feedback loop | Store thumbs up/down; rerank or fine-tune prompts |
| Multi-language | i18n in UI; LLM responds in user locale |
| Caching recommendations | Redis keyed by preference hash + dataset version |

---

## 14. Technology Recommendations

| Concern | Suggested choice | Alternatives |
|---------|------------------|--------------|
| Language | Python 3.11+ | Node.js |
| Dataset | `datasets`, `pandas` | Polars |
| API | FastAPI | Flask, Express |
| UI (fastest) | Streamlit | React + Vite |
| LLM (default) | **Groq** (`groq` SDK, Chat Completions) | OpenAI SDK, LiteLLM (multi-provider) |
| Config | `pydantic-settings` | dotenv only |
| Tests | `pytest` | unittest |

---

## 15. Success Criteria (Architecture Verification)

The implementation satisfies the architecture when:

1. Every displayed restaurant exists in the processed Hugging Face dataset.
2. User preferences flow through validate → filter → prompt → LLM → merge without bypassing the filter.
3. Each result includes name, cuisine, rating, estimated cost, and LLM explanation.
4. Empty filter results never trigger fabricated listings from the LLM.
5. Groq (or mock) LLM provider and UI can be swapped without changing filter or ingestion contracts.

---

## References

- Product context: [`context.md`](context.md)
- Original problem statement: [`docs/problemstatement.txt`](docs/problemstatement.txt)
- Dataset: https://huggingface.co/datasets/ManikaSaini/zomato-restaurant-recommendation
