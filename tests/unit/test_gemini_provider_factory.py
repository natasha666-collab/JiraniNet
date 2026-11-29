"""Tests for selecting the Gemini provider."""

import sys
from types import SimpleNamespace

from backend.services.providers import factory


def test_factory_selects_gemini(monkeypatch):
    """The factory should return GeminiProvider when Gemini is selected."""

    monkeypatch.setattr(factory, "AI_PROVIDER", "gemini")

    expected_provider = object()

    fake_module = SimpleNamespace(
        GeminiProvider=lambda: expected_provider
    )

    monkeypatch.setitem(
        sys.modules,
        "backend.services.providers.gemini_provider",
        fake_module,
    )

    result = factory.get_ai_provider()

    assert result is expected_provider