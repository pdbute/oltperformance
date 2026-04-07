# Feature: web-pro-enhancements
# Property 20: Rechazo de acceso no autenticado
"""
Property test for JWT Auth Middleware.

- Property 20: For any protected API endpoint, a request without JWT token
  or with an invalid token must return HTTP 401.

Uses Hypothesis to generate random protected paths and invalid tokens.

**Validates: Requirements 11.1**
"""

from __future__ import annotations

import string

from hypothesis import given, settings, assume, HealthCheck
from hypothesis import strategies as st

import olt_perf_tester.web.app as app_module
from olt_perf_tester.web.app import app, PUBLIC_PATHS, PUBLIC_PREFIXES
from olt_perf_tester.web.auth import AuthService
from fastapi.testclient import TestClient

import pytest


# ---------------------------------------------------------------------------
# Strategies
# ---------------------------------------------------------------------------

# Known protected API paths that exist in the application
_KNOWN_PROTECTED_PATHS: list[str] = [
    "/api/test/status",
    "/api/results",
    "/api/results/csv",
    "/api/ont/query",
    "/api/ont/store",
    "/api/olts",
    "/api/history",
    "/api/alarms",
    "/api/health/1",
    "/api/scheduler/jobs",
]

# Strategy: pick from known protected paths
_known_path_st = st.sampled_from(_KNOWN_PROTECTED_PATHS)

# Strategy: generate random /api/* paths that are NOT public
_path_segment_st = st.text(
    alphabet=string.ascii_lowercase + string.digits,
    min_size=1,
    max_size=12,
)

_random_api_path_st = st.builds(
    lambda segments: "/api/" + "/".join(segments),
    st.lists(_path_segment_st, min_size=1, max_size=3),
)

# Combined strategy: mix known and random protected paths
_protected_path_st = st.one_of(_known_path_st, _random_api_path_st)

# Strategy: generate garbage tokens (not valid JWTs)
_garbage_token_st = st.text(
    alphabet=string.ascii_letters + string.digits + ".-_",
    min_size=1,
    max_size=80,
)

_SECRET_KEY = "prop-test-mw-secret-key-12345"


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(autouse=True)
def _disable_auth_env(monkeypatch):
    """Ensure AUTH_DISABLED is not set so middleware is active."""
    monkeypatch.delenv("AUTH_DISABLED", raising=False)


@pytest.fixture()
def auth_service(tmp_path):
    """Create a temporary AuthService and inject it into app module."""
    db_path = str(tmp_path / "prop_mw.db")
    svc = AuthService(db_path=db_path, secret_key=_SECRET_KEY)
    old = app_module._auth_service
    app_module._auth_service = svc
    yield svc
    app_module._auth_service = old
    svc.close()


@pytest.fixture()
def client():
    return TestClient(app, raise_server_exceptions=False)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _is_public(path: str) -> bool:
    """Mirror the app's _is_public_path logic."""
    if path in PUBLIC_PATHS:
        return True
    for prefix in PUBLIC_PREFIXES:
        if path.startswith(prefix):
            return True
    return False


# ---------------------------------------------------------------------------
# Property 20 — Rechazo de acceso no autenticado (no token)
# ---------------------------------------------------------------------------

@settings(max_examples=30, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(path=_protected_path_st)
def test_property_20_no_token_returns_401(
    path: str,
    client: TestClient,
    auth_service: AuthService,
) -> None:
    """For any protected API endpoint, a request without JWT token must
    return HTTP 401.

    **Validates: Requirements 11.1**
    """
    assume(not _is_public(path))

    resp = client.get(path)
    assert resp.status_code == 401, (
        f"Expected 401 for protected path {path!r} without token, "
        f"got {resp.status_code}"
    )


# ---------------------------------------------------------------------------
# Property 20 — Rechazo de acceso no autenticado (invalid token)
# ---------------------------------------------------------------------------

@settings(max_examples=30, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(path=_protected_path_st, token=_garbage_token_st)
def test_property_20_invalid_token_returns_401(
    path: str,
    token: str,
    client: TestClient,
    auth_service: AuthService,
) -> None:
    """For any protected API endpoint, a request with an invalid/garbage
    JWT token must return HTTP 401.

    **Validates: Requirements 11.1**
    """
    assume(not _is_public(path))

    resp = client.get(
        path,
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 401, (
        f"Expected 401 for protected path {path!r} with invalid token, "
        f"got {resp.status_code}"
    )
