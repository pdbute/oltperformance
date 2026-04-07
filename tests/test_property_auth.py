# Feature: web-pro-enhancements
# Properties 21, 22, 23: AuthService property tests
"""
Property tests for AuthService covering:

- Property 21: Creación de JWT con expiración correcta
- Property 22: Uniformidad de errores de autenticación
- Property 23: Hashing seguro de contraseñas

Uses Hypothesis with max_examples=50 (bcrypt is slow).
"""

from __future__ import annotations

import bcrypt
import jwt
from hypothesis import given, settings
from hypothesis import strategies as st

from olt_perf_tester.web.auth import AuthService, TOKEN_EXPIRY_SECONDS


# ---------------------------------------------------------------------------
# Strategies
# ---------------------------------------------------------------------------

_username_st = st.text(
    alphabet="abcdefghijklmnopqrstuvwxyz0123456789",
    min_size=1,
    max_size=20,
)

_password_st = st.text(
    alphabet="abcdefghijklmnopqrstuvwxyz0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ",
    min_size=8,
    max_size=30,
)

_SECRET_KEY = "test-property-secret-key-12345"


# ---------------------------------------------------------------------------
# Property 21 — Creación de JWT con expiración correcta
# ---------------------------------------------------------------------------


@settings(max_examples=50, deadline=None)
@given(username=_username_st, password=_password_st)
def test_property_21_jwt_expiry_is_8_hours(
    username: str,
    password: str,
    tmp_path_factory,
) -> None:
    # Feature: web-pro-enhancements, Property 21: Creación de JWT con expiración correcta
    """For any valid credentials (username, password), the login endpoint must
    return a JWT whose `exp` claim is exactly 8 hours (28800 seconds) after
    the `iat` moment.

    **Validates: Requirements 11.2**
    """
    db_path = str(tmp_path_factory.mktemp("db") / "test.db")
    svc = AuthService(db_path=db_path, secret_key=_SECRET_KEY)
    try:
        svc.create_user(username, password)
        token = svc.authenticate(username, password)
        assert token is not None, "authenticate must return a token for valid credentials"

        payload = jwt.decode(token, _SECRET_KEY, algorithms=["HS256"])
        assert "iat" in payload, "JWT must contain 'iat' claim"
        assert "exp" in payload, "JWT must contain 'exp' claim"
        assert payload["exp"] - payload["iat"] == TOKEN_EXPIRY_SECONDS, (
            f"exp - iat must be {TOKEN_EXPIRY_SECONDS}, "
            f"got {payload['exp'] - payload['iat']}"
        )
    finally:
        svc.close()


# ---------------------------------------------------------------------------
# Property 22 — Uniformidad de errores de autenticación
# ---------------------------------------------------------------------------


@settings(max_examples=50, deadline=None)
@given(
    real_username=_username_st,
    real_password=_password_st,
    fake_username=_username_st,
    fake_password=_password_st,
)
def test_property_22_uniform_auth_errors(
    real_username: str,
    real_password: str,
    fake_username: str,
    fake_password: str,
    tmp_path_factory,
) -> None:
    # Feature: web-pro-enhancements, Property 22: Uniformidad de errores de autenticación
    """For any combination of invalid credentials (nonexistent user, wrong
    password, both wrong), authenticate must return None without revealing
    which field is incorrect.

    **Validates: Requirements 11.3**
    """
    db_path = str(tmp_path_factory.mktemp("db") / "test.db")
    svc = AuthService(db_path=db_path, secret_key=_SECRET_KEY)
    try:
        svc.create_user(real_username, real_password)

        # Case 1: nonexistent user (ensure fake_username differs)
        if fake_username != real_username:
            result = svc.authenticate(fake_username, real_password)
            assert result is None, (
                "authenticate must return None for nonexistent user"
            )

        # Case 2: wrong password (ensure fake_password differs)
        if fake_password != real_password:
            result = svc.authenticate(real_username, fake_password)
            assert result is None, (
                "authenticate must return None for wrong password"
            )

        # Case 3: both wrong
        if fake_username != real_username and fake_password != real_password:
            result = svc.authenticate(fake_username, fake_password)
            assert result is None, (
                "authenticate must return None when both user and password are wrong"
            )
    finally:
        svc.close()


# ---------------------------------------------------------------------------
# Property 23 — Hashing seguro de contraseñas
# ---------------------------------------------------------------------------


@settings(max_examples=50, deadline=None)
@given(username=_username_st, password=_password_st)
def test_property_23_secure_password_hashing(
    username: str,
    password: str,
    tmp_path_factory,
) -> None:
    # Feature: web-pro-enhancements, Property 23: Hashing seguro de contraseñas
    """For any user created with a plaintext password, the stored password_hash
    must be a valid bcrypt hash (prefix `$2b`), the original password must not
    appear in the hash, and `bcrypt.checkpw(password, password_hash)` must
    return True.

    **Validates: Requirements 11.4**
    """
    db_path = str(tmp_path_factory.mktemp("db") / "test.db")
    svc = AuthService(db_path=db_path, secret_key=_SECRET_KEY)
    try:
        user = svc.create_user(username, password)

        # Must be a valid bcrypt hash with $2b prefix
        assert user.password_hash.startswith("$2b"), (
            f"password_hash must start with '$2b', got {user.password_hash[:4]!r}"
        )

        # Original password must not appear in the hash
        assert password not in user.password_hash, (
            "plaintext password must not appear in the hash"
        )

        # bcrypt.checkpw must verify the password
        assert bcrypt.checkpw(
            password.encode("utf-8"),
            user.password_hash.encode("utf-8"),
        ), "bcrypt.checkpw must return True for the original password"
    finally:
        svc.close()
