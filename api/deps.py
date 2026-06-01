"""FastAPI dependencies (Phase 5)."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Request

from config.settings import Settings, get_settings
from data.repository import RestaurantRepository
from models.preferences import UserPreferences
from models.recommendation import RecommendationResponse
from services.recommender import Recommender
from services.validation import validate_and_normalize_preferences

from api.schemas import RecommendationRequest, RecommendationResponseOut, RecommendationItemOut, RecommendationMetaOut


def get_app_settings() -> Settings:
    return get_settings()


def get_repository(request: Request) -> RestaurantRepository:
    return request.app.state.repository


def get_recommender(request: Request) -> Recommender:
    return request.app.state.recommender


def request_to_preferences(body: RecommendationRequest, settings: Settings) -> UserPreferences:
    prefs = UserPreferences(
        location=body.location,
        budget=body.budget,
        cuisines=body.cuisines,
        min_rating=body.min_rating,
        additional_preferences=body.additional_preferences,
        top_k=min(body.top_k, settings.llm_top_k),
    )
    return validate_and_normalize_preferences(prefs, settings)


def to_api_response(response: RecommendationResponse) -> RecommendationResponseOut:
    return RecommendationResponseOut(
        summary=response.summary,
        recommendations=[
            RecommendationItemOut(
                rank=item.rank,
                name=item.name,
                cuisines=item.cuisines,
                rating=item.rating,
                estimated_cost=item.estimated_cost,
                explanation=item.explanation,
            )
            for item in response.recommendations
        ],
        meta=RecommendationMetaOut(
            candidates_considered=response.meta.candidates_considered,
            filters_applied=response.meta.filters_applied,
            total_matches=response.meta.total_matches,
            capped=response.meta.capped,
            degraded=response.meta.degraded,
        ),
    )


RepositoryDep = Annotated[RestaurantRepository, Depends(get_repository)]
RecommenderDep = Annotated[Recommender, Depends(get_recommender)]
SettingsDep = Annotated[Settings, Depends(get_app_settings)]
