"""Shared helpers for Streamlit UI and CLI (Phase 4)."""

from __future__ import annotations

from config.settings import Settings
from models.preferences import BudgetTier, UserPreferences
from models.recommendation import RecommendationItem
from services.llm import LLMConfigurationError
from services.validation import PreferenceValidationError, validate_and_normalize_preferences


def parse_cuisines_input(raw: str) -> list[str]:
    if not raw or not raw.strip():
        return []
    return [c.strip() for c in raw.replace("\n", ",").split(",") if c.strip()]


def parse_additional_prefs(raw: str) -> list[str]:
    if not raw or not raw.strip():
        return []
    return [p.strip() for p in raw.replace("\n", ",").split(",") if p.strip()]


def build_preferences(
    *,
    location: str,
    budget_label: str,
    cuisines_raw: str,
    min_rating: float,
    additional_raw: str,
    top_k: int,
) -> UserPreferences:
    budget_map = {
        "low": BudgetTier.LOW,
        "medium": BudgetTier.MEDIUM,
        "high": BudgetTier.HIGH,
    }
    budget = budget_map.get(budget_label.lower().strip())
    if budget is None:
        raise PreferenceValidationError(
            "Budget must be low, medium, or high.",
            field="budget",
        )
    prefs = UserPreferences(
        location=location,
        budget=budget,
        cuisines=parse_cuisines_input(cuisines_raw),
        min_rating=min_rating,
        additional_preferences=parse_additional_prefs(additional_raw),
        top_k=top_k,
    )
    return validate_and_normalize_preferences(prefs)


def check_llm_ready(settings: Settings) -> tuple[bool, str | None]:
    """Return (ok, error_message) for UI-012 / LLM-001."""
    provider = settings.llm_provider.lower().strip()
    if provider == "mock":
        return True, None
    if provider == "groq":
        if settings.effective_llm_api_key:
            return True, None
        return (
            False,
            "GROQ_API_KEY is missing. Add it to your `.env` file. "
            "Get a free key at https://console.groq.com/",
        )
    if provider == "openai":
        if settings.effective_llm_api_key:
            return True, None
        return False, "LLM_API_KEY is missing in `.env`."
    return False, f"Unsupported LLM_PROVIDER: {settings.llm_provider}"


def format_rating(rating: float | None) -> str:
    if rating is None:
        return "Not available"
    return f"{rating:.1f} / 5"


def format_cost(cost: int | None) -> str:
    if cost is None:
        return "Cost not available"
    return f"₹{cost:,} for two"


def format_cuisines(cuisines: list[str]) -> str:
    return ", ".join(cuisines) if cuisines else "—"
