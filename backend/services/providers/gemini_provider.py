"""Gemini API provider implementation."""

import logging

from google import genai
from google.genai import errors

from backend.config import GEMINI_API_KEY, GEMINI_MODEL
from backend.services.providers.base import AIProvider, AIProviderError

logger = logging.getLogger(__name__)


class GeminiProvider(AIProvider):
    """AI provider powered by Google's Gemini API."""

    def __init__(self):
        if not GEMINI_API_KEY:
            raise AIProviderError("Gemini API key is not configured.")

        try:
            self.client = genai.Client(api_key=GEMINI_API_KEY)
        except Exception as exc:
            logger.exception("Failed to initialize Gemini client.")
            raise AIProviderError(
                "Could not initialize the Gemini provider."
            ) from exc

    def complete(self, system_prompt, messages) -> str:
        """Generate a response using Gemini."""

        try:
            # Convert the existing provider message format into text.
            conversation = "\n".join(
                f"{message['role']}: {message['content']}"
                for message in messages
            )

            response = self.client.models.generate_content(
                model=GEMINI_MODEL,
                contents=conversation,
                config={
                    "system_instruction": system_prompt,
                },
            )

            answer = response.text

            if not answer or not answer.strip():
                raise AIProviderError("Gemini returned an empty response.")

            return answer.strip()

        except AIProviderError:
            raise
        except Exception as exc:
            logger.exception("Gemini API request failed.")
            raise AIProviderError(
                "The Gemini service could not complete the request."
            ) from exc
