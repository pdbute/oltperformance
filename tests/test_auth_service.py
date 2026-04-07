"""Unit tests para AuthService."""

from __future__ import annotations

import os
import tempfile
import time

import bcrypt
import jwt
import pytest

from olt_perf_tester.web.auth import AuthService, User, TOKEN_EXPIRY_SECONDS


@pytest.fixture()
def auth_service(tmp_path):
    """Crea un AuthService con BD temporal."""
    db_path = str(tmp_path / "test_auth.db")
    svc = AuthService(db_path=db_path, secret_key="test-secret-key-12345")
    yield svc
    svc.close()


class TestCreateUser:
    def test_create_user_returns_user(self, auth_service: AuthService):
        user = auth_service.create_user("admin", "password123")
        assert isinstance(user, User)
        assert user.username == "admin"
        assert user.id is not None

    def test_password_is_hashed_with_bcrypt(self, auth_service: AuthService):
        user = auth_service.create_user("admin", "mypassword")
        assert user.password_hash != "mypassword"
        assert user.password_hash.startswith("$2")
        assert bcrypt.checkpw(
            "mypassword".encode("utf-8"),
            user.password_hash.encode("utf-8"),
        )

    def test_duplicate_username_raises(self, auth_service: AuthService):
        auth_service.create_user("admin", "pass1")
        with pytest.raises(Exception):
            auth_service.create_user("admin", "pass2")


class TestAuthenticate:
    def test_valid_credentials_return_token(self, auth_service: AuthService):
        auth_service.create_user("admin", "secret")
        token = auth_service.authenticate("admin", "secret")
        assert token is not None
        assert isinstance(token, str)

    def test_wrong_password_returns_none(self, auth_service: AuthService):
        auth_service.create_user("admin", "secret")
        result = auth_service.authenticate("admin", "wrong")
        assert result is None

    def test_nonexistent_user_returns_none(self, auth_service: AuthService):
        result = auth_service.authenticate("ghost", "pass")
        assert result is None

    def test_uniform_error_for_bad_user_and_bad_password(self, auth_service: AuthService):
        """Both bad-user and bad-password return None (uniform error)."""
        auth_service.create_user("admin", "secret")
        assert auth_service.authenticate("nouser", "secret") is None
        assert auth_service.authenticate("admin", "wrong") is None

    def test_token_payload_structure(self, auth_service: AuthService):
        auth_service.create_user("admin", "secret")
        token = auth_service.authenticate("admin", "secret")
        payload = jwt.decode(token, "test-secret-key-12345", algorithms=["HS256"])
        assert payload["sub"] == "admin"
        assert "jti" in payload
        assert "iat" in payload
        assert "exp" in payload

    def test_token_expiry_is_8_hours(self, auth_service: AuthService):
        auth_service.create_user("admin", "secret")
        token = auth_service.authenticate("admin", "secret")
        payload = jwt.decode(token, "test-secret-key-12345", algorithms=["HS256"])
        assert payload["exp"] - payload["iat"] == TOKEN_EXPIRY_SECONDS


class TestVerifyToken:
    def test_valid_token_returns_payload(self, auth_service: AuthService):
        auth_service.create_user("admin", "secret")
        token = auth_service.authenticate("admin", "secret")
        payload = auth_service.verify_token(token)
        assert payload is not None
        assert payload["sub"] == "admin"

    def test_invalid_token_returns_none(self, auth_service: AuthService):
        assert auth_service.verify_token("not.a.valid.token") is None

    def test_tampered_token_returns_none(self, auth_service: AuthService):
        auth_service.create_user("admin", "secret")
        token = auth_service.authenticate("admin", "secret")
        # Tamper with the token
        tampered = token[:-5] + "XXXXX"
        assert auth_service.verify_token(tampered) is None

    def test_wrong_secret_token_returns_none(self, auth_service: AuthService):
        """Token signed with a different secret is rejected."""
        payload = {"sub": "admin", "jti": "abc", "iat": 1000, "exp": 9999999999}
        token = jwt.encode(payload, "wrong-secret", algorithm="HS256")
        assert auth_service.verify_token(token) is None

    def test_revoked_token_returns_none(self, auth_service: AuthService):
        auth_service.create_user("admin", "secret")
        token = auth_service.authenticate("admin", "secret")
        auth_service.invalidate_token(token)
        assert auth_service.verify_token(token) is None


class TestInvalidateToken:
    def test_invalidate_makes_token_unverifiable(self, auth_service: AuthService):
        auth_service.create_user("admin", "secret")
        token = auth_service.authenticate("admin", "secret")
        assert auth_service.verify_token(token) is not None
        auth_service.invalidate_token(token)
        assert auth_service.verify_token(token) is None

    def test_invalidate_garbage_token_does_not_raise(self, auth_service: AuthService):
        # Should not raise
        auth_service.invalidate_token("garbage.token.here")

    def test_double_invalidate_does_not_raise(self, auth_service: AuthService):
        auth_service.create_user("admin", "secret")
        token = auth_service.authenticate("admin", "secret")
        auth_service.invalidate_token(token)
        auth_service.invalidate_token(token)  # Should not raise


class TestSQLiteTables:
    def test_users_table_exists(self, auth_service: AuthService):
        cur = auth_service._conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='users'"
        )
        assert cur.fetchone() is not None

    def test_revoked_tokens_table_exists(self, auth_service: AuthService):
        cur = auth_service._conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='revoked_tokens'"
        )
        assert cur.fetchone() is not None
