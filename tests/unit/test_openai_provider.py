from unittest.mock import MagicMock, patch

import pytest

from backend.services.providers.base import AIProviderError
from backend.services.providers.openai_provider import OpenAIProvider


@patch("backend.services.providers.openai_provider.OpenAI")
@patch("backend.services.providers.openai_provider.AI_API_KEY", "test-key")
def test_openai_provider_returns_response(mock_openai):
    mock_client = MagicMock()
    mock_openai.return_value = mock_client

    mock_response = MagicMock()
    mock_response.output_text = "Zone A connectivity is stable."

    mock_client.responses.create.return_value = mock_response

    provider = OpenAIProvider()
    result = provider.complete(
        "You are Jirani AI.",
        [{"role": "user", "content": "Check Zone A."}],
    )

    assert result == "Zone A connectivity is stable."
    mock_client.responses.create.assert_called_once()


@patch("backend.services.providers.openai_provider.AI_API_KEY", None)
def test_missing_api_key_raises_provider_error():
    with pytest.raises(AIProviderError):
        OpenAIProvider()


@patch("backend.services.providers.openai_provider.OpenAI")
@patch("backend.services.providers.openai_provider.AI_API_KEY", "test-key")
def test_empty_response_raises_provider_error(mock_openai):
    mock_client = MagicMock()
    mock_openai.return_value = mock_client

    mock_response = MagicMock()
    mock_response.output_text = ""

    mock_client.responses.create.return_value = mock_response

    provider = OpenAIProvider()

    with pytest.raises(AIProviderError):
        provider.complete(
            "You are Jirani AI.",
            [{"role": "user", "content": "Check Zone A."}],
        )