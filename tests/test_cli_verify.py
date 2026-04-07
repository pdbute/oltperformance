"""Tests para CLIVerificationService."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from olt_perf_tester.web.cli_verify import (
    CLIConnectionParams,
    CLIResult,
    CLIVerificationService,
    DEFAULT_TIMEOUT,
    SUPPORTED_COMMANDS,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_params(
    protocol: str = "telnet",
    host: str = "192.168.1.1",
    port: int = 23,
    username: str = "admin",
    password: str = "admin123",
    olt_model: str = "huawei",
    timeout: int = DEFAULT_TIMEOUT,
) -> CLIConnectionParams:
    return CLIConnectionParams(
        protocol=protocol,
        host=host,
        port=port,
        username=username,
        password=password,
        olt_model=olt_model,
        timeout=timeout,
    )


# ---------------------------------------------------------------------------
# Dataclass tests
# ---------------------------------------------------------------------------

class TestCLIConnectionParams:
    def test_defaults(self):
        p = _make_params()
        assert p.protocol == "telnet"
        assert p.host == "192.168.1.1"
        assert p.port == 23
        assert p.username == "admin"
        assert p.password == "admin123"
        assert p.olt_model == "huawei"
        assert p.timeout == DEFAULT_TIMEOUT

    def test_ssh_params(self):
        p = _make_params(protocol="ssh", port=22)
        assert p.protocol == "ssh"
        assert p.port == 22

    def test_custom_timeout(self):
        p = _make_params(timeout=60)
        assert p.timeout == 60


class TestCLIResult:
    def test_success_result(self):
        r = CLIResult(success=True, output="OK", error_message=None, execution_time_ms=12.5)
        assert r.success is True
        assert r.output == "OK"
        assert r.error_message is None
        assert r.execution_time_ms == 12.5

    def test_error_result(self):
        r = CLIResult(success=False, output="", error_message="timeout: ...", execution_time_ms=30000.0)
        assert r.success is False
        assert r.error_message is not None
        assert "timeout" in r.error_message


# ---------------------------------------------------------------------------
# SUPPORTED_COMMANDS tests
# ---------------------------------------------------------------------------

class TestSupportedCommands:
    def test_huawei_commands_present(self):
        assert "huawei" in SUPPORTED_COMMANDS
        cmds = SUPPORTED_COMMANDS["huawei"]
        assert "display ont info" in cmds
        assert "display service-port all" in cmds
        assert "display ont optical-info" in cmds
        assert "display ont version" in cmds
        assert "display ont wan-info" in cmds

    def test_zte_commands_present(self):
        assert "zte" in SUPPORTED_COMMANDS
        cmds = SUPPORTED_COMMANDS["zte"]
        assert "show gpon onu detail-info" in cmds
        assert "show service-port" in cmds
        assert "show gpon onu state" in cmds
        assert "show gpon onu optical-info" in cmds

    def test_no_other_models(self):
        assert set(SUPPORTED_COMMANDS.keys()) == {"huawei", "zte"}


# ---------------------------------------------------------------------------
# CLIVerificationService tests
# ---------------------------------------------------------------------------

class TestExecuteCommandValidation:
    """Tests de validación sin conexión real."""

    @pytest.mark.asyncio
    async def test_unsupported_model(self):
        svc = CLIVerificationService()
        params = _make_params(olt_model="nokia")
        result = await svc.execute_command(params, "display ont info 0/1/0 1")
        assert result.success is False
        assert "no soportado" in result.error_message.lower()
        assert result.execution_time_ms >= 0

    @pytest.mark.asyncio
    async def test_unsupported_command_huawei(self):
        svc = CLIVerificationService()
        params = _make_params(olt_model="huawei")
        result = await svc.execute_command(params, "show interfaces")
        assert result.success is False
        assert "no soportado" in result.error_message.lower()

    @pytest.mark.asyncio
    async def test_unsupported_command_zte(self):
        svc = CLIVerificationService()
        params = _make_params(olt_model="zte")
        result = await svc.execute_command(params, "display ont info 0/1/0 1")
        assert result.success is False
        assert "no soportado" in result.error_message.lower()

    @pytest.mark.asyncio
    async def test_unsupported_protocol(self):
        svc = CLIVerificationService()
        params = _make_params(protocol="ftp")
        result = await svc.execute_command(params, "display ont info 0/1/0 1")
        assert result.success is False
        assert "protocolo" in result.error_message.lower()

    @pytest.mark.asyncio
    async def test_valid_huawei_command_with_args(self):
        """Comando base válido con argumentos adicionales debe pasar validación."""
        svc = CLIVerificationService()
        params = _make_params(olt_model="huawei")
        # Patcheamos la conexión para no conectar realmente
        with patch.object(svc, "_execute_telnet", new_callable=AsyncMock) as mock_tel:
            mock_tel.return_value = "ONT info output here"
            result = await svc.execute_command(params, "display ont info 0/1/0 1 all")
            assert result.success is True
            assert result.output == "ONT info output here"

    @pytest.mark.asyncio
    async def test_valid_zte_command_with_args(self):
        svc = CLIVerificationService()
        params = _make_params(olt_model="zte", protocol="ssh", port=22)
        with patch.object(svc, "_execute_ssh", new_callable=AsyncMock) as mock_ssh:
            mock_ssh.return_value = "ONU detail info"
            result = await svc.execute_command(params, "show gpon onu detail-info gpon-olt_1/1/1")
            assert result.success is True
            assert result.output == "ONU detail info"


class TestExecuteCommandTelnet:
    """Tests de ejecución Telnet con mocks."""

    @pytest.mark.asyncio
    async def test_successful_telnet_execution(self):
        svc = CLIVerificationService()
        params = _make_params(protocol="telnet")
        with patch.object(svc, "_execute_telnet", new_callable=AsyncMock) as mock_tel:
            mock_tel.return_value = "  ONT-ID  : 1\n  Status  : online"
            result = await svc.execute_command(params, "display ont info 0/1/0 1")
            assert result.success is True
            assert "ONT-ID" in result.output
            assert result.error_message is None
            assert result.execution_time_ms >= 0
            mock_tel.assert_awaited_once_with(params, "display ont info 0/1/0 1")

    @pytest.mark.asyncio
    async def test_telnet_timeout(self):
        svc = CLIVerificationService()
        params = _make_params(protocol="telnet")
        with patch.object(svc, "_execute_telnet", new_callable=AsyncMock) as mock_tel:
            mock_tel.side_effect = asyncio.TimeoutError()
            result = await svc.execute_command(params, "display ont info 0/1/0 1")
            assert result.success is False
            assert "timeout" in result.error_message
            assert result.execution_time_ms >= 0

    @pytest.mark.asyncio
    async def test_telnet_connection_refused(self):
        svc = CLIVerificationService()
        params = _make_params(protocol="telnet")
        with patch.object(svc, "_execute_telnet", new_callable=AsyncMock) as mock_tel:
            mock_tel.side_effect = ConnectionRefusedError()
            result = await svc.execute_command(params, "display ont info 0/1/0 1")
            assert result.success is False
            assert "connection_refused" in result.error_message

    @pytest.mark.asyncio
    async def test_telnet_os_error(self):
        svc = CLIVerificationService()
        params = _make_params(protocol="telnet")
        with patch.object(svc, "_execute_telnet", new_callable=AsyncMock) as mock_tel:
            mock_tel.side_effect = OSError("Network unreachable")
            result = await svc.execute_command(params, "display ont info 0/1/0 1")
            assert result.success is False
            assert "connection_refused" in result.error_message


class TestExecuteCommandSSH:
    """Tests de ejecución SSH con mocks."""

    @pytest.mark.asyncio
    async def test_successful_ssh_execution(self):
        svc = CLIVerificationService()
        params = _make_params(protocol="ssh", port=22)
        with patch.object(svc, "_execute_ssh", new_callable=AsyncMock) as mock_ssh:
            mock_ssh.return_value = "ONU state: working"
            result = await svc.execute_command(params, "display ont info 0/1/0 1")
            assert result.success is True
            assert "working" in result.output
            mock_ssh.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_ssh_auth_failure(self):
        svc = CLIVerificationService()
        params = _make_params(protocol="ssh", port=22)
        import asyncssh
        with patch.object(svc, "_execute_ssh", new_callable=AsyncMock) as mock_ssh:
            mock_ssh.side_effect = asyncssh.PermissionDenied("Auth failed")
            result = await svc.execute_command(params, "display ont info 0/1/0 1")
            assert result.success is False
            assert "authentication_failed" in result.error_message

    @pytest.mark.asyncio
    async def test_ssh_disconnect_error(self):
        svc = CLIVerificationService()
        params = _make_params(protocol="ssh", port=22)
        import asyncssh
        with patch.object(svc, "_execute_ssh", new_callable=AsyncMock) as mock_ssh:
            mock_ssh.side_effect = asyncssh.DisconnectError(reason=11, code=11)
            result = await svc.execute_command(params, "display ont info 0/1/0 1")
            assert result.success is False
            assert "connection_refused" in result.error_message

    @pytest.mark.asyncio
    async def test_ssh_timeout(self):
        svc = CLIVerificationService()
        params = _make_params(protocol="ssh", port=22)
        with patch.object(svc, "_execute_ssh", new_callable=AsyncMock) as mock_ssh:
            mock_ssh.side_effect = asyncio.TimeoutError()
            result = await svc.execute_command(params, "display ont info 0/1/0 1")
            assert result.success is False
            assert "timeout" in result.error_message


class TestEquipmentErrorDetection:
    """Tests de detección de errores del equipo en la salida."""

    @pytest.mark.asyncio
    async def test_huawei_parameter_error(self):
        svc = CLIVerificationService()
        params = _make_params(olt_model="huawei")
        with patch.object(svc, "_execute_telnet", new_callable=AsyncMock) as mock_tel:
            mock_tel.return_value = "  % Parameter error, the index is 0"
            result = await svc.execute_command(params, "display ont info 0/1/0 999")
            assert result.success is False
            assert "equipment_error" in result.error_message
            assert result.output != ""

    @pytest.mark.asyncio
    async def test_huawei_unknown_command(self):
        svc = CLIVerificationService()
        params = _make_params(olt_model="huawei")
        with patch.object(svc, "_execute_telnet", new_callable=AsyncMock) as mock_tel:
            mock_tel.return_value = "  % Unknown command found"
            result = await svc.execute_command(params, "display ont info bad")
            assert result.success is False
            assert "equipment_error" in result.error_message

    @pytest.mark.asyncio
    async def test_zte_invalid_input(self):
        svc = CLIVerificationService()
        params = _make_params(olt_model="zte", protocol="ssh", port=22)
        with patch.object(svc, "_execute_ssh", new_callable=AsyncMock) as mock_ssh:
            mock_ssh.return_value = "% Invalid input detected at '^' marker"
            result = await svc.execute_command(params, "show gpon onu detail-info bad")
            assert result.success is False
            assert "equipment_error" in result.error_message

    @pytest.mark.asyncio
    async def test_zte_no_such_onu(self):
        svc = CLIVerificationService()
        params = _make_params(olt_model="zte", protocol="ssh", port=22)
        with patch.object(svc, "_execute_ssh", new_callable=AsyncMock) as mock_ssh:
            mock_ssh.return_value = "No such onu on this port"
            result = await svc.execute_command(params, "show gpon onu state gpon-olt_1/1/1")
            assert result.success is False
            assert "equipment_error" in result.error_message

    @pytest.mark.asyncio
    async def test_clean_output_no_error(self):
        svc = CLIVerificationService()
        params = _make_params(olt_model="huawei")
        with patch.object(svc, "_execute_telnet", new_callable=AsyncMock) as mock_tel:
            mock_tel.return_value = "ONT-ID: 1\nStatus: online\nSN: HWTC12345678"
            result = await svc.execute_command(params, "display ont info 0/1/0 1")
            assert result.success is True
            assert result.error_message is None


class TestExecutionTimeMeasurement:
    """Verifica que execution_time_ms se mide correctamente."""

    @pytest.mark.asyncio
    async def test_time_is_positive(self):
        svc = CLIVerificationService()
        params = _make_params()
        with patch.object(svc, "_execute_telnet", new_callable=AsyncMock) as mock_tel:
            mock_tel.return_value = "OK"
            result = await svc.execute_command(params, "display ont info 0/1/0 1")
            assert result.execution_time_ms >= 0

    @pytest.mark.asyncio
    async def test_time_on_error(self):
        svc = CLIVerificationService()
        params = _make_params(olt_model="invalid")
        result = await svc.execute_command(params, "display ont info 0/1/0 1")
        assert result.execution_time_ms >= 0
