# Feature: olt-provision-performance, Property 20: Completitud del logging INFO del ciclo de vida
# Feature: olt-provision-performance, Property 21: Completitud del logging ERROR en fallos SNMP
"""
Propiedad 20: Completitud del logging INFO del ciclo de vida de aprovisionamiento.

Para cualquier ONT aprovisionada, el sistema debe emitir al menos un mensaje INFO al
inicio (conteniendo ONT ID, Puerto PON, número de serie y operación) y al menos un
mensaje INFO al completar (conteniendo resultado éxito/error, tiempo total en
milisegundos y Puerto PON).

**Validates: Requirements 12.8, 12.9**

Propiedad 21: Completitud del logging ERROR en fallos SNMP.

Para cualquier operación SNMP SET que falle, el mensaje de log a nivel ERROR debe
contener todos los campos de contexto: OID afectado, código de error SNMP,
identificador de la ONT, Puerto PON, shelf, slot y mensaje descriptivo del error.

**Validates: Requirement 12.10**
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
# Concrete stub for testing the ABC (mirrors test_base_engine._StubEngine)
# ---------------------------------------------------------------------------

class _StubEngine(ProvisioningEngine):
    """Minimal concrete engine that returns preset OperationResults."""

    def __init__(
        self,
        snmp_client: SNMPClient,
        *,
        ont_result: OperationResult | None = None,
        mgmt_result: OperationResult | None = None,
        hsi_result: OperationResult | None = None,
    ) -> None:
        super().__init__(snmp_client)
        self._ont_result = ont_result or _ok("ont_creation")
        self._mgmt_result = mgmt_result or _ok("management")
        self._hsi_result = hsi_result or _ok("hsi")

    def create_ont(self, ont_params: OntParams) -> OperationResult:
        return self._ont_result

    def create_management_service_port(self, ont_params: OntParams) -> OperationResult:
        return self._mgmt_result

    def create_hsi_service_ports(self, ont_params: OntParams) -> OperationResult:
        return self._hsi_result

    def delete_hsi_service_ports(self, ont_params: OntParams) -> OperationResult:
        return _ok("delete_hsi")

    def delete_management_service_port(self, ont_params: OntParams) -> OperationResult:
        return _ok("delete_management")

    def delete_ont(self, ont_params: OntParams) -> OperationResult:
        return _ok("delete_ont")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _ok(operation: str) -> OperationResult:
    now = time.time()
    return OperationResult(
        operation=operation,
        success=True,
        start_time=now,
        end_time=now + 0.01,
        duration_ms=10.0,
    )


def _fail(
    operation: str,
    *,
    oid: str = "1.3.6.1.4.1.2011.6.128.1.1.2.43.1.1",
    error_code: str = "genErr",
    error_message: str = "simulated error",
) -> OperationResult:
    now = time.time()
    return OperationResult(
        operation=operation,
        success=False,
        start_time=now,
        end_time=now + 0.01,
        duration_ms=10.0,
        error_message=error_message,
        error_code=error_code,
        oid_affected=oid,
    )


_DUMMY_CLIENT = SNMPClient(
    host="127.0.0.1", port=161, community="public", timeout=5.0
)


# ---------------------------------------------------------------------------
# Strategies
# ---------------------------------------------------------------------------

ont_ids = st.integers(min_value=0, max_value=255)
pon_ports = st.integers(min_value=0, max_value=15)
shelves = st.integers(min_value=0, max_value=7)
slots = st.integers(min_value=0, max_value=15)

serial_numbers = st.from_regex(r"[A-Z]{4}[0-9]{8}", fullmatch=True)

trace_ids = st.uuids().map(str)

# OIDs for error scenarios
oid_strings = st.from_regex(
    r"1\.3\.6\.1\.4\.1\.\d{1,4}\.\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}",
    fullmatch=True,
)

snmp_error_codes = st.sampled_from([
    "genErr", "noAccess", "wrongType", "wrongValue",
    "noCreation", "inconsistentValue", "resourceUnavailable",
])

error_messages = st.text(
    min_size=3,
    max_size=80,
    alphabet=st.characters(whitelist_categories=("L", "N"), whitelist_characters=" _-:."),
).map(lambda s: s.strip()).filter(lambda s: len(s) >= 3)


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


class _LogCapture(logging.Handler):
    """Captures log records for assertion."""

    def __init__(self) -> None:
        super().__init__()
        self.records: list[logging.LogRecord] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append(record)



# ---------------------------------------------------------------------------
# Property 20: INFO logging completeness for provisioning lifecycle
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
def test_info_start_message_contains_required_fields(
    ont_id: int,
    pon_port: int,
    serial_number: str,
    shelf: int,
    slot: int,
    trace_id: str,
) -> None:
    """INFO message at provisioning start must contain ONT ID, PON port,
    serial number, and operation.

    **Validates: Requirement 12.8**
    """
    params = _make_params(ont_id, pon_port, serial_number, shelf, slot, trace_id)
    engine = _StubEngine(_DUMMY_CLIENT)

    logger = logging.getLogger("olt_perf_tester")
    original_level = logger.level
    logger.setLevel(logging.DEBUG)

    capture = _LogCapture()
    capture.setLevel(logging.INFO)
    logger.addHandler(capture)

    try:
        engine.provision_ont(params)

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

        # Must contain ONT ID
        assert str(ont_id) in msg, (
            f"ONT ID {ont_id} not found in start message: {msg!r}"
        )
        # Must contain PON port
        assert str(pon_port) in msg, (
            f"PON port {pon_port} not found in start message: {msg!r}"
        )
        # Must contain serial number
        assert serial_number in msg, (
            f"Serial {serial_number!r} not found in start message: {msg!r}"
        )
        # Must contain operation keyword
        assert "provision" in msg.lower(), (
            f"Operation keyword 'provision' not found in start message: {msg!r}"
        )
    finally:
        logger.removeHandler(capture)
        logger.setLevel(original_level)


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
def test_info_complete_message_contains_required_fields(
    ont_id: int,
    pon_port: int,
    serial_number: str,
    shelf: int,
    slot: int,
    trace_id: str,
    all_success: bool,
) -> None:
    """INFO message at provisioning completion must contain result (success/error),
    total time in milliseconds, and PON port.

    **Validates: Requirement 12.9**
    """
    params = _make_params(ont_id, pon_port, serial_number, shelf, slot, trace_id)

    if all_success:
        engine = _StubEngine(_DUMMY_CLIENT)
    else:
        engine = _StubEngine(_DUMMY_CLIENT, ont_result=_fail("ont_creation"))

    logger = logging.getLogger("olt_perf_tester")
    original_level = logger.level
    logger.setLevel(logging.DEBUG)

    capture = _LogCapture()
    capture.setLevel(logging.INFO)
    logger.addHandler(capture)

    try:
        engine.provision_ont(params)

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

        # Must contain result status
        expected_status = "success" if all_success else "error"
        assert f"result={expected_status}" in msg, (
            f"Expected 'result={expected_status}' in complete message: {msg!r}"
        )

        # Must contain total_time_ms with a numeric value
        assert "total_time_ms=" in msg, (
            f"'total_time_ms=' not found in complete message: {msg!r}"
        )

        # Must contain PON port
        assert str(pon_port) in msg, (
            f"PON port {pon_port} not found in complete message: {msg!r}"
        )
    finally:
        logger.removeHandler(capture)
        logger.setLevel(original_level)


# ---------------------------------------------------------------------------
# Property 21: ERROR logging completeness for SNMP failures
# ---------------------------------------------------------------------------

# Which step fails determines which abstract method returns the error
_FAIL_STEPS = st.sampled_from(["ont_creation", "management", "hsi"])


@settings(max_examples=100)
@given(
    ont_id=ont_ids,
    pon_port=pon_ports,
    serial_number=serial_numbers,
    shelf=shelves,
    slot=slots,
    trace_id=trace_ids,
    fail_step=_FAIL_STEPS,
    oid=oid_strings,
    error_code=snmp_error_codes,
    error_msg=error_messages,
)
def test_error_log_contains_all_context_fields(
    ont_id: int,
    pon_port: int,
    serial_number: str,
    shelf: int,
    slot: int,
    trace_id: str,
    fail_step: str,
    oid: str,
    error_code: str,
    error_msg: str,
) -> None:
    """ERROR log for a failed SNMP SET must contain: OID affected, SNMP error code,
    ONT identifier, PON port, shelf, slot, and descriptive error message.

    **Validates: Requirement 12.10**
    """
    params = _make_params(ont_id, pon_port, serial_number, shelf, slot, trace_id)

    fail_result = _fail(
        fail_step, oid=oid, error_code=error_code, error_message=error_msg,
    )

    kwargs: dict = {}
    if fail_step == "ont_creation":
        kwargs["ont_result"] = fail_result
    elif fail_step == "management":
        kwargs["mgmt_result"] = fail_result
    else:
        kwargs["hsi_result"] = fail_result

    engine = _StubEngine(_DUMMY_CLIENT, **kwargs)

    logger = logging.getLogger("olt_perf_tester")
    original_level = logger.level
    logger.setLevel(logging.DEBUG)

    capture = _LogCapture()
    capture.setLevel(logging.ERROR)
    logger.addHandler(capture)

    try:
        engine.provision_ont(params)

        error_records = [r for r in capture.records if r.levelno == logging.ERROR]
        assert len(error_records) >= 1, (
            f"Expected at least 1 ERROR record for fail_step={fail_step}, "
            f"got {len(error_records)}"
        )

        log_text = error_records[0].getMessage()

        # OID affected
        assert oid in log_text, (
            f"OID {oid!r} not found in ERROR log: {log_text!r}"
        )
        # SNMP error code
        assert error_code in log_text, (
            f"Error code {error_code!r} not found in ERROR log: {log_text!r}"
        )
        # ONT identifier (ont_id)
        assert str(ont_id) in log_text, (
            f"ONT ID {ont_id} not found in ERROR log: {log_text!r}"
        )
        # PON port
        assert str(pon_port) in log_text, (
            f"PON port {pon_port} not found in ERROR log: {log_text!r}"
        )
        # Shelf
        assert str(shelf) in log_text, (
            f"Shelf {shelf} not found in ERROR log: {log_text!r}"
        )
        # Slot
        assert str(slot) in log_text, (
            f"Slot {slot} not found in ERROR log: {log_text!r}"
        )
        # Descriptive error message
        assert error_msg in log_text, (
            f"Error message {error_msg!r} not found in ERROR log: {log_text!r}"
        )
    finally:
        logger.removeHandler(capture)
        logger.setLevel(original_level)
