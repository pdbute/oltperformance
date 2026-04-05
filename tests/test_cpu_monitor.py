"""Unit tests for CpuMonitor."""

from __future__ import annotations

import threading
import time
from unittest.mock import MagicMock, patch

import pytest

from olt_perf_tester.cpu_monitor import CpuMonitor, _HW_CPU_OID
from olt_perf_tester.engines.snmp_client import SNMPError, SNMPResponse, SNMPTimeoutError


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_snmp_client(cpu_value: float = 42.0) -> MagicMock:
    """Return a mock SNMPClient whose get() returns a fixed CPU value."""
    client = MagicMock()
    client.get.return_value = SNMPResponse(
        success=True,
        var_binds=[(_HW_CPU_OID, cpu_value)],
        duration_ms=5.0,
    )
    return client


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestCpuMonitorConstruction:
    def test_default_interval(self) -> None:
        client = _make_snmp_client()
        monitor = CpuMonitor(client)
        assert monitor._interval == 5.0

    def test_custom_interval(self) -> None:
        client = _make_snmp_client()
        monitor = CpuMonitor(client, interval=2.0)
        assert monitor._interval == 2.0

    def test_initial_samples_empty(self) -> None:
        client = _make_snmp_client()
        monitor = CpuMonitor(client)
        assert monitor.get_samples() == []


class TestCpuMonitorStartStop:
    def test_start_creates_daemon_thread(self) -> None:
        client = _make_snmp_client()
        monitor = CpuMonitor(client, interval=0.05)
        monitor.start()
        try:
            assert monitor._thread is not None
            assert monitor._thread.is_alive()
            assert monitor._thread.daemon is True
            assert monitor._thread.name == "cpu-monitor"
        finally:
            monitor.stop()

    def test_stop_joins_thread(self) -> None:
        client = _make_snmp_client()
        monitor = CpuMonitor(client, interval=0.05)
        monitor.start()
        monitor.stop()
        assert monitor._thread is None

    def test_collects_samples(self) -> None:
        client = _make_snmp_client(cpu_value=55.0)
        monitor = CpuMonitor(client, interval=0.02)
        monitor.start()
        time.sleep(0.15)
        monitor.stop()
        samples = monitor.get_samples()
        assert len(samples) >= 1
        for s in samples:
            assert s.cpu_usage_percent == 55.0
            assert s.timestamp > 0


class TestCpuMonitorOID:
    def test_queries_correct_oid(self) -> None:
        client = _make_snmp_client()
        monitor = CpuMonitor(client, interval=0.02)
        monitor.start()
        time.sleep(0.08)
        monitor.stop()
        # Verify the OID used in get() calls
        assert client.get.call_count >= 1
        for call in client.get.call_args_list:
            assert call[0][0] == [_HW_CPU_OID]


class TestCpuMonitorErrorHandling:
    def test_snmp_error_continues(self) -> None:
        """SNMP errors are logged but monitoring continues."""
        client = MagicMock()
        call_count = 0

        def side_effect(oids):
            nonlocal call_count
            call_count += 1
            if call_count <= 2:
                raise SNMPTimeoutError("timeout")
            return SNMPResponse(
                success=True,
                var_binds=[(_HW_CPU_OID, 30.0)],
                duration_ms=5.0,
            )

        client.get.side_effect = side_effect
        monitor = CpuMonitor(client, interval=0.02)
        monitor.start()
        time.sleep(0.15)
        monitor.stop()
        # Should have recovered and collected at least one sample
        samples = monitor.get_samples()
        assert len(samples) >= 1
        assert samples[0].cpu_usage_percent == 30.0

    def test_unexpected_error_continues(self) -> None:
        """Non-SNMP exceptions are caught and monitoring continues."""
        client = MagicMock()
        call_count = 0

        def side_effect(oids):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                raise RuntimeError("unexpected")
            return SNMPResponse(
                success=True,
                var_binds=[(_HW_CPU_OID, 20.0)],
                duration_ms=5.0,
            )

        client.get.side_effect = side_effect
        monitor = CpuMonitor(client, interval=0.02)
        monitor.start()
        time.sleep(0.12)
        monitor.stop()
        samples = monitor.get_samples()
        assert len(samples) >= 1


class TestCpuMonitorThreadSafety:
    def test_get_samples_returns_copy(self) -> None:
        """get_samples() returns a copy, not the internal list."""
        client = _make_snmp_client()
        monitor = CpuMonitor(client, interval=0.02)
        monitor.start()
        time.sleep(0.08)
        monitor.stop()
        s1 = monitor.get_samples()
        s2 = monitor.get_samples()
        assert s1 == s2
        assert s1 is not s2  # different list objects
