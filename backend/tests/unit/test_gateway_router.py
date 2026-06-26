"""
Unit tests for app.gateway.router.AIGateway.

All AI provider calls are mocked — no real API keys or network required.
Tests cover: provider resolution, task overrides, fallback retry,
fallback model switch, and total failure behaviour.
"""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.gateway.base import (
    AIAuthenticationError,
    AIProviderError,
    AIRateLimitError,
    AIResponse,
)
from app.gateway.router import AIGateway


# ── Helpers ───────────────────────────────────────────────────────────────────

def _make_response(provider="mock", model="mock-model") -> AIResponse:
    return AIResponse(
        content="AI-generated content",
        provider=provider,
        model=model,
        input_tokens=10,
        output_tokens=20,
        cost_usd=0.0001,
        latency_ms=100.0,
    )


def _make_gateway(**kwargs) -> AIGateway:
    defaults = dict(
        provider_keys={"gemini": "fake-gemini-key", "openai": "fake-openai-key"},
        default_provider="gemini",
    )
    defaults.update(kwargs)
    return AIGateway(**defaults)


def _inject_mock_provider(gateway: AIGateway, provider_name: str, mock) -> None:
    """Bypass _get_provider by pre-loading the provider cache."""
    gateway._provider_cache[provider_name] = mock


# ── Provider Resolution ───────────────────────────────────────────────────────

class TestProviderResolution:
    def test_default_provider_resolved(self):
        gw = _make_gateway(default_provider="gemini")
        provider, model = gw._resolve_provider_and_model(task=None)
        assert provider == "gemini"

    def test_task_override_takes_precedence(self):
        gw = _make_gateway(
            default_provider="gemini",
            task_overrides={"script": {"provider": "openai", "model": "gpt-4o"}},
        )
        provider, model = gw._resolve_provider_and_model(task="script")
        assert provider == "openai"
        assert model == "gpt-4o"

    def test_unknown_task_uses_default(self):
        gw = _make_gateway(default_provider="openai", default_model="gpt-4o-mini")
        provider, model = gw._resolve_provider_and_model(task="unknown-task")
        assert provider == "openai"
        assert model == "gpt-4o-mini"

    def test_no_task_uses_default(self):
        gw = _make_gateway(default_provider="gemini", default_model="gemini-2.5-flash")
        provider, model = gw._resolve_provider_and_model(task=None)
        assert provider == "gemini"
        assert model == "gemini-2.5-flash"


# ── API Key / Provider Lookup ─────────────────────────────────────────────────

class TestProviderLookup:
    def test_missing_api_key_raises_auth_error(self):
        gw = AIGateway(provider_keys={}, default_provider="gemini")
        with pytest.raises(AIAuthenticationError) as exc_info:
            gw._get_provider("gemini")
        assert "gemini" in str(exc_info.value).lower()

    def test_unknown_provider_name_raises_error(self):
        gw = _make_gateway(provider_keys={"phantom": "key"})
        with pytest.raises(AIProviderError):
            gw._get_provider("phantom")

    def test_provider_cached_after_first_get(self):
        gw = _make_gateway()
        # Manually inject a mock into cache
        mock = MagicMock()
        gw._provider_cache["gemini"] = mock
        assert gw._get_provider("gemini") is mock


# ── Successful Generation ─────────────────────────────────────────────────────

class TestGeneration:
    @pytest.mark.asyncio
    async def test_generate_returns_ai_response(self):
        gw = _make_gateway()
        mock_provider = MagicMock()
        mock_provider.generate = AsyncMock(return_value=_make_response("gemini"))
        _inject_mock_provider(gw, "gemini", mock_provider)

        result = await gw.generate("Hello world")
        assert isinstance(result, AIResponse)
        assert result.content == "AI-generated content"

    @pytest.mark.asyncio
    async def test_generate_passes_prompt_and_kwargs(self):
        gw = _make_gateway()
        mock_provider = MagicMock()
        mock_provider.generate = AsyncMock(return_value=_make_response())
        _inject_mock_provider(gw, "gemini", mock_provider)

        await gw.generate("prompt text", system_prompt="be helpful", temperature=0.3)
        call_kwargs = mock_provider.generate.call_args.kwargs
        assert call_kwargs["system_prompt"] == "be helpful"
        assert call_kwargs["temperature"] == 0.3

    @pytest.mark.asyncio
    async def test_generate_with_task_override(self):
        gw = _make_gateway(
            provider_keys={"gemini": "key", "openai": "key"},
            task_overrides={"content": {"provider": "openai", "model": "gpt-4o"}},
        )
        mock_provider = MagicMock()
        mock_provider.generate = AsyncMock(return_value=_make_response("openai", "gpt-4o"))
        _inject_mock_provider(gw, "openai", mock_provider)

        result = await gw.generate("topic", task="content")
        assert result.provider == "openai"

    @pytest.mark.asyncio
    async def test_get_available_providers_static(self):
        providers = AIGateway.get_available_providers()
        assert "gemini" in providers
        assert "openai" in providers
        assert "anthropic" in providers


# ── No Fallback — Raises Immediately ─────────────────────────────────────────

class TestNoFallback:
    @pytest.mark.asyncio
    async def test_primary_failure_raises_when_fallback_disabled(self):
        gw = _make_gateway(fallback_enabled=False)
        mock_provider = MagicMock()
        mock_provider.generate = AsyncMock(side_effect=AIRateLimitError("rate limit", provider="gemini"))
        _inject_mock_provider(gw, "gemini", mock_provider)

        with pytest.raises(AIProviderError):
            await gw.generate("prompt")

    @pytest.mark.asyncio
    async def test_primary_failure_calls_provider_once_when_no_fallback(self):
        gw = _make_gateway(fallback_enabled=False)
        mock_provider = MagicMock()
        mock_provider.generate = AsyncMock(side_effect=AIProviderError("fail", provider="gemini"))
        _inject_mock_provider(gw, "gemini", mock_provider)

        with pytest.raises(AIProviderError):
            await gw.generate("prompt")
        mock_provider.generate.assert_called_once()


# ── Fallback: Retry ───────────────────────────────────────────────────────────

class TestFallbackRetry:
    @pytest.mark.asyncio
    async def test_retry_succeeds_on_second_attempt(self):
        gw = _make_gateway(
            fallback_enabled=True,
            fallback_action="retry",
            retry_count=2,
        )
        mock_provider = MagicMock()
        # First call fails, second succeeds
        mock_provider.generate = AsyncMock(
            side_effect=[AIRateLimitError("hit", provider="gemini"), _make_response()]
        )
        _inject_mock_provider(gw, "gemini", mock_provider)

        with patch("asyncio.sleep", new=AsyncMock()):
            result = await gw.generate("prompt")
        assert result.content == "AI-generated content"

    @pytest.mark.asyncio
    async def test_all_retries_exhausted_raises(self):
        gw = _make_gateway(
            fallback_enabled=True,
            fallback_action="retry",
            retry_count=2,
        )
        mock_provider = MagicMock()
        # All 3 calls (1 primary + 2 retries) fail
        mock_provider.generate = AsyncMock(
            side_effect=AIProviderError("fail", provider="gemini")
        )
        _inject_mock_provider(gw, "gemini", mock_provider)

        with patch("asyncio.sleep", new=AsyncMock()):
            with pytest.raises(AIProviderError):
                await gw.generate("prompt")

        assert mock_provider.generate.call_count == 3  # 1 primary + 2 retries


# ── Fallback: Switch Model ────────────────────────────────────────────────────

class TestFallbackSwitchModel:
    @pytest.mark.asyncio
    async def test_switches_to_fallback_provider_on_failure(self):
        gw = _make_gateway(
            provider_keys={"gemini": "key", "openai": "key"},
            default_provider="gemini",
            fallback_enabled=True,
            fallback_action="switch_model",
            fallback_provider="openai",
            fallback_model="gpt-4o-mini",
        )
        # Primary (gemini) fails
        mock_gemini = MagicMock()
        mock_gemini.generate = AsyncMock(side_effect=AIProviderError("fail", provider="gemini"))
        _inject_mock_provider(gw, "gemini", mock_gemini)

        # Fallback (openai) succeeds
        mock_openai = MagicMock()
        mock_openai.generate = AsyncMock(return_value=_make_response("openai", "gpt-4o-mini"))
        _inject_mock_provider(gw, "openai", mock_openai)

        result = await gw.generate("prompt")
        assert result.provider == "openai"

    @pytest.mark.asyncio
    async def test_both_providers_fail_raises(self):
        gw = _make_gateway(
            provider_keys={"gemini": "key", "openai": "key"},
            default_provider="gemini",
            fallback_enabled=True,
            fallback_action="switch_model",
            fallback_provider="openai",
        )
        for name in ("gemini", "openai"):
            mock = MagicMock()
            mock.generate = AsyncMock(side_effect=AIProviderError("fail", provider=name))
            _inject_mock_provider(gw, name, mock)

        with pytest.raises(AIProviderError):
            await gw.generate("prompt")
