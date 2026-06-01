from pydantic import BaseModel, Field

from models.restaurant import RestaurantRecord


class FilterResult(BaseModel):
    """Output of the filter service (Phase 2)."""

    candidates: list[RestaurantRecord] = Field(default_factory=list)
    filters_applied: list[str] = Field(default_factory=list)
    total_matches: int = 0
    capped: bool = False
    message: str | None = None

    @property
    def is_empty(self) -> bool:
        return len(self.candidates) == 0
