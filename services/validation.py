"""User preference validation and normalization (Phase 2)."""

from __future__ import annotations

import re
from models.preferences import UserPreferences
from config.settings import Settings, get_settings

MAX_ADDITIONAL_PREF_LEN = 200
MAX_LOCATION_LEN = 100


class PreferenceValidationError(ValueError):
    """Raised when user preferences fail business validation."""

    def __init__(self, message: str, field: str | None = None) -> None:
        self.field = field
        super().__init__(message)


def sanitize_text(text: str) -> str:
    """
    Sanitize user text input to mitigate prompt injection (SEC-001, SEC-002).
    Removes control characters, swaps markdown formatting characters (backticks/braces),
    and filters out high-risk injection phrases case-insensitively.
    """
    if not text:
        return ""
    
    # 1. Remove non-printable control characters
    text = "".join(ch for ch in text if ch.isprintable() or ch in "\n\r\t")
    
    # 2. Prevent structural escaping in prompt templates
    text = text.replace("`", "'").replace("{", "(").replace("}", ")")
    
    # 3. Clean common prompt-injection phrasing
    injection_patterns = [
        r"ignore\s+(?:previous|all|above)?\s*instructions",
        r"forget\s+(?:previous|all)?\s*instructions",
        r"forget\s+everything",
        r"system\s+prompt",
        r"you\s+are\s+now",
        r"instead,\s*output",
        r"instead\s+output",
    ]
    for pattern in injection_patterns:
        text = re.sub(pattern, "[removed]", text, flags=re.IGNORECASE)
        
    return text.strip()


def validate_and_normalize_preferences(
    preferences: UserPreferences,
    settings: Settings | None = None,
) -> UserPreferences:
    """
    Validate and return a normalized copy of preferences.
    Raises PreferenceValidationError on invalid input (INP-* edge cases).
    """
    settings = settings or get_settings()
    data = preferences.model_dump()

    raw_location = (data.get("location") or "").strip()
    if not raw_location:
        raise PreferenceValidationError(
            "Please enter a city or location.",
            field="location",
        )
    
    # Sanitize and truncate location
    location = sanitize_text(raw_location)
    if len(location) > MAX_LOCATION_LEN:
        location = location[:MAX_LOCATION_LEN]

    min_rating = float(data.get("min_rating", 0.0))
    if min_rating < 0 or min_rating > 5:
        raise PreferenceValidationError(
            "Minimum rating must be between 0 and 5.",
            field="min_rating",
        )

    top_k = int(data.get("top_k", settings.llm_top_k))
    if top_k < 1:
        raise PreferenceValidationError(
            "Show at least 1 recommendation.",
            field="top_k",
        )
    top_k = min(top_k, settings.llm_top_k)

    cuisines = data.get("cuisines") or []
    seen: set[str] = set()
    deduped_cuisines: list[str] = []
    for c in cuisines:
        c = sanitize_text(str(c))
        if not c:
            continue
        key = c.lower()
        if key not in seen:
            seen.add(key)
            deduped_cuisines.append(c)

    additional = data.get("additional_preferences") or []
    normalized_additional: list[str] = []
    for pref in additional:
        pref = sanitize_text(str(pref))
        if not pref:
            continue
        if len(pref) > MAX_ADDITIONAL_PREF_LEN:
            pref = pref[:MAX_ADDITIONAL_PREF_LEN]
        normalized_additional.append(pref)

    return UserPreferences(
        location=location,
        budget=preferences.budget,
        cuisines=deduped_cuisines,
        min_rating=min_rating,
        additional_preferences=normalized_additional,
        top_k=top_k,
    )

