"""
backend/services/providers/mock_provider.py
────────────────────────────────────────────
MockAIProvider — the default AI provider for JiraniNet.

Purpose
───────
Provides deterministic, canned AI responses without requiring an API key or
network access.  Used in:
  - All automated tests (unit, integration, property-based).
  - Any environment where AI_PROVIDER=mock (the default) or where
    AI_PROVIDER=openai is set but JIRANINET_AI_API_KEY is absent.

Design
──────
Responses are selected by scanning the user's most recent message for
recognised keywords (zone names, issue words, general status queries).
This is intentionally simple — the mock is for testing plumbing and
demonstration fallback, not for realistic AI behaviour.

The mock never invents metric values.  Its responses acknowledge the
query and explain that it is a test provider.  This keeps the demo
honest when a real API key is not configured.

Thread safety
─────────────
MockAIProvider is stateless; all state lives in the caller.  It is safe
to call from multiple threads simultaneously.
"""

from backend.services.providers.base import AIProvider


# Keyword → canned response mapping.
# Keys are lowercase substrings searched in the combined question text.
# The first matching entry wins.
_CANNED_RESPONSES: list[tuple[str, str]] = [
    (
        "zone a",
        "[MockAI] Zone A status: No significant anomalies are present in "
        "the current mock context.  Nodes A1, A2 and A3 are reporting "
        "normal simulated metrics.  (This is a mock response — no real "
        "telemetry has been retrieved.)",
    ),
    (
        "zone b",
        "[MockAI] Zone B status: The mock context contains no active "
        "alerts for Zone B.  Nodes B1, B2 and B3 are within normal "
        "simulated parameters.  (This is a mock response.)",
    ),
    (
        "zone c",
        "[MockAI] Zone C status: No anomalies detected in the mock "
        "context for Zone C.  (This is a mock response.)",
    ),
    (
        "zone d",
        "[MockAI] Zone D status: No anomalies detected in the mock "
        "context for Zone D.  (This is a mock response.)",
    ),
    (
        "zone e",
        "[MockAI] Zone E status: No anomalies detected in the mock "
        "context for Zone E.  (This is a mock response.)",
    ),
    (
        "corroborated",
        "[MockAI] A Corroborated classification means that available "
        "telemetry showed conditions consistent with the reported symptom.  "
        "It does not prove causation.  (This is a mock response.)",
    ),
    (
        "unverified",
        "[MockAI] An Unverified classification means that telemetry was "
        "available but did not show a matching anomaly.  This does not "
        "mean the resident's report is incorrect.  (This is a mock response.)",
    ),
    (
        "blind spot",
        "[MockAI] A Blind Spot classification means that insufficient "
        "telemetry data was available to evaluate the report.  "
        "(This is a mock response.)",
    ),
    (
        "latency",
        "[MockAI] Latency is a measure of network round-trip delay in "
        "milliseconds.  An anomaly is detected when current latency "
        "exceeds the historical mean by more than 2 standard deviations.  "
        "(This is a mock response.)",
    ),
    (
        "packet loss",
        "[MockAI] Packet loss indicates the percentage of transmitted "
        "data packets that did not reach their destination.  "
        "(This is a mock response.)",
    ),
    (
        "downtime",
        "[MockAI] The Node Downtime simulation scenario marks designated "
        "nodes as DOWN and sets their throughput to zero.  "
        "(This is a mock response.)",
    ),
]

_DEFAULT_RESPONSE = (
    "[MockAI] I am the JiraniNet mock AI provider.  I do not have access "
    "to real telemetry in this configuration.  To enable real AI responses, "
    "set AI_PROVIDER=openai and provide a valid JIRANINET_AI_API_KEY in your "
    "environment.  (This is a mock response.)"
)


class MockAIProvider(AIProvider):
    """
    Deterministic mock AI provider for testing and demo fallback.

    Returns canned responses based on keyword matching in the conversation.
    Requires no API key or network access.
    """

    def complete(self, system_prompt: str, messages: list[dict[str, str]]) -> str:
        """
        Return a canned response based on the most recent user message.

        The system_prompt is accepted but not used — the mock does not
        process grounding instructions.  In tests this confirms that the
        AI service layer constructs a prompt; it does not verify content.
        """
        # Find the last user message
        user_text = ""
        for msg in reversed(messages):
            if msg.get("role") == "user":
                user_text = msg.get("content", "").lower()
                break

        for keyword, response in _CANNED_RESPONSES:
            if keyword in user_text:
                return response

        return _DEFAULT_RESPONSE
