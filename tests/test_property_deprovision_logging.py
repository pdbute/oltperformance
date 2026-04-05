# Feature: migration-workflow-enhancements, Property 16: Completitud del logging de desaprovisionamiento
"""
Propiedad 16: Completitud del logging de desaprovisionamiento.

Para cualquier ONT desaprovisionada, el sistema debe emitir al menos un mensaje INFO al
inicio (conteniendo ONT ID, Puerto PON, número de serie y operación "deprovision") y al
menos un mensaje INFO al completar (conteniendo resultado éxito/error, tiempo total en
milisegundos y Puerto PON). Cada operación SNMP DELETE individual debe generar un
mensaje DEBUG.

**Validates: Requirement 10.5**
"""

from __future__ import annotations

import logging
import time

from hypothesis import given, settings
from hypothesis import strategies as st

from olt_perf_tester.engines.base import ProvisioningEngine
from olt_perf_tester.engines.snmp_client import SNMPClient
from olt_perf_tester.models import OntParams, OperationResult


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_DUMMY_CLIENT = SNMPClient(
    host="127.0.0.1", port=161, community="public", timeout=5.0,
)

_logger = logging.getLogger("olt_perf_tester")


def _ok(operation: str) -> OperationResult:
    now = time.time()
    return OperationResult(
        operation=operation,
        success=True,
        start_time=now,
        end_time=now + 0.01,
        duration_ms=10.0,
    )


def _fail(operation: str) -> OperationResult:
    now = time.time()
    return OperationResult(
        operation=operation,
        success=False,
        start_time=now,
        end_time=now + 0.01,
        duration_ms=10.0,
        error_message="simulated error",
        error_code="genErr",
        oid_affected="1.3.6.1.4.1.2011.5.14.5.2.1.15.1",
    )


# ---------------------------------------------------------------------------
# Stub engine that emits DEBUG messages in delete methods (like real engines)
# ---------------------------------------------------------------------------

class _StubDeprovisionEngine(ProvisioningEngine):
    """Concrete stub that emits DEBUG logs in delete_* methods, mirroring
    the behaviour of HuaweiEngine / ZteEngine."""

    def __init__(
        self,
        snmp_client: SNMPClient,
        *,
        hsi_result: OperationResult | None = None,
        mgmt_result: OperationResult | None = None,
        ont_result: OperationResult | None = None,
    ) -> None:
        super().__init__(snmp_client)
        self._hsi_result = hsi_result or _ok("delete_hsi")
        self._mgmt_result = mgmt_result or _ok("delete_management")
        self._ont_result = ont_result or _ok("delete_ont")

    # -- provision stubs (not used in these tests) --
    def create_ont(self, ont_params: OntParams) -> OperationResult:
        return _ok("ont_creation")

    def create_management_service_port(self, ont_params: OntParams) -> OperationResult:
        return _ok("management")

    def create_hsi_service_ports(self, ont_params: OntParams) -> OperationResult:
        return _ok("hsi")

    # -- delete stubs with DEBUG logging --
    def delete_hsi_service_ports(self, ont_params: OntParams) -> OperationResult:
        from olt_perf_tester.logging_setup import get_trace_logger
        trace_log = get_trace_logger(ont_params.trace_id, _logger)
        trace_log.debug("delete_hsi: destroying HSI service ports")
        return self._hsi_result

    def delete_management_service_port(self, ont_params: OntParams) -> OperationResult:
        from olt_perf_tester.logging_setup import get_trace_logger
        trace_log = get_trace_logger(ont_params.trace_id, _logger)
        trace_log.debug("delete_management: destroying management service port")
        return self._mgmt_result

    def delete_ont(self, ont_params: OntParams) -> OperationResult:
        from olt_perf_tester.logging_setup import get_trace_logger
        trace_log = get_trace_logger(ont_params.trace_id, _logger)
        trace_log.debug("delete_ont: destroying ONT")
        return self._ont_result


# ---------------------------------------------------------------------------
# Log capture handler
# ---------------------------------------------------------------------------

class _LogCapture(logging.Handler):
    """Captures log records for assertion."""

    def __init__(self) -> None:
        super().__init__()
        self.records: list[logging.LogRecord] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append(record)


# ---------------------------------------------------------------------------
# Strategies
# ---------------------------------------------------------------------------

ont_ids = st.integers(min_value=0, max_value=255)
pon_ports = st.integers(min_value=0, max_value=15)
shelves = st.integers(min_value=0, max_value=7)
slots = st.integers(min_value=0, max_value=15)
serial_numbers = st.from_regex(r"[A-Z]{4}[0-9]{8}", fullmatch=True)
trace_ids = st.uuids().map(str)


def _make_params(
    ont_id: int,
    pon_port: int,
    serial_number: str,
    shelf: int,
    slot: int,
    trace_id: str,
) -> OntParams:
    return OntParams(
        pon_port=pon_port,
        ont_id=ont_id,
        serial_number=serial_number,
        serial_hex=b"5445535430303030",
        shelf=shelf,
        slot=slot,
        line_profile="DEFAULT-LINE",
        service_profile="DEFAULT-SRV",
        description="test",
        mgmt_vlan=100,
        mgmt_user_vlan=101,
        hsi_vlan=200,
        hsi_user_vlan=201,
        traffic_profile_index=1,
        iptv_us_traffic_index=2,
        iptv_ds_traffic_index=3,
        trace_id=trace_id,
    )


# ---------------------------------------------------------------------------
# Property 16a: INFO start message for deprovision contains required fields
# ---------------------------------------------------------------------------

@settings(max_examples=100)
@given(
    ont_id=ont_ids,
    pon_port=pon_ports,
    serial_number=serial_numbers,
    shelf=shelves,
    slot=slots,
    trace_id=trace_ids,
)
def test_deprovision_info_start_message_contains_required_fields(
    ont_id: int,
    pon_port: int,
    serial_number: str,
    shelf: int,
    slot: int,
    trace_id: str,
) -> None:
    """INFO message at deprovision start must contain ONT ID, PON port,
    serial number, and operation 'deprovision'.

    **Validates: Requirement 10.5**
    """
    params = _make_params(ont_id, pon_port, serial_number, shelf, slot, trace_id)
    engine = _StubDeprovisionEngine(_DUMMY_CLIENT)

    logger = logging.getLogger("olt_perf_tester")
    original_level = logger.level
    logger.setLevel(logging.DEBUG)

    capture = _LogCapture()
    capture.setLevel(logging.DEBUG)
    logger.addHandler(capture)

    try:
        engine.deprovision_ont(params)

        info_records = [r for r in capture.records if r.levelno == logging.INFO]
        start_msgs = [
            r.getMessage()
            for r in info_records
            if "start" in r.getMessage().lower()
        ]

        assert len(start_msgs) >= 1, (
            f"Expected at least 1 INFO start message, got {len(start_msgs)}. "
            f"All INFO: {[r.getMessage() for r in info_records]}"
        )

        msg = start_msgs[0]

        assert str(ont_id) in msg, (
            f"ONT ID {ont_id} not found in start message: {msg!r}"
        )
        assert str(pon_port) in msg, (
            f"PON port {pon_port} not found in start message: {msg!r}"
        )
        assert serial_number in msg, (
            f"Serial {serial_number!r} not found in start message: {msg!r}"
        )
        assert "deprovision" in msg.lower(), (
            f"Operation keyword 'deprovision' not found in start message: {msg!r}"
        )
    finally:
        logger.removeHandler(capture)
        logger.setLevel(original_level)


# ---------------------------------------------------------------------------
# Property 16b: INFO complete message for deprovision contains required fields
# ---------------------------------------------------------------------------

@settings(max_examples=100)
@given(
    ont_id=ont_ids,
    pon_port=pon_ports,
    serial_number=serial_numbers,
    shelf=shelves,
    slot=slots,
    trace_id=trace_ids,
    all_success=st.booleans(),
)
def test_deprovision_info_complete_message_contains_required_fields(
    ont_id: int,
    pon_port: int,
    serial_number: str,
    shelf: int,
    slot: int,
    trace_id: str,
    all_success: bool,
) -> None:
    """INFO message at deprovision completion must contain result (success/error),
    total time in milliseconds, and PON port.

    **Validates: Requirement 10.5**
    """
    params = _make_params(ont_id, pon_port, serial_number, shelf, slot, trace_id)

    if all_success:
        engine = _StubDeprovisionEngine(_DUMMY_CLIENT)
    else:
        engine = _StubDeprovisionEngine(
            _DUMMY_CLIENT, hsi_result=_fail("delete_hsi"),
        )

    logger = logging.getLogger("olt_perf_tester")
    original_level = logger.level
    logger.setLevel(logging.DEBUG)

    capture = _LogCapture()
    capture.setLevel(logging.DEBUG)
    logger.addHandler(capture)

    try:
        engine.deprovision_ont(params)

        info_records = [r for r in capture.records if r.levelno == logging.INFO]
        complete_msgs = [
            r.getMessage()
            for r in info_records
            if "complete" in r.getMessage().lower()
        ]

        assert len(complete_msgs) >= 1, (
            f"Expected at least 1 INFO complete message, got {len(complete_msgs)}. "
            f"All INFO: {[r.getMessage() for r in info_records]}"
        )

        msg = complete_msgs[0]

        expected_status = "success" if all_success else "error"
        assert f"result={expected_status}" in msg, (
            f"Expected 'result={expected_status}' in complete message: {msg!r}"
        )

        assert "total_time_ms=" in msg, (
            f"'total_time_ms=' not found in complete message: {msg!r}"
        )

        assert str(pon_port) in msg, (
            f"PON port {pon_port} not found in complete message: {msg!r}"
        )
    finally:
        logger.removeHandler(capture)
        logger.setLevel(original_level)


# ---------------------------------------------------------------------------
# Property 16c: Each SNMP DELETE operation generates a DEBUG message
# ---------------------------------------------------------------------------

@settings(max_examples=100)
@given(
    ont_id=ont_ids,
    pon_port=pon_ports,
    serial_number=serial_numbers,
    shelf=shelves,
    slot=slots,
    trace_id=trace_ids,
)
def test_deprovision_debug_messages_per_delete_operation(
    ont_id: int,
    pon_port: int,
    serial_number: str,
    shelf: int,
    slot: int,
    trace_id: str,
) -> None:
    """Each individual SNMP DELETE operation (delete_hsi, delete_management,
    delete_ont) must generate at least one DEBUG message.

    **Validates: Requirement 10.5**
    """
    params = _make_params(ont_id, pon_port, serial_number, shelf, slot, trace_id)
    engine = _StubDeprovisionEngine(_DUMMY_CLIENT)

    logger = logging.getLogger("olt_perf_tester")
    original_level = logger.level
    logger.setLevel(logging.DEBUG)

    capture = _LogCapture()
    capture.setLevel(logging.DEBUG)
    logger.addHandler(capture)

    try:
        engine.deprovision_ont(params)

        debug_records = [r for r in capture.records if r.levelno == logging.DEBUG]
        debug_msgs = [r.getMessage() for r in debug_records]

        # At least one DEBUG for delete_hsi
        hsi_debugs = [m for m in debug_msgs if "delete_hsi" in m]
        assert len(hsi_debugs) >= 1, (
            f"Expected at least 1 DEBUG message for delete_hsi, got {len(hsi_debugs)}. "
            f"All DEBUG: {debug_msgs}"
        )

        # At least one DEBUG for delete_management
        mgmt_debugs = [m for m in debug_msgs if "delete_management" in m]
        assert len(mgmt_debugs) >= 1, (
            f"Expected at least 1 DEBUG message for delete_management, got {len(mgmt_debugs)}. "
            f"All DEBUG: {debug_msgs}"
        )

        # At least one DEBUG for delete_ont
        ont_debugs = [m for m in debug_msgs if "delete_ont" in m]
        assert len(ont_debugs) >= 1, (
            f"Expected at least 1 DEBUG message for delete_ont, got {len(ont_debugs)}. "
            f"All DEBUG: {debug_msgs}"
        )
    finally:
        logger.removeHandler(capture)
        logger.setLevel(original_level)
