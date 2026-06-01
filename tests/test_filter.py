"""Phase 2 filter service and validation tests."""

import pytest

from models.preferences import BudgetTier, UserPreferences
from models.restaurant import RestaurantRecord
from services.filter import filter_restaurants
from services.validation import PreferenceValidationError, validate_and_normalize_preferences


class TestValidation:
    def test_rejects_empty_location(self, bangalore_medium_prefs):
        prefs = bangalore_medium_prefs.model_copy(update={"location": "   "})
        with pytest.raises(PreferenceValidationError, match="location"):
            validate_and_normalize_preferences(prefs)

    def test_rejects_invalid_min_rating(self, bangalore_medium_prefs):
        prefs = bangalore_medium_prefs.model_copy(update={"min_rating": 6.0})
        with pytest.raises(PreferenceValidationError, match="rating"):
            validate_and_normalize_preferences(prefs)

    def test_rejects_zero_top_k(self, bangalore_medium_prefs):
        prefs = bangalore_medium_prefs.model_copy(update={"top_k": 0})
        with pytest.raises(PreferenceValidationError, match="recommendation"):
            validate_and_normalize_preferences(prefs)

    def test_clamps_top_k_to_settings(self, bangalore_medium_prefs, test_settings):
        prefs = bangalore_medium_prefs.model_copy(update={"top_k": 100})
        normalized = validate_and_normalize_preferences(prefs, test_settings)
        assert normalized.top_k == test_settings.llm_top_k

    def test_dedupes_cuisines(self, bangalore_medium_prefs):
        prefs = bangalore_medium_prefs.model_copy(
            update={"cuisines": ["Italian", "italian", "Cafe"]}
        )
        normalized = validate_and_normalize_preferences(prefs)
        assert len(normalized.cuisines) == 2

    def test_trims_location(self, bangalore_medium_prefs):
        prefs = bangalore_medium_prefs.model_copy(update={"location": "  Bangalore  "})
        normalized = validate_and_normalize_preferences(prefs)
        assert normalized.location == "Bangalore"


class TestLocationFilter:
    def test_matches_city_case_insensitive(self, sample_restaurants, test_settings):
        prefs = UserPreferences(location="bangalore", budget=BudgetTier.LOW)
        result = filter_restaurants(
            sample_restaurants, prefs, test_settings, validate=False
        )
        names = {r.name for r in result.candidates}
        assert "Budget Cafe" in names
        assert "Delhi Diner" not in names

    def test_bengaluru_alias(self, sample_restaurants, test_settings):
        prefs = UserPreferences(location="Bengaluru", budget=BudgetTier.MEDIUM)
        result = filter_restaurants(
            sample_restaurants, prefs, test_settings, validate=False
        )
        assert any(r.city == "Bangalore" for r in result.candidates)

    def test_unknown_city_empty(self, sample_restaurants, test_settings):
        prefs = UserPreferences(location="Mumbai", budget=BudgetTier.MEDIUM)
        result = filter_restaurants(
            sample_restaurants, prefs, test_settings, validate=False
        )
        assert result.is_empty
        assert result.message is not None
        assert "location" in result.filters_applied


class TestBudgetFilter:
    def test_budget_medium(self, sample_restaurants, test_settings):
        prefs = UserPreferences(location="Bangalore", budget=BudgetTier.MEDIUM)
        result = filter_restaurants(
            sample_restaurants, prefs, test_settings, validate=False
        )
        for r in result.candidates:
            assert r.budget_tier == "medium"

    def test_excludes_unknown_budget_tier(self, sample_restaurants, test_settings):
        prefs = UserPreferences(
            location="Bangalore",
            budget=BudgetTier.MEDIUM,
            cuisines=["Chinese"],
        )
        result = filter_restaurants(
            sample_restaurants, prefs, test_settings, validate=False
        )
        assert all(r.name != "Unknown Budget Spot" for r in result.candidates)


class TestCuisineFilter:
    def test_any_cuisine_or_semantics(self, sample_restaurants, test_settings):
        prefs = UserPreferences(
            location="Bangalore",
            budget=BudgetTier.HIGH,
            cuisines=["Italian", "Chinese"],
        )
        result = filter_restaurants(
            sample_restaurants, prefs, test_settings, validate=False
        )
        names = {r.name for r in result.candidates}
        assert "Truffles" in names

    def test_empty_cuisines_skips_cuisine_filter(self, sample_restaurants, test_settings):
        prefs = UserPreferences(location="Delhi", budget=BudgetTier.MEDIUM, cuisines=[])
        result = filter_restaurants(
            sample_restaurants, prefs, test_settings, validate=False
        )
        assert "cuisine" not in result.filters_applied
        assert len(result.candidates) >= 2

    def test_case_insensitive_cuisine(self, sample_restaurants, test_settings):
        prefs = UserPreferences(
            location="Bangalore",
            budget=BudgetTier.HIGH,
            cuisines=["italian"],
        )
        result = filter_restaurants(
            sample_restaurants, prefs, test_settings, validate=False
        )
        assert any(r.name == "Truffles" for r in result.candidates)

    def test_no_cuisine_match_empty(self, sample_restaurants, test_settings):
        prefs = UserPreferences(
            location="Bangalore",
            budget=BudgetTier.LOW,
            cuisines=["Mexican"],
        )
        result = filter_restaurants(
            sample_restaurants, prefs, test_settings, validate=False
        )
        assert result.is_empty


class TestRatingFilter:
    def test_min_rating_excludes_low_and_null(self, sample_restaurants, test_settings):
        prefs = UserPreferences(
            location="Bangalore",
            budget=BudgetTier.MEDIUM,
            min_rating=4.0,
        )
        result = filter_restaurants(
            sample_restaurants, prefs, test_settings, validate=False
        )
        names = {r.name for r in result.candidates}
        assert "Budget Cafe" not in names
        assert "New Place" not in names
        assert "Meghana Foods" in names

    def test_min_rating_zero_includes_null_rating(self, sample_restaurants, test_settings):
        prefs = UserPreferences(
            location="Bangalore",
            budget=BudgetTier.MEDIUM,
            min_rating=0,
        )
        result = filter_restaurants(
            sample_restaurants, prefs, test_settings, validate=False
        )
        assert any(r.name == "New Place" for r in result.candidates)


class TestAdditionalPreferences:
    def test_keyword_in_highlights(self, sample_restaurants, test_settings):
        prefs = UserPreferences(
            location="Bangalore",
            budget=BudgetTier.HIGH,
            additional_preferences=["family-friendly"],
        )
        result = filter_restaurants(
            sample_restaurants, prefs, test_settings, validate=False
        )
        assert all(r.name == "Truffles" for r in result.candidates)

    def test_fallback_search_without_highlights(self, sample_restaurants, test_settings):
        prefs = UserPreferences(
            location="Bangalore",
            budget=BudgetTier.LOW,
            additional_preferences=["cafe"],
        )
        result = filter_restaurants(
            sample_restaurants, prefs, test_settings, validate=False
        )
        assert any(r.name == "Budget Cafe" for r in result.candidates)

    def test_strict_additional_empty(self, sample_restaurants, test_settings):
        prefs = UserPreferences(
            location="Delhi",
            budget=BudgetTier.HIGH,
            additional_preferences=["Michelin"],
        )
        result = filter_restaurants(
            sample_restaurants, prefs, test_settings, validate=False
        )
        assert result.is_empty


class TestCapAndSort:
    def test_caps_at_llm_max_candidates(self, test_settings):
        restaurants = [
            RestaurantRecord(
                id=f"m{i}",
                name=f"Medium Spot {i}",
                city="Bangalore",
                cuisines=["Cafe"],
                rating=4.0 + i * 0.1,
                budget_tier="medium",
            )
            for i in range(5)
        ]
        prefs = UserPreferences(location="Bangalore", budget=BudgetTier.MEDIUM)
        result = filter_restaurants(restaurants, prefs, test_settings, validate=False)
        assert len(result.candidates) == test_settings.llm_max_candidates
        assert result.capped is True
        assert result.total_matches == 5

    def test_sorted_by_rating_desc(self, sample_restaurants, test_settings):
        prefs = UserPreferences(
            location="Delhi",
            budget=BudgetTier.MEDIUM,
            cuisines=[],
            min_rating=0,
        )
        result = filter_restaurants(
            sample_restaurants, prefs, test_settings, validate=False
        )
        ratings = [r.rating for r in result.candidates if r.rating is not None]
        assert ratings == sorted(ratings, reverse=True)

    def test_combined_filters(self, sample_restaurants, bangalore_medium_prefs, test_settings):
        result = filter_restaurants(
            sample_restaurants, bangalore_medium_prefs, test_settings
        )
        assert len(result.candidates) == 1
        assert result.candidates[0].name == "Meghana Foods"
        assert "location" in result.filters_applied
        assert "cuisine" in result.filters_applied
        assert "min_rating" in result.filters_applied

    def test_zero_matches_no_side_effects(self, sample_restaurants, test_settings):
        prefs = UserPreferences(
            location="Bangalore",
            budget=BudgetTier.HIGH,
            cuisines=["Mexican"],
            min_rating=5.0,
        )
        result = filter_restaurants(
            sample_restaurants, prefs, test_settings, validate=False
        )
        assert result.candidates == []
        assert result.total_matches == 0

    def test_candidate_count_never_exceeds_pool(self, sample_restaurants, test_settings):
        prefs = UserPreferences(location="Bangalore", budget=BudgetTier.MEDIUM)
        result = filter_restaurants(
            sample_restaurants, prefs, test_settings, validate=False
        )
        assert len(result.candidates) <= len(sample_restaurants)
        assert len(result.candidates) <= test_settings.llm_max_candidates
