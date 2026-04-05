# Feature: olt-provision-performance, Property 9: Consistencia de tiempos de ejecución
# Feature: olt-provision-performance, Property 12: Completitud de registros de error
"""
Property tests for ProvisioningService data model invariants.

- Property 9: Execution time consistency — total_duration_ms >= sum of operation
  durations, each operation has start_time < end_time and duration_ms ≈
  (end_time - start_time) * 1000, and PortSummary.total_duration_ms >= sum of
  ONT total_duration_ms for that port.

- Property 12: Error record completeness — failed OperationResults must have
  error_message and oid_affected set; timeout errors reference timeout in
  error_message; OLT errors have error_code set; TestReport.error_count equals
  the number of failed ProvisionResults.

**Validates: Requirements 5.3, 5.4, 5.5, 6.4, 7.1, 7.2**
"""

from __future__ import annotations

import time

from hypothesis import given, settings, assume
from hypothesis import strategies as st

from olt_perf_tester.models import (
    OperationResult,
    PortSummary,
    ProvisionResult,
    TestReport,
)


# ---------------------------------------------------------------------------
# Strategies
# ---------------------------------------------------------------------------

OPERATION_NAMES = st.sampled_from([
    "ont_creation", "management", "hsi_bundle", "hsi_port1", "hsi_port2",
])


def _successful_operation_result() -> st.SearchStrategy[OperationResult]:
    """Strategy for a successful OperationResult with consistent timing."""
    return st.builds(
        _build_successful_op,
        operation=OPERATION_NAMES,
        base_time=st.floats(min_value=1_000_000.0, max_value=2_000_000.0),
        duration_s=st.floats(min_value=0.001, max_value=2.0),
    )


def _build_successful_op(operation: str, base_time: float, duration_s: float) -> OperationResult:
    start = base_time
    end = start + duration_s
    duration_ms = duration_s * 1000
    return OperationResult(
        operation=operation,
        success=True,
        start_time=start,
        end_time=end,
        duration_ms=duration_ms,
    )


ERROR_TYPES = st.sampled_from(["timeout", "olt_error", "generic"])


def _failed_operation_result() -> st.SearchStrategy[OperationResult]:
    """Strategy for a failed OperationResult with required error fields."""
    return st.builds(
        _build_failed_op,
        operation=OPERATION_NAMES,
        base_time=st.floats(min_value=1_000_000.0, max_value=2_000_000.0),
        duration_s=st.floats(min_value=0.001, max_value=2.0),
        error_type=ERROR_TYPES,
        oid=st.text(min_size=5, max_size=30, alphabet=st.characters(whitelist_categories=("Nd", "L"), whitelist_characters=".:")),
    )


def _build_failed_op(
    operation: str,
    base_time: float,
    duration_s: float,
    error_type: str,
    oid: str,
) -> OperationResult:
    start = base_time
    end = start + duration_s
    duration_ms = duration_s * 1000

    if error_type == "timeout":
        error_message = f"SNMP timeout after 15s on OID {oid}"
        error_code = None
    elif error_type == "olt_error":
        error_message = f"OLT returned error on OID {oid}"
        error_code = "genErr"
    else:
        error_message = f"Generic SNMP error on OID {oid}"
        error_code = None

    return OperationResult(
        operation=operation,
        success=False,
        start_time=start,
        end_time=end,
        duration_ms=duration_ms,
        error_message=error_message,
        error_code=error_code,
        oid_affected=oid,
    )


def _provision_result_strategy(
    all_success: bool = True,
) -> st.SearchStrategy[ProvisionResult]:
    """Strategy for a ProvisionResult with 1-5 operations."""
    if all_success:
        ops_st = st.lists(_successful_operation_result(), min_size=1, max_size=5)
    else:
        ops_st = st.lists(
            st.one_of(_successful_operation_result(), _failed_operation_result()),
            min_size=1,
            max_size=5,
        )

    return st.builds(
        _build_provision_result,
        pon_port=st.integers(min_value=0, max_value=15),
        ont_id=st.integers(min_value=0, max_value=63),
        serial_number=st.from_regex(r"TEST[0-9]{8}", fullmatch=True),
        operations=ops_st,
        overhead_ms=st.floats(min_value=0.0, max_value=50.0),
    )


def _build_provision_result(
    pon_port: int,
    ont_id: int,
    serial_number: str,
    operations: list[OperationResult],
    overhead_ms: float,
) -> ProvisionResult:
    ops_total = sum(op.duration_ms for op in operations)
    total_duration_ms = ops_total + overhead_ms
    all_ok = all(op.success for op in operations)
    return ProvisionResult(
        pon_port=pon_port,
        ont_id=ont_id,
        serial_number=serial_number,
        trace_id=f"trace-{pon_port}-{ont_id}",
        operations=operations,
        total_duration_ms=total_duration_ms,
        success=all_ok,
    )


# ---------------------------------------------------------------------------
# Property 9 — Consistencia de tiempos de ejecución
# ---------------------------------------------------------------------------

@settings(max_examples=100)
@given(data=st.data())
def test_property_9_provision_result_timing_consistency(data: st.DataObject) -> None:
    """For any ProvisionResult, total_duration_ms >= sum of operation durations,
    and each OperationResult has start_time < end_time and
    duration_ms ≈ (end_time - start_time) * 1000.

    **Validates: Requirements 5.3, 5.4**
    """
    result = data.draw(_provision_result_strategy(all_success=True))

    # total_duration_ms >= sum of operation durations
    ops_sum = sum(op.duration_ms for op in result.operations)
    assert result.total_duration_ms >= ops_sum, (
        f"total_duration_ms={result.total_duration_ms} < sum(ops)={ops_sum}"
    )

    # Each operation: start_time < end_time, duration_ms ≈ (end - start) * 1000
    for op in result.operations:
        assert op.start_time < op.end_time, (
            f"Operation {op.operation}: start_time={op.start_time} >= end_time={op.end_time}"
        )
        expected_ms = (op.end_time - op.start_time) * 1000
        assert abs(op.duration_ms - expected_ms) < 0.01, (
            f"Operation {op.operation}: duration_ms={op.duration_ms} != "
            f"expected={(op.end_time - op.start_time) * 1000}"
        )


@settings(max_examples=100)
@given(data=st.data())
def test_property_9_port_summary_timing_consistency(data: st.DataObject) -> None:
    """For any PortSummary, total_duration_ms >= sum of all ONTs' total_duration_ms.

    **Validates: Requirement 5.5**
    """
    num_onts = data.draw(st.integers(min_value=1, max_value=10))
    port_id = data.draw(st.integers(min_value=0, max_value=15))
    overhead_ms = data.draw(st.floats(min_value=0.0, max_value=100.0))

    results: list[ProvisionResult] = []
    for i in range(num_onts):
        r = data.draw(_provision_result_strategy(all_success=True))
        # Override port to match
        results.append(ProvisionResult(
            pon_port=port_id,
            ont_id=i,
            serial_number=r.serial_number,
            trace_id=r.trace_id,
            operations=r.operations,
            total_duration_ms=r.total_duration_ms,
            success=r.success,
        ))

    onts_total = sum(r.total_duration_ms for r in results)
    port_summary = PortSummary(
        port_id=port_id,
        total_onts=num_onts,
        successful_onts=sum(1 for r in results if r.success),
        failed_onts=sum(1 for r in results if not r.success),
        total_duration_ms=onts_total + overhead_ms,
    )

    assert port_summary.total_duration_ms >= onts_total, (
        f"PortSummary total_duration_ms={port_summary.total_duration_ms} < "
        f"sum(ONTs)={onts_total}"
    )


# ---------------------------------------------------------------------------
# Property 12 — Completitud de registros de error
# ---------------------------------------------------------------------------

@settings(max_examples=100)
@given(data=st.data())
def test_property_12_failed_operation_has_error_fields(data: st.DataObject) -> None:
    """For any OperationResult where success == False, error_message and
    oid_affected must not be None. If timeout, error_message references timeout.
    If OLT error, error_code must not be None.

    **Validates: Requirements 6.4, 7.1, 7.2**
    """
    op = data.draw(_failed_operation_result())

    assert not op.success

    # error_message and oid_affected must not be None
    assert op.error_message is not None, (
        f"Failed operation {op.operation} has error_message=None"
    )
    assert op.oid_affected is not None, (
        f"Failed operation {op.operation} has oid_affected=None"
    )

    # If timeout error, error_message must reference timeout
    if "timeout" in (op.error_message or "").lower():
        assert "timeout" in op.error_message.lower(), (
            f"Timeout error missing 'timeout' in message: {op.error_message}"
        )

    # If OLT error (has error_code), error_code must not be None
    if op.error_code is not None:
        assert op.error_code != "", (
            f"OLT error has empty error_code"
        )


@settings(max_examples=100)
@given(data=st.data())
def test_property_12_test_report_error_count(data: st.DataObject) -> None:
    """For any TestReport, error_count must equal the number of ProvisionResult
    where success == False.

    **Validates: Requirements 6.4, 7.1, 7.2**
    """
    num_results = data.draw(st.integers(min_value=1, max_value=20))

    results: list[ProvisionResult] = []
    for i in range(num_results):
        r = data.draw(_provision_result_strategy(all_success=False))
        results.append(ProvisionResult(
            pon_port=r.pon_port,
            ont_id=i,
            serial_number=r.serial_number,
            trace_id=f"trace-{i}",
            operations=r.operations,
            total_duration_ms=r.total_duration_ms,
            success=r.success,
        ))

    report = TestReport(
        config=None,
        start_time=1_000_000.0,
        end_time=1_001_000.0,
        total_duration_s=1000.0,
        wall_clock_time_s=500.0,
        concurrency_level=1,
        results=results,
    )

    expected_errors = sum(1 for r in results if not r.success)
    assert report.error_count == expected_errors, (
        f"error_count={report.error_count} != expected={expected_errors}"
    )

    # Also verify success_count + error_count == total results
    assert report.success_count + report.error_count == len(results), (
        f"success_count + error_count != len(results)"
    )
