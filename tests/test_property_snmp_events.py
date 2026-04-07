# Feature: web-pro-enhancements
# Property 6: Completitud de eventos SNMP
"""
Property test for SNMP operation event completeness.

- Property 6: For any SNMP operation (SET or GET) executed by SNMPClient,
  the emitted snmp_operation event must contain: timestamp (ISO 8601),
  operation type ("SET"/"GET"), affected OID, value (sent or received),
  and result (success boolean). Additionally, if success=False, the event
  must include non-null error_code and error_message.

Uses Hypothesis with at least 100 iterations.

**Validates: Requirements 4.2, 4.3, 4.4**
"""

from __future__ import annotations

import datetime
import re

from hypothesis import given, settings
from hypothesis import strategies as st

from olt_perf_tester.engines.snmp_client import SNMPClient
from olt_perf_tester.events import EventEmitter


# ---------------------------------------------------------------------------
# Strategies
# ---------------------------------------------------------------------------

_operation_st = st.sampled_from(["SET", "GET"])

_oid_st = st.from_regex(
    r"1\.3\.6\.1(\.\d{1,5}){2,8}",
    fullmatch=True,
)

_value_st = st.one_of(
    st.integers(min_value=0, max_value=65535),
    st.text(
        alphabet="abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789",
        min_size=1,
        max_size=40,
    ),
)

_success_st = st.booleans()

_error_code_st = st.text(
    alphabet="abcdefghijklmnopqrstuvwxyz0123456789_",
    min_size=1,
    max_size=30,
)

_error_message_st = st.text(
    alphabet="abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 ._:-",
    min_size=1,
    max_size=100,
)

_duration_ms_st = st.floats(min_value=0.01, max_value=30000.0, allow_nan=False, allow_infinity=False)

# ISO 8601 timestamp pattern with Z suffix: YYYY-MM-DDTHH:MM:SS.mmmZ
_ISO8601_Z_PATTERN = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$"
)

# Required fields in every snmp_operation event
_REQUIRED_FIELDS = {
    "timestamp", "operation", "oid", "value",
    "success", "error_code", "error_message", "duration_ms",
}


def _make_client_with_capture() -> tuple[SNMPClient, list[dict]]:
    """Create an SNMPClient with an EventEmitter that captures events."""
    emitter = EventEmitter()
    events: list[dict] = []
    emitter.on("snmp_operation", lambda data: events.append(data))
    client = SNMPClient(
        host="127.0.0.1",
        port=161,
        community="public",
        timeout=5.0,
        retries=0,
        event_emitter=emitter,
    )
    return client, events


# ---------------------------------------------------------------------------
# Property 6 — Completitud de eventos SNMP
# ---------------------------------------------------------------------------


@settings(max_examples=100)
@given(
    operation=_operation_st,
    oid=_oid_st,
    value=_value_st,
    success=_success_st,
    error_code=_error_code_st,
    error_message=_error_message_st,
    duration_ms=_duration_ms_st,
)
def test_property_6_snmp_event_completeness(
    operation: str,
    oid: str,
    value: int | str,
    success: bool,
    error_code: str,
    error_message: str,
    duration_ms: float,
) -> None:
    # Feature: web-pro-enhancements, Property 6: Completitud de eventos SNMP
    """For any SNMP operation (SET or GET), the emitted snmp_operation event
    must contain all required fields with correct types and formats.
    When success=False, error_code and error_message must be non-null.

    **Validates: Requirements 4.2, 4.3, 4.4**
    """
    client, events = _make_client_with_capture()

    # Determine error fields based on success state
    ec = None if success else error_code
    em = None if success else error_message

    client._emit_snmp_event(
        operation,
        [oid],
        [value],
        success=success,
        error_code=ec,
        error_message=em,
        duration_ms=duration_ms,
    )

    # Exactly one event must be emitted for a single OID
    assert len(events) == 1
    evt = events[0]

    # 1) All required fields must be present
    assert set(evt.keys()) == _REQUIRED_FIELDS

    # 2) Timestamp must be ISO 8601 with Z suffix
    assert _ISO8601_Z_PATTERN.match(evt["timestamp"]), (
        f"Timestamp '{evt['timestamp']}' does not match ISO 8601 with Z suffix"
    )
    # Must be parseable as a valid datetime
    parsed = datetime.datetime.strptime(evt["timestamp"], "%Y-%m-%dT%H:%M:%S.%fZ")
    assert parsed is not None

    # 3) Operation must be exactly the one provided
    assert evt["operation"] == operation

    # 4) OID must match
    assert evt["oid"] == oid

    # 5) Value must be the string representation of the input value
    assert evt["value"] == str(value)

    # 6) Success must be a boolean matching the input
    assert evt["success"] is success

    # 7) Duration must be present and numeric
    assert isinstance(evt["duration_ms"], (int, float))

    # 8) When success=False, error_code and error_message must be non-null
    if not success:
        assert evt["error_code"] is not None, (
            "error_code must be non-null when success=False"
        )
        assert evt["error_message"] is not None, (
            "error_message must be non-null when success=False"
        )
        assert isinstance(evt["error_code"], str)
        assert isinstance(evt["error_message"], str)
        assert len(evt["error_code"]) > 0
        assert len(evt["error_message"]) > 0

    # 9) When success=True, error fields should be None
    if success:
        assert evt["error_code"] is None
        assert evt["error_message"] is None
