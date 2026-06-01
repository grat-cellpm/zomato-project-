"""
Parse and validate LLM JSON output; merge with restaurant records (Phase 3).
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any

from pydantic import ValidationError

from models.preferences import UserPreferences
from models.recommendation import (
    LLMOutputSchema,
    LLMRecommendationRaw,
    RecommendationItem,
)
from models.restaurant import RestaurantRecord

logger = logging.getLogger(__name__)


def extract_json_text(raw: str) -> str:
    """Strip markdown fences and isolate JSON object (LLM-006)."""
    text = raw.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
        text = text.strip()

    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        return text[start : end + 1]
    return text


def parse_llm_response(raw: str, allowed_ids: set[str]) -> LLMOutputSchema:
    """Parse LLM text into schema; drop invalid restaurant IDs (PAR-001)."""
    json_text = extract_json_text(raw)
    try:
        data: Any = json.loads(json_text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON from LLM: {exc}") from exc

    try:
        parsed = LLMOutputSchema.model_validate(data)
    except ValidationError as exc:
        raise ValueError(f"LLM JSON schema validation failed: {exc}") from exc

    seen: set[str] = set()
    valid_recs: list[LLMRecommendationRaw] = []

    for rec in sorted(parsed.recommendations, key=lambda r: r.rank):
        rid = rec.restaurant_id
        if rid not in allowed_ids:
            logger.warning("Dropping hallucinated restaurant_id: %s", rid)
            continue
        if rid in seen:
            logger.warning("Dropping duplicate restaurant_id: %s", rid)
            continue
        seen.add(rid)
        explanation = rec.explanation.strip() if rec.explanation else ""
        valid_recs.append(
            LLMRecommendationRaw(
                restaurant_id=rid,
                rank=rec.rank,
                explanation=explanation,
            )
        )

    return LLMOutputSchema(summary=parsed.summary, recommendations=valid_recs)


def template_explanation(restaurant: RestaurantRecord, preferences: UserPreferences) -> str:
    """Degraded-mode explanation (LLM-012)."""
    cuisine = (
        preferences.cuisines[0]
        if preferences.cuisines
        else (restaurant.cuisines[0] if restaurant.cuisines else "your preferred")
    )
    rating_part = (
        f" with a {restaurant.rating:.1f} rating"
        if restaurant.rating is not None
        else ""
    )
    return (
        f"Highly rated match for {cuisine} cuisine in {preferences.location}"
        f"{rating_part}, within your {preferences.budget.value} budget."
    )


def template_summary(preferences: UserPreferences, count: int) -> str:
    return (
        f"Top {count} restaurant{'s' if count != 1 else ''} in {preferences.location} "
        f"matching your {preferences.budget.value} budget preferences."
    )


def merge_recommendations(
    llm_output: LLMOutputSchema,
    candidates_by_id: dict[str, RestaurantRecord],
    preferences: UserPreferences,
    top_k: int,
) -> list[RecommendationItem]:
    """Enrich validated LLM rows with repository fields (PAR-007)."""
    items: list[RecommendationItem] = []
    for rec in llm_output.recommendations[:top_k]:
        restaurant = candidates_by_id.get(rec.restaurant_id)
        if restaurant is None:
            logger.error("Data integrity bug: restaurant_id valid but repo lookup fails for %s (PAR-003)", rec.restaurant_id)
            continue
        explanation = rec.explanation.strip()
        if not explanation:
            explanation = template_explanation(restaurant, preferences)
        items.append(
            RecommendationItem(
                rank=len(items) + 1,
                restaurant_id=restaurant.id,
                name=restaurant.name,
                cuisines=list(restaurant.cuisines),
                rating=restaurant.rating,
                estimated_cost=restaurant.cost_for_two,
                explanation=explanation,
            )
        )
    return items


def build_degraded_recommendations(
    candidates: list[RestaurantRecord],
    preferences: UserPreferences,
    top_k: int,
) -> list[RecommendationItem]:
    """Fallback ranking without LLM (LLM-012)."""
    items: list[RecommendationItem] = []
    for restaurant in candidates[:top_k]:
        items.append(
            RecommendationItem(
                rank=len(items) + 1,
                restaurant_id=restaurant.id,
                name=restaurant.name,
                cuisines=list(restaurant.cuisines),
                rating=restaurant.rating,
                estimated_cost=restaurant.cost_for_two,
                explanation=template_explanation(restaurant, preferences),
            )
        )
    return items
