"""Unit tests for the Gemini AI provider."""

from unittest.mock import MagicMock

import pytest

from backend.services.providers.base import AIProviderError
from backend.services.providers.gemini_provider import GeminiProvider


def test_gemini_provider_returns_response(monkeypatch):
    """A successful Gemini response should return its text."""

    monkeypatch.setattr(
        "backend.services.providers.gemini_provider.GEMINI_API_KEY",
        "test-api-key",
    )

    mock_client = MagicMock()
    mock_client.models.generate_content.return_value.text = "Test Gemini response"

    monkeypatch.setattr(
        "backend.services.providers.gemini_provider.genai.Client",
        lambda **kwargs: mock_client,
    )

    provider = GeminiProvider()
    result = provider.complete("System instructions", [
        {"role": "user", "content": "Hello"}
    ])

    assert result == "Test Gemini response"


def test_gemini_provider_rejects_missing_key(monkeypatch):
    """A missing API key should raise AIProviderError."""

    monkeypatch.setattr(
        "backend.services.providers.gemini_provider.GEMINI_API_KEY",
        "",
    )

    with pytest.raises(AIProviderError):
        GeminiProvider()


def test_gemini_provider_rejects_empty_response(monkeypatch):
    """An empty Gemini response should raise AIProviderError."""

    monkeypatch.setattr(
        "backend.services.providers.gemini_provider.GEMINI_API_KEY",
        "test-api-key",
    )

    mock_client = MagicMock()
    mock_client.models.generate_content.return_value.text = ""

    monkeypatch.setattr(
        "backend.services.providers.gemini_provider.genai.Client",
        lambda **kwargs: mock_client,
    )

    provider = GeminiProvider()

    with pytest.raises(AIProviderError):
        provider.complete("System instructions", [
            {"role": "user", "content": "Hello"}
        ])


def test_gemini_provider_wraps_api_errors(monkeypatch):
    """Unexpected API errors should be wrapped in AIProviderError."""

    monkeypatch.setattr(
        "backend.services.providers.gemini_provider.GEMINI_API_KEY",
        "test-api-key",
    )

    mock_client = MagicMock()
    mock_client.models.generate_content.side_effect = RuntimeError(
        "Simulated API failure"
    )

    monkeypatch.setattr(
        "backend.services.providers.gemini_provider.genai.Client",
        lambda **kwargs: mock_client,
    )

    provider = GeminiProvider()

    with pytest.raises(AIProviderError):
        provider.complete("System instructions", [
            {"role": "user", "content": "Hello"}
        ])
