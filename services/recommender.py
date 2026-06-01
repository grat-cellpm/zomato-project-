"""
Recommendation orchestrator: filter -> prompt -> LLM -> parse -> merge (Phase 3).
"""

from __future__ import annotations

import logging

from config.settings import Settings, get_settings
from data.repository import RestaurantRepository, get_repository
from models.preferences import UserPreferences
from models.recommendation import RecommendationMeta, RecommendationResponse
from models.restaurant import RestaurantRecord
from services.filter import filter_restaurants
from services.llm import (
    LLMClient,
    LLMConfigurationError,
    LLMError,
    complete_with_retry,
    get_llm_client,
)
from services.parser import (
    build_degraded_recommendations,
    merge_recommendations,
    parse_llm_response,
    template_summary,
)
from services.prompt import build_messages

logger = logging.getLogger(__name__)


class NoMatchingRestaurantsError(Exception):
    """Raised when the filter returns zero candidates (FIL-001)."""

    def __init__(self, message: str, filters_applied: list[str]) -> None:
        self.message = message
        self.filters_applied = filters_applied
        super().__init__(message)


class Recommender:
    def __init__(
        self,
        repository: RestaurantRepository | None = None,
        settings: Settings | None = None,
        llm_client: LLMClient | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.repository = repository or get_repository()
        self.llm_client = llm_client

    def _ensure_restaurants(self, restaurants: list[RestaurantRecord] | None) -> list[RestaurantRecord]:
        if restaurants is not None:
            return restaurants
        if not self.repository.is_loaded:
            self.repository.load()
        return self.repository.get_all()

    def recommend(
        self,
        preferences: UserPreferences,
        restaurants: list[RestaurantRecord] | None = None,
        *,
        use_llm: bool = True,
    ) -> RecommendationResponse:
        """
        Full pipeline: validate -> filter -> LLM rank/explain -> merge.

        Raises NoMatchingRestaurantsError when filter is empty.
        """
        all_restaurants = self._ensure_restaurants(restaurants)
        filter_result = filter_restaurants(all_restaurants, preferences, self.settings)

        if filter_result.is_empty:
            raise NoMatchingRestaurantsError(
                filter_result.message or "No restaurants match your preferences.",
                filter_result.filters_applied,
            )

        candidates = filter_result.candidates
        top_k = min(preferences.top_k, len(candidates))
        candidates_by_id = {r.id: r for r in candidates}
        allowed_ids = set(candidates_by_id.keys())

        meta = RecommendationMeta(
            candidates_considered=len(candidates),
            filters_applied=filter_result.filters_applied,
            total_matches=filter_result.total_matches,
            capped=filter_result.capped,
            degraded=False,
        )

        if not use_llm:
            items = build_degraded_recommendations(candidates, preferences, top_k)
            return RecommendationResponse(
                summary=template_summary(preferences, len(items)),
                recommendations=items,
                meta=meta.model_copy(update={"degraded": True}),
            )

        messages = build_messages(preferences, candidates, top_k=top_k)
        client = get_llm_client(self.settings, self.llm_client)

        try:
            raw = complete_with_retry(client, messages)
            llm_output = parse_llm_response(raw, allowed_ids)
            items = merge_recommendations(
                llm_output, candidates_by_id, preferences, top_k
            )

            if not items:
                return self._degraded_response(
                    candidates, preferences, top_k, meta, reason="empty_llm_recommendations"
                )

            summary = (llm_output.summary or "").strip() or template_summary(
                preferences, len(items)
            )
            return RecommendationResponse(
                summary=summary,
                recommendations=items,
                meta=meta,
            )

        except LLMConfigurationError:
            raise
        except (LLMError, ValueError) as exc:
            logger.warning("LLM pipeline failed (%s)", exc)
            if self.settings.llm_enable_degraded:
                return self._degraded_response(
                    candidates, preferences, top_k, meta, reason=str(exc)
                )
            raise

    def _degraded_response(
        self,
        candidates: list[RestaurantRecord],
        preferences: UserPreferences,
        top_k: int,
        meta: RecommendationMeta,
        *,
        reason: str,
    ) -> RecommendationResponse:
        logger.info("Using degraded recommendations: %s", reason)
        items = build_degraded_recommendations(candidates, preferences, top_k)
        return RecommendationResponse(
            summary=template_summary(preferences, len(items)),
            recommendations=items,
            meta=meta.model_copy(update={"degraded": True}),
        )
