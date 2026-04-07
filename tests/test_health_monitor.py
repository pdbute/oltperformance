"""Unit tests for HealthMonitorService."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from unittest.mock import MagicMock

import pytest

from olt_perf_tester.engines.snmp_client import SNMPResponse
from olt_perf_tester.web.health_monitor import (
    HEALTH_OIDS,
    HealthMetrics,
    HealthMonitorService,
    classify_threshold,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_snmp_response(
    value: Any, success: bool = True, error_message: str | None = None,
    oid: str = "1.3.6.1.4.1.2011.5.25.31.1.1.1.1.5.67108867",
) -> SNMPResponse:
    """Build a minimal SNMPResponse for testing.

    The default OID is a child of the Huawei CPU health OID to simulate
    a GETNEXT response returning the first table instance.
    """
    return SNMPResponse(
        success=success,
        var_binds=[(oid, value)] if success else [],
        error_message=error_message,
        duration_ms=5.0,
    )


def _make_service(model: str = "huawei") -> tuple[HealthMonitorService, MagicMock]:
    """Create a HealthMonitorService with a mocked SNMPClient.

    The mock's get_next method automatically returns OIDs that are children
    of the requested OID, simulating real GETNEXT behavior.
    """
    mock_client = MagicMock()
    svc = HealthMonitorService(snmp_client=mock_client, olt_model=model)
    return svc, mock_client


def _make_getnext_side_effect(values: list):
    """Create a side_effect function for get_next that returns child OIDs.

    Each value can be a number (success), an Exception, or an SNMPResponse.
    For numeric values, the returned OID is the requested OID + '.67108867'.
    """
    call_idx = [0]

    def _side_effect(oids):
        idx = call_idx[0]
        call_idx[0] += 1
        val = values[idx]
        if isinstance(val, Exception):
            raise val
        if isinstance(val, SNMPResponse):
            return val
        # Numeric value — build response with child OID
        base_oid = oids[0] if oids else "1.3.6.1.4.1.0"
        return SNMPResponse(
            success=True,
            var_binds=[(f"{base_oid}.67108867", val)],
            duration_ms=5.0,
        )

    return _side_effect


# ---------------------------------------------------------------------------
# classify_threshold
# ---------------------------------------------------------------------------

class TestClassifyThreshold:
    @pytest.mark.parametrize("value,expected", [
        (0, "green"),
        (30, "green"),
        (60, "green"),
        (61, "yellow"),
        (70, "yellow"),
        (80, "yellow"),
        (81, "red"),
        (90, "red"),
        (100, "red"),
    ])
    def test_threshold_classification(self, value, expected):
        assert classify_threshold(value) == expected


# ---------------------------------------------------------------------------
# HEALTH_OIDS
# ---------------------------------------------------------------------------

class TestHealthOIDs:
    def test_huawei_oids_present(self):
        assert "huawei" in HEALTH_OIDS
        assert set(HEALTH_OIDS["huawei"].keys()) == {"cpu", "memory", "temperature"}

    def test_zte_oids_present(self):
        assert "zte" in HEALTH_OIDS
        assert set(HEALTH_OIDS["zte"].keys()) == {"cpu", "memory", "temperature"}

    def test_huawei_oid_values(self):
        h = HEALTH_OIDS["huawei"]
        assert h["cpu"] == "1.3.6.1.4.1.2011.2.6.7.1.1.2.1.5"
        assert h["memory"] == "1.3.6.1.4.1.2011.2.6.7.1.1.2.1.6"
        assert h["temperature"] == "1.3.6.1.4.1.2011.2.6.7.1.1.2.1.10"

    def test_zte_oid_values(self):
        z = HEALTH_OIDS["zte"]
        assert z["cpu"] == "1.3.6.1.4.1.3902.1082.500.1.2.1.1.7"
        assert z["memory"] == "1.3.6.1.4.1.3902.1082.500.1.2.1.1.8"
        assert z["temperature"] == "1.3.6.1.4.1.3902.1082.500.1.2.1.1.9"


# ---------------------------------------------------------------------------
# HealthMetrics dataclass
# ---------------------------------------------------------------------------

class TestHealthMetrics:
    def test_defaults(self):
        m = HealthMetrics(
            cpu_percent=50.0,
            memory_percent=60.0,
            temperature_celsius=35.0,
            timestamp="2024-01-01T00:00:00.000Z",
        )
        assert m.errors == {}

    def test_none_values(self):
        m = HealthMetrics(
            cpu_percent=None,
            memory_percent=None,
            temperature_celsius=None,
            timestamp="2024-01-01T00:00:00.000Z",
            errors={"cpu": "timeout"},
        )
        assert m.cpu_percent is None
        assert m.errors["cpu"] == "timeout"


# ---------------------------------------------------------------------------
# HealthMonitorService.get_health — success
# ---------------------------------------------------------------------------

class TestGetHealthSuccess:
    def test_all_metrics_returned(self):
        svc, mock_client = _make_service("huawei")
        mock_client.get_next.side_effect = _make_getnext_side_effect([45, 62, 38])
        metrics = svc.get_health()
        assert metrics.cpu_percent == 45.0
        assert metrics.memory_percent == 62.0
        assert metrics.temperature_celsius == 38.0
        assert metrics.errors == {}
        assert metrics.timestamp.endswith("Z")

    def test_zte_model_uses_zte_oids(self):
        svc, mock_client = _make_service("zte")
        mock_client.get_next.side_effect = _make_getnext_side_effect([30, 50, 42])
        metrics = svc.get_health()
        assert metrics.cpu_percent == 30.0
        # Verify ZTE OIDs were used
        calls = mock_client.get_next.call_args_list
        assert calls[0][0][0] == [HEALTH_OIDS["zte"]["cpu"]]
        assert calls[1][0][0] == [HEALTH_OIDS["zte"]["memory"]]
        assert calls[2][0][0] == [HEALTH_OIDS["zte"]["temperature"]]

    def test_model_case_insensitive(self):
        svc, mock_client = _make_service("HUAWEI")
        mock_client.get_next.side_effect = _make_getnext_side_effect([10, 20, 30])
        metrics = svc.get_health()
        assert metrics.cpu_percent == 10.0


# ---------------------------------------------------------------------------
# HealthMonitorService.get_health — partial failures
# ---------------------------------------------------------------------------

class TestGetHealthPartialFailure:
    def test_cpu_failure_others_ok(self):
        svc, mock_client = _make_service("huawei")
        mock_client.get_next.side_effect = _make_getnext_side_effect([
            Exception("SNMP timeout"), 55, 40,
        ])
        metrics = svc.get_health()
        assert metrics.cpu_percent is None
        assert metrics.memory_percent == 55.0
        assert metrics.temperature_celsius == 40.0
        assert "cpu" in metrics.errors

    def test_memory_failure_others_ok(self):
        svc, mock_client = _make_service("huawei")
        mock_client.get_next.side_effect = _make_getnext_side_effect([
            45, Exception("Connection refused"), 38,
        ])
        metrics = svc.get_health()
        assert metrics.cpu_percent == 45.0
        assert metrics.memory_percent is None
        assert metrics.temperature_celsius == 38.0
        assert "memory" in metrics.errors

    def test_all_metrics_fail(self):
        svc, mock_client = _make_service("huawei")
        mock_client.get_next.side_effect = _make_getnext_side_effect([
            Exception("timeout cpu"),
            Exception("timeout memory"),
            Exception("timeout temperature"),
        ])
        metrics = svc.get_health()
        assert metrics.cpu_percent is None
        assert metrics.memory_percent is None
        assert metrics.temperature_celsius is None
        assert len(metrics.errors) == 3
        assert set(metrics.errors.keys()) == {"cpu", "memory", "temperature"}

    def test_snmp_response_not_success(self):
        svc, mock_client = _make_service("huawei")
        mock_client.get_next.side_effect = _make_getnext_side_effect([
            SNMPResponse(success=False, var_binds=[], error_message="OLT error", duration_ms=5.0),
            50, 35,
        ])
        metrics = svc.get_health()
        assert metrics.cpu_percent is None
        assert "cpu" in metrics.errors
        assert metrics.memory_percent == 50.0


# ---------------------------------------------------------------------------
# Unknown model
# ---------------------------------------------------------------------------

class TestUnknownModel:
    def test_unknown_model_returns_all_none(self):
        svc, mock_client = _make_service("nokia")
        metrics = svc.get_health()
        assert metrics.cpu_percent is None
        assert metrics.memory_percent is None
        assert metrics.temperature_celsius is None
        assert metrics.errors == {}
        mock_client.get_next.assert_not_called()
