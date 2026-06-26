"""
Unit tests for app.core.exceptions.

Tests the exception hierarchy, default attributes, custom messages,
and the structured response format produced by the exception handlers.
"""
from __future__ import annotations

import pytest


# ── Exception Hierarchy ───────────────────────────────────────────────────────

class TestExceptionHierarchy:
    def test_all_domain_exceptions_inherit_app_exception(self):
        from app.core.exceptions import (
            AppException,
            AuthenticationError, InvalidTokenError, TokenExpiredError,
            InvalidRefreshTokenError, ForbiddenError, InsufficientRoleError,
            NotFoundError, ConflictError, EmailAlreadyExistsError,
            ValidationError, RateLimitExceededError,
            EmailNotVerifiedError, InvalidOTPError,
        )
        domain_exceptions = [
            AuthenticationError, InvalidTokenError, TokenExpiredError,
            InvalidRefreshTokenError, ForbiddenError, InsufficientRoleError,
            NotFoundError, ConflictError, EmailAlreadyExistsError,
            ValidationError, RateLimitExceededError,
            EmailNotVerifiedError, InvalidOTPError,
        ]
        for exc_cls in domain_exceptions:
            assert issubclass(exc_cls, AppException), f"{exc_cls.__name__} must inherit AppException"

    def test_app_exception_inherits_from_exception(self):
        from app.core.exceptions import AppException
        assert issubclass(AppException, Exception)

    def test_auth_exceptions_inherit_authentication_error(self):
        from app.core.exceptions import (
            AuthenticationError, InvalidTokenError,
            TokenExpiredError, InvalidRefreshTokenError,
        )
        for cls in (InvalidTokenError, TokenExpiredError, InvalidRefreshTokenError):
            assert issubclass(cls, AuthenticationError)

    def test_email_exists_inherits_conflict(self):
        from app.core.exceptions import ConflictError, EmailAlreadyExistsError
        assert issubclass(EmailAlreadyExistsError, ConflictError)

    def test_insufficient_role_inherits_forbidden(self):
        from app.core.exceptions import ForbiddenError, InsufficientRoleError
        assert issubclass(InsufficientRoleError, ForbiddenError)


# ── Status Codes ──────────────────────────────────────────────────────────────

class TestStatusCodes:
    @pytest.mark.parametrize("exc_cls,expected_status", [
        ("AuthenticationError", 401),
        ("InvalidTokenError", 401),
        ("TokenExpiredError", 401),
        ("InvalidRefreshTokenError", 401),
        ("ForbiddenError", 403),
        ("InsufficientRoleError", 403),
        ("EmailNotVerifiedError", 403),
        ("NotFoundError", 404),
        ("ConflictError", 409),
        ("EmailAlreadyExistsError", 409),
        ("ValidationError", 422),
        ("RateLimitExceededError", 429),
        ("InvalidOTPError", 400),
    ])
    def test_status_code(self, exc_cls: str, expected_status: int):
        import app.core.exceptions as exc_module
        cls = getattr(exc_module, exc_cls)
        assert cls.status_code == expected_status


# ── Error Codes ───────────────────────────────────────────────────────────────

class TestErrorCodes:
    def test_authentication_error_code(self):
        from app.core.exceptions import AuthenticationError
        assert AuthenticationError.error_code == "AUTHENTICATION_ERROR"

    def test_not_found_error_code(self):
        from app.core.exceptions import NotFoundError
        assert NotFoundError.error_code == "NOT_FOUND"

    def test_forbidden_error_code(self):
        from app.core.exceptions import ForbiddenError
        assert ForbiddenError.error_code == "FORBIDDEN"

    def test_rate_limit_error_code(self):
        from app.core.exceptions import RateLimitExceededError
        assert RateLimitExceededError.error_code == "RATE_LIMIT_EXCEEDED"

    def test_email_exists_error_code(self):
        from app.core.exceptions import EmailAlreadyExistsError
        assert EmailAlreadyExistsError.error_code == "EMAIL_ALREADY_EXISTS"


# ── Instantiation and Message Override ────────────────────────────────────────

class TestExceptionInstantiation:
    def test_default_message_used_when_none_provided(self):
        from app.core.exceptions import NotFoundError
        exc = NotFoundError()
        assert exc.message == "The requested resource was not found"

    def test_custom_message_overrides_default(self):
        from app.core.exceptions import NotFoundError
        exc = NotFoundError(message="Project not found")
        assert exc.message == "Project not found"

    def test_str_representation_matches_message(self):
        from app.core.exceptions import ConflictError
        exc = ConflictError("Custom conflict")
        assert "Custom conflict" in str(exc)

    def test_details_default_to_empty_list(self):
        from app.core.exceptions import AppException
        exc = AppException()
        assert exc.details == []

    def test_details_can_be_provided(self):
        from app.core.exceptions import ValidationError
        details = [{"field": "email", "msg": "invalid email"}]
        exc = ValidationError(details=details)
        assert exc.details == details

    def test_headers_default_to_none(self):
        from app.core.exceptions import AppException
        exc = AppException()
        assert exc.headers is None

    def test_headers_can_be_provided(self):
        from app.core.exceptions import AuthenticationError
        exc = AuthenticationError(headers={"WWW-Authenticate": "Bearer"})
        assert exc.headers == {"WWW-Authenticate": "Bearer"}

    def test_exception_is_raise_catchable(self):
        from app.core.exceptions import NotFoundError
        with pytest.raises(NotFoundError) as exc_info:
            raise NotFoundError("Resource gone")
        assert exc_info.value.status_code == 404

    def test_catch_as_app_exception(self):
        from app.core.exceptions import AppException, ForbiddenError
        with pytest.raises(AppException):
            raise ForbiddenError("Not allowed")
