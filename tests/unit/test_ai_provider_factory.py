from unittest.mock import patch

from backend.services.providers.factory import get_ai_provider
from backend.services.providers.mock_provider import MockAIProvider


def test_mock_provider_is_selected_by_default():
    with patch(
        "backend.services.providers.factory.AI_PROVIDER",
        "mock",
    ):
        provider = get_ai_provider()

    assert isinstance(provider, MockAIProvider)


def test_unknown_provider_falls_back_to_mock():
    with patch(
        "backend.services.providers.factory.AI_PROVIDER",
        "unknown",
    ):
        provider = get_ai_provider()

    assert isinstance(provider, MockAIProvider)


def test_openai_provider_is_selected():
    with patch(
        "backend.services.providers.factory.AI_PROVIDER",
        "openai",
    ), patch(
        "backend.services.providers.openai_provider.OpenAIProvider"
    ) as mock_openai:
        provider = get_ai_provider()

    mock_openai.assert_called_once()
    assert provider == mock_openai.return_value