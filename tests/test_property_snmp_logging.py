# Feature: olt-provision-performance, Property 19: Completitud del logging DEBUG de operaciones SNMP
"""
Propiedad 19: Completitud del logging DEBUG de operaciones SNMP.

Para cualquier operación SNMP SET ejecutada (request + response), los mensajes de log
a nivel DEBUG deben contener: en el mensaje de request, la lista completa de OIDs,
los valores enviados, la dirección IP de destino y el timestamp; en el mensaje de
response, los OIDs recibidos, los valores de respuesta y el tiempo de respuesta en
milisegundos.

**Validates: Requirements 12.6, 12.7**
"""

from __future__ import annotations

import logging
import re
from unittest.mock import MagicMock, patch

from hypothesis import given, settings
from hypothesis import strategies as st

from olt_perf_tester.engines.snmp_client import SNMPClient


# --- Strategies ---

# Generate valid OID strings like "1.3.6.1.2.1.X.Y.Z"
oid_component = st.integers(min_value=0, max_value=999)
oid_strategy = st.tuples(
    oid_component, oid_component, oid_component
).map(lambda t: f"1.3.6.1.2.1.{t[0]}.{t[1]}.{t[2]}")

# Generate integer values for SNMP SET
snmp_value = st.integers(min_value=0, max_value=65535)

# Generate a non-empty list of (oid, value, type_hint) tuples
oid_value_list = st.lists(
    st.tuples(oid_strategy, snmp_value, st.just("integer")),
    min_size=1,
    max_size=8,
)

# Generate valid IPv4 addresses
ipv4_address = st.tuples(
    st.integers(min_value=1, max_value=254),
    st.integers(min_value=0, max_value=255),
    st.integers(min_value=0, max_value=255),
    st.integers(min_value=1, max_value=254),
).map(lambda t: f"{t[0]}.{t[1]}.{t[2]}.{t[3]}")

snmp_port = st.integers(min_value=1, max_value=65535)


# --- Tests ---


@settings(max_examples=100)
@given(
    oid_values=oid_value_list,
    host=ipv4_address,
    port=snmp_port,
)
def test_snmp_set_request_log_contains_oids_values_ip_timestamp(
    oid_values: list[tuple[str, int, str]],
    host: str,
    port: int,
) -> None:
    """DEBUG log for SNMP SET request must contain: OIDs, values, IP address, timestamp.

    **Validates: Requirements 12.6**
    """
    client = SNMPClient(
        host=host,
        port=port,
        community="public",
        timeout=5.0,
        retries=0,
    )

    expected_oids = [oid for oid, _, _ in oid_values]
    expected_values = [val for _, val, _ in oid_values]

    # Build a mock Slim that returns a successful response
    mock_slim_instance = MagicMock()
    # Simulate pysnmp response: (errorIndication, errorStatus, errorIndex, varBinds)
    # varBinds is a list of (oid, value) tuples
    mock_var_binds = [(MagicMock(__str__=lambda s: oid), val) for oid, val, _ in oid_values]

    async def _mock_set(*args, **kwargs):
        return (None, 0, 0, mock_var_binds)

    mock_slim_instance.set = _mock_set
    mock_slim_instance.close = MagicMock()

    logger = logging.getLogger("olt_perf_tester")
    original_level = logger.level
    logger.setLevel(logging.DEBUG)

    records: list[logging.LogRecord] = []

    class _RecordCapture(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            records.append(record)

    capture = _RecordCapture()
    capture.setLevel(logging.DEBUG)
    logger.addHandler(capture)

    try:
        with patch("olt_perf_tester.engines.snmp_client.Slim", return_value=mock_slim_instance):
            client.set(oid_values)

        # Find the request log record
        request_records = [
            r for r in records
            if "request" in r.getMessage().lower() and "SET" in r.getMessage()
        ]
        assert len(request_records) >= 1, (
            f"Expected at least 1 SNMP SET request log record, got {len(request_records)}. "
            f"All records: {[r.getMessage() for r in records]}"
        )

        request_msg = request_records[0].getMessage()

        # Verify OIDs are present
        for oid in expected_oids:
            assert oid in request_msg, (
                f"OID {oid!r} not found in request log: {request_msg!r}"
            )

        # Verify values are present
        for val in expected_values:
            assert str(val) in request_msg, (
                f"Value {val!r} not found in request log: {request_msg!r}"
            )

        # Verify IP address is present
        assert host in request_msg, (
            f"IP address {host!r} not found in request log: {request_msg!r}"
        )

        # Verify timestamp is present (format: YYYY-MM-DDTHH:MM:SS)
        assert re.search(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}", request_msg), (
            f"Timestamp not found in request log: {request_msg!r}"
        )
    finally:
        logger.removeHandler(capture)
        logger.setLevel(original_level)


@settings(max_examples=100)
@given(
    oid_values=oid_value_list,
    host=ipv4_address,
    port=snmp_port,
)
def test_snmp_set_response_log_contains_oids_values_time_ms(
    oid_values: list[tuple[str, int, str]],
    host: str,
    port: int,
) -> None:
    """DEBUG log for SNMP SET response must contain: OIDs, values, time_ms.

    **Validates: Requirements 12.7**
    """
    client = SNMPClient(
        host=host,
        port=port,
        community="public",
        timeout=5.0,
        retries=0,
    )

    # Build a mock Slim that returns a successful response
    mock_slim_instance = MagicMock()
    # Each var_bind in the response is a (oid_obj, value) pair
    response_oid_strs = [oid for oid, _, _ in oid_values]
    response_values = [val for _, val, _ in oid_values]

    mock_var_binds = []
    for oid_str, val, _ in oid_values:
        oid_mock = MagicMock()
        oid_mock.__str__ = lambda s, o=oid_str: o
        mock_var_binds.append((oid_mock, val))

    async def _mock_set(*args, **kwargs):
        return (None, 0, 0, mock_var_binds)

    mock_slim_instance.set = _mock_set
    mock_slim_instance.close = MagicMock()

    logger = logging.getLogger("olt_perf_tester")
    original_level = logger.level
    logger.setLevel(logging.DEBUG)

    records: list[logging.LogRecord] = []

    class _RecordCapture(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            records.append(record)

    capture = _RecordCapture()
    capture.setLevel(logging.DEBUG)
    logger.addHandler(capture)

    try:
        with patch("olt_perf_tester.engines.snmp_client.Slim", return_value=mock_slim_instance):
            client.set(oid_values)

        # Find the response log record
        response_records = [
            r for r in records
            if "response" in r.getMessage().lower() and "SET" in r.getMessage()
        ]
        assert len(response_records) >= 1, (
            f"Expected at least 1 SNMP SET response log record, got {len(response_records)}. "
            f"All records: {[r.getMessage() for r in records]}"
        )

        response_msg = response_records[0].getMessage()

        # Verify response OIDs are present
        for oid_str in response_oid_strs:
            assert oid_str in response_msg, (
                f"Response OID {oid_str!r} not found in response log: {response_msg!r}"
            )

        # Verify response values are present
        for val in response_values:
            assert str(val) in response_msg, (
                f"Response value {val!r} not found in response log: {response_msg!r}"
            )

        # Verify time_ms is present
        assert "time_ms" in response_msg, (
            f"'time_ms' not found in response log: {response_msg!r}"
        )

        # Verify the time_ms has a numeric value (float format)
        assert re.search(r"time_ms=\d+\.\d+", response_msg), (
            f"time_ms with numeric value not found in response log: {response_msg!r}"
        )
    finally:
        logger.removeHandler(capture)
        logger.setLevel(original_level)
