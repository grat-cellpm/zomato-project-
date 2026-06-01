import json

import pytest

from models.preferences import BudgetTier, UserPreferences
from models.recommendation import LLMOutputSchema
from models.restaurant import RestaurantRecord
from services.parser import (
    build_degraded_recommendations,
    extract_json_text,
    merge_recommendations,
    parse_llm_response,
    template_explanation,
)


def test_extract_json_from_markdown_fence():
    raw = '```json\n{"summary": "hi", "recommendations": []}\n```'
    assert '"summary"' in extract_json_text(raw)


def test_parse_drops_invalid_ids():
    raw = json.dumps(
        {
            "summary": "Test",
            "recommendations": [
                {"restaurant_id": "fake", "rank": 1, "explanation": "bad"},
                {"restaurant_id": "r2", "rank": 2, "explanation": "good"},
            ],
        }
    )
    parsed = parse_llm_response(raw, {"r2"})
    assert len(parsed.recommendations) == 1
    assert parsed.recommendations[0].restaurant_id == "r2"


def test_parse_dedupes_duplicate_ids():
    raw = json.dumps(
        {
            "summary": "Test",
            "recommendations": [
                {"restaurant_id": "r1", "rank": 2, "explanation": "second"},
                {"restaurant_id": "r1", "rank": 1, "explanation": "first"},
            ],
        }
    )
    parsed = parse_llm_response(raw, {"r1"})
    assert len(parsed.recommendations) == 1


def test_parse_invalid_json_raises():
    with pytest.raises(ValueError, match="Invalid JSON"):
        parse_llm_response("not json", {"r1"})


def test_merge_uses_repository_fields_not_llm():
    restaurant = RestaurantRecord(
        id="r1",
        name="Real Name",
        city="Bangalore",
        cuisines=["Italian"],
        rating=4.5,
        cost_for_two=999,
    )
    llm_output = LLMOutputSchema.model_validate(
        {
            "summary": "Great picks",
            "recommendations": [
                {"restaurant_id": "r1", "rank": 1, "explanation": "Fits Italian craving."}
            ],
        }
    )
    prefs = UserPreferences(location="Bangalore", budget=BudgetTier.MEDIUM)
    items = merge_recommendations(llm_output, {"r1": restaurant}, prefs, top_k=5)
    assert items[0].name == "Real Name"
    assert items[0].estimated_cost == 999
    assert items[0].explanation == "Fits Italian craving."


def test_merge_fills_empty_explanation():
    restaurant = RestaurantRecord(id="r1", name="Cafe", city="Bangalore", cuisines=["Cafe"])
    llm_output = LLMOutputSchema.model_validate(
        {
            "recommendations": [{"restaurant_id": "r1", "rank": 1, "explanation": "  "}]
        }
    )
    prefs = UserPreferences(location="Bangalore", budget=BudgetTier.LOW, cuisines=["Cafe"])
    items = merge_recommendations(llm_output, {"r1": restaurant}, prefs, top_k=1)
    assert items[0].explanation
    assert "Bangalore" in items[0].explanation


def test_template_explanation():
    r = RestaurantRecord(id="r1", name="X", city="Delhi", cuisines=["North Indian"], rating=4.2)
    prefs = UserPreferences(location="Delhi", budget=BudgetTier.MEDIUM, cuisines=["North Indian"])
    text = template_explanation(r, prefs)
    assert "Delhi" in text
    assert "medium" in text


def test_degraded_recommendations_count():
    candidates = [
        RestaurantRecord(id=f"r{i}", name=f"R{i}", city="Bangalore", budget_tier="medium")
        for i in range(4)
    ]
    prefs = UserPreferences(location="Bangalore", budget=BudgetTier.MEDIUM, top_k=2)
    items = build_degraded_recommendations(candidates, prefs, top_k=2)
    assert len(items) == 2
    assert items[0].rank == 1
