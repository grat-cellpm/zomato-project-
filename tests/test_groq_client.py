"""Groq LLM client wiring tests."""

import pytest

from config.settings import Settings
from services.llm import LLMConfigurationError, MockLLMClient, get_llm_client


def test_get_llm_client_groq_requires_key():
    settings = Settings(llm_provider="groq", groq_api_key=None, llm_api_key=None)
    with pytest.raises(LLMConfigurationError, match="GROQ_API_KEY"):
        get_llm_client(settings)


def test_effective_llm_api_key_fallback():
    settings = Settings(
        llm_provider="groq",
        groq_api_key=None,
        llm_api_key="gsk-fallback",
    )
    assert settings.effective_llm_api_key == "gsk-fallback"


def test_get_llm_client_mock():
    settings = Settings(llm_provider="mock")
    client = get_llm_client(settings)
    assert isinstance(client, MockLLMClient)


def test_groq_live_connection():
    """Verify that a live call to the Groq API works using the key from Settings."""
    import os
    from services.llm import GroqClient
    from config.settings import Settings

    settings = Settings()
    api_key = settings.effective_llm_api_key
    if not api_key:
        pytest.skip("GROQ_API_KEY or LLM_API_KEY not configured. Skipping live E2E LLM test.")

    client = GroqClient(settings)
    messages = [{"role": "user", "content": "Return a JSON object with a single key 'status' and value 'ok'."}]
    
    try:
        response = client.complete(messages)
        print("\nLive LLM Response:", response)
        assert "status" in response
        assert "ok" in response
    except Exception as exc:
        pytest.fail(f"Live Groq LLM call failed with error: {exc}")

