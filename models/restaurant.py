from typing import Literal

from pydantic import BaseModel, Field

BudgetTierValue = Literal["low", "medium", "high", "unknown"]


class RestaurantRecord(BaseModel):
    """Canonical restaurant record after ingestion (architecture §3.1)."""

    id: str
    name: str
    location: str = ""
    city: str = ""
    cuisines: list[str] = Field(default_factory=list)
    rating: float | None = None
    cost_for_two: int | None = None
    budget_tier: BudgetTierValue = "unknown"
    address: str = ""
    highlights: list[str] = Field(default_factory=list)
