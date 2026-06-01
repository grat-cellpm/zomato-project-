from pydantic import BaseModel, Field


class RecommendationItem(BaseModel):
    """Final recommendation card for display (architecture §3.5, §6)."""

    rank: int
    restaurant_id: str
    name: str
    cuisines: list[str] = Field(default_factory=list)
    rating: float | None = None
    estimated_cost: int | None = None
    explanation: str


class RecommendationMeta(BaseModel):
    candidates_considered: int = 0
    filters_applied: list[str] = Field(default_factory=list)
    total_matches: int = 0
    capped: bool = False
    degraded: bool = False


class RecommendationResponse(BaseModel):
    summary: str | None = None
    recommendations: list[RecommendationItem] = Field(default_factory=list)
    meta: RecommendationMeta = Field(default_factory=RecommendationMeta)


class LLMRecommendationRaw(BaseModel):
    restaurant_id: str
    rank: int
    explanation: str = ""


class LLMOutputSchema(BaseModel):
    summary: str | None = None
    recommendations: list[LLMRecommendationRaw] = Field(default_factory=list)
