"""Unit tests para JWT Auth Middleware en app.py."""

from __future__ import annotations

import os
import tempfile

import jwt
import pytest
from fastapi.testclient import TestClient

from olt_perf_tester.web.auth import AuthService


@pytest.fixture(autouse=True)
def _enable_auth(monkeypatch):
    """Habilita auth para todos los tests de este módulo."""
    monkeypatch.delenv("AUTH_DISABLED", raising=False)


@pytest.fixture()
def auth_service(tmp_path):
    """Crea un AuthService temporal y lo inyecta en app."""
    import olt_perf_tester.web.app as app_module

    db_path = str(tmp_path / "test_mw.db")
    svc = AuthService(db_path=db_path, secret_key="mw-test-secret")
    svc.create_user("testuser", "testpass")
    # Inyectar en el módulo app
    old = app_module._auth_service
    app_module._auth_service = svc
    yield svc
    app_module._auth_service = old
    svc.close()


@pytest.fixture()
def client():
    from olt_perf_tester.web.app import app
    return TestClient(app, raise_server_exceptions=False)


@pytest.fixture()
def valid_token(auth_service: AuthService) -> str:
    token = auth_service.authenticate("testuser", "testpass")
    assert token is not None
    return token


class TestPublicRoutes:
    """Rutas públicas deben ser accesibles sin token."""

    def test_login_endpoint_is_public(self, client, auth_service):
        # POST /api/auth/login no requiere token del middleware.
        # El endpoint existe y retorna 401 por credenciales inválidas,
        # pero el detalle del error es del endpoint, no del middleware.
        resp = client.post("/api/auth/login", json={"username": "x", "password": "y"})
        # El 401 viene del endpoint (credenciales inválidas), no del middleware
        # (que diría "Token de autenticación requerido").
        if resp.status_code == 401:
            assert resp.json()["detail"] == "Credenciales inválidas"

    def test_docs_is_public(self, client, auth_service):
        resp = client.get("/docs")
        assert resp.status_code != 401

    def test_openapi_json_is_public(self, client, auth_service):
        resp = client.get("/openapi.json")
        assert resp.status_code == 200

    def test_events_sse_is_public(self, client, auth_service):
        resp = client.get("/api/events")
        # SSE puede retornar 200 (streaming) — no debe ser 401
        assert resp.status_code != 401


class TestProtectedRoutes:
    """Rutas protegidas deben requerir token válido."""

    def test_no_token_returns_401(self, client, auth_service):
        resp = client.get("/api/test/status")
        assert resp.status_code == 401
        assert "Token" in resp.json()["detail"]

    def test_invalid_bearer_format_returns_401(self, client, auth_service):
        resp = client.get(
            "/api/test/status",
            headers={"Authorization": "Basic abc123"},
        )
        assert resp.status_code == 401

    def test_empty_bearer_token_returns_401(self, client, auth_service):
        resp = client.get(
            "/api/test/status",
            headers={"Authorization": "Bearer "},
        )
        assert resp.status_code == 401

    def test_garbage_token_returns_401(self, client, auth_service):
        resp = client.get(
            "/api/test/status",
            headers={"Authorization": "Bearer not.a.real.token"},
        )
        assert resp.status_code == 401
        assert "inválido" in resp.json()["detail"] or "expirado" in resp.json()["detail"]

    def test_expired_token_returns_401(self, client, auth_service):
        """Token con exp en el pasado debe ser rechazado."""
        payload = {"sub": "testuser", "jti": "abc", "iat": 1000, "exp": 1001}
        token = jwt.encode(payload, "mw-test-secret", algorithm="HS256")
        resp = client.get(
            "/api/test/status",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 401

    def test_revoked_token_returns_401(self, client, auth_service, valid_token):
        # Primero funciona
        resp = client.get(
            "/api/test/status",
            headers={"Authorization": f"Bearer {valid_token}"},
        )
        assert resp.status_code != 401

        # Revocar
        auth_service.invalidate_token(valid_token)

        # Ahora debe fallar
        resp = client.get(
            "/api/test/status",
            headers={"Authorization": f"Bearer {valid_token}"},
        )
        assert resp.status_code == 401

    def test_valid_token_allows_access(self, client, auth_service, valid_token):
        resp = client.get(
            "/api/test/status",
            headers={"Authorization": f"Bearer {valid_token}"},
        )
        # Debe pasar el middleware (status puede ser 200, no 401)
        assert resp.status_code != 401


class TestAuthDisabled:
    """Cuando AUTH_DISABLED=1, el middleware no bloquea nada."""

    def test_protected_route_accessible_without_token(self, monkeypatch):
        monkeypatch.setenv("AUTH_DISABLED", "1")
        from olt_perf_tester.web.app import app
        client = TestClient(app, raise_server_exceptions=False)
        resp = client.get("/api/test/status")
        assert resp.status_code != 401


class TestNoAuthService:
    """Cuando _auth_service es None, el middleware deja pasar (modo degradado)."""

    def test_no_auth_service_allows_access(self, monkeypatch):
        import olt_perf_tester.web.app as app_module
        monkeypatch.delenv("AUTH_DISABLED", raising=False)
        old = app_module._auth_service
        app_module._auth_service = None
        try:
            from olt_perf_tester.web.app import app
            client = TestClient(app, raise_server_exceptions=False)
            resp = client.get("/api/test/status")
            assert resp.status_code != 401
        finally:
            app_module._auth_service = old
