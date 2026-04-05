# Feature: olt-provision-performance, Property 10: Consistencia de estadísticas del reporte
# Feature: olt-provision-performance, Property 11: Round-trip de exportación CSV
"""
Property tests for ReportGenerator and TestReport statistics.

- Property 10: Report statistics consistency — avg_ont_time_ms equals the
  arithmetic mean of all total_duration_ms, min/max are correct, success_count +
  error_count == N, concurrency_level >= 1, wall_clock_time_s <= total_duration_s.

- Property 11: CSV export round-trip — exporting a TestReport to CSV and parsing
  it back produces exactly N data rows with matching fields: pon_port, ont_id,
  ont_creation_ms, management_ms, hsi_ms, total_ms, status.

**Validates: Requirements 6.1, 6.3, 13.7**
"""

from __future__ import annotations

import csv
import os
import tempfile

from hypothesis import given, settings, assume
from hypothesis import strategies as st

from olt_perf_tester.models import (
    OperationResult,
    ProvisionResult,
    TestReport,
)
from olt_perf_tester.report import ReportGenerator


# ---------------------------------------------------------------------------
# Strategies
# ---------------------------------------------------------------------------

OPERATION_NAMES = st.sampled_from([
    "ont_creation", "management", "hsi_bundle", "hsi_port1", "hsi_port2",
])


def _build_operation(
    operation: str, base_time: float, duration_s: float, success: bool,
) -> OperationResult:
    start = base_time
    end = start + duration_s
    duration_ms = duration_s * 1000
    return OperationResult(
        operation=operation,
        success=success,
        start_time=start,
        end_time=end,
        duration_ms=duration_ms,
        error_message=None if success else "SNMP error",
        error_code=None if success else "genErr",
        oid_affected=None if success else "1.3.6.1.4.1.2011",
    )


def _operation_result_strategy() -> st.SearchStrategy[OperationResult]:
    return st.builds(
        _build_operation,
        operation=OPERATION_NAMES,
        base_time=st.floats(min_value=1_000_000.0, max_value=2_000_000.0),
        duration_s=st.floats(min_value=0.001, max_value=2.0),
        success=st.booleans(),
    )


def _provision_result_with_standard_ops(
    pon_port: int,
    ont_id: int,
    success: bool,
    ont_creation_s: float,
    management_s: float,
    hsi_bundle_s: float,
    hsi_port1_s: float,
    base_time: float,
) -> ProvisionResult:
    """Build a ProvisionResult with the standard operation set used by CSV export."""
    ops = [
        _build_operation("ont_creation", base_time, ont_creation_s, success),
        _build_operation("management", base_time + ont_creation_s, management_s, success),
        _build_operation("hsi_bundle", base_time + ont_creation_s + management_s, hsi_bundle_s, success),
        _build_operation("hsi_port1", base_time + ont_creation_s + management_s + hsi_bundle_s, hsi_port1_s, success),
    ]
    total_ms = sum(op.duration_ms for op in ops)
    return ProvisionResult(
        pon_port=pon_port,
        ont_id=ont_id,
        serial_number=f"TEST{ont_id:08d}",
        trace_id=f"trace-{pon_port}-{ont_id}",
        operations=ops,
        total_duration_ms=total_ms,
        success=success,
    )


def _standard_provision_result_strategy() -> st.SearchStrategy[ProvisionResult]:
    """Strategy producing ProvisionResults with the 4 standard operations."""
    return st.builds(
        _provision_result_with_standard_ops,
        pon_port=st.integers(min_value=0, max_value=15),
        ont_id=st.integers(min_value=0, max_value=63),
        success=st.booleans(),
        ont_creation_s=st.floats(min_value=0.001, max_value=2.0),
        management_s=st.floats(min_value=0.001, max_value=2.0),
        hsi_bundle_s=st.floats(min_value=0.001, max_value=2.0),
        hsi_port1_s=st.floats(min_value=0.001, max_value=2.0),
        base_time=st.floats(min_value=1_000_000.0, max_value=2_000_000.0),
    )


def _build_test_report(
    results: list[ProvisionResult],
    concurrency_level: int,
    wall_clock_factor: float,
) -> TestReport:
    """Build a TestReport where wall_clock_time_s <= total_duration_s."""
    total_s = sum(r.total_duration_ms for r in results) / 1000.0 if results else 1.0
    # wall_clock_factor in [0, 1] ensures wall_clock <= total
    wall_clock_s = total_s * wall_clock_factor
    return TestReport(
        config=None,
        start_time=1_000_000.0,
        end_time=1_000_000.0 + total_s,
        total_duration_s=total_s,
        wall_clock_time_s=wall_clock_s,
        concurrency_level=concurrency_level,
        results=results,
    )


# ---------------------------------------------------------------------------
# Property 10 — Consistencia de estadísticas del reporte
# ---------------------------------------------------------------------------

@settings(max_examples=100)
@given(data=st.data())
def test_property_10_report_statistics_consistency(data: st.DataObject) -> None:
    """For any TestReport with N results: avg_ont_time_ms equals the arithmetic
    mean of all total_duration_ms, min_ont_time_ms is the minimum,
    max_ont_time_ms is the maximum, success_count + error_count == N,
    concurrency_level >= 1, and wall_clock_time_s <= total_duration_s.

    **Validates: Requirements 6.1, 13.7**
    """
    num_results = data.draw(st.integers(min_value=1, max_value=20))
    concurrency = data.draw(st.integers(min_value=1, max_value=16))
    wall_clock_factor = data.draw(st.floats(min_value=0.0, max_value=1.0))

    results: list[ProvisionResult] = []
    for i in range(num_results):
        r = data.draw(_standard_provision_result_strategy())
        # Ensure unique ont_id per result for clarity
        results.append(ProvisionResult(
            pon_port=r.pon_port,
            ont_id=i,
            serial_number=r.serial_number,
            trace_id=f"trace-{i}",
            operations=r.operations,
            total_duration_ms=r.total_duration_ms,
            success=r.success,
        ))

    report = _build_test_report(results, concurrency, wall_clock_factor)

    n = len(results)
    durations = [r.total_duration_ms for r in results]

    # avg_ont_time_ms == arithmetic mean
    expected_avg = sum(durations) / n
    assert abs(report.avg_ont_time_ms - expected_avg) < 1e-6, (
        f"avg_ont_time_ms={report.avg_ont_time_ms} != expected={expected_avg}"
    )

    # min_ont_time_ms == min
    assert report.min_ont_time_ms == min(durations), (
        f"min_ont_time_ms={report.min_ont_time_ms} != min={min(durations)}"
    )

    # max_ont_time_ms == max
    assert report.max_ont_time_ms == max(durations), (
        f"max_ont_time_ms={report.max_ont_time_ms} != max={max(durations)}"
    )

    # success_count + error_count == N
    assert report.success_count + report.error_count == n, (
        f"success_count({report.success_count}) + error_count({report.error_count}) != {n}"
    )

    # concurrency_level >= 1
    assert report.concurrency_level >= 1, (
        f"concurrency_level={report.concurrency_level} < 1"
    )

    # wall_clock_time_s <= total_duration_s
    assert report.wall_clock_time_s <= report.total_duration_s + 1e-9, (
        f"wall_clock_time_s={report.wall_clock_time_s} > total_duration_s={report.total_duration_s}"
    )


# ---------------------------------------------------------------------------
# Property 11 — Round-trip de exportación CSV
# ---------------------------------------------------------------------------

@settings(max_examples=100)
@given(data=st.data())
def test_property_11_csv_export_round_trip(data: st.DataObject) -> None:
    """For any TestReport with N results, exporting to CSV and parsing back
    must produce exactly N data rows, each containing: pon_port, ont_id,
    ont_creation_ms, management_ms, hsi_ms, total_ms, status, with values
    matching the original report data.

    **Validates: Requirement 6.3**
    """
    num_results = data.draw(st.integers(min_value=1, max_value=15))

    results: list[ProvisionResult] = []
    for i in range(num_results):
        r = data.draw(_standard_provision_result_strategy())
        results.append(ProvisionResult(
            pon_port=r.pon_port,
            ont_id=i,
            serial_number=r.serial_number,
            trace_id=f"trace-{i}",
            operations=r.operations,
            total_duration_ms=r.total_duration_ms,
            success=r.success,
        ))

    report = _build_test_report(results, concurrency_level=1, wall_clock_factor=1.0)
    gen = ReportGenerator(report)

    # Export to a temp CSV file
    tmp = tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False)
    tmp_path = tmp.name
    tmp.close()

    try:
        gen.export_csv(tmp_path)

        with open(tmp_path) as fh:
            reader = csv.DictReader(fh)
            rows = list(reader)

        # Exactly N data rows
        assert len(rows) == num_results, (
            f"CSV has {len(rows)} rows, expected {num_results}"
        )

        # Required fields present
        required_fields = {
            "pon_port", "ont_id", "ont_creation_ms",
            "management_ms", "hsi_ms", "total_ms", "status",
        }
        assert required_fields.issubset(set(reader.fieldnames or [])), (
            f"Missing CSV fields: {required_fields - set(reader.fieldnames or [])}"
        )

        # Each row matches original data
        for idx, (row, result) in enumerate(zip(rows, results)):
            assert row["pon_port"] == str(result.pon_port), (
                f"Row {idx}: pon_port={row['pon_port']} != {result.pon_port}"
            )
            assert row["ont_id"] == str(result.ont_id), (
                f"Row {idx}: ont_id={row['ont_id']} != {result.ont_id}"
            )
            assert row["total_ms"] == f"{result.total_duration_ms:.2f}", (
                f"Row {idx}: total_ms={row['total_ms']} != {result.total_duration_ms:.2f}"
            )
            expected_status = "success" if result.success else "error"
            assert row["status"] == expected_status, (
                f"Row {idx}: status={row['status']} != {expected_status}"
            )

            # Verify operation-specific columns match
            ops_by_name: dict[str, float] = {}
            for op in result.operations:
                if op.operation.startswith("hsi"):
                    ops_by_name["hsi"] = ops_by_name.get("hsi", 0.0) + op.duration_ms
                else:
                    ops_by_name[op.operation] = ops_by_name.get(op.operation, 0.0) + op.duration_ms

            if "ont_creation" in ops_by_name:
                assert row["ont_creation_ms"] == f"{ops_by_name['ont_creation']:.2f}", (
                    f"Row {idx}: ont_creation_ms mismatch"
                )
            if "management" in ops_by_name:
                assert row["management_ms"] == f"{ops_by_name['management']:.2f}", (
                    f"Row {idx}: management_ms mismatch"
                )
            if "hsi" in ops_by_name:
                assert row["hsi_ms"] == f"{ops_by_name['hsi']:.2f}", (
                    f"Row {idx}: hsi_ms mismatch"
                )
    finally:
        os.unlink(tmp_path)
