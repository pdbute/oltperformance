"""Unit tests for auto-saving test results to TestHistoryStore (task 15.1)."""

from __future__ import annotations

import json
from dataclasses import field
from unittest.mock import MagicMock, patch

import pytest

from olt_perf_tester.config import TestConfig
from olt_perf_tester.models import (
    MigrationPhaseResult,
    MigrationReport,
    ProvisionResult,
    TestReport,
)
from olt_perf_tester.web.history_store import TestHistoryRecord, TestHistoryStore
from olt_perf_tester.web.routes import _save_to_history, init_history_store, get_history_store


@pytest.fixture()
def history_store(tmp_path):
    db_path = str(tmp_path / "test.db")
    store = TestHistoryStore(db_path=db_path)
    store.initialize()
    yield store
    store.close()


@pytest.fixture()
def provision_config():
    return TestConfig(
        olt_model="huawei",
        olt_host="10.0.0.1",
        snmp_community="public",
        mode="provision",
        concurrency_level=2,
        pon_ports=[0, 1],
        onts_per_port=4,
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


def _make_provision_result(success: bool = True) -> ProvisionResult:
    return ProvisionResult(
        pon_port=0,
        ont_id=1,
        serial_number="TEST00000001",
        trace_id="trace-1",
        operations=[],
        total_duration_ms=150.0,
        success=success,
    )


def _make_test_report(config, results=None) -> TestReport:
    if results is None:
        results = [_make_provision_result(True), _make_provision_result(False)]
    return TestReport(
        config=config,
        start_time=1000.0,
        end_time=1005.0,
        total_duration_s=5.0,
        wall_clock_time_s=3.5,
        concurrency_level=config.concurrency_level,
        results=results,
    )


def _make_migration_report(config) -> MigrationReport:
    results = [_make_provision_result(True)]
    phase = MigrationPhaseResult(
        phase="provision",
        phase_number=1,
        start_time=1000.0,
        end_time=1002.0,
        wall_clock_time_s=2.0,
        total_duration_s=1.5,
        results=results,
        success_count=1,
        error_count=0,
    )
    return MigrationReport(
        config=config,
        phase1_provision=phase,
        phase2_deprovision=MigrationPhaseResult(
            phase="deprovision", phase_number=2,
            start_time=1002.0, end_time=1003.0,
            wall_clock_time_s=1.0, total_duration_s=0.8,
            results=results, success_count=1, error_count=0,
        ),
        phase3_reprovision=MigrationPhaseResult(
            phase="reprovision", phase_number=3,
            start_time=1003.0, end_time=1004.0,
            wall_clock_time_s=1.0, total_duration_s=0.9,
            results=results, success_count=1, error_count=0,
        ),
        migration_window_time_s=2.0,
        total_time_s=4.0,
        concurrency_level=config.concurrency_level,
    )


class TestSaveToHistoryProvision:
    """Tests for saving provision results to history."""

    def test_saves_provision_result(self, history_store, provision_config):
        init_history_store(history_store)
        report = _make_test_report(provision_config)

        _save_to_history(provision_config, report)

        records = history_store.list_recent(limit=10)
        assert len(records) == 1
        rec = records[0]
        assert rec.mode == "provision"
        assert rec.olt_model == "huawei"
        assert rec.olt_host == "10.0.0.1"
        assert rec.total_onts == 2
        assert rec.success_count == 1
        assert rec.error_count == 1
        assert rec.wall_clock_time_s == 3.5
        assert rec.concurrency_level == 2
        assert rec.migration_window_s is None

    def test_saves_config_json(self, history_store, provision_config):
        init_history_store(history_store)
        report = _make_test_report(provision_config)

        _save_to_history(provision_config, report)

        records = history_store.list_recent(limit=10)
        config_data = json.loads(records[0].config_json)
        assert config_data["olt_model"] == "huawei"
        assert config_data["olt_host"] == "10.0.0.1"
        assert config_data["mode"] == "provision"
        assert config_data["concurrency_level"] == 2

    def test_saves_console_report(self, history_store, provision_config):
        init_history_store(history_store)
        report = _make_test_report(provision_config)

        _save_to_history(provision_config, report)

        records = history_store.list_recent(limit=10)
        assert "OLT Provision Performance Report" in records[0].console_report


class TestSaveToHistoryMigration:
    """Tests for saving migration results to history."""

    def test_saves_migration_result(self, history_store, migration_config):
        init_history_store(history_store)
        report = _make_migration_report(migration_config)

        _save_to_history(migration_config, report)

        records = history_store.list_recent(limit=10)
        assert len(records) == 1
        rec = records[0]
        assert rec.mode == "migration"
        assert rec.olt_model == "zte"
        assert rec.olt_host == "10.0.0.2"
        assert rec.total_onts == 1
        assert rec.migration_window_s == 2.0
        assert rec.wall_clock_time_s == 4.0

    def test_saves_migration_console_report(self, history_store, migration_config):
        init_history_store(history_store)
        report = _make_migration_report(migration_config)

        _save_to_history(migration_config, report)

        records = history_store.list_recent(limit=10)
        assert "Migration" in records[0].console_report


class TestSaveToHistoryEdgeCases:
    """Edge case tests for _save_to_history."""

    def test_no_store_does_not_raise(self, provision_config):
        init_history_store(None)
        report = _make_test_report(provision_config)
        # Should not raise even with no store
        _save_to_history(provision_config, report)

    def test_store_error_does_not_raise(self, provision_config):
        mock_store = MagicMock(spec=TestHistoryStore)
        mock_store.save.side_effect = RuntimeError("DB error")
        init_history_store(mock_store)
        report = _make_test_report(provision_config)
        # Should not raise even when store fails
        _save_to_history(provision_config, report)
