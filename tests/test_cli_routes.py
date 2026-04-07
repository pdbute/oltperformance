"""Unit tests para cli_routes.py — endpoints de verificación CLI."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from olt_perf_tester.web.cli_routes import init_cli_service
from olt_perf_tester.web.cli_verify import CLIResult, CLIVerificationService


@pytest.fixture(autouse=True)
def _disable_auth(monkeypatch):
    """Desactiva auth para simplificar tests de rutas CLI."""
    monkeypatch.setenv("AUTH_DISABLED", "1")


@pytest.fixture()
def mock_cli_service():
    """Crea un mock del CLIVerificationService e inyecta en el módulo de rutas."""
    service = CLIVerificationService()
    init_cli_service(service)
    yield service
    init_cli_service(None)


@pytest.fixture()
def client():
    from olt_perf_tester.web.app import app
    return TestClient(app, raise_server_exceptions=False)


def _valid_cli_payload(**overrides) -> dict:
    defaults = {
        "protocol": "telnet",
        "host": "10.0.0.1",
        "port": 23,
        "username": "admin",
        "password": "secret",
        "command": "display ont info",
        "olt_model": "huawei",
    }
    defaults.update(overrides)
    return defaults


# -----------------------------------------------------------------------
# GET /api/cli/commands/{olt_model}
# -----------------------------------------------------------------------

class TestListCliCommands:
    def test_huawei_commands(self, client, mock_cli_service):
        resp = client.get("/api/cli/commands/huawei")
        assert resp.status_code == 200
        data = resp.json()
        assert data["olt_model"] == "huawei"
        assert isinstance(data["commands"], list)
        assert len(data["commands"]) > 0
        assert "display ont info" in data["commands"]

    def test_zte_commands(self, client, mock_cli_service):
        resp = client.get("/api/cli/commands/zte")
        assert resp.status_code == 200
        data = resp.json()
        assert data["olt_model"] == "zte"
        assert "show gpon onu detail-info" in data["commands"]

    def test_case_insensitive(self, client, mock_cli_service):
        resp = client.get("/api/cli/commands/HUAWEI")
        assert resp.status_code == 200
        assert resp.json()["olt_model"] == "huawei"

    def test_unsupported_model_returns_404(self, client, mock_cli_service):
        resp = client.get("/api/cli/commands/nokia")
        assert resp.status_code == 404
        assert "no soportado" in resp.json()["detail"]


# -----------------------------------------------------------------------
# POST /api/cli/execute
# -----------------------------------------------------------------------

class TestExecuteCli:
    def test_execute_success(self, client, mock_cli_service):
        mock_result = CLIResult(
            success=True,
            output="ONT info output here",
            error_message=None,
            execution_time_ms=150.5,
        )
        with patch.object(
            mock_cli_service, "execute_command", new_callable=AsyncMock, return_value=mock_result
        ):
            resp = client.post("/api/cli/execute", json=_valid_cli_payload())
            assert resp.status_code == 200
            data = resp.json()
            assert data["success"] is True
            assert data["output"] == "ONT info output here"
            assert data["error_message"] is None
            assert data["execution_time_ms"] == 150.5

    def test_execute_failure(self, client, mock_cli_service):
        mock_result = CLIResult(
            success=False,
            output="",
            error_message="timeout: Conexión excedió 30s",
            execution_time_ms=30000.0,
        )
        with patch.object(
            mock_cli_service, "execute_command", new_callable=AsyncMock, return_value=mock_result
        ):
            resp = client.post("/api/cli/execute", json=_valid_cli_payload())
            assert resp.status_code == 200
            data = resp.json()
            assert data["success"] is False
            assert "timeout" in data["error_message"]

    def test_invalid_protocol_returns_422(self, client, mock_cli_service):
        resp = client.post("/api/cli/execute", json=_valid_cli_payload(protocol="ftp"))
        assert resp.status_code == 422
        assert "Protocolo inválido" in resp.json()["detail"]

    def test_any_model_accepted(self, client, mock_cli_service):
        """Any model is accepted — the OLT validates commands, not us."""
        from unittest.mock import AsyncMock, patch
        mock_result = CLIResult(
            success=True, output="ok", error_message=None, execution_time_ms=10.0,
        )
        with patch.object(mock_cli_service, "execute_command", new_callable=AsyncMock, return_value=mock_result):
            resp = client.post("/api/cli/execute", json=_valid_cli_payload(olt_model="nokia"))
            assert resp.status_code == 200

    def test_ssh_protocol(self, client, mock_cli_service):
        mock_result = CLIResult(
            success=True,
            output="SSH output",
            error_message=None,
            execution_time_ms=200.0,
        )
        with patch.object(
            mock_cli_service, "execute_command", new_callable=AsyncMock, return_value=mock_result
        ) as mock_exec:
            payload = _valid_cli_payload(protocol="ssh", port=22)
            resp = client.post("/api/cli/execute", json=payload)
            assert resp.status_code == 200
            assert resp.json()["success"] is True
            # Verify the params passed to execute_command
            call_args = mock_exec.call_args
            params = call_args[0][0]
            assert params.protocol == "ssh"
            assert params.port == 22

    def test_zte_model_execute(self, client, mock_cli_service):
        mock_result = CLIResult(
            success=True,
            output="ZTE output",
            error_message=None,
            execution_time_ms=100.0,
        )
        with patch.object(
            mock_cli_service, "execute_command", new_callable=AsyncMock, return_value=mock_result
        ):
            payload = _valid_cli_payload(
                olt_model="zte",
                command="show gpon onu detail-info",
            )
            resp = client.post("/api/cli/execute", json=payload)
            assert resp.status_code == 200
            assert resp.json()["output"] == "ZTE output"

    def test_missing_required_fields(self, client, mock_cli_service):
        # Missing host
        payload = {"protocol": "telnet", "username": "admin", "password": "x", "command": "test", "olt_model": "huawei"}
        resp = client.post("/api/cli/execute", json=payload)
        assert resp.status_code == 422  # Pydantic validation error

    def test_optional_olt_id(self, client, mock_cli_service):
        mock_result = CLIResult(
            success=True, output="ok", error_message=None, execution_time_ms=50.0,
        )
        with patch.object(
            mock_cli_service, "execute_command", new_callable=AsyncMock, return_value=mock_result
        ):
            payload = _valid_cli_payload(olt_id=5)
            resp = client.post("/api/cli/execute", json=payload)
            assert resp.status_code == 200
