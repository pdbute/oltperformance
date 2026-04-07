# Feature: web-pro-enhancements
# Property 1: Selección de protocolo CLI
# Property 2: Clasificación y propagación de errores CLI
"""
Property tests for CLIVerificationService.

- Property 1: For any set of CLI connection parameters with protocol 'telnet' or 'ssh',
  the CLIVerificationService must attempt the connection using exactly the specified
  protocol (Telnet on default port 23, SSH on default port 22) and not the other.

- Property 2: For any CLI connection failure (timeout, authentication failed, connection
  refused, equipment error), the CLIResult must contain success=False, a non-empty
  error_message that includes the specific failure type, and when the error comes from
  the equipment, the original equipment message must be present in error_message.

Uses Hypothesis with at least 100 iterations.

**Validates: Requirements 1.1, 1.5, 1.6**
"""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, patch

import asyncssh
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from olt_perf_tester.web.cli_verify import (
    CLIConnectionParams,
    CLIVerificationService,
    DEFAULT_TIMEOUT,
    SUPPORTED_COMMANDS,
)

# ---------------------------------------------------------------------------
# Strategies
# ---------------------------------------------------------------------------

_protocol_st = st.sampled_from(["telnet", "ssh"])

_model_st = st.sampled_from(["huawei", "zte"])

_host_st = st.from_regex(
    r"(192\.168\.\d{1,3}\.\d{1,3}|10\.\d{1,3}\.\d{1,3}\.\d{1,3})",
    fullmatch=True,
)

_username_st = st.text(
    alphabet="abcdefghijklmnopqrstuvwxyz0123456789",
    min_size=3,
    max_size=20,
)

_password_st = st.text(
    alphabet="abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789!@#",
    min_size=4,
    max_size=30,
)

_timeout_st = st.integers(min_value=5, max_value=120)

# Commands per model
_huawei_commands = [
    "display ont info 0/1/0 1",
    "display service-port all",
    "display ont optical-info 0/1/0 1",
    "display ont version 0/1/0 1",
    "display ont wan-info 0/1/0 1",
]

_zte_commands = [
    "show gpon onu detail-info gpon-olt_1/1/1",
    "show service-port",
    "show gpon onu state gpon-olt_1/1/1",
    "show gpon onu optical-info gpon-olt_1/1/1 1",
]

_command_st = st.one_of(
    st.sampled_from(_huawei_commands),
    st.sampled_from(_zte_commands),
)

# Valid command strategy that matches the model
def _valid_command_for_model(model: str) -> st.SearchStrategy[str]:
    if model == "huawei":
        return st.sampled_from(_huawei_commands)
    return st.sampled_from(_zte_commands)


# Equipment error messages per model
_huawei_equipment_errors = [
    "  % Parameter error, the index is 0",
    "  % Unknown command found at '^' position",
    "  Error: unrecognized command",
    "  Failure: operation not permitted",
    "  The item does not exist",
    "  Command is incomplete",
]

_zte_equipment_errors = [
    "% Invalid input detected at '^' marker",
    "% Unknown command at '^' marker",
    "Error: cannot execute command",
    "Command incomplete, possible completions:",
    "No such onu on this port",
]


def _equipment_error_for_model(model: str) -> st.SearchStrategy[str]:
    """Return equipment error messages appropriate for the given OLT model."""
    if model == "huawei":
        return st.sampled_from(_huawei_equipment_errors)
    return st.sampled_from(_zte_equipment_errors)

# Error type for Property 2
_error_type_st = st.sampled_from([
    "timeout",
    "authentication_failed",
    "connection_refused",
    "equipment_error",
])


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_params(
    protocol: str,
    host: str,
    model: str,
    username: str = "admin",
    password: str = "admin123",
    port: int | None = None,
    timeout: int = DEFAULT_TIMEOUT,
) -> CLIConnectionParams:
    if port is None:
        port = 23 if protocol == "telnet" else 22
    return CLIConnectionParams(
        protocol=protocol,
        host=host,
        port=port,
        username=username,
        password=password,
        olt_model=model,
        timeout=timeout,
    )


# ---------------------------------------------------------------------------
# Property 1 — Selección de protocolo CLI
# ---------------------------------------------------------------------------

@settings(max_examples=100)
@given(
    protocol=_protocol_st,
    model=_model_st,
    host=_host_st,
    username=_username_st,
    password=_password_st,
    timeout=_timeout_st,
)
def test_property_1_protocol_selection(
    protocol: str,
    model: str,
    host: str,
    username: str,
    password: str,
    timeout: int,
) -> None:
    # Feature: web-pro-enhancements, Property 1: Selección de protocolo CLI
    """For any CLI connection params with protocol 'telnet' or 'ssh',
    the service must use exactly the specified protocol and the correct
    default port (23 for telnet, 22 for ssh).

    **Validates: Requirements 1.1**
    """
    svc = CLIVerificationService()

    # Pick a valid command for the model
    if model == "huawei":
        command = "display ont info 0/1/0 1"
    else:
        command = "show gpon onu detail-info gpon-olt_1/1/1"

    expected_port = 23 if protocol == "telnet" else 22
    params = _make_params(
        protocol=protocol,
        host=host,
        model=model,
        username=username,
        password=password,
        port=expected_port,
        timeout=timeout,
    )

    # Verify default port assignment
    if protocol == "telnet":
        assert params.port == 23, "Telnet default port must be 23"
    else:
        assert params.port == 22, "SSH default port must be 22"

    # Mock both transport methods and verify only the correct one is called
    with patch.object(svc, "_execute_telnet", new_callable=AsyncMock) as mock_telnet, \
         patch.object(svc, "_execute_ssh", new_callable=AsyncMock) as mock_ssh:

        mock_telnet.return_value = "OK output"
        mock_ssh.return_value = "OK output"

        result = asyncio.run(svc.execute_command(params, command))

        # The correct protocol method must be called
        if protocol == "telnet":
            mock_telnet.assert_awaited_once()
            mock_ssh.assert_not_awaited()
            # Verify the params passed to telnet have the right port
            call_params = mock_telnet.call_args[0][0]
            assert call_params.port == 23
            assert call_params.protocol == "telnet"
        else:
            mock_ssh.assert_awaited_once()
            mock_telnet.assert_not_awaited()
            # Verify the params passed to ssh have the right port
            call_params = mock_ssh.call_args[0][0]
            assert call_params.port == 22
            assert call_params.protocol == "ssh"

        # Result must be successful since mock returned clean output
        assert result.success is True
        assert result.execution_time_ms >= 0


# ---------------------------------------------------------------------------
# Property 2 — Clasificación y propagación de errores CLI
# ---------------------------------------------------------------------------

@settings(max_examples=100)
@given(
    protocol=_protocol_st,
    model=_model_st,
    host=_host_st,
    error_type=_error_type_st,
    data=st.data(),
)
def test_property_2_error_classification_and_propagation(
    protocol: str,
    model: str,
    host: str,
    error_type: str,
    data: st.DataObject,
) -> None:
    # Feature: web-pro-enhancements, Property 2: Clasificación y propagación de errores CLI
    """For any CLI connection failure (timeout, authentication_failed,
    connection_refused, equipment_error), the CLIResult must contain
    success=False, a non-empty error_message that includes the specific
    failure type, and when the error comes from the equipment, the original
    equipment message must be present in error_message.

    **Validates: Requirements 1.5, 1.6**
    """
    svc = CLIVerificationService()

    # Draw model-appropriate equipment error message when needed
    equipment_msg = data.draw(
        _equipment_error_for_model(model), label="equipment_msg"
    ) if error_type == "equipment_error" else ""

    if model == "huawei":
        command = "display ont info 0/1/0 1"
    else:
        command = "show gpon onu detail-info gpon-olt_1/1/1"

    port = 23 if protocol == "telnet" else 22
    params = _make_params(
        protocol=protocol,
        host=host,
        model=model,
        port=port,
    )

    mock_method = "_execute_telnet" if protocol == "telnet" else "_execute_ssh"

    with patch.object(svc, mock_method, new_callable=AsyncMock) as mock_conn:
        if error_type == "timeout":
            mock_conn.side_effect = asyncio.TimeoutError()
        elif error_type == "authentication_failed":
            mock_conn.side_effect = asyncssh.PermissionDenied("Auth failed")
        elif error_type == "connection_refused":
            mock_conn.side_effect = ConnectionRefusedError()
        elif error_type == "equipment_error":
            # Equipment errors come from the output, not exceptions
            mock_conn.return_value = equipment_msg

        result = asyncio.run(svc.execute_command(params, command))

    # All error types must produce success=False
    assert result.success is False, (
        f"Expected success=False for error_type={error_type}, got True"
    )

    # error_message must be non-empty
    assert result.error_message is not None, (
        f"error_message must not be None for error_type={error_type}"
    )
    assert len(result.error_message) > 0, (
        f"error_message must not be empty for error_type={error_type}"
    )

    # error_message must include the specific failure type keyword
    if error_type == "timeout":
        assert "timeout" in result.error_message.lower(), (
            f"error_message must contain 'timeout': {result.error_message}"
        )
    elif error_type == "authentication_failed":
        assert "authentication_failed" in result.error_message, (
            f"error_message must contain 'authentication_failed': {result.error_message}"
        )
    elif error_type == "connection_refused":
        assert "connection_refused" in result.error_message, (
            f"error_message must contain 'connection_refused': {result.error_message}"
        )
    elif error_type == "equipment_error":
        # The error_message must contain 'equipment_error' prefix
        assert "equipment_error" in result.error_message, (
            f"error_message must contain 'equipment_error': {result.error_message}"
        )
        # The original equipment message must be present in error_message
        # The service extracts the error line from the output
        # Check that some part of the original message is preserved
        error_line = equipment_msg.strip()
        # The service returns the stripped line from output that matched
        assert any(
            part in result.error_message
            for part in [error_line, error_line.lstrip("% ")]
        ), (
            f"Original equipment message must be in error_message. "
            f"Equipment msg: '{equipment_msg}', error_message: '{result.error_message}'"
        )

    # execution_time_ms must be non-negative
    assert result.execution_time_ms >= 0
