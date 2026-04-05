# Feature: migration-workflow-enhancements
# Property 12: Completitud del reporte de migración y estadísticas
# Property 13: Round-trip de exportación CSV de migración
"""
Property tests for MigrationReportGenerator.

- Property 12: For any MigrationReport with N ONTs, the console report must
  contain: the times of the 3 phases, the Tiempo_Ventana_Migración, the
  concurrency level, and per-phase statistics (average, minimum, maximum).
  Additionally, for each phase, avg_ont_time_ms must be the arithmetic mean
  of total_duration_ms, min_ont_time_ms the minimum, and max_ont_time_ms
  the maximum.

- Property 13: For any MigrationReport with N ONTs, exporting to CSV and
  then parsing the CSV must produce exactly N data rows, and each row must
  contain the columns: pon_port, ont_id, serial_number, phase1_total_ms,
  phase1_status, phase2_total_ms, phase2_status, phase3_total_ms,
  phase3_status, migration_window_ms, with values matching the original
  report data.

**Validates: Requirements 5.5, 6.1, 6.2, 6.3, 6.4, 12.5**
"""

from __future__ import annotations

import csv
import os
import tempfile

from hypothesis import given, settings
from hypothesis import strategies as st

from olt_perf_tester.models import (
    DeprovisionResult,
    MigrationPhaseResult,
    MigrationReport,
    OperationResult,
    ProvisionResult,
)
from olt_perf_tester.report import MigrationReportGenerator


# ---------------------------------------------------------------------------
# Strategies
# ---------------------------------------------------------------------------


def _build_operation(
    operation: str, base_time: float, duration_s: float, success: bool,
) -> OperationResult:
    start = base_time
    end = start + duration_s
    return OperationResult(
        operation=operation,
        success=success,
        start_time=start,
        end_time=end,
        duration_ms=duration_s * 1000,
        error_message=None if success else "SNMP error",
        error_code=None if success else "genErr",
    )


def _build_provision_result(
    pon_port: int, ont_id: int, serial_number: str,
    success: bool, total_ms: float, base_time: float,
) -> ProvisionResult:
    ops = [_build_operation("ont_creation", base_time, total_ms / 1000, success)]
    return ProvisionResult(
        pon_port=pon_port,
        ont_id=ont_id,
        serial_number=serial_number,
        trace_id=f"trace-p-{pon_port}-{ont_id}",
        operations=ops,
        total_duration_ms=total_ms,
        success=success,
    )


def _build_deprovision_result(
    pon_port: int, ont_id: int, serial_number: str,
    success: bool, total_ms: float, base_time: float,
) -> DeprovisionResult:
    ops = [_build_operation("delete_hsi", base_time, total_ms / 1000, success)]
    return DeprovisionResult(
        pon_port=pon_port,
        ont_id=ont_id,
        serial_number=serial_number,
        trace_id=f"trace-d-{pon_port}-{ont_id}",
        operations=ops,
        total_duration_ms=total_ms,
        success=success,
    )


def _build_phase(
    phase: str, phase_number: int, results: list,
    wall_clock_s: float, total_duration_s: float,
    start_time: float,
) -> MigrationPhaseResult:
    success_count = sum(1 for r in results if r.success)
    error_count = sum(1 for r in results if not r.success)
    return MigrationPhaseResult(
        phase=phase,
        phase_number=phase_number,
        start_time=start_time,
        end_time=start_time + wall_clock_s,
        wall_clock_time_s=wall_clock_s,
        total_duration_s=total_duration_s,
        results=results,
        success_count=success_count,
        error_count=error_count,
    )


@st.composite
def migration_report_strategy(draw: st.DrawFn) -> MigrationReport:
    """Generate a valid MigrationReport with N ONTs (1..15)."""
    n = draw(st.integers(min_value=1, max_value=15))
    concurrency = draw(st.integers(min_value=1, max_value=8))

    pon_ports = draw(st.lists(
        st.integers(min_value=0, max_value=15), min_size=n, max_size=n,
    ))
    ont_ids = list(range(n))
    serials = [f"TEST{i:08d}" for i in range(n)]
    successes = draw(st.lists(st.booleans(), min_size=n, max_size=n))

    p1_durations = draw(st.lists(
        st.floats(min_value=1.0, max_value=500.0), min_size=n, max_size=n,
    ))
    p2_durations = draw(st.lists(
        st.floats(min_value=1.0, max_value=500.0), min_size=n, max_size=n,
    ))
    p3_durations = draw(st.lists(
        st.floats(min_value=1.0, max_value=500.0), min_size=n, max_size=n,
    ))

    base = 1_000_000.0

    p1_results = [
        _build_provision_result(pon_ports[i], ont_ids[i], serials[i],
                                successes[i], p1_durations[i], base)
        for i in range(n)
    ]
    p2_results = [
        _build_deprovision_result(pon_ports[i], ont_ids[i], serials[i],
                                  successes[i], p2_durations[i], base)
        for i in range(n)
    ]
    p3_results = [
        _build_provision_result(pon_ports[i], ont_ids[i], serials[i],
                                successes[i], p3_durations[i], base)
        for i in range(n)
    ]

    p1_wall = draw(st.floats(min_value=0.5, max_value=10.0))
    p2_wall = draw(st.floats(min_value=0.5, max_value=10.0))
    p3_wall = draw(st.floats(min_value=0.5, max_value=10.0))

    p1_total_s = sum(p1_durations) / 1000.0
    p2_total_s = sum(p2_durations) / 1000.0
    p3_total_s = sum(p3_durations) / 1000.0

    phase1 = _build_phase("provision", 1, p1_results, p1_wall, p1_total_s, base)
    phase2 = _build_phase("deprovision", 2, p2_results, p2_wall, p2_total_s,
                          base + p1_wall)
    phase3 = _build_phase("reprovision", 3, p3_results, p3_wall, p3_total_s,
                          base + p1_wall + p2_wall)

    return MigrationReport(
        config=None,
        phase1_provision=phase1,
        phase2_deprovision=phase2,
        phase3_reprovision=phase3,
        migration_window_time_s=p2_wall + p3_wall,
        total_time_s=p1_wall + p2_wall + p3_wall,
        concurrency_level=concurrency,
    )


# ---------------------------------------------------------------------------
# Property 12 — Completitud del reporte de migración y estadísticas
# ---------------------------------------------------------------------------

@settings(max_examples=100)
@given(report=migration_report_strategy())
def test_property_12_migration_report_completeness(report: MigrationReport) -> None:
    """For any MigrationReport with N ONTs, the console report must contain:
    the times of the 3 phases, the Tiempo_Ventana_Migración, the concurrency
    level, and per-phase statistics (avg, min, max). Additionally, for each
    phase, avg_ont_time_ms must be the arithmetic mean of total_duration_ms,
    min_ont_time_ms the minimum, and max_ont_time_ms the maximum.

    **Validates: Requirements 5.5, 6.1, 6.3, 6.4**
    """
    gen = MigrationReportGenerator(report)
    text = gen.generate_console_report()

    # Report must contain migration window time
    assert "MIGRATION WINDOW TIME" in text

    # Report must contain concurrency level
    assert str(report.concurrency_level) in text

    # Report must contain all three phases
    assert "Phase 1" in text
    assert "Phase 2" in text
    assert "Phase 3" in text

    # Report must contain wall clock times for each phase
    for phase in (report.phase1_provision, report.phase2_deprovision,
                  report.phase3_reprovision):
        assert f"{phase.wall_clock_time_s:.2f} s" in text, (
            f"Phase {phase.phase_number} wall_clock_time "
            f"{phase.wall_clock_time_s:.2f} s not found in report"
        )

    # Report must contain per-phase statistics labels
    assert "Avg ONT time" in text
    assert "Min ONT time" in text
    assert "Max ONT time" in text

    # Verify statistical correctness for each phase
    for phase in (report.phase1_provision, report.phase2_deprovision,
                  report.phase3_reprovision):
        durations = [r.total_duration_ms for r in phase.results]
        n = len(durations)
        assert n > 0  # guaranteed by strategy min_value=1

        expected_avg = sum(durations) / n
        expected_min = min(durations)
        expected_max = max(durations)

        assert abs(phase.avg_ont_time_ms - expected_avg) < 1e-6, (
            f"Phase {phase.phase_number}: avg_ont_time_ms="
            f"{phase.avg_ont_time_ms} != expected={expected_avg}"
        )
        assert phase.min_ont_time_ms == expected_min, (
            f"Phase {phase.phase_number}: min_ont_time_ms="
            f"{phase.min_ont_time_ms} != expected={expected_min}"
        )
        assert phase.max_ont_time_ms == expected_max, (
            f"Phase {phase.phase_number}: max_ont_time_ms="
            f"{phase.max_ont_time_ms} != expected={expected_max}"
        )

        # The computed statistics must appear in the console text
        assert f"{phase.avg_ont_time_ms:.2f} ms" in text, (
            f"Phase {phase.phase_number} avg {phase.avg_ont_time_ms:.2f} ms "
            f"not found in report"
        )
        assert f"{phase.min_ont_time_ms:.2f} ms" in text, (
            f"Phase {phase.phase_number} min {phase.min_ont_time_ms:.2f} ms "
            f"not found in report"
        )
        assert f"{phase.max_ont_time_ms:.2f} ms" in text, (
            f"Phase {phase.phase_number} max {phase.max_ont_time_ms:.2f} ms "
            f"not found in report"
        )


# ---------------------------------------------------------------------------
# Property 13 — Round-trip de exportación CSV de migración
# ---------------------------------------------------------------------------

@settings(max_examples=100)
@given(report=migration_report_strategy())
def test_property_13_csv_export_round_trip(report: MigrationReport) -> None:
    """For any MigrationReport with N ONTs, exporting to CSV and then parsing
    the CSV must produce exactly N data rows, and each row must contain the
    columns: pon_port, ont_id, serial_number, phase1_total_ms, phase1_status,
    phase2_total_ms, phase2_status, phase3_total_ms, phase3_status,
    migration_window_ms, with values matching the original report data.

    **Validates: Requirements 6.2, 12.5**
    """
    gen = MigrationReportGenerator(report)

    tmp = tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False)
    tmp_path = tmp.name
    tmp.close()

    try:
        gen.export_csv(tmp_path)

        with open(tmp_path) as fh:
            reader = csv.DictReader(fh)
            rows = list(reader)

        n = report.total_onts

        # Exactly N data rows
        assert len(rows) == n, (
            f"CSV has {len(rows)} rows, expected {n}"
        )

        # Required columns present
        required_cols = {
            "pon_port", "ont_id", "serial_number",
            "phase1_total_ms", "phase1_status",
            "phase2_total_ms", "phase2_status",
            "phase3_total_ms", "phase3_status",
            "migration_window_ms",
        }
        assert required_cols.issubset(set(reader.fieldnames or [])), (
            f"Missing CSV columns: {required_cols - set(reader.fieldnames or [])}"
        )

        # Index phase 2 and phase 3 results by (pon_port, ont_id)
        p2_by_key = {
            (r.pon_port, r.ont_id): r
            for r in report.phase2_deprovision.results
        }
        p3_by_key = {
            (r.pon_port, r.ont_id): r
            for r in report.phase3_reprovision.results
        }

        # Verify each row matches original data
        for idx, (row, p1) in enumerate(
            zip(rows, report.phase1_provision.results)
        ):
            key = (p1.pon_port, p1.ont_id)
            p2 = p2_by_key.get(key)
            p3 = p3_by_key.get(key)

            # Identity columns
            assert row["pon_port"] == str(p1.pon_port), (
                f"Row {idx}: pon_port={row['pon_port']} != {p1.pon_port}"
            )
            assert row["ont_id"] == str(p1.ont_id), (
                f"Row {idx}: ont_id={row['ont_id']} != {p1.ont_id}"
            )
            assert row["serial_number"] == p1.serial_number, (
                f"Row {idx}: serial_number={row['serial_number']} "
                f"!= {p1.serial_number}"
            )

            # Phase 1
            assert row["phase1_total_ms"] == f"{p1.total_duration_ms:.2f}", (
                f"Row {idx}: phase1_total_ms={row['phase1_total_ms']} "
                f"!= {p1.total_duration_ms:.2f}"
            )
            expected_p1_status = "success" if p1.success else "error"
            assert row["phase1_status"] == expected_p1_status, (
                f"Row {idx}: phase1_status={row['phase1_status']} "
                f"!= {expected_p1_status}"
            )

            # Phase 2
            assert p2 is not None, f"Row {idx}: missing phase 2 result"
            assert row["phase2_total_ms"] == f"{p2.total_duration_ms:.2f}", (
                f"Row {idx}: phase2_total_ms={row['phase2_total_ms']} "
                f"!= {p2.total_duration_ms:.2f}"
            )
            expected_p2_status = "success" if p2.success else "error"
            assert row["phase2_status"] == expected_p2_status, (
                f"Row {idx}: phase2_status={row['phase2_status']} "
                f"!= {expected_p2_status}"
            )

            # Phase 3
            assert p3 is not None, f"Row {idx}: missing phase 3 result"
            assert row["phase3_total_ms"] == f"{p3.total_duration_ms:.2f}", (
                f"Row {idx}: phase3_total_ms={row['phase3_total_ms']} "
                f"!= {p3.total_duration_ms:.2f}"
            )
            expected_p3_status = "success" if p3.success else "error"
            assert row["phase3_status"] == expected_p3_status, (
                f"Row {idx}: phase3_status={row['phase3_status']} "
                f"!= {expected_p3_status}"
            )

            # Migration window = phase2 + phase3
            p2_ms = p2.total_duration_ms
            p3_ms = p3.total_duration_ms
            expected_window = f"{p2_ms + p3_ms:.2f}"
            assert row["migration_window_ms"] == expected_window, (
                f"Row {idx}: migration_window_ms={row['migration_window_ms']} "
                f"!= {expected_window}"
            )
    finally:
        os.unlink(tmp_path)
