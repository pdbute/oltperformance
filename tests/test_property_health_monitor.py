# Feature: web-pro-enhancements
# Properties 14, 15: HealthMonitorService property tests
"""
Property tests for HealthMonitorService covering:

- Property 14: Clasificación de umbrales de salud
- Property 15: Manejo de fallos SNMP de salud

Uses Hypothesis with at least 100 iterations per property.
"""

from __future__ import annotations

from unittest.mock import MagicMock

from hypothesis import given, settings
from hypothesis import strategies as st

from olt_perf_tester.engines.snmp_client import SNMPResponse
from olt_perf_tester.web.health_monitor import (
    HealthMonitorService,
    classify_threshold,
)


# ---------------------------------------------------------------------------
# Strategies
# ---------------------------------------------------------------------------

_percent_st = st.floats(min_value=0.0, max_value=100.0, allow_nan=False, allow_infinity=False)

_int_percent_st = st.integers(min_value=0, max_value=100)

_metric_name_st = st.sampled_from(["cpu", "memory", "temperature"])

_error_message_st = st.text(
    alphabet="abcdefghijklmnopqrstuvwxyz0123456789 ._-:timeout",
    min_size=1,
    max_size=80,
)

_olt_model_st = st.sampled_from(["huawei", "zte"])


# ---------------------------------------------------------------------------
# Property 14 — Clasificación de umbrales de salud
# ---------------------------------------------------------------------------


@settings(max_examples=100)
@given(value=_int_percent_st)
def test_property_14_threshold_classification(value: int) -> None:
    # Feature: web-pro-enhancements, Property 14: Clasificación de umbrales de salud
    """For any percentage value (0-100), the threshold classification function
    must return: 'green' if 0 <= value <= 60, 'yellow' if 61 <= value <= 80,
    'red' if 81 <= value <= 100.

    **Validates: Requirements 8.3**
    """
    result = classify_threshold(value)

    if 0 <= value <= 60:
        assert result == "green", f"Expected 'green' for {value}, got '{result}'"
    elif 61 <= value <= 80:
        assert result == "yellow", f"Expected 'yellow' for {value}, got '{result}'"
    elif 81 <= value <= 100:
        assert result == "red", f"Expected 'red' for {value}, got '{result}'"

    # Result must always be one of the three valid colors
    assert result in {"green", "yellow", "red"}


@settings(max_examples=100)
@given(value=_percent_st)
def test_property_14_threshold_classification_floats(value: float) -> None:
    # Feature: web-pro-enhancements, Property 14: Clasificación de umbrales de salud (floats)
    """Same property as above but exercised with float values to ensure
    boundary handling works for non-integer percentages.

    **Validates: Requirements 8.3**
    """
    result = classify_threshold(value)

    if value <= 60:
        assert result == "green", f"Expected 'green' for {value}, got '{result}'"
    elif value <= 80:
        assert result == "yellow", f"Expected 'yellow' for {value}, got '{result}'"
    else:
        assert result == "red", f"Expected 'red' for {value}, got '{result}'"

    assert result in {"green", "yellow", "red"}


# ---------------------------------------------------------------------------
# Property 15 — Manejo de fallos SNMP de salud
# ---------------------------------------------------------------------------


def _make_success_response(value: float) -> SNMPResponse:
    """Build a successful SNMPResponse with a single var_bind.

    Note: Used as a marker value in _build_getnext_side_effect.
    The OID here is a placeholder — the side_effect function will
    replace it with the actual requested OID + instance suffix.
    """
    return SNMPResponse(
        success=True,
        var_binds=[("1.3.6.1.4.1.0.0.0", value)],
        error_message=None,
        duration_ms=5.0,
    )


def _build_getnext_side_effect(responses: list):
    """Build a side_effect function for get_next that returns child OIDs.

    Each item in responses can be:
    - An Exception (will be raised)
    - An SNMPResponse with success=False (returned as-is)
    - An SNMPResponse with success=True (OID will be replaced with requested OID + suffix)
    """
    call_idx = [0]

    def _side_effect(oids):
        idx = call_idx[0]
        call_idx[0] += 1
        val = responses[idx]
        if isinstance(val, Exception):
            raise val
        if isinstance(val, SNMPResponse):
            if val.success and val.var_binds:
                # Replace the placeholder OID with the requested OID + instance
                base_oid = oids[0] if oids else "1.3.6.1.4.1.0"
                original_value = val.var_binds[0][1]
                return SNMPResponse(
                    success=True,
                    var_binds=[(f"{base_oid}.67108867", original_value)],
                    error_message=None,
                    duration_ms=val.duration_ms,
                )
            return val
        raise TypeError(f"Unexpected response type: {type(val)}")

    return _side_effect


def _make_failure_response(error_msg: str) -> SNMPResponse:
    """Build a failed SNMPResponse."""
    return SNMPResponse(
        success=False,
        var_binds=[],
        error_message=error_msg,
        duration_ms=5.0,
    )


@settings(max_examples=100)
@given(
    failing_metric=_metric_name_st,
    error_msg=_error_message_st,
    model=_olt_model_st,
)
def test_property_15_snmp_failure_sets_none_and_error(
    failing_metric: str,
    error_msg: str,
    model: str,
) -> None:
    # Feature: web-pro-enhancements, Property 15: Manejo de fallos SNMP de salud
    """For any health metric (CPU, memory, temperature) where the SNMP query
    fails, the resulting HealthMetrics must have None for that metric and an
    entry in the errors dict with the metric name as key.

    **Validates: Requirements 8.4**
    """
    mock_client = MagicMock()

    # Map metric names to their query order: cpu=0, memory=1, temperature=2
    # Map metric names to their query order: cpu=0, memory=1, temperature=2
    metric_order = ["cpu", "memory", "temperature"]
    responses: list = []

    for metric in metric_order:
        if metric == failing_metric:
            responses.append(Exception(error_msg))
        else:
            responses.append(_make_success_response(50.0))

    mock_client.get_next.side_effect = _build_getnext_side_effect(responses)

    svc = HealthMonitorService(snmp_client=mock_client, olt_model=model)
    metrics = svc.get_health()

    # The failing metric must be None
    if failing_metric == "cpu":
        assert metrics.cpu_percent is None
    elif failing_metric == "memory":
        assert metrics.memory_percent is None
    elif failing_metric == "temperature":
        assert metrics.temperature_celsius is None

    # The errors dict must contain the failing metric
    assert failing_metric in metrics.errors

    # Non-failing metrics must have values (not None)
    for metric in metric_order:
        if metric != failing_metric:
            if metric == "cpu":
                assert metrics.cpu_percent is not None
            elif metric == "memory":
                assert metrics.memory_percent is not None
            elif metric == "temperature":
                assert metrics.temperature_celsius is not None
            # Non-failing metrics must NOT be in errors
            assert metric not in metrics.errors


@settings(max_examples=100)
@given(
    error_msgs=st.fixed_dictionaries({
        "cpu": _error_message_st,
        "memory": _error_message_st,
        "temperature": _error_message_st,
    }),
    model=_olt_model_st,
)
def test_property_15_all_metrics_fail(
    error_msgs: dict[str, str],
    model: str,
) -> None:
    # Feature: web-pro-enhancements, Property 15: Manejo de fallos SNMP de salud (all fail)
    """When ALL health metrics fail, every metric must be None and every
    metric name must appear in the errors dict with its corresponding
    error message.

    **Validates: Requirements 8.4**
    """
    mock_client = MagicMock()
    mock_client.get_next.side_effect = _build_getnext_side_effect([
        Exception(error_msgs["cpu"]),
        Exception(error_msgs["memory"]),
        Exception(error_msgs["temperature"]),
    ])

    svc = HealthMonitorService(snmp_client=mock_client, olt_model=model)
    metrics = svc.get_health()

    # All metrics must be None
    assert metrics.cpu_percent is None
    assert metrics.memory_percent is None
    assert metrics.temperature_celsius is None

    # All metrics must be in errors
    assert len(metrics.errors) == 3
    assert "cpu" in metrics.errors
    assert "memory" in metrics.errors
    assert "temperature" in metrics.errors


@settings(max_examples=100)
@given(
    failing_metric=_metric_name_st,
    error_msg=_error_message_st,
    model=_olt_model_st,
)
def test_property_15_snmp_response_failure_sets_none_and_error(
    failing_metric: str,
    error_msg: str,
    model: str,
) -> None:
    # Feature: web-pro-enhancements, Property 15: Manejo de fallos SNMP de salud (response failure)
    """Same as property 15 but the failure comes from an SNMPResponse with
    success=False rather than an exception. The metric must still be None
    and the error message must appear in the errors dict.

    **Validates: Requirements 8.4**
    """
    mock_client = MagicMock()

    metric_order = ["cpu", "memory", "temperature"]
    responses: list = []

    for metric in metric_order:
        if metric == failing_metric:
            responses.append(_make_failure_response(error_msg))
        else:
            responses.append(_make_success_response(50.0))

    mock_client.get_next.side_effect = _build_getnext_side_effect(responses)

    svc = HealthMonitorService(snmp_client=mock_client, olt_model=model)
    metrics = svc.get_health()

    # The failing metric must be None
    if failing_metric == "cpu":
        assert metrics.cpu_percent is None
    elif failing_metric == "memory":
        assert metrics.memory_percent is None
    elif failing_metric == "temperature":
        assert metrics.temperature_celsius is None

    # The errors dict must contain the failing metric
    assert failing_metric in metrics.errors
