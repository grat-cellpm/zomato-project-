import json

import pytest

from models.preferences import BudgetTier, UserPreferences
from services.llm import LLMError, MockLLMClient
from services.recommender import NoMatchingRestaurantsError, Recommender


def _llm_json(recs: list[dict], summary: str = "Top picks for you.") -> str:
    return json.dumps({"summary": summary, "recommendations": recs})


@pytest.fixture
def mock_llm_r2_only():
    return MockLLMClient(
        response=_llm_json(
            [
                {
                    "restaurant_id": "r2",
                    "rank": 1,
                    "explanation": "Excellent North Indian and biryani for your Bangalore search.",
                }
            ]
        )
    )


class TestRecommenderPipeline:
    def test_full_pipeline_mock_llm(
        self, sample_restaurants, bangalore_medium_prefs, test_settings, mock_llm_r2_only
    ):
        recommender = Recommender(settings=test_settings, llm_client=mock_llm_r2_only)
        response = recommender.recommend(
            bangalore_medium_prefs, restaurants=sample_restaurants
        )

        assert len(response.recommendations) == 1
        assert response.recommendations[0].name == "Meghana Foods"
        assert response.recommendations[0].restaurant_id == "r2"
        assert response.recommendations[0].explanation
        assert response.summary
        assert response.meta.candidates_considered >= 1
        assert "location" in response.meta.filters_applied
        assert response.meta.degraded is False

    def test_drops_hallucinated_ids(
        self, sample_restaurants, bangalore_medium_prefs, test_settings
    ):
        mock = MockLLMClient(
            response=_llm_json(
                [
                    {"restaurant_id": "hallucinated", "rank": 1, "explanation": "Fake"},
                    {
                        "restaurant_id": "r2",
                        "rank": 2,
                        "explanation": "Real match for North Indian in Bangalore.",
                    },
                ]
            )
        )
        recommender = Recommender(settings=test_settings, llm_client=mock)
        response = recommender.recommend(
            bangalore_medium_prefs, restaurants=sample_restaurants
        )
        assert len(response.recommendations) == 1
        assert response.recommendations[0].restaurant_id == "r2"

    def test_top_k_limits_results(self, sample_restaurants, test_settings):
        prefs = UserPreferences(
            location="Bangalore",
            budget=BudgetTier.MEDIUM,
            min_rating=0,
            top_k=1,
        )
        mock = MockLLMClient(
            response=_llm_json(
                [
                    {"restaurant_id": "r2", "rank": 1, "explanation": "First"},
                    {"restaurant_id": "r6", "rank": 2, "explanation": "Second"},
                ]
            )
        )
        recommender = Recommender(settings=test_settings, llm_client=mock)
        response = recommender.recommend(prefs, restaurants=sample_restaurants)
        assert len(response.recommendations) <= 1

    def test_empty_filter_raises(self, sample_restaurants, test_settings):
        prefs = UserPreferences(
            location="Mumbai",
            budget=BudgetTier.MEDIUM,
        )
        recommender = Recommender(settings=test_settings, llm_client=MockLLMClient())
        with pytest.raises(NoMatchingRestaurantsError):
            recommender.recommend(prefs, restaurants=sample_restaurants)

    def test_empty_filter_no_llm_call(self, sample_restaurants, test_settings):
        mock = MockLLMClient()
        recommender = Recommender(settings=test_settings, llm_client=mock)
        prefs = UserPreferences(location="Mumbai", budget=BudgetTier.LOW)
        with pytest.raises(NoMatchingRestaurantsError):
            recommender.recommend(prefs, restaurants=sample_restaurants)
        assert len(mock.calls) == 0

    def test_degraded_mode_on_llm_failure(self, sample_restaurants, bangalore_medium_prefs, test_settings):
        mock = MockLLMClient(raise_error=LLMError("Service down"))
        recommender = Recommender(settings=test_settings, llm_client=mock)
        response = recommender.recommend(
            bangalore_medium_prefs, restaurants=sample_restaurants
        )
        assert response.meta.degraded is True
        assert len(response.recommendations) >= 1
        assert response.recommendations[0].restaurant_id == "r2"

    def test_degraded_when_llm_returns_only_invalid_ids(
        self, sample_restaurants, bangalore_medium_prefs, test_settings
    ):
        mock = MockLLMClient(
            response=_llm_json(
                [{"restaurant_id": "invalid", "rank": 1, "explanation": "Nope"}]
            )
        )
        recommender = Recommender(settings=test_settings, llm_client=mock)
        response = recommender.recommend(
            bangalore_medium_prefs, restaurants=sample_restaurants
        )
        assert response.meta.degraded is True
        assert len(response.recommendations) >= 1

    def test_auto_mock_client_integration(
        self, sample_restaurants, test_settings
    ):
        prefs = UserPreferences(
            location="Bangalore",
            budget=BudgetTier.HIGH,
            cuisines=["Italian"],
        )
        mock = MockLLMClient()
        recommender = Recommender(settings=test_settings, llm_client=mock)
        response = recommender.recommend(prefs, restaurants=sample_restaurants)
        assert response.recommendations
        assert all(r.explanation for r in response.recommendations)

    def test_all_output_ids_in_candidate_set(
        self, sample_restaurants, bangalore_medium_prefs, test_settings, mock_llm_r2_only
    ):
        recommender = Recommender(settings=test_settings, llm_client=mock_llm_r2_only)
        response = recommender.recommend(
            bangalore_medium_prefs, restaurants=sample_restaurants
        )
        allowed = {"r2"}
        for item in response.recommendations:
            assert item.restaurant_id in allowed
