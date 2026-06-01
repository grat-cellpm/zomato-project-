"""
Prompt builder for LLM ranking and explanations (Phase 3).
"""

from __future__ import annotations

import json

from models.preferences import UserPreferences
from models.restaurant import RestaurantRecord


SYSTEM_PROMPT = """You are a restaurant recommendation assistant for a Zomato-style app.

RULES (strict):
1. Use ONLY restaurants from the CANDIDATES JSON below. Never invent restaurants or IDs.
2. Return ONLY valid JSON matching the schema — no markdown, no extra text.
3. Rank by best fit for the user's preferences (location, budget, cuisine, rating, extras).
4. Write concise, specific explanations tied to the user's stated preferences.
5. Include at most {top_k} recommendations.

OUTPUT JSON SCHEMA:
{{
  "summary": "one short paragraph overview",
  "recommendations": [
    {{
      "restaurant_id": "<id from candidates>",
      "rank": 1,
      "explanation": "why this fits the user"
    }}
  ]
}}"""


def _candidate_payload(restaurant: RestaurantRecord) -> dict:
    return {
        "restaurant_id": restaurant.id,
        "name": restaurant.name,
        "city": restaurant.city,
        "location": restaurant.location,
        "cuisines": restaurant.cuisines,
        "rating": restaurant.rating,
        "cost_for_two": restaurant.cost_for_two,
        "budget_tier": restaurant.budget_tier,
        "highlights": restaurant.highlights,
    }


def _preferences_payload(preferences: UserPreferences) -> dict:
    return {
        "location": preferences.location,
        "budget": preferences.budget.value,
        "cuisines": preferences.cuisines,
        "min_rating": preferences.min_rating,
        "additional_preferences": preferences.additional_preferences,
        "top_k": preferences.top_k,
    }


def build_messages(
    preferences: UserPreferences,
    candidates: list[RestaurantRecord],
    top_k: int | None = None,
) -> list[dict[str, str]]:
    """Build chat messages for the LLM provider."""
    k = top_k or preferences.top_k
    candidate_block = [_candidate_payload(r) for r in candidates]

    system = SYSTEM_PROMPT.format(top_k=k)
    user_content = (
        "USER PREFERENCES:\n"
        f"{json.dumps(_preferences_payload(preferences), indent=2)}\n\n"
        f"CANDIDATES ({len(candidate_block)} restaurants):\n"
        f"{json.dumps(candidate_block, indent=2)}\n\n"
        f"Rank the top {k} restaurants and explain each choice."
    )

    return [
        {"role": "system", "content": system},
        {"role": "user", "content": user_content},
    ]
