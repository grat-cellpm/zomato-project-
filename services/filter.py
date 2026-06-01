"""
Restaurant filter service: preferences -> bounded candidate list (Phase 2).
No LLM calls — empty results return FilterResult with message metadata.
"""

from __future__ import annotations

import logging
import unicodedata
from typing import Iterable

from config.settings import Settings, get_settings
from models.filter_result import FilterResult
from models.preferences import BudgetTier, UserPreferences
from models.restaurant import RestaurantRecord
from services.validation import validate_and_normalize_preferences

logger = logging.getLogger(__name__)

_EMPTY_MESSAGE = (
    "No restaurants match your preferences. "
    "Try a broader budget, different cuisine, or lower minimum rating."
)

# Log once per process when additional-prefs search falls back past highlights
_additional_fallback_logged = False


def _normalize_unicode(text: str) -> str:
    return unicodedata.normalize("NFKC", text).strip()


def _canonical_city(name: str, settings: Settings) -> str:
    """Normalize city/location for matching (aliases + case)."""
    text = _normalize_unicode(name)
    if not text:
        return ""
    key = text.lower()
    return settings.city_aliases.get(key, text)


def _location_matches(restaurant: RestaurantRecord, user_location: str, settings: Settings) -> bool:
    """Case-insensitive match on city or location (FIL-013, INP-015)."""
    user_canonical = _canonical_city(user_location, settings).lower()
    user_raw = _normalize_unicode(user_location).lower()

    city = _canonical_city(restaurant.city, settings).lower() if restaurant.city else ""
    locality = _normalize_unicode(restaurant.location).lower() if restaurant.location else ""

    if not user_canonical and not user_raw:
        return False

    # Exact city match (preferred, FIL-014)
    if city and (city == user_canonical or city == user_raw):
        return True

    # Exact locality match
    if locality and (locality == user_canonical or locality == user_raw):
        return True

    # User searched locality appears in restaurant locality
    if locality and user_raw and user_raw in locality:
        return True

    # City contains user search only if equal length ratio avoids "del" -> "delhi" false positives:
    # require user term length >= 3 and match full city or full word boundary
    if city and user_raw and len(user_raw) >= 3:
        if city == user_raw or user_canonical == city:
            return True
        if f" {user_raw} " in f" {city} ":
            return True

    return False


def _budget_matches(restaurant: RestaurantRecord, budget: BudgetTier) -> bool:
    """Match budget tier; exclude unknown tiers (FIL-005)."""
    if restaurant.budget_tier == "unknown":
        return False
    return restaurant.budget_tier == budget.value


def _cuisine_matches(restaurant: RestaurantRecord, user_cuisines: list[str]) -> bool:
    """OR semantics: any user cuisine matches any restaurant cuisine (FIL-006, FIL-008)."""
    if not user_cuisines:
        return True

    restaurant_lower = {c.strip().lower() for c in restaurant.cuisines if c.strip()}
    if not restaurant_lower:
        return False

    for user_c in user_cuisines:
        user_lower = user_c.strip().lower()
        if not user_lower:
            continue
        if user_lower in restaurant_lower:
            return True
    return False


def _rating_matches(restaurant: RestaurantRecord, min_rating: float) -> bool:
    """FIL-015: null rating excluded when min_rating > 0."""
    if min_rating <= 0:
        return True
    if restaurant.rating is None:
        return False
    return restaurant.rating >= min_rating


def _searchable_text(restaurant: RestaurantRecord) -> str:
    parts = [
        restaurant.name,
        restaurant.address,
        restaurant.location,
        restaurant.city,
        " ".join(restaurant.cuisines),
        " ".join(restaurant.highlights),
    ]
    return " ".join(p for p in parts if p).lower()


def _additional_pref_matches(restaurant: RestaurantRecord, preferences: list[str]) -> bool:
    """
    AND semantics: every additional preference keyword must appear in searchable text.
    FIL-011: uses highlights; falls back to name/address/cuisines when highlights empty.
    """
    global _additional_fallback_logged

    if not preferences:
        return True

    text = _searchable_text(restaurant)
    if not restaurant.highlights and not _additional_fallback_logged:
        logger.debug(
            "Additional preferences: searching name/address/cuisines for '%s' (no highlights)",
            restaurant.name,
        )
        _additional_fallback_logged = True

    for pref in preferences:
        keywords = [k.strip().lower() for k in pref.replace(",", " ").split() if k.strip()]
        if not keywords:
            continue
        if not any(kw in text for kw in keywords):
            return False
    return True


def _apply_filters(
    restaurants: Iterable[RestaurantRecord],
    preferences: UserPreferences,
    settings: Settings,
) -> tuple[list[RestaurantRecord], list[str]]:
    filters_applied: list[str] = ["location", "budget"]

    if preferences.cuisines:
        filters_applied.append("cuisine")
    if preferences.min_rating > 0:
        filters_applied.append("min_rating")
    if preferences.additional_preferences:
        filters_applied.append("additional_preferences")

    matched: list[RestaurantRecord] = []
    for restaurant in restaurants:
        if not _location_matches(restaurant, preferences.location, settings):
            continue
        if not _budget_matches(restaurant, preferences.budget):
            continue
        if not _cuisine_matches(restaurant, preferences.cuisines):
            continue
        if not _rating_matches(restaurant, preferences.min_rating):
            continue
        if not _additional_pref_matches(restaurant, preferences.additional_preferences):
            continue
        matched.append(restaurant)

    return matched, filters_applied


def _sort_candidates(restaurants: list[RestaurantRecord]) -> list[RestaurantRecord]:
    """Rating descending; nulls last; tie-break by name (FIL-016)."""

    def sort_key(r: RestaurantRecord) -> tuple:
        rating = r.rating if r.rating is not None else -1.0
        name = r.name.lower()
        cost = r.cost_for_two if r.cost_for_two is not None else 999999
        return (-rating, cost, name)

    sorted_res = sorted(restaurants, key=sort_key)
    
    # Deduplicate by name
    seen_names = set()
    deduped = []
    for r in sorted_res:
        name_lower = r.name.strip().lower()
        if name_lower not in seen_names:
            seen_names.add(name_lower)
            deduped.append(r)
            
    return deduped


def filter_restaurants(
    restaurants: list[RestaurantRecord],
    preferences: UserPreferences,
    settings: Settings | None = None,
    *,
    validate: bool = True,
) -> FilterResult:
    """
    Filter restaurants by user preferences and return capped candidates for the LLM.

    Parameters
    ----------
    restaurants:
        Full list from RestaurantRepository.get_all().
    preferences:
        User preferences (validated/normalized when validate=True).
    validate:
        Run validate_and_normalize_preferences before filtering.
    """
    settings = settings or get_settings()

    if validate:
        preferences = validate_and_normalize_preferences(preferences, settings)

    matched, filters_applied = _apply_filters(restaurants, preferences, settings)
    total_matches = len(matched)

    if total_matches == 0:
        return FilterResult(
            candidates=[],
            filters_applied=filters_applied,
            total_matches=0,
            capped=False,
            message=_EMPTY_MESSAGE,
        )

    sorted_matches = _sort_candidates(matched)
    max_candidates = settings.llm_max_candidates
    capped = total_matches > max_candidates
    candidates = sorted_matches[:max_candidates]

    if capped:
        logger.info(
            "Filter capped candidates from %d to %d (LLM_MAX_CANDIDATES)",
            total_matches,
            max_candidates,
        )

    return FilterResult(
        candidates=candidates,
        filters_applied=filters_applied,
        total_matches=total_matches,
        capped=capped,
        message=None,
    )
