"""CLI demo: run recommendation pipeline (Phase 3)."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config.logging_config import setup_logging
from models.preferences import BudgetTier, UserPreferences
from services.recommender import NoMatchingRestaurantsError, Recommender


def main() -> None:
    setup_logging()
    prefs = UserPreferences(
        location="Bangalore",
        budget=BudgetTier.MEDIUM,
        cuisines=["North Indian"],
        min_rating=4.0,
        top_k=3,
    )
    try:
        response = Recommender().recommend(prefs)
    except NoMatchingRestaurantsError as exc:
        print(json.dumps({"error": exc.message, "filters_applied": exc.filters_applied}, indent=2))
        sys.exit(1)

    print(json.dumps(response.model_dump(), indent=2))


if __name__ == "__main__":
    main()
