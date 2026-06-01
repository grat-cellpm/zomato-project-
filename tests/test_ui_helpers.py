"""Phase 4 UI helper tests."""

import pytest

from config.settings import Settings
from models.preferences import BudgetTier
from services.llm import LLMConfigurationError
from services.validation import PreferenceValidationError
from ui.helpers import (
    build_preferences,
    check_llm_ready,
    format_cost,
    format_rating,
    parse_cuisines_input,
)


def test_parse_cuisines_input():
    assert parse_cuisines_input("Italian, Cafe") == ["Italian", "Cafe"]
    assert parse_cuisines_input("") == []


def test_build_preferences_valid():
    prefs = build_preferences(
        location="Bangalore",
        budget_label="medium",
        cuisines_raw="North Indian, Biryani",
        min_rating=4.0,
        additional_raw="family-friendly",
        top_k=3,
    )
    assert prefs.location == "Bangalore"
    assert prefs.budget == BudgetTier.MEDIUM
    assert "North Indian" in prefs.cuisines


def test_build_preferences_invalid_budget():
    with pytest.raises(PreferenceValidationError):
        build_preferences(
            location="Delhi",
            budget_label="luxury",
            cuisines_raw="",
            min_rating=0,
            additional_raw="",
            top_k=5,
        )


def test_build_preferences_empty_location():
    with pytest.raises(PreferenceValidationError):
        build_preferences(
            location="   ",
            budget_label="low",
            cuisines_raw="",
            min_rating=0,
            additional_raw="",
            top_k=1,
        )


def test_check_llm_ready_groq_missing_key():
    settings = Settings(llm_provider="groq", groq_api_key=None, llm_api_key=None)
    ok, msg = check_llm_ready(settings)
    assert ok is False
    assert "GROQ_API_KEY" in (msg or "")


def test_check_llm_ready_groq_with_key():
    settings = Settings(llm_provider="groq", groq_api_key="test-key")
    ok, msg = check_llm_ready(settings)
    assert ok is True
    assert msg is None


def test_check_llm_ready_mock():
    settings = Settings(llm_provider="mock")
    ok, msg = check_llm_ready(settings)
    assert ok is True


def test_format_rating_and_cost():
    assert "4.5" in format_rating(4.5)
    assert format_rating(None) == "Not available"
    assert "₹" in format_cost(800)
    assert format_cost(None) == "Cost not available"
