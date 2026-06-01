# Zomato AI Restaurant Recommendation System

AI-powered restaurant recommendations using the [Hugging Face Zomato dataset](https://huggingface.co/datasets/ManikaSaini/zomato-restaurant-recommendation) and **Groq** for ranking and explanations.

## Setup

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows
# source .venv/bin/activate     # macOS/Linux
pip install -r requirements.txt
copy .env.example .env          # Windows
# cp .env.example .env          # macOS/Linux
```

### Groq API key (required for live recommendations)

1. Create a free key at [Groq Console](https://console.groq.com/)
2. Add to `.env`:

```env
LLM_PROVIDER=groq
GROQ_API_KEY=your_key_here
LLM_MODEL=llama-3.3-70b-versatile
```

Faster UI option: `LLM_MODEL=llama-3.1-8b-instant`

For offline tests only: `LLM_PROVIDER=mock`

## Phase 1: Data ingestion

```bash
python -m data.ingestion
```

Output: `data/processed/restaurants.parquet` (gitignored).

## Phase 4: Streamlit UI (Groq)

```bash
streamlit run ui/app.py
```

1. Open the app in your browser (default `http://localhost:8501`)
2. Enter city, budget, cuisines, and optional filters
3. Click **Get recommendations** — results are ranked and explained by Groq

### CLI demo (optional)

```bash
python cli.py --location Bangalore --budget medium --cuisines "North Indian" --min-rating 4
```

## Phase 3: Recommendation pipeline (code)

```python
from models.preferences import BudgetTier, UserPreferences
from services.recommender import Recommender

prefs = UserPreferences(
    location="Bangalore",
    budget=BudgetTier.MEDIUM,
    cuisines=["North Indian"],
    min_rating=4.0,
    top_k=3,
)
response = Recommender().recommend(prefs)
print(response.summary, response.recommendations)
```

## Phase 5: REST API

```bash
# Ensure data is ingested first
python -m data.ingestion

# Start API server
uvicorn api.main:app --reload
# or: python scripts/run_api.py
```

- **Docs:** http://localhost:8000/docs
- **Health:** `GET /health`
- **Ready:** `GET /ready` (503 until dataset loaded)
- **Recommend:** `POST /api/v1/recommendations`

```bash
curl -X POST http://localhost:8000/api/v1/recommendations ^
  -H "Content-Type: application/json" ^
  -d "{\"location\":\"Bangalore\",\"budget\":\"medium\",\"cuisines\":[\"North Indian\"],\"min_rating\":4.0,\"top_k\":3}"
```

| Status | Meaning |
|--------|---------|
| 200 | Success (may include `meta.degraded: true`) |
| 400 | Invalid preferences |
| 404 | No restaurants match filters |
| 422 | Malformed JSON / invalid enum |
| 502 | LLM failure (when degraded mode off) |
| 503 | Dataset not loaded or LLM not configured |

## Phase 2: Filter service

```python
from data.repository import RestaurantRepository
from models.preferences import BudgetTier, UserPreferences
from services.filter import filter_restaurants

repo = RestaurantRepository()
repo.load()
result = filter_restaurants(repo.get_all(), UserPreferences(
    location="Bangalore", budget=BudgetTier.MEDIUM, cuisines=["North Indian"]
))
```

## Safety & Security (Phase 6 Hardening)

To protect the application against potential attacks and LLM prompt vulnerabilities, the recommendation pipeline has built-in safety controls:
*   **Prompt Injection Neutralization (SEC-001, SEC-002):** Case-insensitive pattern filters identify and clean common instruction-bypass phrasing (e.g. `"ignore previous instructions"`). Control symbols and format escaping characters (backticks, braces) are cleaned automatically during validation.
*   **Dataset Grounding (PAR-001):** The engine enforces an ID whitelist. Any restaurant recommended by the LLM that is not strictly present within the deterministic filter candidate set is rejected.

## Tests

```bash
python -m pytest
```

## Project docs

- [`docs/demo-script.md`](docs/demo-script.md) — **Step-by-step evaluator testing guide**
- [`context.md`](context.md) — product context
- [`architecture.md`](architecture.md) — system design (Groq default)
- [`implementation-plan.md`](implementation-plan.md) — phased delivery
- [`edge-cases.md`](edge-cases.md) — edge case handling

