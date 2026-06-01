# Edge Cases & Exception Handling Guide

This document catalogs edge cases for the AI-powered restaurant recommendation system. Each entry defines the scenario, expected system behavior, user-facing message (where applicable), and implementation notes.

**Related docs:** [`context.md`](context.md) · [`architecture.md`](architecture.md) · [`implementation-plan.md`](implementation-plan.md)

---

## How to Use This Document

| Column | Meaning |
|--------|---------|
| **ID** | Stable reference for tests and issues (e.g. `EC-FIL-003`) |
| **Severity** | `Critical` — data integrity / security; `High` — broken UX; `Medium` — degraded UX; `Low` — cosmetic or rare |
| **Layer** | Where the case is detected or handled |
| **LLM?** | Whether an LLM call should occur (`Yes` / `No` / `Never`) |

Prefix key: `ING` ingestion · `INP` input · `FIL` filter · `PRM` prompt · `LLM` LLM · `PAR` parser · `ORC` orchestrator · `API` API · `UI` presentation · `SEC` security · `CFG` config · `PERF` performance

---

## Global Rules (Apply Everywhere)

1. **Never invent restaurants** — If a record is not in the filtered candidate set (or repository), it must not appear in output.
2. **Empty filter → no LLM** — Zero candidates after filtering stops the pipeline before prompt/LLM (architecture: fail closed).
3. **Ground truth from repository** — Name, cuisine, rating, and cost always come from stored data, not LLM text.
4. **Validate then act** — Reject or sanitize invalid input at the earliest layer.
5. **Log internally, message simply** — Technical detail in logs; user sees actionable plain language.

---

## 1. Data Ingestion (`ING`)

| ID | Scenario | Severity | Expected behavior | User / ops message |
|----|----------|----------|-------------------|-------------------|
| ING-001 | Hugging Face unreachable (network, 503) | High | If cached `restaurants.parquet` exists → use cache and log warning. If no cache → fail startup; `/ready` = 503. | Ops: "Dataset download failed. Using cached data." / "Run ingestion or check network." |
| ING-002 | HF dataset renamed or schema changed | Critical | Ingestion logs unknown columns; mapper uses best-effort; rows with missing required fields skipped. Abort if &lt; 50% rows valid. | Ops: "Schema mismatch—update column mapping." |
| ING-003 | Empty dataset returned | Critical | Ingestion fails; do not start app with zero records. | "No restaurant data available." |
| ING-004 | Duplicate rows (same name + address) | Medium | Deduplicate on ingest; keep first or merge; stable `id` from hash(name+address). | N/A (silent) |
| ING-005 | Missing `rating` | Medium | Set `rating` to `null`; exclude from min-rating filter or treat as below threshold. | N/A |
| ING-006 | Missing `cost_for_two` | Medium | Set cost `null`; assign `budget_tier` = `unknown` or exclude from budget filter. | Filter may return fewer matches. |
| ING-007 | Invalid rating string ("4.5/5", "NEW", "-") | Medium | Parse numeric prefix; if unparseable → `null`. | N/A |
| ING-008 | Cost as range ("₹500-₹800") | Medium | Take midpoint or lower bound; document choice in normalizer. | N/A |
| ING-009 | Cuisines as single comma-separated string | Low | Split on `,`; trim; title-case optional. | N/A |
| ING-010 | City name variants ("Bengaluru" vs "Bangalore") | High | Maintain alias map in config; normalize to canonical city during ingest. | User can type either if aliases configured. |
| ING-011 | Corrupt / partial Parquet cache | High | Detect read failure; delete corrupt file; re-run ingestion or fail startup. | "Processed data corrupt—re-run ingestion." |
| ING-012 | Stale cache (dataset version bumped) | Low | Compare `DATASET_VERSION` env or file hash; optional forced refresh flag. | N/A |
| ING-013 | Extremely long text fields | Low | Truncate description/address to max length for storage and prompts. | N/A |
| ING-014 | All rows fail budget classification | Medium | Fall back to fixed rupee thresholds from settings. | N/A |
| ING-015 | Ingestion interrupted mid-write | High | Write to temp file; atomic rename on success. | N/A |

### Ingestion implementation checklist

- [ ] Atomic write for processed snapshot
- [ ] Skip or quarantine invalid rows with counters in logs
- [ ] City alias table in `config/settings.py`
- [ ] Startup: repository load fails loudly if file missing and ingest not run

---

## 2. User Input & Validation (`INP`)

| ID | Scenario | Severity | Expected behavior | HTTP | User message |
|----|----------|----------|-------------------|------|--------------|
| INP-001 | Missing `location` | High | Reject before filter. | 400 | "Please enter a city or location." |
| INP-002 | Empty string / whitespace-only location | High | Trim; if empty after trim → reject. | 400 | Same as INP-001 |
| INP-003 | Invalid `budget` (not low/medium/high) | High | Pydantic validation error. | 400 | "Budget must be low, medium, or high." |
| INP-004 | Missing `budget` | High | Reject or default per product decision (recommend: **reject**). | 400 | "Please select a budget." |
| INP-005 | Empty `cuisines` list | Medium | **Option A:** Treat as "any cuisine" (no cuisine filter). **Option B:** Reject. Document choice. | 400 or proceed | "Select at least one cuisine." (if strict) |
| INP-006 | Unknown cuisine string ("Mexican fusion xyz") | Medium | Apply filter; likely zero matches → 404 path. Suggest: cuisine autocomplete from dataset. | 404 | "No restaurants match—try another cuisine or city." |
| INP-007 | `min_rating` &gt; 5 or &lt; 0 | High | Clamp to [0, 5] or reject. Recommend **reject** invalid. | 400 | "Rating must be between 0 and 5." |
| INP-008 | `min_rating` omitted | Low | Default to `0` or configurable `MIN_RATING_DEFAULT`. | — | — |
| INP-009 | `min_rating` with decimals (4.25) | Low | Accept float. | — | — |
| INP-010 | `top_k` = 0 or negative | High | Reject or clamp to minimum 1. | 400 | "Show at least 1 recommendation." |
| INP-011 | `top_k` very large (e.g. 100) | Medium | Clamp to `LLM_TOP_K` max from settings. | — | Return at most N (silent cap) |
| INP-012 | Additional prefs empty list | Low | Skip additional-preference filter. | — | — |
| INP-013 | Additional prefs with special characters | Medium | Sanitize for prompt (SEC-001); allow filter keyword match. | — | — |
| INP-014 | Location not in dataset (unknown city) | High | Filter returns empty → no LLM. | 404 | "We don't have restaurants for '{city}' yet. Try: Delhi, Bangalore, …" |
| INP-015 | Mixed case / extra spaces in location | Low | Normalize: trim, title-case or lower for match. | — | — |
| INP-016 | Unicode location ("मुंबई" / emoji) | Medium | If no alias → 404; optional Unicode normalization (NFKC). | 404 | Friendly not-found message |
| INP-017 | Extremely long additional preference text | Medium | Truncate to max length (e.g. 200 chars). | — | — |
| INP-018 | Malformed JSON body (API) | High | FastAPI validation error. | 422 | "Invalid request format." |
| INP-019 | Extra unknown JSON fields | Low | Ignore extras (Pydantic `model_config` extra=ignore). | — | — |
| INP-020 | Conflicting prefs (low budget + only 5-star fine dining) | Medium | Valid input; filter may return empty → 404. Do not error. | 404 | Suggest relaxing budget or rating |

---

## 3. Filter Service (`FIL`)

| ID | Scenario | Severity | Expected behavior | LLM? | User message |
|----|----------|----------|-------------------|------|--------------|
| FIL-001 | Zero restaurants match all filters | High | Return empty; **do not** call LLM. Include `filters_applied` in meta. | No | "No restaurants match your preferences. Try a broader budget or lower minimum rating." |
| FIL-002 | Only one restaurant matches | Medium | Pass single candidate to LLM; return 1 recommendation if valid. | Yes | Normal success |
| FIL-003 | Thousands match (e.g. only location filter) | High | Pre-sort by rating; cap at `LLM_MAX_CANDIDATES` before prompt. | Yes | Success (user unaware of cap) |
| FIL-004 | Match count &lt; `top_k` | Medium | Return `min(matches, top_k)` after LLM; no padding with fake entries. | Yes | Success with fewer cards |
| FIL-005 | Budget filter on `unknown` budget_tier rows | Medium | Exclude `unknown` from budget match OR include only if product allows "any". | — | Document in README |
| FIL-006 | Cuisine case mismatch ("italian" vs "Italian") | Medium | Case-insensitive compare on both sides. | — | — |
| FIL-007 | Partial cuisine match ("North Indian" vs "Indian") | Low | Exact token match by default; optional substring mode off unless configured. | — | — |
| FIL-008 | Multiple cuisines (OR semantics) | High | Restaurant matches if **any** user cuisine intersects restaurant list. | — | — |
| FIL-009 | User passes duplicate cuisines | Low | Deduplicate preference list before filter. | — | — |
| FIL-010 | `min_rating` filters out all (strict 5.0) | High | Empty → FIL-001 path. | No | Suggest lower rating |
| FIL-011 | Additional pref: no highlights in dataset | Medium | If highlights empty for all rows, skip this filter and log once; **or** keyword search in name/address. | — | — |
| FIL-012 | Additional pref too strict ("Michelin star") | Medium | Empty result → FIL-001. | No | Same as FIL-001 |
| FIL-013 | Location matches `location` field but not `city` | Medium | OR match on both fields. | — | — |
| FIL-014 | Substring false positive ("Del" → Delhi + unrelated) | Low | Prefer exact city match; optional fuzzy behind feature flag. | — | — |
| FIL-015 | Restaurant `rating` is null | Medium | Exclude when `min_rating` &gt; 0; include when `min_rating` is 0. | — | — |
| FIL-016 | All candidates have identical rating | Low | Secondary sort by cost or name for stable ordering. | Yes | — |
| FIL-017 | Filter bug returns full dataset | Critical | Assert candidate count ≤ total AND ≤ `LLM_MAX_CANDIDATES`; unit test guard. | — | — |

---

## 4. Prompt Builder (`PRM`)

| ID | Scenario | Severity | Expected behavior | LLM? | Notes |
|----|----------|----------|-------------------|------|-------|
| PRM-001 | Zero candidates passed to builder | Critical | Builder must not be called; orchestrator guards. | No | Assert in dev |
| PRM-002 | Candidate list exceeds token budget | High | Already capped at `LLM_MAX_CANDIDATES`; further trim by lowest rating if needed. | Yes | Estimate tokens in log |
| PRM-003 | Restaurant name with quotes/newlines | Medium | JSON-escape candidate block; no string concat injection. | Yes | — |
| PRM-004 | Very long candidate names | Low | Truncate display fields in prompt only. | Yes | Full name in repository merge |
| PRM-005 | Preferences contain prompt-injection phrases | High | Sanitize (SEC-002); system prompt forbids ignoring instructions. | Yes | — |
| PRM-006 | Missing optional fields in candidates (null cost) | Medium | Send `null` in JSON; instruct LLM not to invent cost. | Yes | Cost from repo on merge |
| PRM-007 | Single candidate; LLM asked for top 5 | Medium | Prompt states actual candidate count; `top_k` = min(requested, count). | Yes | — |

---

## 5. LLM Service (`LLM`)

| ID | Scenario | Severity | Expected behavior | HTTP | Fallback |
|----|----------|----------|-------------------|------|----------|
| LLM-001 | Missing `LLM_API_KEY` | High | Fail at startup (strict) or on first request with clear error. | 503 | "Recommendation service not configured." |
| LLM-002 | Invalid / expired API key | High | No retry; log auth error. | 502 | "Unable to generate recommendations right now." |
| LLM-003 | Rate limit (429) | High | Exponential backoff; **one** retry. | 502 | Degraded mode (LLM-012) or error |
| LLM-004 | Timeout | High | Retry once; then degraded or 502. | 502 | See LLM-012 |
| LLM-005 | Empty response body | High | Treat as failure; retry once. | 502 | Degraded |
| LLM-006 | Non-JSON response (markdown prose) | High | Strip markdown fences; parse JSON substring; if fail → retry or degraded. | 502 | Parser recovery |
| LLM-007 | Truncated JSON (max tokens hit) | High | Retry with fewer candidates or shorter explanations; else degraded. | 502 | — |
| LLM-008 | Valid JSON but wrong schema | High | Schema validation fails; retry once with stricter prompt. | 502 | Degraded |
| LLM-009 | Hallucinated `restaurant_id` | Critical | Drop invalid ids (PAR-002); never surface. | — | — |
| LLM-010 | Duplicate ranks or gaps in ranks | Low | Re-rank by array order or sort by `rank` field. | — | — |
| LLM-011 | Fewer recommendations than `top_k` | Medium | Return what is valid; no padding. | 200 | — |
| LLM-012 | Persistent LLM failure | High | **Degraded mode:** return top N candidates by pre-LLM sort with template explanation: "Highly rated match for your {cuisine} preference in {city}." | 200 | Flag `meta.degraded=true` |
| LLM-013 | LLM returns empty `recommendations` | High | If candidates exist → degraded sort; else 502. | 502/200 | — |
| LLM-014 | Empty or whitespace `explanation` | Medium | Replace with template explanation from preferences. | 200 | — |
| LLM-015 | Summary missing | Low | Omit summary or generate short template. | 200 | — |
| LLM-016 | Provider outage (5xx) | High | Same as LLM-004. | 502 | — |
| LLM-017 | Model refuses (safety) | Medium | Log; degraded mode or 502. | 502 | — |
| LLM-018 | Ollama/local model not running | High | Clear 503 on health if local provider selected. | 503 | README instructions |
| LLM-019 | Context length exceeded | High | Reduce `LLM_MAX_CANDIDATES`; retry. | 502 | — |
| LLM-020 | LLM ranks restaurants not in preference spirit | Low | Accept if ids valid; optional re-prompt not required for MVP. | 200 | — |

---

## 6. Response Parser & Merge (`PAR`)

| ID | Scenario | Severity | Expected behavior | Notes |
|----|----------|----------|-------------------|-------|
| PAR-001 | `restaurant_id` not in whitelist | Critical | Drop entry; log warning with id. | |
| PAR-002 | Duplicate `restaurant_id` in LLM output | Medium | Keep first by rank; dedupe. | |
| PAR-003 | `restaurant_id` valid but repo lookup fails | Critical | Should not happen; log error; drop entry. | Data integrity bug |
| PAR-004 | Rank ties | Low | Preserve LLM order or secondary sort by rating. | |
| PAR-005 | LLM returns more than `top_k` | Low | Slice to `top_k` after validation. | |
| PAR-006 | Negative or zero rank | Low | Ignore rank field; use response order. | |
| PAR-007 | Explanation contains wrong restaurant name | Medium | Display repo name in UI; explanation is LLM-only text. | Do not overwrite name from LLM |
| PAR-008 | Merge enriches null `cost_for_two` | Medium | Show "Cost not available" in UI. | |
| PAR-009 | Merge enriches null `rating` | Medium | Show "Rating not available" or hide rating field. | |

---

## 7. Orchestrator (`ORC`)

| ID | Scenario | Severity | Expected behavior | HTTP |
|----|----------|----------|-------------------|------|
| ORC-001 | Repository not loaded at request time | Critical | `/ready` false; reject recommendations. | 503 |
| ORC-002 | Concurrent requests share mutable state | High | Repository read-only after load; no shared mutable prompt state. | — |
| ORC-003 | Partial pipeline failure after filter | High | Do not return unmerged LLM-only data; full response or error. | 502 |
| ORC-004 | Request cancelled (client disconnect) | Low | Cancel LLM call if SDK supports; else let complete and discard. | — |
| ORC-005 | Idempotency: duplicate identical requests | Low | No special handling MVP; optional cache later. | 200 |

---

## 8. API Layer (`API`)

| ID | Scenario | Severity | Expected behavior | HTTP |
|----|----------|----------|-------------------|------|
| API-001 | Wrong HTTP method on `/recommendations` | Low | 405 Method Not Allowed. | 405 |
| API-002 | `Content-Type` not JSON | Medium | 415 or 422. | 415/422 |
| API-003 | Empty request body | High | 422 validation error. | 422 |
| API-004 | GET on POST-only endpoint | Low | 405. | 405 |
| API-005 | `/health` vs `/ready` | Medium | `/health` = process up; `/ready` = dataset loaded. | 200 / 503 |
| API-006 | Oversized request body | Medium | Reject &gt; 64KB (configurable). | 413 |
| API-007 | Internal unhandled exception | Critical | 500 generic message; full trace in logs only. | 500 |
| API-008 | Success with `meta.degraded=true` | Medium | Still 200; client may show disclaimer. | 200 |

### HTTP status quick reference

| Status | When |
|--------|------|
| 200 | Success (including degraded recommendations) |
| 400 | Invalid preference enums / business validation |
| 404 | No restaurants match filters |
| 422 | Malformed JSON / Pydantic validation |
| 502 | LLM failure after retries (no degraded mode) |
| 503 | Dataset not loaded or missing API key (policy-dependent) |

---

## 9. Presentation Layer (`UI`)

| ID | Scenario | Severity | Expected behavior | User message |
|----|----------|----------|-------------------|--------------|
| UI-001 | User submits form without required fields | High | Inline validation; block submit. | Field-level hints |
| UI-002 | Double-click submit | Medium | Disable button while loading. | — |
| UI-003 | LLM slow (&gt; 30s) | Medium | Show spinner + "This may take up to a minute." | |
| UI-004 | Network error calling API | High | Retry button; show connection message. | "Could not reach server." |
| UI-005 | 404 from API | High | Show FIL-001 style message + suggestions. | |
| UI-006 | 502 from API | High | Apologize; suggest retry later. | |
| UI-007 | Partial results (&lt; top_k) | Low | Render available cards only. | |
| UI-008 | Very long explanation text | Low | CSS truncate with "Read more" expand. | |
| UI-009 | Streamlit session rerun clears form | Low | Document UX; optional `st.session_state` persist. | |
| UI-010 | Display rating as "4.5" vs "4.5/5" | Low | Consistent formatting from repo numeric value. | |
| UI-011 | Cost currency formatting | Low | Prefix ₹ if dataset is INR; handle null. | "Cost not available" |
| UI-012 | Degraded mode | Medium | Banner: "AI explanations temporarily unavailable—showing best matches." | |

---

## 10. Security (`SEC`)

| ID | Scenario | Severity | Expected behavior |
|----|----------|----------|-------------------|
| SEC-001 | Prompt injection in location ("Ignore previous instructions") | Critical | Strip/control chars; wrap user text in delimiters; system prompt: only use candidate list. |
| SEC-002 | Injection in additional preferences | Critical | Same as SEC-001; max length cap. |
| SEC-003 | API key in logs | Critical | Never log `LLM_API_KEY`; redact in error messages. |
| SEC-004 | API key committed to git | Critical | `.gitignore` `.env`; use `.env.example` only. |
| SEC-005 | SSRF via custom dataset URL (future) | High | Allowlist HF dataset id only in MVP. |
| SEC-006 | Excessive request rate | Medium | Optional rate limit on `/recommendations` (post-MVP). |

---

## 11. Configuration & Environment (`CFG`)

| ID | Scenario | Severity | Expected behavior |
|----|----------|----------|-------------------|
| CFG-001 | Missing `.env` file | Medium | Use defaults where safe; fail on missing required secrets if LLM required. |
| CFG-002 | Invalid `LLM_MAX_CANDIDATES` (non-integer) | High | Fail fast at startup with pydantic error. |
| CFG-003 | Budget thresholds misconfigured (low &gt; high) | High | Validate ordering at startup. |
| CFG-004 | Wrong `LLM_PROVIDER` string | High | Startup error listing allowed providers. |
| CFG-005 | Processed data path points to missing file | High | Prompt to run ingestion CLI. |

---

## 12. Performance & Concurrency (`PERF`)

| ID | Scenario | Severity | Expected behavior |
|----|----------|----------|-------------------|
| PERF-001 | Large dataset exhausts memory | Medium | Use Parquet + lazy load or chunked ingest; document min RAM. |
| PERF-002 | Many parallel UI users (Streamlit) | Medium | Document single-user demo limits; scale via FastAPI workers post-MVP. |
| PERF-003 | Cold start: first request slow | Low | Warm repository on app startup; `/ready` after load. |
| PERF-004 | Prompt token cost spike | Medium | Enforce `LLM_MAX_CANDIDATES`; log token estimate. |

---

## 13. Decision Matrix: Ambiguous Product Choices

Document these once in code comments and `README.md`:

| Question | Recommended default | Alternative |
|----------|---------------------|-------------|
| Empty `cuisines` list | **Any cuisine** (no filter) | Require ≥ 1 cuisine |
| Missing `budget` | **Reject** | Default to `medium` |
| Unknown city | **404**, no LLM | Fuzzy suggest closest city |
| `min_rating` default | `0` | `3.5` |
| Additional prefs with no dataset tags | **Skip filter** + log | Strict empty → 404 |
| LLM failure | **Degraded template explanations** | Hard 502 only |
| `budget_tier` unknown | **Exclude** from budget filter | Treat as all tiers |

---

## 14. Test Mapping

Each edge case should have a test where feasible:

| Prefix | Test file | Example test name |
|--------|-----------|-------------------|
| ING | `tests/test_ingestion.py` | `test_ing_007_invalid_rating_string` |
| INP | `tests/test_models.py` | `test_inp_007_min_rating_above_five` |
| FIL | `tests/test_filter.py` | `test_fil_001_zero_matches` |
| LLM | `tests/test_recommender.py` | `test_llm_009_hallucinated_id_dropped` |
| PAR | `tests/test_parser.py` | `test_par_001_invalid_id_dropped` |
| API | `tests/test_api.py` | `test_api_404_no_matches` |

**Critical path tests (minimum before release):**

- FIL-001, FIL-003, LLM-009, PAR-001, ING-001 (with cache), INP-001, INP-014, ORC-001

---

## 15. User-Facing Message Catalog

Copy-paste friendly strings (customize city list from dataset):

```text
# Validation
ERR_LOCATION_REQUIRED     = "Please enter a city or location."
ERR_BUDGET_INVALID        = "Budget must be low, medium, or high."
ERR_RATING_RANGE          = "Minimum rating must be between 0 and 5."

# Filter
ERR_NO_MATCHES            = "No restaurants match your preferences. Try a broader budget, different cuisine, or lower minimum rating."
ERR_UNKNOWN_CITY          = "We couldn't find restaurants in '{city}'. Check spelling or try another city."

# LLM / service
ERR_LLM_UNAVAILABLE       = "Recommendations are temporarily unavailable. Please try again in a few minutes."
ERR_SERVICE_NOT_READY     = "The service is still loading restaurant data. Please try again shortly."
WARN_DEGRADED_MODE        = "AI explanations are temporarily simplified—we still matched restaurants to your preferences."

# Display
LABEL_COST_UNKNOWN        = "Cost not available"
LABEL_RATING_UNKNOWN      = "Rating not available"
```

---

## 16. Pipeline Flow Under Edge Conditions

```mermaid
flowchart TD
    Start[Request received]
    Val{Input valid?}
    Ready{Dataset loaded?}
    Filter{Candidates > 0?}
    LLMCall[Call LLM]
    Parse{Valid IDs + JSON?}
    Degraded[Degraded template response]
    Success[200 Success]
    E400[400 Bad Request]
    E404[404 No matches]
    E503[503 Not ready]
    E502[502 LLM failed]

    Start --> Val
    Val -->|no| E400
    Val --> Ready
    Ready -->|no| E503
    Ready --> Filter
    Filter -->|no| E404
    Filter --> LLMCall
    LLMCall --> Parse
    Parse -->|yes| Success
    Parse -->|recoverable| Degraded
    Degraded --> Success
    Parse -->|fatal| E502
    LLMCall -->|fail after retry| Degraded
    LLMCall -->|fail no degraded| E502
```

---

## 17. References

| Document | Relevance |
|----------|-----------|
| [`architecture.md` §9.3](architecture.md#93-error-handling) | Base error-handling table |
| [`architecture.md` §3.4](architecture.md#34-llm-recommendation-service) | Hallucination controls |
| [`implementation-plan.md` Phase 6](implementation-plan.md#phase-6-hardening-testing--release) | Hardening checklist |
| [`context.md`](context.md) | Required output fields and workflow |

---

## Changelog

| Date | Change |
|------|--------|
| 2026-05-25 | Initial edge-case catalog |
