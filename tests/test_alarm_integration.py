"""Unit tests for alarm integration in routes.py (task 18.1).

Tests alarm generation in _run_test_background():
- severity="error" when an operation fails
- severity="warning" when error_count / total_onts > 0.10
"""

from __future__ import annotations

import pytest

from olt_perf_tester.config import TestConfig
from olt_perf_tester.models import (
    MigrationPhaseResult,
    MigrationReport,
    ProvisionResult,
    TestReport,
)
from olt_perf_tester.web.alarm_service import AlarmService
from olt_perf_tester.web.routes import (
    _check_error_rate_alarm,
    _create_operation_error_alarm,
    init_alarm_service,
)


@pytest.fixture()
def alarm_service(tmp_path):
    db_path = str(tmp_path / "test.db")
    svc = AlarmService(db_path=db_path)
    svc.initialize()
    init_alarm_service(svc)
    yield svc
    svc.close()
    init_alarm_service(None)


@pytest.fixture()
def provision_config():
    return TestConfig(
        olt_model="huawei",
        olt_host="10.0.0.1",
        snmp_community="public",
        mode="provision",
        concurrency_level=1,
        pon_ports=[0],
        onts_per_port=10,
    )


@pytest.fixture()
def migration_config():
    return TestConfig(
        olt_model="zte",
        olt_host="10.0.0.2",
        snmp_community="private",
        mode="migration",
        concurrency_level=1,
    )


def _make_result(success: bool) -> ProvisionResult:
    return ProvisionResult(
        pon_port=0,
        ont_id=1,
        serial_number="TEST00000001",
        trace_id="t-1",
        operations=[],
        total_duration_ms=100.0,
        success=success,
    )


def _make_test_report(config, n_success: int, n_error: int) -> TestReport:
    results = [_make_result(True) for _ in range(n_success)] + [
        _make_result(False) for _ in range(n_error)
    ]
    return TestReport(
        config=config,
        start_time=1000.0,
        end_time=1005.0,
        total_duration_s=5.0,
        wall_clock_time_s=3.0,
        concurrency_level=config.concurrency_level,
        results=results,
    )


def _make_migration_report(config, n_success: int, n_error: int) -> MigrationReport:
    results = [_make_result(True) for _ in range(n_success)] + [
        _make_result(False) for _ in range(n_error)
    ]
    phase1 = MigrationPhaseResult(
        phase="provision", phase_number=1,
        start_time=1000.0, end_time=1002.0,
        wall_clock_time_s=2.0, total_duration_s=1.5,
        results=results, success_count=n_success, error_count=n_error,
    )
    phase2 = MigrationPhaseResult(
        phase="deprovision", phase_number=2,
        start_time=1002.0, end_time=1003.0,
        wall_clock_time_s=1.0, total_duration_s=0.8,
        results=results, success_count=n_success, error_count=0,
    )
    phase3 = MigrationPhaseResult(
        phase="reprovision", phase_number=3,
        start_time=1003.0, end_time=1004.0,
        wall_clock_time_s=1.0, total_duration_s=0.9,
        results=results, success_count=n_success, error_count=0,
    )
    return MigrationReport(
        config=config,
        phase1_provision=phase1,
        phase2_deprovision=phase2,
        phase3_reprovision=phase3,
        migration_window_time_s=2.0,
        total_time_s=4.0,
        concurrency_level=config.concurrency_level,
    )


# -----------------------------------------------------------------------
# Tests: _create_operation_error_alarm
# -----------------------------------------------------------------------

class TestOperationErrorAlarm:
    """Alarma severity='error' cuando una operación falla."""

    def test_creates_error_alarm_on_provision_failure(self, alarm_service, provision_config):
        exc = RuntimeError("SNMP timeout")
        _create_operation_error_alarm(provision_config, exc)

        alarms = alarm_service.list_alarms()
        assert len(alarms) == 1
        assert alarms[0].severity == "error"
        assert alarms[0].source == "provision"
        assert "SNMP timeout" in alarms[0].detail

    def test_creates_error_alarm_on_migration_failure(self, alarm_service, migration_config):
        exc = ValueError("Connection refused")
        _create_operation_error_alarm(migration_config, exc)

        alarms = alarm_service.list_alarms()
        assert len(alarms) == 1
        assert alarms[0].severity == "error"
        assert alarms[0].source == "migration"
        assert "Connection refused" in alarms[0].detail

    def test_no_alarm_when_service_not_available(self, provision_config):
        init_alarm_service(None)
        exc = RuntimeError("fail")
        # Should not raise
        _create_operation_error_alarm(provision_config, exc)

    def test_alarm_message_contains_host(self, alarm_service, provision_config):
        _create_operation_error_alarm(provision_config, RuntimeError("err"))
        alarms = alarm_service.list_alarms()
        assert "10.0.0.1" in alarms[0].message


# -----------------------------------------------------------------------
# Tests: _check_error_rate_alarm
# -----------------------------------------------------------------------

class TestErrorRateAlarm:
    """Alarma severity='warning' cuando error_count/total_onts > 0.10."""

    def test_warning_when_error_rate_above_10_percent(self, alarm_service, provision_config):
        report = _make_test_report(provision_config, n_success=8, n_error=2)
        _check_error_rate_alarm(provision_config, report)

        alarms = alarm_service.list_alarms()
        assert len(alarms) == 1
        assert alarms[0].severity == "warning"
        assert alarms[0].source == "provision"

    def test_no_warning_when_error_rate_at_10_percent(self, alarm_service, provision_config):
        report = _make_test_report(provision_config, n_success=9, n_error=1)
        _check_error_rate_alarm(provision_config, report)

        alarms = alarm_service.list_alarms()
        assert len(alarms) == 0

    def test_no_warning_when_error_rate_below_10_percent(self, alarm_service, provision_config):
        report = _make_test_report(provision_config, n_success=19, n_error=1)
        _check_error_rate_alarm(provision_config, report)

        alarms = alarm_service.list_alarms()
        assert len(alarms) == 0

    def test_warning_for_migration_report(self, alarm_service, migration_config):
        report = _make_migration_report(migration_config, n_success=7, n_error=3)
        _check_error_rate_alarm(migration_config, report)

        alarms = alarm_service.list_alarms()
        assert len(alarms) == 1
        assert alarms[0].severity == "warning"
        assert alarms[0].source == "migration"

    def test_no_warning_when_no_errors(self, alarm_service, provision_config):
        report = _make_test_report(provision_config, n_success=10, n_error=0)
        _check_error_rate_alarm(provision_config, report)

        alarms = alarm_service.list_alarms()
        assert len(alarms) == 0

    def test_no_alarm_when_service_not_available(self, provision_config):
        init_alarm_service(None)
        report = _make_test_report(provision_config, n_success=5, n_error=5)
        # Should not raise
        _check_error_rate_alarm(provision_config, report)

    def test_warning_message_contains_counts(self, alarm_service, provision_config):
        report = _make_test_report(provision_config, n_success=7, n_error=3)
        _check_error_rate_alarm(provision_config, report)

        alarms = alarm_service.list_alarms()
        assert "3/10" in alarms[0].message
