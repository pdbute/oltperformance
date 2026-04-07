"""Unit tests para auth_routes.py — endpoints de login, logout y creación de usuarios."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from olt_perf_tester.web.auth import AuthService


@pytest.fixture(autouse=True)
def _enable_auth(monkeypatch):
    """Habilita auth para todos los tests de este módulo."""
    monkeypatch.delenv("AUTH_DISABLED", raising=False)


@pytest.fixture()
def auth_service(tmp_path):
    """Crea un AuthService temporal e inyecta en app."""
    import olt_perf_tester.web.app as app_module

    db_path = str(tmp_path / "test_auth_routes.db")
    svc = AuthService(db_path=db_path, secret_key="routes-test-secret")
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
def seeded_service(auth_service: AuthService) -> AuthService:
    """AuthService con un usuario 'admin' / 'secret123' pre-creado."""
    auth_service.create_user("admin", "secret123")
    return auth_service


@pytest.fixture()
def valid_token(seeded_service: AuthService) -> str:
    token = seeded_service.authenticate("admin", "secret123")
    assert token is not None
    return token


# -----------------------------------------------------------------------
# POST /api/auth/login
# -----------------------------------------------------------------------

class TestLogin:
    def test_login_success(self, client, seeded_service):
        resp = client.post("/api/auth/login", json={"username": "admin", "password": "secret123"})
        assert resp.status_code == 200
        data = resp.json()
        assert "token" in data
        assert data["expires_in"] == 28800

    def test_login_wrong_password(self, client, seeded_service):
        resp = client.post("/api/auth/login", json={"username": "admin", "password": "wrong"})
        assert resp.status_code == 401
        assert resp.json()["detail"] == "Credenciales inválidas"

    def test_login_nonexistent_user(self, client, seeded_service):
        resp = client.post("/api/auth/login", json={"username": "ghost", "password": "pass"})
        assert resp.status_code == 401
        assert resp.json()["detail"] == "Credenciales inválidas"

    def test_login_uniform_error_message(self, client, seeded_service):
        """Req 11.3: mismo mensaje para usuario inexistente y contraseña incorrecta."""
        r1 = client.post("/api/auth/login", json={"username": "ghost", "password": "x"})
        r2 = client.post("/api/auth/login", json={"username": "admin", "password": "x"})
        assert r1.status_code == r2.status_code == 401
        assert r1.json()["detail"] == r2.json()["detail"] == "Credenciales inválidas"

    def test_login_returns_valid_jwt(self, client, seeded_service):
        resp = client.post("/api/auth/login", json={"username": "admin", "password": "secret123"})
        token = resp.json()["token"]
        # El token debe ser aceptado por el middleware
        status_resp = client.get(
            "/api/test/status",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert status_resp.status_code != 401


# -----------------------------------------------------------------------
# POST /api/auth/logout
# -----------------------------------------------------------------------

class TestLogout:
    def test_logout_invalidates_token(self, client, seeded_service, valid_token):
        # Token funciona antes de logout
        resp = client.get(
            "/api/test/status",
            headers={"Authorization": f"Bearer {valid_token}"},
        )
        assert resp.status_code != 401

        # Logout
        resp = client.post(
            "/api/auth/logout",
            headers={"Authorization": f"Bearer {valid_token}"},
        )
        assert resp.status_code == 200
        assert resp.json()["detail"] == "Sesión cerrada"

        # Token ya no funciona
        resp = client.get(
            "/api/test/status",
            headers={"Authorization": f"Bearer {valid_token}"},
        )
        assert resp.status_code == 401

    def test_logout_without_token_returns_401(self, client, seeded_service):
        resp = client.post("/api/auth/logout")
        assert resp.status_code == 401

    def test_logout_with_empty_bearer_returns_401(self, client, seeded_service):
        resp = client.post(
            "/api/auth/logout",
            headers={"Authorization": "Bearer "},
        )
        assert resp.status_code == 401


# -----------------------------------------------------------------------
# POST /api/auth/users
# -----------------------------------------------------------------------

class TestCreateUser:
    def test_create_user_success(self, client, auth_service, valid_token):
        resp = client.post(
            "/api/auth/users",
            json={"username": "newuser", "password": "newpass"},
            headers={"Authorization": f"Bearer {valid_token}"},
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["username"] == "newuser"
        assert "id" in data
        assert "created_at" in data

    def test_create_user_duplicate_returns_409(self, client, seeded_service, valid_token):
        resp = client.post(
            "/api/auth/users",
            json={"username": "admin", "password": "other"},
            headers={"Authorization": f"Bearer {valid_token}"},
        )
        assert resp.status_code == 409
        assert "ya existe" in resp.json()["detail"]

    def test_create_user_is_protected(self, client, auth_service):
        """Req 11.1: endpoint protegido requiere JWT."""
        resp = client.post(
            "/api/auth/users",
            json={"username": "hacker", "password": "pass"},
        )
        assert resp.status_code == 401

    def test_created_user_can_login(self, client, auth_service, valid_token):
        # Crear usuario
        client.post(
            "/api/auth/users",
            json={"username": "bob", "password": "bobpass"},
            headers={"Authorization": f"Bearer {valid_token}"},
        )
        # Login con el nuevo usuario
        resp = client.post("/api/auth/login", json={"username": "bob", "password": "bobpass"})
        assert resp.status_code == 200
        assert "token" in resp.json()
