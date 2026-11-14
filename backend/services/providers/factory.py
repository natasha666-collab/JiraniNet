"""
backend/services/providers/factory.py
───────────────────────────────────────
Provider factory: returns the correct AIProvider instance based on config.

Adding a new provider
─────────────────────
1. Create a new module in this package (e.g. gemini_provider.py) that
   implements AIProvider.
2. Add an elif branch below mapping the provider name string to your class.
3. Set AI_PROVIDER=<name> in the environment.
"""

import logging

from backend.config import AI_PROVIDER
from backend.services.providers.base import AIProvider
from backend.services.providers.mock_provider import MockAIProvider

logger = logging.getLogger(__name__)


def get_ai_provider() -> AIProvider:
    """
    Instantiate and return the configured AIProvider.

    Falls back to MockAIProvider if the requested provider is unknown.
    (OpenAI fallback to mock when key is absent is handled in config.py.)
    """
    if AI_PROVIDER == "mock":
        logger.info("AI provider: MockAIProvider (no API key required).")
        return MockAIProvider()

    if AI_PROVIDER == "openai":
        # OpenAIProvider is implemented in Milestone 4.
        # config.py already falls back to "mock" if the key is absent,
        # so if we reach here the key is present.
        try:
            from backend.services.providers.openai_provider import OpenAIProvider  # noqa: PLC0415
            logger.info("AI provider: OpenAIProvider.")
            return OpenAIProvider()
        except ImportError:
            logger.warning(
                "OpenAIProvider module not yet implemented.  "
                "Falling back to MockAIProvider."
            )
            return MockAIProvider()

    logger.warning(
        "Unknown AI_PROVIDER value '%s'.  Falling back to MockAIProvider.",
        AI_PROVIDER,
    )
    return MockAIProvider()
