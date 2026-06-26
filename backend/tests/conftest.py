"""
Shared pytest fixtures for the backend test suite.

Environment patching happens at module load time (before any app imports)
so that the lru_cache'd get_settings() always sees test values.
"""
from __future__ import annotations

import os
import sys
from unittest.mock import AsyncMock, MagicMock

# ── Prevent Celery/Redis connection at import time ────────────────────────────
# app.worker is imported inside the lifespan; stub it before any app module loads.
sys.modules.setdefault("app.worker", MagicMock())

# ── Test environment variables ────────────────────────────────────────────────
# Must be set before get_settings() is ever called.
# ENCRYPTION_KEY: base64.urlsafe_b64encode(b'12345678901234567890123456789012')
_TEST_ENV = {
    "JWT_SECRET_KEY": "test-jwt-secret-key-at-least-32-chars-long!!",
    "JWT_ALGORITHM": "HS256",
    "ENCRYPTION_KEY": "MTIzNDU2Nzg5MDEyMzQ1Njc4OTAxMjM0NTY3ODkwMTI=",
    "DATABASE_URL": "postgresql+asyncpg://test:test@localhost:5432/test_db",
    "REDIS_URL": "redis://localhost:6379/1",
    "ENVIRONMENT": "development",
    "SECRET_KEY": "test-secret-key-for-tests-only",
}

for _k, _v in _TEST_ENV.items():
    os.environ.setdefault(_k, _v)

# ── Fixtures ──────────────────────────────────────────────────────────────────
import pytest
from fastapi.testclient import TestClient


@pytest.fixture(scope="session")
def test_settings():
    """Return the (cached) settings instance loaded with test env vars."""
    from app.core.config import get_settings
    return get_settings()


@pytest.fixture
def reset_settings_cache():
    """Clear and restore the settings LRU cache around a single test."""
    from app.core.config import get_settings
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture(scope="session")
def test_app():
    """FastAPI application configured for testing (lifespan bypassed)."""
    from app.main import create_app
    from contextlib import asynccontextmanager

    @asynccontextmanager
    async def _noop_lifespan(app):
        yield

    application = create_app()
    application.router.lifespan_context = _noop_lifespan
    return application


@pytest.fixture(scope="session")
def client(test_app):
    """Synchronous TestClient wrapping the test app."""
    with TestClient(test_app, raise_server_exceptions=True) as c:
        yield c


@pytest.fixture
def mock_ai_provider():
    """A mock AIProvider whose generate() returns a canned AIResponse."""
    from app.gateway.base import AIResponse

    provider = MagicMock()
    provider.generate = AsyncMock(return_value=AIResponse(
        content="Generated content",
        provider="mock",
        model="mock-model",
        input_tokens=10,
        output_tokens=20,
        cost_usd=0.0001,
        latency_ms=150.0,
    ))
    return provider
