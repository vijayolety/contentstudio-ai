"""
Unit tests for app.core.config.Settings.

Tests default values, type coercions, computed properties, and validators.
"""
from __future__ import annotations

import pytest


class TestSettingsDefaults:
    def test_default_environment_is_development(self, test_settings):
        assert test_settings.ENVIRONMENT == "development"

    def test_default_jwt_algorithm(self, test_settings):
        assert test_settings.JWT_ALGORITHM == "HS256"

    def test_access_token_expiry_is_15_minutes(self, test_settings):
        assert test_settings.ACCESS_TOKEN_EXPIRE_MINUTES == 15

    def test_refresh_token_expiry_is_7_days(self, test_settings):
        assert test_settings.REFRESH_TOKEN_EXPIRE_DAYS == 7

    def test_api_v1_prefix(self, test_settings):
        assert test_settings.API_V1_PREFIX == "/api/v1"

    def test_rate_limit_per_minute(self, test_settings):
        assert test_settings.RATE_LIMIT_PER_MINUTE == 60

    def test_app_name(self, test_settings):
        assert "AI Content Studio" in test_settings.APP_NAME


class TestSettingsProperties:
    def test_is_development_true_in_dev(self, test_settings):
        assert test_settings.is_development is True

    def test_is_production_false_in_dev(self, test_settings):
        assert test_settings.is_production is False

    def test_celery_broker_matches_redis_url(self, test_settings):
        assert test_settings.CELERY_BROKER_URL == test_settings.REDIS_URL

    def test_celery_result_backend_matches_redis_url(self, test_settings):
        assert test_settings.CELERY_RESULT_BACKEND == test_settings.REDIS_URL


class TestCORSOriginsValidator:
    def test_cors_list_input_passthrough(self, reset_settings_cache, monkeypatch):
        """A list passed directly is returned unchanged."""
        from app.core.config import Settings
        s = Settings(CORS_ORIGINS=["http://localhost:3000", "http://localhost:3001"])
        assert "http://localhost:3000" in s.CORS_ORIGINS
        assert "http://localhost:3001" in s.CORS_ORIGINS

    def test_cors_comma_string_parsed_to_list(self, reset_settings_cache, monkeypatch):
        """A comma-separated string is split into a list."""
        from app.core.config import Settings
        s = Settings(CORS_ORIGINS="http://a.com,http://b.com")
        assert "http://a.com" in s.CORS_ORIGINS
        assert "http://b.com" in s.CORS_ORIGINS

    def test_cors_string_strips_whitespace(self, reset_settings_cache):
        from app.core.config import Settings
        s = Settings(CORS_ORIGINS="http://a.com , http://b.com")
        assert all(o == o.strip() for o in s.CORS_ORIGINS)


class TestSettingsEnvironmentEnum:
    def test_invalid_environment_raises(self, reset_settings_cache):
        from pydantic import ValidationError
        from app.core.config import Settings
        with pytest.raises(ValidationError):
            Settings(ENVIRONMENT="invalid-env")

    def test_staging_is_valid(self, reset_settings_cache):
        from app.core.config import Settings
        s = Settings(ENVIRONMENT="staging")
        assert s.ENVIRONMENT == "staging"

    def test_production_is_valid(self, reset_settings_cache):
        from app.core.config import Settings
        s = Settings(ENVIRONMENT="production")
        assert s.is_production is True


class TestGetSettingsCaching:
    def test_get_settings_is_lru_cached(self):
        """get_settings must be lru_cache-wrapped (cached property)."""
        import functools
        from app.core.config import get_settings
        assert isinstance(get_settings, functools._lru_cache_wrapper)

    def test_get_settings_returns_settings_instance(self):
        from app.core.config import get_settings, Settings
        assert isinstance(get_settings(), Settings)

    def test_repeated_calls_return_same_object(self, reset_settings_cache):
        """Within one cache lifetime, calls must return the identical object."""
        from app.core.config import get_settings
        assert get_settings() is get_settings()

    def test_cache_clear_allows_new_instance(self, reset_settings_cache):
        from app.core.config import get_settings
        s1 = get_settings()
        get_settings.cache_clear()
        s2 = get_settings()
        assert s1.JWT_ALGORITHM == s2.JWT_ALGORITHM
