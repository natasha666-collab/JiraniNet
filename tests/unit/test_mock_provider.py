"""
tests/unit/test_mock_provider.py
─────────────────────────────────
Unit tests for MockAIProvider.

Covers (from design spec §12.2):
- Returns a non-empty string without raising.
- No API key required.
- Deterministic output per keyword input.
- Raises AIProviderError gracefully (not applicable to mock — mock never raises).
- Zone-specific keyword matching.
- Default response for unrecognised input.
"""

import pytest
from backend.services.providers.mock_provider import MockAIProvider
from backend.services.providers.base import AIProvider


class TestMockAIProviderInterface:
    """MockAIProvider must implement the AIProvider abstract interface."""

    def test_is_subclass_of_ai_provider(self):
        assert issubclass(MockAIProvider, AIProvider)

    def test_instance_is_ai_provider(self):
        provider = MockAIProvider()
        assert isinstance(provider, AIProvider)


class TestMockAIProviderComplete:
    """complete() behaviour."""

    def setup_method(self):
        self.provider = MockAIProvider()
        self.system_prompt = "You are a helpful assistant."

    def _call(self, user_message: str) -> str:
        return self.provider.complete(
            self.system_prompt,
            [{"role": "user", "content": user_message}],
        )

    def test_returns_non_empty_string(self):
        result = self._call("What is the network status?")
        assert isinstance(result, str)
        assert len(result) > 0

    def test_requires_no_api_key(self):
        """Should complete without raising even with no env vars set."""
        result = self._call("hello")
        assert isinstance(result, str)

        def test_zone_a_keyword(self):
            result = self._call("How is Zone A performing?")
            assert "demonstration response" in result.lower()
            assert "Node A1" not in result

        def test_zone_b_keyword(self):
            result = self._call("Tell me about Zone B")
            assert "demonstration response" in result.lower()
            assert "Node B1" not in result

        def test_zone_c_keyword(self):
            result = self._call("zone c status")
            assert "demonstration response" in result.lower()
            assert "Node C1" not in result

        def test_zone_d_keyword(self):
            result = self._call("Zone D issues?")
            assert "demonstration response" in result.lower()
            assert "Node D1" not in result

        def test_zone_e_keyword(self):
            result = self._call("zone e")
            assert "demonstration response" in result.lower()
            assert "Node E1" not in result
                
    def test_corroborated_keyword(self):
        result = self._call("What does corroborated mean?")
        assert "Corroborated" in result or "corroborated" in result.lower()

    def test_unverified_keyword(self):
        result = self._call("explain unverified classification")
        assert "Unverified" in result or "unverified" in result.lower()

    def test_blind_spot_keyword(self):
        result = self._call("what is a blind spot?")
        assert "Blind Spot" in result or "blind spot" in result.lower()

    def test_latency_keyword(self):
        result = self._call("What is latency?")
        assert "latency" in result.lower()

    def test_packet_loss_keyword(self):
        result = self._call("explain packet loss")
        assert "packet loss" in result.lower()

    def test_unrecognised_input_returns_default(self):
        result = self._call("xyzzyx completely unrelated query 12345")
        assert "mock" in result.lower() or "MockAI" in result

    def test_deterministic_same_input(self):
        """Same input must always produce the same output."""
        msg = "Tell me about Zone A"
        result_1 = self._call(msg)
        result_2 = self._call(msg)
        assert result_1 == result_2

    def test_empty_messages_list(self):
        """Should not raise with an empty messages list."""
        result = self.provider.complete(self.system_prompt, [])
        assert isinstance(result, str)
        assert len(result) > 0

    def test_case_insensitive_matching(self):
        """Keyword matching should be case-insensitive."""
        result_lower = self._call("zone a network")
        result_upper = self._call("ZONE A NETWORK")
        assert result_lower == result_upper

    def test_last_user_message_used(self):
        """The last user message governs the response."""
        messages = [
            {"role": "user", "content": "What is latency?"},
            {"role": "assistant", "content": "Previous response."},
            {"role": "user", "content": "Now tell me about Zone B"},
        ]

        result = self.provider.complete(self.system_prompt, messages)

        assert "demonstration response" in result.lower()
        assert "latency is a measure" not in result.lower()

    def test_system_prompt_accepted_without_error(self):
        """System prompt may contain any string; mock must not raise."""
        result = self.provider.complete(
            "Some very long system prompt with special chars: <>&\"'",
            [{"role": "user", "content": "Zone C"}],
        )
        assert isinstance(result, str)
