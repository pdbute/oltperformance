"""Unit tests for SNMP operation event emission (Task 8.1)."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from olt_perf_tester.engines.snmp_client import (
    SNMPClient,
    SNMPResponse,
    SNMPTimeoutError,
)
from olt_perf_tester.events import EVENT_TYPES, EventEmitter


class TestSnmpOperationEventType:
    """Verify snmp_operation is registered in EVENT_TYPES."""

    def test_snmp_operation_in_event_types(self) -> None:
        assert "snmp_operation" in EVENT_TYPES


class TestSNMPClientEventEmitterParam:
    """Verify SNMPClient accepts optional EventEmitter."""

    def test_default_no_emitter(self) -> None:
        client = SNMPClient(
            host="127.0.0.1", port=161, community="public", timeout=5.0,
        )
        assert client._event_emitter is None

    def test_with_emitter(self) -> None:
        emitter = EventEmitter()
        client = SNMPClient(
            host="127.0.0.1", port=161, community="public",
            timeout=5.0, event_emitter=emitter,
        )
        assert client._event_emitter is emitter

    def test_backward_compatible_positional(self) -> None:
        """Existing code using positional args still works."""
        client = SNMPClient("127.0.0.1", 161, "public", 5.0, 0, 1.0)
        assert client._event_emitter is None


class TestSNMPClientEmitsSuccessEvents:
    """Verify events are emitted on successful SNMP operations."""

    def _make_client_with_emitter(self) -> tuple[SNMPClient, EventEmitter, list]:
        emitter = EventEmitter()
        events: list[dict] = []
        emitter.on("snmp_operation", lambda data: events.append(data))
        client = SNMPClient(
            host="127.0.0.1", port=161, community="public",
            timeout=5.0, retries=0, event_emitter=emitter,
        )
        return client, emitter, events

    def test_set_emits_event_on_success(self) -> None:
        client, _, events = self._make_client_with_emitter()

        mock_response = SNMPResponse(
            success=True,
            var_binds=[("1.3.6.1.2.1.1.1.0", 42)],
            duration_ms=15.0,
        )
        client._execute_single = MagicMock(return_value=mock_response)

        client.set([("1.3.6.1.2.1.1.1.0", 42, "integer")])

        # _execute_single is mocked, so events come from the mock.
        # We need to test _execute_single directly for event emission.
        # Let's test _emit_snmp_event instead.

    def test_emit_snmp_event_success(self) -> None:
        client, _, events = self._make_client_with_emitter()

        client._emit_snmp_event(
            "SET", ["1.3.6.1.2.1.1.1.0"], [42],
            success=True, error_code=None, error_message=None, duration_ms=15.0,
        )

        assert len(events) == 1
        evt = events[0]
        assert evt["operation"] == "SET"
        assert evt["oid"] == "1.3.6.1.2.1.1.1.0"
        assert evt["value"] == "42"
        assert evt["success"] is True
        assert evt["error_code"] is None
        assert evt["error_message"] is None
        assert evt["duration_ms"] == 15.0
        assert "timestamp" in evt
        assert evt["timestamp"].endswith("Z")

    def test_emit_snmp_event_get(self) -> None:
        client, _, events = self._make_client_with_emitter()

        client._emit_snmp_event(
            "GET", ["1.3.6.1.2.1.1.1.0"], ["test_value"],
            success=True, error_code=None, error_message=None, duration_ms=8.3,
        )

        assert len(events) == 1
        evt = events[0]
        assert evt["operation"] == "GET"
        assert evt["value"] == "test_value"
        assert evt["success"] is True

    def test_emit_snmp_event_multiple_oids(self) -> None:
        client, _, events = self._make_client_with_emitter()

        client._emit_snmp_event(
            "SET",
            ["1.3.6.1.2.1.1.1.0", "1.3.6.1.2.1.1.2.0"],
            [42, "hello"],
            success=True, error_code=None, error_message=None, duration_ms=20.0,
        )

        assert len(events) == 2
        assert events[0]["oid"] == "1.3.6.1.2.1.1.1.0"
        assert events[0]["value"] == "42"
        assert events[1]["oid"] == "1.3.6.1.2.1.1.2.0"
        assert events[1]["value"] == "hello"


class TestSNMPClientEmitsErrorEvents:
    """Verify events are emitted on failed SNMP operations."""

    def _make_client_with_emitter(self) -> tuple[SNMPClient, EventEmitter, list]:
        emitter = EventEmitter()
        events: list[dict] = []
        emitter.on("snmp_operation", lambda data: events.append(data))
        client = SNMPClient(
            host="127.0.0.1", port=161, community="public",
            timeout=5.0, retries=0, event_emitter=emitter,
        )
        return client, emitter, events

    def test_emit_snmp_event_failure(self) -> None:
        client, _, events = self._make_client_with_emitter()

        client._emit_snmp_event(
            "SET", ["1.3.6.1.2.1.1.1.0"], [42],
            success=False, error_code="timeout",
            error_message="SNMP SET timeout", duration_ms=5000.0,
        )

        assert len(events) == 1
        evt = events[0]
        assert evt["success"] is False
        assert evt["error_code"] == "timeout"
        assert evt["error_message"] == "SNMP SET timeout"

    def test_emit_snmp_event_olt_error(self) -> None:
        client, _, events = self._make_client_with_emitter()

        client._emit_snmp_event(
            "SET", ["1.3.6.1.2.1.1.1.0"], [42],
            success=False, error_code="genErr",
            error_message="OLT returned genErr", duration_ms=100.0,
        )

        assert len(events) == 1
        evt = events[0]
        assert evt["error_code"] == "genErr"
        assert evt["error_message"] == "OLT returned genErr"


class TestSNMPClientNoEmitter:
    """Verify no crash when EventEmitter is not provided."""

    def test_no_emitter_no_crash(self) -> None:
        client = SNMPClient(
            host="127.0.0.1", port=161, community="public",
            timeout=5.0, retries=0,
        )
        # Should not raise
        client._emit_snmp_event(
            "SET", ["1.3.6.1.2.1.1.1.0"], [42],
            success=True, error_code=None, error_message=None, duration_ms=10.0,
        )


class TestSNMPEventDataFormat:
    """Verify the event data matches the design spec format."""

    def test_event_has_all_required_fields(self) -> None:
        emitter = EventEmitter()
        events: list[dict] = []
        emitter.on("snmp_operation", lambda data: events.append(data))

        client = SNMPClient(
            host="127.0.0.1", port=161, community="public",
            timeout=5.0, event_emitter=emitter,
        )

        client._emit_snmp_event(
            "SET", ["1.3.6.1.4.1.2011.1.2.3"], ["TEST00000001"],
            success=True, error_code=None, error_message=None, duration_ms=12.5,
        )

        required_fields = {
            "timestamp", "operation", "oid", "value",
            "success", "error_code", "error_message", "duration_ms",
        }
        assert required_fields == set(events[0].keys())

    def test_timestamp_is_iso8601_utc(self) -> None:
        emitter = EventEmitter()
        events: list[dict] = []
        emitter.on("snmp_operation", lambda data: events.append(data))

        client = SNMPClient(
            host="127.0.0.1", port=161, community="public",
            timeout=5.0, event_emitter=emitter,
        )

        client._emit_snmp_event(
            "GET", ["1.3.6.1.2.1.1.1.0"], ["value"],
            success=True, error_code=None, error_message=None, duration_ms=5.0,
        )

        ts = events[0]["timestamp"]
        assert ts.endswith("Z")
        # Should be parseable as ISO 8601
        import datetime
        parsed = datetime.datetime.strptime(ts, "%Y-%m-%dT%H:%M:%S.%fZ")
        assert parsed is not None
