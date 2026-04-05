"""Unit tests for olt_perf_tester.report.ReportGenerator and MigrationReportGenerator."""

from __future__ import annotations

import csv
import os
import tempfile

import pytest

from olt_perf_tester.models import (
    DeprovisionResult,
    MigrationPhaseResult,
    MigrationReport,
    OperationResult,
    PortSummary,
    ProvisionResult,
    TestReport,
)
from olt_perf_tester.report import MigrationReportGenerator, ReportGenerator


def _make_op(operation: str, duration_ms: float, success: bool = True) -> OperationResult:
    return OperationResult(
        operation=operation,
        success=success,
        start_time=1000.0,
        end_time=1000.0 + duration_ms / 1000,
        duration_ms=duration_ms,
        error_message=None if success else "timeout",
        error_code=None if success else "genErr",
    )


def _make_result(
    pon_port: int = 0,
    ont_id: int = 0,
    success: bool = True,
    ont_ms: float = 10.0,
    mgmt_ms: float = 5.0,
    hsi_ms: float = 8.0,
) -> ProvisionResult:
    ops = [
        _make_op("ont_creation", ont_ms, success),
        _make_op("management", mgmt_ms, success),
        _make_op("hsi_bundle", hsi_ms / 2, success),
        _make_op("hsi_port1", hsi_ms / 2, success),
    ]
    total = ont_ms + mgmt_ms + hsi_ms
    return ProvisionResult(
        pon_port=pon_port,
        ont_id=ont_id,
        serial_number=f"TEST{ont_id:08d}",
        trace_id=f"trace-{ont_id}",
        operations=ops,
        total_duration_ms=total,
        success=success,
    )


def _make_report(
    results: list[ProvisionResult] | None = None,
    concurrency: int = 1,
) -> TestReport:
    if results is None:
        results = [_make_result(ont_id=0), _make_result(ont_id=1)]
    port_summaries: dict[int, PortSummary] = {}
    for r in results:
        if r.pon_port not in port_summaries:
            port_summaries[r.pon_port] = PortSummary(
                port_id=r.pon_port,
                total_onts=0,
                successful_onts=0,
                failed_onts=0,
                total_duration_ms=0.0,
            )
        ps = port_summaries[r.pon_port]
        ps.total_onts += 1
        ps.total_duration_ms += r.total_duration_ms
        if r.success:
            ps.successful_onts += 1
        else:
            ps.failed_onts += 1

    return TestReport(
        config=None,
        start_time=1000.0,
        end_time=1002.0,
        total_duration_s=2.0,
        wall_clock_time_s=1.5,
        concurrency_level=concurrency,
        results=results,
        port_summaries=port_summaries,
    )


class TestConsoleReport:
    """Tests for generate_console_report()."""

    def test_contains_total_test_time(self):
        report = _make_report()
        gen = ReportGenerator(report)
        text = gen.generate_console_report()
        assert "2.00 s" in text

    def test_contains_wall_clock_time(self):
        report = _make_report()
        gen = ReportGenerator(report)
        text = gen.generate_console_report()
        assert "1.50 s" in text

    def test_contains_concurrency_level(self):
        report = _make_report(concurrency=4)
        gen = ReportGenerator(report)
        text = gen.generate_console_report()
        assert "4" in text

    def test_contains_avg_min_max(self):
        r1 = _make_result(ont_id=0, ont_ms=10.0, mgmt_ms=5.0, hsi_ms=5.0)  # total=20
        r2 = _make_result(ont_id=1, ont_ms=20.0, mgmt_ms=10.0, hsi_ms=10.0)  # total=40
        report = _make_report(results=[r1, r2])
        gen = ReportGenerator(report)
        text = gen.generate_console_report()
        assert "30.00" in text  # avg
        assert "20.00" in text  # min
        assert "40.00" in text  # max

    def test_contains_error_count(self):
        r1 = _make_result(ont_id=0, success=True)
        r2 = _make_result(ont_id=1, success=False)
        report = _make_report(results=[r1, r2])
        gen = ReportGenerator(report)
        text = gen.generate_console_report()
        assert "Errors:             1" in text
        assert "Successful:         1" in text

    def test_contains_port_summary(self):
        r1 = _make_result(pon_port=0, ont_id=0)
        r2 = _make_result(pon_port=1, ont_id=1)
        report = _make_report(results=[r1, r2])
        gen = ReportGenerator(report)
        text = gen.generate_console_report()
        assert "Port 0:" in text
        assert "Port 1:" in text

    def test_empty_results(self):
        report = _make_report(results=[])
        gen = ReportGenerator(report)
        text = gen.generate_console_report()
        assert "Total ONTs:         0" in text
        assert "Errors:             0" in text


class TestCsvExport:
    """Tests for export_csv()."""

    def test_csv_has_header_and_rows(self):
        report = _make_report()
        gen = ReportGenerator(report)
        with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False) as f:
            path = f.name
        try:
            gen.export_csv(path)
            with open(path) as fh:
                reader = csv.DictReader(fh)
                rows = list(reader)
            assert len(rows) == 2
            assert set(reader.fieldnames) == {
                "pon_port", "ont_id", "ont_creation_ms",
                "management_ms", "hsi_ms", "total_ms", "status",
            }
        finally:
            os.unlink(path)

    def test_csv_status_values(self):
        r1 = _make_result(ont_id=0, success=True)
        r2 = _make_result(ont_id=1, success=False)
        report = _make_report(results=[r1, r2])
        gen = ReportGenerator(report)
        with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False) as f:
            path = f.name
        try:
            gen.export_csv(path)
            with open(path) as fh:
                rows = list(csv.DictReader(fh))
            statuses = [row["status"] for row in rows]
            assert "success" in statuses
            assert "error" in statuses
        finally:
            os.unlink(path)

    def test_csv_ont_creation_ms_value(self):
        r = _make_result(ont_id=0, ont_ms=12.5)
        report = _make_report(results=[r])
        gen = ReportGenerator(report)
        with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False) as f:
            path = f.name
        try:
            gen.export_csv(path)
            with open(path) as fh:
                rows = list(csv.DictReader(fh))
            assert rows[0]["ont_creation_ms"] == "12.50"
        finally:
            os.unlink(path)

    def test_csv_hsi_sums_sub_operations(self):
        """HSI column should sum hsi_bundle + hsi_port1 durations."""
        r = _make_result(ont_id=0, hsi_ms=8.0)  # split into 4.0 + 4.0
        report = _make_report(results=[r])
        gen = ReportGenerator(report)
        with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False) as f:
            path = f.name
        try:
            gen.export_csv(path)
            with open(path) as fh:
                rows = list(csv.DictReader(fh))
            assert rows[0]["hsi_ms"] == "8.00"
        finally:
            os.unlink(path)

    def test_csv_missing_operations(self):
        """If ONT creation failed, management and HSI columns are empty."""
        op = _make_op("ont_creation", 5.0, success=False)
        result = ProvisionResult(
            pon_port=0,
            ont_id=0,
            serial_number="TEST00000000",
            trace_id="trace-0",
            operations=[op],
            total_duration_ms=5.0,
            success=False,
        )
        report = _make_report(results=[result])
        gen = ReportGenerator(report)
        with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False) as f:
            path = f.name
        try:
            gen.export_csv(path)
            with open(path) as fh:
                rows = list(csv.DictReader(fh))
            assert rows[0]["ont_creation_ms"] == "5.00"
            assert rows[0]["management_ms"] == ""
            assert rows[0]["hsi_ms"] == ""
            assert rows[0]["status"] == "error"
        finally:
            os.unlink(path)

    def test_csv_total_ms_matches(self):
        r = _make_result(ont_id=0, ont_ms=10.0, mgmt_ms=5.0, hsi_ms=8.0)
        report = _make_report(results=[r])
        gen = ReportGenerator(report)
        with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False) as f:
            path = f.name
        try:
            gen.export_csv(path)
            with open(path) as fh:
                rows = list(csv.DictReader(fh))
            assert rows[0]["total_ms"] == "23.00"
        finally:
            os.unlink(path)

    def test_csv_empty_results(self):
        report = _make_report(results=[])
        gen = ReportGenerator(report)
        with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False) as f:
            path = f.name
        try:
            gen.export_csv(path)
            with open(path) as fh:
                reader = csv.DictReader(fh)
                rows = list(reader)
            assert len(rows) == 0
            assert reader.fieldnames is not None
        finally:
            os.unlink(path)


# --- Migration Report Generator helpers ---


def _make_provision_result(
    pon_port: int = 0,
    ont_id: int = 0,
    serial_number: str = "TEST00000000",
    success: bool = True,
    total_ms: float = 20.0,
) -> ProvisionResult:
    ops = [_make_op("ont_creation", total_ms * 0.4, success)]
    return ProvisionResult(
        pon_port=pon_port,
        ont_id=ont_id,
        serial_number=serial_number,
        trace_id=f"trace-{ont_id}",
        operations=ops,
        total_duration_ms=total_ms,
        success=success,
    )


def _make_deprovision_result(
    pon_port: int = 0,
    ont_id: int = 0,
    serial_number: str = "TEST00000000",
    success: bool = True,
    total_ms: float = 15.0,
) -> DeprovisionResult:
    ops = [_make_op("delete_hsi", total_ms * 0.5, success)]
    return DeprovisionResult(
        pon_port=pon_port,
        ont_id=ont_id,
        serial_number=serial_number,
        trace_id=f"trace-{ont_id}",
        operations=ops,
        total_duration_ms=total_ms,
        success=success,
    )


def _make_phase(
    phase: str,
    phase_number: int,
    results: list,
    wall_clock_s: float = 1.0,
    total_duration_s: float = 2.0,
) -> MigrationPhaseResult:
    success_count = sum(1 for r in results if r.success)
    error_count = sum(1 for r in results if not r.success)
    return MigrationPhaseResult(
        phase=phase,
        phase_number=phase_number,
        start_time=1000.0,
        end_time=1000.0 + wall_clock_s,
        wall_clock_time_s=wall_clock_s,
        total_duration_s=total_duration_s,
        results=results,
        success_count=success_count,
        error_count=error_count,
    )


def _make_migration_report(
    n_onts: int = 2,
    concurrency: int = 1,
    p1_wall: float = 2.0,
    p2_wall: float = 1.0,
    p3_wall: float = 1.5,
    p1_total_s: float = 3.0,
    p2_total_s: float = 2.0,
    p3_total_s: float = 2.5,
    p1_success: bool = True,
    p2_success: bool = True,
    p3_success: bool = True,
) -> MigrationReport:
    p1_results = [
        _make_provision_result(
            pon_port=0, ont_id=i, serial_number=f"TEST{i:08d}",
            success=p1_success, total_ms=20.0 + i * 5,
        )
        for i in range(n_onts)
    ]
    p2_results = [
        _make_deprovision_result(
            pon_port=0, ont_id=i, serial_number=f"TEST{i:08d}",
            success=p2_success, total_ms=15.0 + i * 3,
        )
        for i in range(n_onts)
    ]
    p3_results = [
        _make_provision_result(
            pon_port=0, ont_id=i, serial_number=f"TEST{i:08d}",
            success=p3_success, total_ms=22.0 + i * 4,
        )
        for i in range(n_onts)
    ]

    phase1 = _make_phase("provision", 1, p1_results, p1_wall, p1_total_s)
    phase2 = _make_phase("deprovision", 2, p2_results, p2_wall, p2_total_s)
    phase3 = _make_phase("reprovision", 3, p3_results, p3_wall, p3_total_s)

    return MigrationReport(
        config=None,
        phase1_provision=phase1,
        phase2_deprovision=phase2,
        phase3_reprovision=phase3,
        migration_window_time_s=p2_wall + p3_wall,
        total_time_s=p1_wall + p2_wall + p3_wall,
        concurrency_level=concurrency,
    )


class TestMigrationConsoleReport:
    """Tests for MigrationReportGenerator.generate_console_report()."""

    def test_contains_migration_window_time(self):
        report = _make_migration_report(p2_wall=1.0, p3_wall=1.5)
        gen = MigrationReportGenerator(report)
        text = gen.generate_console_report()
        assert "MIGRATION WINDOW TIME" in text
        assert "2.50 s" in text

    def test_contains_total_time(self):
        report = _make_migration_report(p1_wall=2.0, p2_wall=1.0, p3_wall=1.5)
        gen = MigrationReportGenerator(report)
        text = gen.generate_console_report()
        assert "4.50 s" in text

    def test_contains_concurrency_level(self):
        report = _make_migration_report(concurrency=4)
        gen = MigrationReportGenerator(report)
        text = gen.generate_console_report()
        assert "4" in text

    def test_contains_total_onts(self):
        report = _make_migration_report(n_onts=5)
        gen = MigrationReportGenerator(report)
        text = gen.generate_console_report()
        assert "5" in text

    def test_contains_all_three_phases(self):
        report = _make_migration_report()
        gen = MigrationReportGenerator(report)
        text = gen.generate_console_report()
        assert "Phase 1" in text
        assert "Phase 2" in text
        assert "Phase 3" in text

    def test_contains_phase_wall_clock_times(self):
        report = _make_migration_report(p1_wall=2.0, p2_wall=1.0, p3_wall=1.5)
        gen = MigrationReportGenerator(report)
        text = gen.generate_console_report()
        assert "2.00 s" in text
        assert "1.00 s" in text
        assert "1.50 s" in text

    def test_contains_phase_statistics(self):
        report = _make_migration_report(n_onts=2)
        gen = MigrationReportGenerator(report)
        text = gen.generate_console_report()
        # Phase 1: ont 0 = 20.0ms, ont 1 = 25.0ms → avg=22.50, min=20.00, max=25.00
        assert "Avg ONT time" in text
        assert "Min ONT time" in text
        assert "Max ONT time" in text

    def test_contains_error_counts(self):
        report = _make_migration_report(n_onts=2, p2_success=False)
        gen = MigrationReportGenerator(report)
        text = gen.generate_console_report()
        assert "Errors:           2" in text

    def test_empty_results(self):
        report = _make_migration_report(n_onts=0)
        gen = MigrationReportGenerator(report)
        text = gen.generate_console_report()
        assert "Total ONTs:         0" in text


class TestMigrationCsvExport:
    """Tests for MigrationReportGenerator.export_csv()."""

    def test_csv_has_correct_columns(self):
        report = _make_migration_report(n_onts=2)
        gen = MigrationReportGenerator(report)
        with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False) as f:
            path = f.name
        try:
            gen.export_csv(path)
            with open(path) as fh:
                reader = csv.DictReader(fh)
                rows = list(reader)
            assert set(reader.fieldnames) == {
                "pon_port", "ont_id", "serial_number",
                "phase1_total_ms", "phase1_status",
                "phase2_total_ms", "phase2_status",
                "phase3_total_ms", "phase3_status",
                "migration_window_ms",
            }
            assert len(rows) == 2
        finally:
            os.unlink(path)

    def test_csv_row_count_matches_onts(self):
        report = _make_migration_report(n_onts=5)
        gen = MigrationReportGenerator(report)
        with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False) as f:
            path = f.name
        try:
            gen.export_csv(path)
            with open(path) as fh:
                rows = list(csv.DictReader(fh))
            assert len(rows) == 5
        finally:
            os.unlink(path)

    def test_csv_serial_number_present(self):
        report = _make_migration_report(n_onts=1)
        gen = MigrationReportGenerator(report)
        with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False) as f:
            path = f.name
        try:
            gen.export_csv(path)
            with open(path) as fh:
                rows = list(csv.DictReader(fh))
            assert rows[0]["serial_number"] == "TEST00000000"
        finally:
            os.unlink(path)

    def test_csv_phase_status_values(self):
        report = _make_migration_report(n_onts=1, p1_success=True, p2_success=False)
        gen = MigrationReportGenerator(report)
        with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False) as f:
            path = f.name
        try:
            gen.export_csv(path)
            with open(path) as fh:
                rows = list(csv.DictReader(fh))
            assert rows[0]["phase1_status"] == "success"
            assert rows[0]["phase2_status"] == "error"
        finally:
            os.unlink(path)

    def test_csv_migration_window_ms(self):
        report = _make_migration_report(n_onts=1)
        gen = MigrationReportGenerator(report)
        with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False) as f:
            path = f.name
        try:
            gen.export_csv(path)
            with open(path) as fh:
                rows = list(csv.DictReader(fh))
            # ont_id=0: p2=15.0ms, p3=22.0ms → window=37.0ms
            assert rows[0]["migration_window_ms"] == "37.00"
        finally:
            os.unlink(path)

    def test_csv_phase_total_ms_values(self):
        report = _make_migration_report(n_onts=1)
        gen = MigrationReportGenerator(report)
        with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False) as f:
            path = f.name
        try:
            gen.export_csv(path)
            with open(path) as fh:
                rows = list(csv.DictReader(fh))
            # ont_id=0: p1=20.0, p2=15.0, p3=22.0
            assert rows[0]["phase1_total_ms"] == "20.00"
            assert rows[0]["phase2_total_ms"] == "15.00"
            assert rows[0]["phase3_total_ms"] == "22.00"
        finally:
            os.unlink(path)

    def test_csv_empty_results(self):
        report = _make_migration_report(n_onts=0)
        gen = MigrationReportGenerator(report)
        with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False) as f:
            path = f.name
        try:
            gen.export_csv(path)
            with open(path) as fh:
                reader = csv.DictReader(fh)
                rows = list(reader)
            assert len(rows) == 0
            assert reader.fieldnames is not None
        finally:
            os.unlink(path)
