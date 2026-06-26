"""
Unit tests for app.core.security.

Covers: password hashing, JWT tokens, OTP generation,
token hashing, and AES-Fernet encryption/decryption.
No database or network calls required.
"""
from __future__ import annotations

import re
from datetime import timedelta

import pytest
from jose import JWTError


# ── Password Hashing ──────────────────────────────────────────────────────────

class TestPasswordHashing:
    def test_hash_returns_string(self):
        from app.core.security import hash_password
        result = hash_password("mypassword")
        assert isinstance(result, str)

    def test_hash_is_bcrypt_format(self):
        from app.core.security import hash_password
        result = hash_password("mypassword")
        assert result.startswith("$2b$") or result.startswith("$2a$")

    def test_same_password_produces_different_hashes(self):
        """bcrypt uses random salt — two hashes of the same password differ."""
        from app.core.security import hash_password
        h1 = hash_password("password123")
        h2 = hash_password("password123")
        assert h1 != h2

    def test_verify_correct_password(self):
        from app.core.security import hash_password, verify_password
        hashed = hash_password("correct-password")
        assert verify_password("correct-password", hashed) is True

    def test_verify_wrong_password(self):
        from app.core.security import hash_password, verify_password
        hashed = hash_password("correct-password")
        assert verify_password("wrong-password", hashed) is False

    def test_verify_empty_password_fails(self):
        from app.core.security import hash_password, verify_password
        hashed = hash_password("real-password")
        assert verify_password("", hashed) is False

    def test_verify_invalid_hash_returns_false(self):
        from app.core.security import verify_password
        assert verify_password("anything", "not-a-valid-hash") is False

    def test_password_truncated_at_72_bytes(self):
        """bcrypt silently truncates at 72 bytes; passwords sharing the first
        72 bytes should verify against each other's hash."""
        from app.core.security import hash_password, verify_password
        base = "a" * 72
        long_pw = base + "extra-suffix-that-gets-truncated"
        hashed = hash_password(base)
        assert verify_password(long_pw, hashed) is True


# ── JWT Tokens ────────────────────────────────────────────────────────────────

class TestJWT:
    def test_create_access_token_returns_string(self):
        from app.core.security import create_access_token
        token = create_access_token("user-123")
        assert isinstance(token, str)
        assert len(token) > 0

    def test_access_token_has_three_segments(self):
        """JWTs consist of header.payload.signature."""
        from app.core.security import create_access_token
        token = create_access_token("user-123")
        assert token.count(".") == 2

    def test_decode_valid_token(self):
        from app.core.security import create_access_token, decode_access_token
        token = create_access_token("user-abc")
        payload = decode_access_token(token)
        assert payload["sub"] == "user-abc"

    def test_decoded_token_type_is_access(self):
        from app.core.security import create_access_token, decode_access_token
        token = create_access_token("user-abc")
        payload = decode_access_token(token)
        assert payload["type"] == "access"

    def test_token_includes_iat_and_exp(self):
        from app.core.security import create_access_token, decode_access_token
        token = create_access_token("user-abc")
        payload = decode_access_token(token)
        assert "iat" in payload
        assert "exp" in payload
        assert payload["exp"] > payload["iat"]

    def test_extra_claims_are_included(self):
        from app.core.security import create_access_token, decode_access_token
        token = create_access_token("user-abc", extra_claims={"role": "admin"})
        payload = decode_access_token(token)
        assert payload["role"] == "admin"

    def test_expired_token_raises_jwt_error(self):
        from app.core.security import create_access_token, decode_access_token
        # Create a token that expired 1 second in the past
        token = create_access_token("user-abc", expires_delta=timedelta(seconds=-1))
        with pytest.raises(JWTError):
            decode_access_token(token)

    def test_tampered_token_raises_jwt_error(self):
        from jose import jwt as jose_jwt
        from app.core.security import decode_access_token
        # Sign with a wrong secret — our app key must reject it
        wrong_key = "wrong-secret-key-never-used-by-the-app-123"
        fake_token = jose_jwt.encode(
            {"sub": "hacker", "type": "access"}, wrong_key, algorithm="HS256"
        )
        with pytest.raises(JWTError):
            decode_access_token(fake_token)

    def test_garbage_string_raises_jwt_error(self):
        from app.core.security import decode_access_token
        with pytest.raises(JWTError):
            decode_access_token("not.a.jwt")

    def test_custom_expiry_is_respected(self):
        """Token created with a 1-hour expiry should expire ~3600s from now."""
        from app.core.security import create_access_token, decode_access_token
        token = create_access_token("u", expires_delta=timedelta(hours=1))
        payload = decode_access_token(token)
        remaining = payload["exp"] - payload["iat"]
        assert 3590 <= remaining <= 3610


# ── Refresh Token ─────────────────────────────────────────────────────────────

class TestRefreshToken:
    def test_refresh_token_is_url_safe_string(self):
        from app.core.security import create_refresh_token
        token = create_refresh_token()
        assert isinstance(token, str)
        assert re.fullmatch(r"[A-Za-z0-9_\-]+", token)

    def test_refresh_token_sufficient_length(self):
        """token_urlsafe(64) → 86 base64 chars minimum."""
        from app.core.security import create_refresh_token
        assert len(create_refresh_token()) >= 80

    def test_refresh_tokens_are_unique(self):
        from app.core.security import create_refresh_token
        tokens = {create_refresh_token() for _ in range(10)}
        assert len(tokens) == 10


# ── Token Hashing ─────────────────────────────────────────────────────────────

class TestTokenHashing:
    def test_hash_token_is_hex_string(self):
        from app.core.security import hash_token
        result = hash_token("my-secret-token")
        assert re.fullmatch(r"[0-9a-f]{64}", result)  # SHA-256 = 64 hex chars

    def test_hash_token_is_deterministic(self):
        from app.core.security import hash_token
        assert hash_token("abc") == hash_token("abc")

    def test_different_tokens_produce_different_hashes(self):
        from app.core.security import hash_token
        assert hash_token("token-a") != hash_token("token-b")


# ── OTP Generation ────────────────────────────────────────────────────────────

class TestOTP:
    def test_otp_default_length_is_6(self):
        from app.core.security import generate_otp
        assert len(generate_otp()) == 6

    def test_otp_custom_length(self):
        from app.core.security import generate_otp
        assert len(generate_otp(length=8)) == 8

    def test_otp_is_numeric(self):
        from app.core.security import generate_otp
        otp = generate_otp()
        assert otp.isdigit()

    def test_otp_values_are_in_range(self):
        from app.core.security import generate_otp
        for _ in range(20):
            otp = generate_otp()
            assert all(c in "0123456789" for c in otp)

    def test_otp_is_random(self):
        from app.core.security import generate_otp
        otps = {generate_otp() for _ in range(50)}
        # With 50 attempts, at least a few should differ
        assert len(otps) > 1


# ── Encryption / Decryption ───────────────────────────────────────────────────

class TestEncryption:
    def test_encrypt_returns_string(self):
        from app.core.security import encrypt_value
        result = encrypt_value("my-api-key")
        assert isinstance(result, str)

    def test_encrypted_differs_from_plaintext(self):
        from app.core.security import encrypt_value
        plaintext = "my-api-key"
        assert encrypt_value(plaintext) != plaintext

    def test_encrypt_decrypt_roundtrip(self):
        from app.core.security import encrypt_value, decrypt_value
        plaintext = "sk-test-api-key-12345"
        assert decrypt_value(encrypt_value(plaintext)) == plaintext

    def test_encrypt_empty_string(self):
        from app.core.security import encrypt_value, decrypt_value
        assert decrypt_value(encrypt_value("")) == ""

    def test_encrypt_unicode(self):
        from app.core.security import encrypt_value, decrypt_value
        plaintext = "api-key-with-unicode-ABC"
        assert decrypt_value(encrypt_value(plaintext)) == plaintext

    def test_same_plaintext_different_ciphertext(self):
        """Fernet uses a random IV per encryption — same input, different output."""
        from app.core.security import encrypt_value
        c1 = encrypt_value("same-key")
        c2 = encrypt_value("same-key")
        assert c1 != c2

    def test_decrypt_wrong_ciphertext_raises(self):
        from app.core.security import decrypt_value
        from cryptography.fernet import InvalidToken
        with pytest.raises((InvalidToken, Exception)):
            decrypt_value("not-valid-fernet-ciphertext")
