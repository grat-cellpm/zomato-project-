"""
FastAPI application (Phase 5).

Run: uvicorn api.main:app --reload
"""

from __future__ import annotations

import logging
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from config.logging_config import setup_logging
from config.settings import Settings, get_settings
from data.repository import RestaurantRepository
from services.llm import LLMClient
from services.recommender import Recommender

from api.routes import router

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = app.state.settings
    repo: RestaurantRepository = app.state.repository
    if not repo.is_loaded:
        try:
            count = repo.load(settings=settings)
            logger.info("API startup: loaded %d restaurants", count)
        except FileNotFoundError:
            logger.warning(
                "API startup: processed data missing at %s — /ready will return not ready",
                settings.processed_data_path,
            )
    yield


def create_app(
    *,
    settings: Settings | None = None,
    repository: RestaurantRepository | None = None,
    llm_client: LLMClient | None = None,
) -> FastAPI:
    """Application factory; inject repository/LLM for tests."""
    setup_logging()
    settings = settings or get_settings()

    repo = repository or RestaurantRepository()
    recommender = Recommender(
        repository=repo,
        settings=settings,
        llm_client=llm_client,
    )

    app = FastAPI(
        title="Zomato AI Restaurant Recommendations",
        description=(
            "AI-powered restaurant recommendations using Hugging Face data "
            "and Groq for ranking and explanations."
        ),
        version="1.0.0",
        lifespan=lifespan,
    )

    app.state.settings = settings
    app.state.repository = repo
    app.state.recommender = recommender

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def request_logging_middleware(request: Request, call_next):
        request_id = str(uuid.uuid4())[:8]
        request.state.request_id = request_id
        start = time.perf_counter()
        response = await call_next(request)
        duration_ms = (time.perf_counter() - start) * 1000
        logger.info(
            "request_id=%s %s %s -> %s (%.0f ms)",
            request_id,
            request.method,
            request.url.path,
            response.status_code,
            duration_ms,
        )
        response.headers["X-Request-ID"] = request_id
        return response

    app.include_router(router)

    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("api.main:app", host="0.0.0.0", port=8000, reload=True)
