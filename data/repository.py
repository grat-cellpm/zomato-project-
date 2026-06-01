from __future__ import annotations

import logging
from pathlib import Path

import pandas as pd

from config.settings import PROJECT_ROOT, Settings, get_settings
from models.restaurant import RestaurantRecord

logger = logging.getLogger(__name__)


class RestaurantRepository:
    """In-memory restaurant store loaded from processed Parquet (MVP)."""

    def __init__(self) -> None:
        self._records: list[RestaurantRecord] = []
        self._by_id: dict[str, RestaurantRecord] = {}
        self._loaded = False
        self._source_path: Path | None = None

    @property
    def is_loaded(self) -> bool:
        return self._loaded

    @property
    def count(self) -> int:
        return len(self._records)

    @property
    def source_path(self) -> Path | None:
        return self._source_path

    def load(self, path: Path | None = None, settings: Settings | None = None) -> int:
        settings = settings or get_settings()
        data_path = path or settings.processed_data_path
        if not data_path.is_absolute():
            data_path = PROJECT_ROOT / data_path

        if not data_path.exists():
            raise FileNotFoundError(
                f"Processed data not found at {data_path}. "
                "Run: python -m data.ingestion"
            )

        df = pd.read_parquet(data_path)
        records: list[RestaurantRecord] = []
        for _, row in df.iterrows():
            cuisines = row.get("cuisines", [])
            if hasattr(cuisines, "tolist"):
                cuisines = cuisines.tolist()
            if isinstance(cuisines, str):
                cuisines = [cuisines]
            highlights = row.get("highlights", [])
            if hasattr(highlights, "tolist"):
                highlights = highlights.tolist()
            if isinstance(highlights, str):
                highlights = [highlights]

            records.append(
                RestaurantRecord(
                    id=str(row["id"]),
                    name=str(row["name"]),
                    location=str(row.get("location", "") or ""),
                    city=str(row.get("city", "") or ""),
                    cuisines=list(cuisines) if cuisines is not None else [],
                    rating=float(row["rating"]) if pd.notna(row.get("rating")) else None,
                    cost_for_two=int(row["cost_for_two"])
                    if pd.notna(row.get("cost_for_two"))
                    else None,
                    budget_tier=row.get("budget_tier", "unknown") or "unknown",
                    address=str(row.get("address", "") or ""),
                    highlights=list(highlights) if highlights is not None else [],
                )
            )

        self._records = records
        self._by_id = {r.id: r for r in records}
        self._loaded = True
        self._source_path = data_path
        logger.info("Loaded %d restaurants from %s", len(records), data_path)
        return len(records)

    def get_all(self) -> list[RestaurantRecord]:
        if not self._loaded:
            raise RuntimeError("Repository not loaded. Call load() first.")
        return list(self._records)

    def get_by_id(self, restaurant_id: str) -> RestaurantRecord | None:
        if not self._loaded:
            raise RuntimeError("Repository not loaded. Call load() first.")
        return self._by_id.get(restaurant_id)

    def load_from_records(self, records: list[RestaurantRecord]) -> int:
        """Load from in-memory list (tests / API fixtures)."""
        self._records = list(records)
        self._by_id = {r.id: r for r in records}
        self._loaded = True
        self._source_path = None
        logger.info("Loaded %d restaurants from in-memory records", len(records))
        return len(records)

    def clear(self) -> None:
        self._records = []
        self._by_id = {}
        self._loaded = False
        self._source_path = None


# Module-level singleton for app use
_repository: RestaurantRepository | None = None


def get_repository() -> RestaurantRepository:
    global _repository
    if _repository is None:
        _repository = RestaurantRepository()
    return _repository
