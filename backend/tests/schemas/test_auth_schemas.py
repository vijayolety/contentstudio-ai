"""
Pydantic validation tests for auth schemas.
"""
from __future__ import annotations

import pytest
from pydantic import ValidationError


class TestRegisterRequest:
    def test_valid_registration(self):
        from app.schemas.auth import RegisterRequest
        req = RegisterRequest(
            email="user@example.com",
            password="securepassword123",
            full_name="Alice Smith",
        )
        assert req.email == "user@example.com"
        assert req.full_name == "Alice Smith"

    def test_invalid_email_raises(self):
        from app.schemas.auth import RegisterRequest
        with pytest.raises(ValidationError):
            RegisterRequest(email="not-an-email", password="pass1234", full_name="Alice")

    def test_password_too_short_raises(self):
        from app.schemas.auth import RegisterRequest
        with pytest.raises(ValidationError):
            RegisterRequest(email="u@example.com", password="short", full_name="Alice")

    def test_password_minimum_8_chars(self):
        from app.schemas.auth import RegisterRequest
        req = RegisterRequest(email="u@example.com", password="12345678", full_name="Alice")
        assert len(req.password) == 8

    def test_password_max_128_chars(self):
        from app.schemas.auth import RegisterRequest
        with pytest.raises(ValidationError):
            RegisterRequest(email="u@example.com", password="a" * 129, full_name="Alice")

    def test_full_name_cannot_be_empty(self):
        from app.schemas.auth import RegisterRequest
        with pytest.raises(ValidationError):
            RegisterRequest(email="u@example.com", password="pass1234", full_name="")

    def test_full_name_max_255_chars(self):
        from app.schemas.auth import RegisterRequest
        with pytest.raises(ValidationError):
            RegisterRequest(email="u@example.com", password="pass1234", full_name="A" * 256)


class TestLoginRequest:
    def test_valid_login(self):
        from app.schemas.auth import LoginRequest
        req = LoginRequest(email="user@example.com", password="pass")
        assert req.email == "user@example.com"

    def test_invalid_email_raises(self):
        from app.schemas.auth import LoginRequest
        with pytest.raises(ValidationError):
            LoginRequest(email="bad-email", password="pass")

    def test_empty_password_raises(self):
        from app.schemas.auth import LoginRequest
        with pytest.raises(ValidationError):
            LoginRequest(email="u@example.com", password="")


class TestVerifyEmailRequest:
    def test_valid_verify(self):
        from app.schemas.auth import VerifyEmailRequest
        req = VerifyEmailRequest(email="u@example.com", otp="123456")
        assert req.otp == "123456"

    def test_otp_must_be_exactly_6_chars(self):
        from app.schemas.auth import VerifyEmailRequest
        with pytest.raises(ValidationError):
            VerifyEmailRequest(email="u@example.com", otp="12345")  # 5 chars
        with pytest.raises(ValidationError):
            VerifyEmailRequest(email="u@example.com", otp="1234567")  # 7 chars


class TestTokenResponse:
    def test_token_response_structure(self):
        from app.schemas.auth import TokenResponse
        resp = TokenResponse(
            access_token="access.token.here",
            refresh_token="refresh-token-value",
        )
        assert resp.token_type == "bearer"
        assert resp.access_token == "access.token.here"
        assert resp.refresh_token == "refresh-token-value"

    def test_token_type_defaults_to_bearer(self):
        from app.schemas.auth import TokenResponse
        resp = TokenResponse(access_token="a", refresh_token="r")
        assert resp.token_type == "bearer"


class TestUserResponse:
    def test_user_response_structure(self):
        from app.schemas.auth import UserResponse
        user = UserResponse(
            id="uuid-123",
            email="user@example.com",
            full_name="Alice Smith",
            is_active=True,
            is_verified=True,
        )
        assert user.avatar_url is None

    def test_user_response_with_avatar(self):
        from app.schemas.auth import UserResponse
        user = UserResponse(
            id="uuid-123",
            email="user@example.com",
            full_name="Alice",
            is_active=True,
            is_verified=False,
            avatar_url="https://example.com/avatar.png",
        )
        assert user.avatar_url == "https://example.com/avatar.png"
        assert user.is_verified is False
