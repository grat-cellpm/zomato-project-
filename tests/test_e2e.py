"""
End-to-End tests hitting the live Groq API (Phase 6).
Run with: pytest -m e2e
Requires GROQ_API_KEY to be set in the environment or .env file.
"""

from __future__ import annotations

import os
import pytest

from config.settings import get_settings
from data.repository import RestaurantRepository
from models.preferences import BudgetTier, UserPreferences
from services.recommender import Recommender

pytestmark = pytest.mark.e2e

@pytest.fixture(scope="session")
def loaded_repository():
    repo = RestaurantRepository()
    try:
        repo.load()
    except FileNotFoundError:
        pytest.skip("Dataset not loaded. Run 'python -m data.ingestion' first.")
    return repo


@pytest.fixture(scope="session")
def live_settings():
    settings = get_settings()
    if not settings.groq_api_key or settings.groq_api_key == "mock":
        pytest.skip("No real GROQ_API_KEY found in environment.")
    
    # Ensure it's not using the mock provider
    settings.llm_provider = "groq"
    return settings


def test_live_groq_recommendation(loaded_repository, live_settings):
    """
    Test a full recommendation pass using the live Groq LLM.
    Validates that the pipeline can talk to Groq, parse the JSON, and ground the IDs.
    """
    recommender = Recommender(repository=loaded_repository, settings=live_settings)
    
    prefs = UserPreferences(
        location="Koramangala 5th Block",
        budget=BudgetTier.MEDIUM,
        cuisines=["North Indian"],
        min_rating=4.0,
        top_k=2,
    )
    
    response = recommender.recommend(prefs)
    
    # Verifications
    assert not response.meta.degraded, "Fell back to degraded mode, LLM failed."
    assert response.meta.total_matches > 0, "No matches found for filter."
    assert len(response.recommendations) <= 2, "Returned more recommendations than top_k."
    
    for item in response.recommendations:
        # Check that grounding worked (restaurant exists in repo)
        assert loaded_repository.get_by_id(item.restaurant_id) is not None
        
        # Check that it extracted the explanation
        assert len(item.explanation) > 10, "Explanation seems empty or too short."
        
        # Check that ranking is present
        assert item.rank > 0

