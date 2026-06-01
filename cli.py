"""Terminal demo for recommendations (Phase 4 optional)."""

from __future__ import annotations

import argparse
import json
import sys

from config.logging_config import setup_logging
from config.settings import get_settings
from models.preferences import BudgetTier, UserPreferences
from services.llm import LLMConfigurationError, LLMError
from services.recommender import NoMatchingRestaurantsError, Recommender


def main() -> None:
    setup_logging()
    parser = argparse.ArgumentParser(description="Zomato AI restaurant recommendations")
    parser.add_argument("--location", default="Bangalore")
    parser.add_argument("--budget", choices=["low", "medium", "high"], default="medium")
    parser.add_argument("--cuisines", default="North Indian", help="Comma-separated")
    parser.add_argument("--min-rating", type=float, default=4.0)
    parser.add_argument("--top-k", type=int, default=3)
    args = parser.parse_args()

    cuisines = [c.strip() for c in args.cuisines.split(",") if c.strip()]
    prefs = UserPreferences(
        location=args.location,
        budget=BudgetTier(args.budget),
        cuisines=cuisines,
        min_rating=args.min_rating,
        top_k=args.top_k,
    )

    settings = get_settings()
    print(f"Using LLM provider: {settings.llm_provider} ({settings.llm_model})")

    try:
        response = Recommender(settings=settings).recommend(prefs)
    except NoMatchingRestaurantsError as exc:
        print(json.dumps({"error": exc.message, "filters": exc.filters_applied}, indent=2))
        sys.exit(1)
    except (LLMConfigurationError, LLMError) as exc:
        print(json.dumps({"error": str(exc)}, indent=2))
        sys.exit(2)

    print(json.dumps(response.model_dump(), indent=2))


if __name__ == "__main__":
    main()
