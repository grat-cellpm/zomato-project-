from enum import Enum

from pydantic import BaseModel, Field


class BudgetTier(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class UserPreferences(BaseModel):
    """User preference input (Phase 2+); defined in Phase 0 for shared types."""

    location: str
    budget: BudgetTier
    cuisines: list[str] = Field(default_factory=list)
    min_rating: float = 0.0
    additional_preferences: list[str] = Field(default_factory=list)
    top_k: int = 5
