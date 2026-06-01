from functools import lru_cache
from pathlib import Path

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    processed_data_path: Path = Field(
        default=PROJECT_ROOT / "data" / "processed" / "restaurants.parquet"
    )
    dataset_id: str = "ManikaSaini/zomato-restaurant-recommendation"
    force_reingest: bool = False

    budget_low_max: int = 400
    budget_medium_max: int = 800

    llm_provider: str = "groq"
    llm_model: str = "llama-3.3-70b-versatile"
    groq_api_key: str | None = None
    llm_api_key: str | None = None
    llm_top_k: int = 5
    llm_max_candidates: int = 30
    llm_temperature: float = 0.3
    llm_max_tokens: int = 2000
    llm_enable_degraded: bool = True

    log_level: str = "INFO"

    city_aliases: dict[str, str] = Field(
        default_factory=lambda: {
            "bengaluru": "Bangalore",
            "bangalore": "Bangalore",
            "bengaluru,": "Bangalore",
            "new delhi": "Delhi",
            "delhi ncr": "Delhi",
        }
    )

    @model_validator(mode="after")
    def _sync_api_key_aliases(self) -> "Settings":
        """Allow GROQ_API_KEY or LLM_API_KEY in .env."""
        if not self.groq_api_key and self.llm_api_key:
            object.__setattr__(self, "groq_api_key", self.llm_api_key)
        return self

    @property
    def effective_llm_api_key(self) -> str | None:
        return self.groq_api_key or self.llm_api_key


@lru_cache
def get_settings() -> Settings:
    return Settings()
