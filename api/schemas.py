"""API request/response models (architecture §6)."""

from pydantic import BaseModel, Field, field_validator

from models.preferences import BudgetTier


class RecommendationRequest(BaseModel):
    location: str = Field(..., min_length=1, description="City or locality")
    budget: BudgetTier
    cuisines: list[str] = Field(default_factory=list)
    min_rating: float = Field(default=0.0, ge=0.0, le=5.0)
    additional_preferences: list[str] = Field(default_factory=list)
    top_k: int = Field(default=5, ge=1, le=20)

    model_config = {"extra": "ignore"}

    @field_validator("location")
    @classmethod
    def strip_location(cls, v: str) -> str:
        return v.strip()


class RecommendationItemOut(BaseModel):
    rank: int
    name: str
    cuisines: list[str] = Field(default_factory=list)
    rating: float | None = None
    estimated_cost: int | None = None
    explanation: str


class RecommendationMetaOut(BaseModel):
    candidates_considered: int = 0
    filters_applied: list[str] = Field(default_factory=list)
    total_matches: int = 0
    capped: bool = False
    degraded: bool = False


class RecommendationResponseOut(BaseModel):
    summary: str | None = None
    recommendations: list[RecommendationItemOut] = Field(default_factory=list)
    meta: RecommendationMetaOut = Field(default_factory=RecommendationMetaOut)


class ErrorResponse(BaseModel):
    detail: str
    filters_applied: list[str] | None = None
    field: str | None = None


class WelcomeResponse(BaseModel):
    message: str
    docs: str
    health: str
    ready: str


class HealthResponse(BaseModel):
    status: str = "ok"


class ReadyResponse(BaseModel):
    ready: bool
    restaurant_count: int = 0
    message: str | None = None
