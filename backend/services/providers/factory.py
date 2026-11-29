"""Factory for selecting the configured AI provider."""

import logging

from backend.config import AI_PROVIDER
from backend.services.providers.base import AIProvider
from backend.services.providers.mock_provider import MockAIProvider

logger = logging.getLogger(__name__)


def get_ai_provider() -> AIProvider:
    """Return the configured AI provider, with a safe mock fallback."""

    if AI_PROVIDER == "mock":
        logger.info("Using MockAIProvider.")
        return MockAIProvider()

    if AI_PROVIDER == "openai":
        try:
            from backend.services.providers.openai_provider import OpenAIProvider

            logger.info("Using OpenAIProvider.")
            return OpenAIProvider()

        except ImportError:
            logger.exception(
                "OpenAI provider is unavailable. Falling back to MockAIProvider."
            )
            return MockAIProvider()
    
    if AI_PROVIDER == "gemini":
        try:
            from backend.services.providers.gemini_provider import GeminiProvider

            logger.info("Using GeminiProvider.")
            return GeminiProvider()

        except ImportError:
            logger.exception(
                "Gemini provider is unavailable. Falling back to MockAIProvider."
            )
            return MockAIProvider()

    logger.warning(
        "Unknown AI provider '%s'. Falling back to MockAIProvider.",
        AI_PROVIDER,
    )
    return MockAIProvider()