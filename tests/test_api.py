"""Phase 5 API tests (TestClient + mock LLM)."""

import json

import pytest
from fastapi.testclient import TestClient

from api.main import create_app
from config.settings import Settings
from data.repository import RestaurantRepository
from models.preferences import BudgetTier
from services.llm import LLMError, MockLLMClient


@pytest.fixture
def api_client(sample_restaurants, test_settings):
    repo = RestaurantRepository()
    repo.load_from_records(sample_restaurants)
    mock = MockLLMClient(
        response=json.dumps(
            {
                "summary": "Top North Indian picks in Bangalore.",
                "recommendations": [
                    {
                        "restaurant_id": "r2",
                        "rank": 1,
                        "explanation": "Excellent biryani within your medium budget.",
                    }
                ],
            }
        )
    )
    app = create_app(
        settings=test_settings,
        repository=repo,
        llm_client=mock,
    )
    return TestClient(app)


@pytest.fixture
def api_client_unloaded(test_settings):
    repo = RestaurantRepository()
    app = create_app(settings=test_settings, repository=repo, llm_client=MockLLMClient())
    return TestClient(app)


def test_health(api_client):
    r = api_client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_ready_ok(api_client):
    r = api_client.get("/ready")
    assert r.status_code == 200
    data = r.json()
    assert data["ready"] is True
    assert data["restaurant_count"] > 0


def test_ready_503_when_unloaded(api_client_unloaded):
    r = api_client_unloaded.get("/ready")
    assert r.status_code == 503
    assert r.json()["ready"] is False


def test_recommendations_200(api_client):
    r = api_client.post(
        "/api/v1/recommendations",
        json={
            "location": "Bangalore",
            "budget": "medium",
            "cuisines": ["North Indian"],
            "min_rating": 4.0,
            "top_k": 3,
        },
    )
    assert r.status_code == 200
    data = r.json()
    assert data["summary"]
    assert len(data["recommendations"]) == 1
    rec = data["recommendations"][0]
    assert rec["name"] == "Meghana Foods"
    assert rec["rank"] == 1
    assert rec["explanation"]
    assert "cuisine" in data["meta"]["filters_applied"]
    assert "X-Request-ID" in r.headers


def test_recommendations_404_no_match(api_client):
    r = api_client.post(
        "/api/v1/recommendations",
        json={
            "location": "Mumbai",
            "budget": "medium",
        },
    )
    assert r.status_code == 404
    detail = r.json()["detail"]
    msg = detail if isinstance(detail, str) else detail.get("detail", "")
    assert "match" in msg.lower()


def test_recommendations_400_empty_location(api_client):
    r = api_client.post(
        "/api/v1/recommendations",
        json={
            "location": "   ",
            "budget": "medium",
        },
    )
    assert r.status_code == 400


def test_recommendations_422_invalid_budget(api_client):
    r = api_client.post(
        "/api/v1/recommendations",
        json={
            "location": "Bangalore",
            "budget": "luxury",
        },
    )
    assert r.status_code == 422


def test_recommendations_503_unloaded(api_client_unloaded):
    r = api_client_unloaded.post(
        "/api/v1/recommendations",
        json={"location": "Bangalore", "budget": "medium"},
    )
    assert r.status_code == 503


def test_recommendations_502_llm_failure(sample_restaurants, test_settings):
    repo = RestaurantRepository()
    repo.load_from_records(sample_restaurants)
    settings = Settings(
        **{
            **test_settings.model_dump(),
            "llm_enable_degraded": False,
        }
    )
    mock = MockLLMClient(raise_error=LLMError("Service down"))
    app = create_app(settings=settings, repository=repo, llm_client=mock)
    client = TestClient(app)
    r = client.post(
        "/api/v1/recommendations",
        json={
            "location": "Bangalore",
            "budget": "medium",
            "cuisines": ["North Indian"],
            "min_rating": 4.0,
        },
    )
    assert r.status_code == 502


def test_recommendations_degraded_200(sample_restaurants, test_settings):
    repo = RestaurantRepository()
    repo.load_from_records(sample_restaurants)
    mock = MockLLMClient(raise_error=LLMError("Service down"))
    app = create_app(
        settings=test_settings,
        repository=repo,
        llm_client=mock,
    )
    client = TestClient(app)
    r = client.post(
        "/api/v1/recommendations",
        json={
            "location": "Bangalore",
            "budget": "medium",
            "cuisines": ["North Indian"],
            "min_rating": 4.0,
        },
    )
    assert r.status_code == 200
    assert r.json()["meta"]["degraded"] is True


def test_openapi_docs(api_client):
    r = api_client.get("/openapi.json")
    assert r.status_code == 200
    assert "/api/v1/recommendations" in r.json()["paths"]
