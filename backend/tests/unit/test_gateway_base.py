"""
Unit tests for app.gateway.base.

Covers: AIResponse dataclass, calculate_cost function,
COST_TABLE completeness, and the provider exception hierarchy.
"""
from __future__ import annotations

import pytest


# ── AIResponse ────────────────────────────────────────────────────────────────

class TestAIResponse:
    def test_required_fields(self):
        from app.gateway.base import AIResponse
        r = AIResponse(content="hello", provider="gemini", model="gemini-2.5-flash")
        assert r.content == "hello"
        assert r.provider == "gemini"
        assert r.model == "gemini-2.5-flash"

    def test_default_numeric_fields_are_zero(self):
        from app.gateway.base import AIResponse
        r = AIResponse(content="x", provider="p", model="m")
        assert r.input_tokens == 0
        assert r.output_tokens == 0
        assert r.cost_usd == 0.0
        assert r.latency_ms == 0.0

    def test_default_metadata_is_empty_dict(self):
        from app.gateway.base import AIResponse
        r = AIResponse(content="x", provider="p", model="m")
        assert r.metadata == {}

    def test_fields_are_settable(self):
        from app.gateway.base import AIResponse
        r = AIResponse(
            content="result",
            provider="openai",
            model="gpt-4o",
            input_tokens=100,
            output_tokens=50,
            cost_usd=0.00125,
            latency_ms=320.5,
            metadata={"finish_reason": "stop"},
        )
        assert r.input_tokens == 100
        assert r.output_tokens == 50
        assert r.cost_usd == 0.00125
        assert r.latency_ms == 320.5
        assert r.metadata["finish_reason"] == "stop"


# ── calculate_cost ────────────────────────────────────────────────────────────

class TestCalculateCost:
    def test_known_model_returns_positive_cost(self):
        from app.gateway.base import calculate_cost
        cost = calculate_cost("gemini-2.5-flash", input_tokens=1000, output_tokens=1000)
        assert cost > 0.0

    def test_zero_tokens_is_zero_cost(self):
        from app.gateway.base import calculate_cost
        assert calculate_cost("gpt-4o", 0, 0) == 0.0

    def test_unknown_model_returns_zero(self):
        from app.gateway.base import calculate_cost
        assert calculate_cost("made-up-model-xyz", 1000, 1000) == 0.0

    def test_cost_scales_with_tokens(self):
        from app.gateway.base import calculate_cost
        cost_1k = calculate_cost("gpt-4o", 1_000, 1_000)
        cost_2k = calculate_cost("gpt-4o", 2_000, 2_000)
        assert abs(cost_2k - 2 * cost_1k) < 1e-10

    def test_gpt4o_costs_more_than_mini(self):
        from app.gateway.base import calculate_cost
        tokens = 10_000
        assert calculate_cost("gpt-4o", tokens, tokens) > calculate_cost("gpt-4o-mini", tokens, tokens)

    def test_gemini_flash_cheaper_than_pro(self):
        from app.gateway.base import calculate_cost
        tokens = 10_000
        cost_flash = calculate_cost("gemini-2.5-flash", tokens, tokens)
        cost_pro = calculate_cost("gemini-2.5-pro", tokens, tokens)
        assert cost_flash < cost_pro

    def test_cost_table_values_match_formula(self):
        """Spot-check: gpt-4o costs $2.50 input / $10.00 output per 1M tokens."""
        from app.gateway.base import calculate_cost
        # 1M input + 1M output
        expected = 2.50 + 10.00
        actual = calculate_cost("gpt-4o", 1_000_000, 1_000_000)
        assert abs(actual - expected) < 0.001

    def test_only_input_tokens(self):
        from app.gateway.base import calculate_cost
        cost = calculate_cost("gpt-4o", input_tokens=1_000_000, output_tokens=0)
        assert abs(cost - 2.50) < 0.001

    def test_only_output_tokens(self):
        from app.gateway.base import calculate_cost
        cost = calculate_cost("gpt-4o", input_tokens=0, output_tokens=1_000_000)
        assert abs(cost - 10.00) < 0.001


# ── COST_TABLE and PROVIDER_MODELS ────────────────────────────────────────────

class TestCostTable:
    def test_cost_table_not_empty(self):
        from app.gateway.base import COST_TABLE
        assert len(COST_TABLE) > 0

    def test_cost_table_values_are_two_floats(self):
        from app.gateway.base import COST_TABLE
        for model, costs in COST_TABLE.items():
            assert len(costs) == 2, f"{model}: expected (input, output) tuple"
            assert all(c >= 0 for c in costs), f"{model}: costs must be non-negative"

    def test_provider_models_covers_major_providers(self):
        from app.gateway.base import PROVIDER_MODELS
        for provider in ("gemini", "openai", "anthropic"):
            assert provider in PROVIDER_MODELS

    def test_provider_models_values_are_lists(self):
        from app.gateway.base import PROVIDER_MODELS
        for provider, models in PROVIDER_MODELS.items():
            assert isinstance(models, list), f"{provider} models must be a list"


# ── Exception Hierarchy ───────────────────────────────────────────────────────

class TestGatewayExceptions:
    def test_all_inherit_ai_provider_error(self):
        from app.gateway.base import (
            AIProviderError, AIRateLimitError,
            AIAuthenticationError, AIModelNotFoundError, AIContentFilterError,
        )
        for cls in (AIRateLimitError, AIAuthenticationError,
                    AIModelNotFoundError, AIContentFilterError):
            assert issubclass(cls, AIProviderError)

    def test_ai_provider_error_inherits_exception(self):
        from app.gateway.base import AIProviderError
        assert issubclass(AIProviderError, Exception)

    def test_provider_error_stores_provider_and_model(self):
        from app.gateway.base import AIProviderError
        exc = AIProviderError("msg", provider="gemini", model="gemini-2.5-flash")
        assert exc.provider == "gemini"
        assert exc.model == "gemini-2.5-flash"

    def test_auth_error_is_catchable_as_provider_error(self):
        from app.gateway.base import AIProviderError, AIAuthenticationError
        with pytest.raises(AIProviderError):
            raise AIAuthenticationError("bad key", provider="openai")

    def test_rate_limit_error_message(self):
        from app.gateway.base import AIRateLimitError
        exc = AIRateLimitError("Rate limit hit", provider="gemini")
        assert "Rate limit hit" in str(exc)
