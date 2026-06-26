"""Integration tests for AI Preference Service."""
from __future__ import annotations

from app.services.ai_preference import AIPreferenceService


class TestAIPreferenceService:
    """Test suite for AIPreferenceService."""

    def test_get_available_providers(self):
        """Test retrieving list of available providers."""
        response = AIPreferenceService.get_available_providers()

        assert response is not None
        assert len(response.providers) > 0
        assert any(p.name == "gemini" for p in response.providers)
        assert any(p.name == "openai" for p in response.providers)
        assert any(p.name == "anthropic" for p in response.providers)

    def test_get_available_providers_with_custom_models(self):
        """Test getting available providers with custom models."""
        custom_models = {"custom_provider": ["custom-model-1"]}
        response = AIPreferenceService.get_available_providers(custom_models)

        assert response is not None
        assert len(response.providers) > 0
