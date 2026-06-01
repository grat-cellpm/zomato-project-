"""
Pluggable LLM client with retry (Phase 3). Default provider: Groq (Phase 4).
"""

from __future__ import annotations

import json
import logging
import time
from abc import ABC, abstractmethod

from config.settings import Settings, get_settings

logger = logging.getLogger(__name__)


class LLMError(Exception):
    """Base LLM failure."""


class LLMConfigurationError(LLMError):
    """Missing or invalid LLM configuration."""


class LLMRateLimitError(LLMError):
    """Rate limited by provider."""


class LLMTimeoutError(LLMError):
    """Request timed out."""


class LLMClient(ABC):
    @abstractmethod
    def complete(self, messages: list[dict[str, str]]) -> str:
        """Return raw text content from the model."""


class GroqClient(LLMClient):
    """Groq Chat Completions API (default for Phase 4 UI)."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        api_key = self.settings.effective_llm_api_key
        if not api_key:
            raise LLMConfigurationError(
                "GROQ_API_KEY is not set. Get a key at https://console.groq.com/ "
                "or use LLM_PROVIDER=mock for offline tests."
            )
        try:
            from groq import Groq
        except ImportError as exc:
            raise LLMConfigurationError(
                "groq package not installed. Run: pip install groq"
            ) from exc
        self._client = Groq(api_key=api_key)

    def complete(self, messages: list[dict[str, str]]) -> str:
        response = self._client.chat.completions.create(
            model=self.settings.llm_model,
            messages=messages,  # type: ignore[arg-type]
            temperature=self.settings.llm_temperature,
            max_tokens=self.settings.llm_max_tokens,
            response_format={"type": "json_object"},
        )
        content = response.choices[0].message.content
        if not content or not content.strip():
            raise LLMError("Empty response from Groq")
        return content.strip()


class OpenAIClient(LLMClient):
    """Optional alternate provider."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        if not self.settings.effective_llm_api_key:
            raise LLMConfigurationError(
                "LLM_API_KEY is not set. Add it to .env or use LLM_PROVIDER=mock for tests."
            )
        try:
            from openai import OpenAI
        except ImportError as exc:
            raise LLMConfigurationError(
                "openai package not installed. Run: pip install openai"
            ) from exc
        self._client = OpenAI(api_key=self.settings.effective_llm_api_key)

    def complete(self, messages: list[dict[str, str]]) -> str:
        response = self._client.chat.completions.create(
            model=self.settings.llm_model,
            messages=messages,  # type: ignore[arg-type]
            temperature=self.settings.llm_temperature,
            max_tokens=self.settings.llm_max_tokens,
            response_format={"type": "json_object"},
        )
        content = response.choices[0].message.content
        if not content or not content.strip():
            raise LLMError("Empty response from OpenAI")
        return content.strip()


class MockLLMClient(LLMClient):
    """Deterministic client for tests; optional fixed response."""

    def __init__(
        self,
        response: str | None = None,
        *,
        raise_error: Exception | None = None,
    ) -> None:
        self.response = response
        self.raise_error = raise_error
        self.calls: list[list[dict[str, str]]] = []

    def complete(self, messages: list[dict[str, str]]) -> str:
        self.calls.append(messages)
        if self.raise_error:
            raise self.raise_error

        if self.response is not None:
            return self.response

        return self._auto_response(messages)

    def _auto_response(self, messages: list[dict[str, str]]) -> str:
        user_msg = next((m["content"] for m in reversed(messages) if m["role"] == "user"), "")
        ids: list[str] = []
        if "CANDIDATES" in user_msg:
            try:
                start = user_msg.index("[", user_msg.index("CANDIDATES"))
                candidates = json.loads(user_msg[start : user_msg.index("]", start) + 1])
                ids = [c["restaurant_id"] for c in candidates[:2]]
            except (ValueError, json.JSONDecodeError, KeyError):
                pass

        recs = [
            {
                "restaurant_id": rid,
                "rank": i + 1,
                "explanation": f"Great fit for your preferences (mock rank {i + 1}).",
            }
            for i, rid in enumerate(ids)
        ]
        return json.dumps(
            {
                "summary": "Mock summary of top picks for your search.",
                "recommendations": recs,
            }
        )


def get_llm_client(
    settings: Settings | None = None,
    client: LLMClient | None = None,
) -> LLMClient:
    if client is not None:
        return client
    settings = settings or get_settings()
    provider = settings.llm_provider.lower().strip()
    if provider == "mock":
        return MockLLMClient()
    if provider == "groq":
        return GroqClient(settings)
    if provider == "openai":
        return OpenAIClient(settings)
    raise LLMConfigurationError(
        f"Unsupported LLM_PROVIDER '{settings.llm_provider}'. Use 'groq', 'mock', or 'openai'."
    )


def _wrap_provider_exception(exc: Exception) -> Exception:
    if isinstance(exc, (LLMRateLimitError, LLMTimeoutError, LLMConfigurationError, LLMError)):
        return exc
    module = type(exc).__module__ or ""
    name = type(exc).__name__
    if "groq" in module or "Groq" in name:
        if name == "RateLimitError":
            return LLMRateLimitError(str(exc))
        if name in {"APITimeoutError", "TimeoutError"}:
            return LLMTimeoutError(str(exc))
        return LLMError(str(exc))
    if "openai" in module:
        if name == "RateLimitError":
            return LLMRateLimitError(str(exc))
        if name == "APITimeoutError":
            return LLMTimeoutError(str(exc))
        return LLMError(str(exc))
    return LLMError(str(exc))


def _is_retryable(exc: Exception) -> bool:
    if isinstance(exc, (LLMRateLimitError, LLMTimeoutError)):
        return True
    return False


def complete_with_retry(
    client: LLMClient,
    messages: list[dict[str, str]],
    *,
    max_retries: int = 1,
    retry_delay_seconds: float = 1.0,
) -> str:
    """Call LLM with one retry on transient failures (LLM-003, LLM-004)."""
    last_error: Exception | None = None
    attempts = max_retries + 1

    for attempt in range(attempts):
        try:
            return client.complete(messages)
        except LLMConfigurationError:
            raise
        except Exception as exc:
            wrapped = _wrap_provider_exception(exc)
            last_error = wrapped
            if attempt < attempts - 1 and _is_retryable(wrapped):
                logger.warning("LLM attempt %d failed (%s); retrying", attempt + 1, exc)
                time.sleep(retry_delay_seconds * (attempt + 1))
                continue
            raise wrapped from exc

    raise LLMError("LLM request failed") from last_error
