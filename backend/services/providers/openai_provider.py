"""
backend/services/providers/openai_provider.py

OpenAI API implementation of the JiraniNet AIProvider interface.
"""

import logging

from openai import OpenAI, OpenAIError

from backend.config import AI_API_KEY, AI_MODEL, AI_TIMEOUT_SECONDS
from backend.services.providers.base import AIProvider, AIProviderError

logger = logging.getLogger(__name__)


class OpenAIProvider(AIProvider):
    """AI provider using the official OpenAI Python SDK."""

    def __init__(self):
        if not AI_API_KEY:
            raise AIProviderError(
                "OpenAI API key is not configured."
            )

        try:
            self.client = OpenAI(
                api_key=AI_API_KEY,
                timeout=AI_TIMEOUT_SECONDS,
            )
        except OpenAIError as exc:
            logger.exception("Failed to initialize OpenAI client.")
            raise AIProviderError(
                "Could not initialize the OpenAI provider."
            ) from exc

    def complete(
        self,
        system_prompt: str,
        messages: list[dict[str, str]],
    ) -> str:
        """Send conversation messages to OpenAI and return its response."""

        try:
            response = self.client.responses.create(
                model=AI_MODEL,
                instructions=system_prompt,
                input=messages,
            )

            answer = response.output_text

            if not answer or not answer.strip():
                raise AIProviderError(
                    "OpenAI returned an empty response."
                )

            return answer.strip()

        except AIProviderError:
            raise

        except OpenAIError as exc:
            logger.exception("OpenAI API request failed.")
            raise AIProviderError(
                "The OpenAI service could not complete the request."
            ) from exc

        except Exception as exc:
            logger.exception("Unexpected OpenAI provider failure.")
            raise AIProviderError(
                "An unexpected error occurred in the OpenAI provider."
            ) from exc