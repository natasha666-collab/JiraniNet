"""
backend/services/providers/base.py
────────────────────────────────────
Abstract AIProvider interface.

All LLM provider implementations must inherit from AIProvider and implement
the complete() method.  The concrete provider is selected at application
startup based on the AI_PROVIDER configuration value.

Switching providers requires only:
  1. Implementing AIProvider in a new module.
  2. Setting AI_PROVIDER=<name> in the environment.
  3. Registering the new class in the provider factory (get_ai_provider).

AIProviderError
───────────────
Raised by complete() on any provider-side failure (network error, API error,
timeout, missing key).  The AI service layer catches this and returns a
structured error response rather than propagating the exception to the user.
"""

from abc import ABC, abstractmethod


class AIProviderError(Exception):
    """Raised when the AI provider fails to complete a request."""
    pass


class AIProvider(ABC):
    """
    Abstract base class for all LLM provider implementations.

    Implementors must override complete() only.  No other methods are required.
    """

    @abstractmethod
    def complete(self, system_prompt: str, messages: list[dict[str, str]]) -> str:
        """
        Send a prompt and message history to the LLM and return the response.

        Parameters
        ──────────
        system_prompt : str
            The grounding instructions prepended to every conversation.
            Must include the JiraniNet hallucination-prevention rules.
        messages : list[dict[str, str]]
            Conversation history in OpenAI-compatible format:
            [{"role": "user"|"assistant", "content": "..."}, ...]

        Returns
        ───────
        str
            The assistant's response text.

        Raises
        ──────
        AIProviderError
            On any provider-side failure.  The caller is responsible for
            catching this and returning a graceful error to the user.
        """
        ...
