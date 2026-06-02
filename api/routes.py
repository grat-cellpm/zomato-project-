"""API route handlers (Phase 5)."""

from __future__ import annotations

import logging
import time

from fastapi import APIRouter, Request

from api.deps import (
    RecommenderDep,
    RepositoryDep,
    SettingsDep,
    request_to_preferences,
    to_api_response,
)
from api.schemas import (
    HealthResponse,
    ReadyResponse,
    RecommendationRequest,
    RecommendationResponseOut,
    WelcomeResponse,
)
from services.llm import LLMConfigurationError, LLMError
from services.recommender import NoMatchingRestaurantsError
from services.validation import PreferenceValidationError

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/", response_model=WelcomeResponse, tags=["general"])
async def root() -> WelcomeResponse:
    """Welcome endpoint — lists key API entry points."""
    return WelcomeResponse(
        message="Zomato AI Restaurant Recommendations API",
        docs="/docs",
        health="/health",
        ready="/ready",
    )


@router.get("/health", response_model=HealthResponse, tags=["health"])
async def health() -> HealthResponse:
    """Liveness probe — process is running."""
    return HealthResponse(status="ok")


@router.get(
    "/ready",
    response_model=ReadyResponse,
    tags=["health"],
    responses={503: {"description": "Dataset not loaded"}},
)
async def ready(repo: RepositoryDep):
    """Readiness probe — dataset loaded and queryable."""
    if repo.is_loaded and repo.count > 0:
        return ReadyResponse(
            ready=True,
            restaurant_count=repo.count,
            message="Dataset loaded",
        )
    body = ReadyResponse(
        ready=False,
        restaurant_count=repo.count if repo.is_loaded else 0,
        message="Dataset not loaded. Run: python -m data.ingestion",
    )
    from fastapi.responses import JSONResponse

    return JSONResponse(status_code=503, content=body.model_dump())


@router.get("/api/v1/locations", tags=["metadata"])
async def get_locations(repo: RepositoryDep):
    """Get all unique locations available in the dataset."""
    if not repo.is_loaded:
        return {"locations": []}
    
    unique_locations = set()
    for r in repo.get_all():
        if r.location:
            unique_locations.add(r.location)
            
    return {"locations": sorted(list(unique_locations))}


@router.post(
    "/api/v1/recommendations",
    response_model=RecommendationResponseOut,
    tags=["recommendations"],
    responses={
        400: {"description": "Invalid preferences"},
        404: {"description": "No restaurants match filters"},
        502: {"description": "LLM provider failure"},
        503: {"description": "Service not ready or LLM not configured"},
    },
)
async def create_recommendations(
    body: RecommendationRequest,
    request: Request,
    repo: RepositoryDep,
    recommender: RecommenderDep,
    settings: SettingsDep,
) -> RecommendationResponseOut:
    """Rank and explain restaurants for the given preferences."""
    request_id = getattr(request.state, "request_id", "-")

    if not repo.is_loaded or repo.count == 0:
        logger.warning("request_id=%s recommend rejected: dataset not loaded", request_id)
        raise _service_unavailable("Dataset not loaded. Run ingestion first.")

    try:
        preferences = request_to_preferences(body, settings)
    except PreferenceValidationError as exc:
        logger.info("request_id=%s validation error: %s", request_id, exc)
        raise _bad_request(str(exc), field=exc.field) from exc

    start = time.perf_counter()
    try:
        response = recommender.recommend(preferences)
    except NoMatchingRestaurantsError as exc:
        logger.info(
            "request_id=%s no matches filters=%s",
            request_id,
            exc.filters_applied,
        )
        raise _not_found(exc.message, exc.filters_applied) from exc
    except LLMConfigurationError as exc:
        logger.warning("request_id=%s llm config error: %s", request_id, exc)
        raise _service_unavailable(str(exc)) from exc
    except LLMError as exc:
        logger.error("request_id=%s llm failure: %s", request_id, exc)
        raise _bad_gateway(
            "Unable to generate recommendations right now. Please try again later."
        ) from exc

    duration_ms = (time.perf_counter() - start) * 1000
    logger.info(
        "request_id=%s recommend ok candidates=%d results=%d degraded=%s duration_ms=%.0f",
        request_id,
        response.meta.candidates_considered,
        len(response.recommendations),
        response.meta.degraded,
        duration_ms,
    )
    return to_api_response(response)


def _bad_request(detail: str, field: str | None = None):
    from fastapi import HTTPException

    payload: dict = {"detail": detail}
    if field:
        payload["field"] = field
    return HTTPException(status_code=400, detail=payload)


def _not_found(detail: str, filters_applied: list[str]):
    from fastapi import HTTPException

    return HTTPException(
        status_code=404,
        detail={"detail": detail, "filters_applied": filters_applied},
    )


def _bad_gateway(detail: str):
    from fastapi import HTTPException

    return HTTPException(status_code=502, detail={"detail": detail})


def _service_unavailable(detail: str):
    from fastapi import HTTPException

    return HTTPException(status_code=503, detail={"detail": detail})
