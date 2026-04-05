"""Unit tests for MigrationService."""

from __future__ import annotations

import time
from unittest.mock import MagicMock, patch

import pytest

from olt_perf_tester.config import LoggingConfig, TestConfig
from olt_perf_tester.engines.snmp_client import SNMPResponse
from olt_perf_tester.events import EventEmitter
from olt_perf_tester.models import (
    DeprovisionResult,
    MigrationReport,
    OperationResult,
    OntParams,
    ProvisionResult,
)
from olt_perf_tester.service import MigrationService


def _make_config(**overrides) -> TestConfig:
    defaults = dict(
        olt_model="huawei",
        olt_host="192.168.1.1",
        snmp_community="public",
        snmp_port=161,
        pon_ports=[0],
        onts_per_port=2,
        concurrency_level=1,
        mode="migration",
        logging=LoggingConfig(log_file_path="/dev/null"),
    )
    defaults.update(overrides)
    return TestConfig(**defaults)


def _fake_provision(params: OntParams) -> ProvisionResult:
    now = time.perf_counter()
    op = OperationResult(
        operation="ont_creation",
        success=True,
        start_time=now,
        end_time=now + 0.001,
        duration_ms=1.0,
    )
    return ProvisionResult(
        pon_port=params.pon_port,
        ont_id=params.ont_id,
        serial_number=params.serial_number,
        trace_id=params.trace_id,
        operations=[op],
        total_duration_ms=1.0,
        success=True,
    )


def _fake_deprovision(params: OntParams) -> DeprovisionResult:
    now = time.perf_counter()
    op = OperationResult(
        operation="delete_hsi",
        success=True,
        start_time=now,
        end_time=now + 0.001,
        duration_ms=1.0,
    )
    return DeprovisionResult(
        pon_port=params.pon_port,
        ont_id=params.ont_id,
        serial_number=params.serial_number,
        trace_id=params.trace_id,
        operations=[op],
        total_duration_ms=1.0,
        success=True,
    )


class TestMigrationServiceBasic:
    """Tests for MigrationService.run_migration() basic flow."""

    @patch("olt_perf_tester.service.SNMPClient")
    @patch("olt_perf_tester.service.setup_logging")
    def test_run_migration_returns_report(self, _mock_log, mock_snmp_cls):
        """run_migration returns a MigrationReport with 3 phases."""
        mock_client = MagicMock()
        mock_client.get.return_value = SNMPResponse(
            success=True, var_binds=[("1.3.6.1.2.1.1.1.0", "OLT")]
        )
        mock_snmp_cls.return_value = mock_client

        config = _make_config()
        emitter = EventEmitter()
        svc = MigrationService(config, emitter)

        with patch(
            "olt_perf_tester.service.ProvisioningService._create_engine"
        ) as mock_eng_factory:
            mock_engine = MagicMock()
            mock_engine.provision_ont.side_effect = _fake_provision
            mock_engine.deprovision_ont.side_effect = _fake_deprovision
            mock_eng_factory.return_value = mock_engine

            report = svc.run_migration()

        assert isinstance(report, MigrationReport)
        assert report.phase1_provision.phase == "provision"
        assert report.phase1_provision.phase_number == 1
        assert report.phase2_deprovision.phase == "deprovision"
        assert report.phase2_deprovision.phase_number == 2
        assert report.phase3_reprovision.phase == "reprovision"
        assert report.phase3_reprovision.phase_number == 3

    @patch("olt_perf_tester.service.SNMPClient")
    @patch("olt_perf_tester.service.setup_logging")
    def test_same_serials_across_phases(self, _mock_log, mock_snmp_cls):
        """All 3 phases use the same serial numbers."""
        mock_client = MagicMock()
        mock_client.get.return_value = SNMPResponse(
            success=True, var_binds=[("1.3.6.1.2.1.1.1.0", "OLT")]
        )
        mock_snmp_cls.return_value = mock_client

        config = _make_config(pon_ports=[0], onts_per_port=3)
        emitter = EventEmitter()
        svc = MigrationService(config, emitter)

        with patch(
            "olt_perf_tester.service.ProvisioningService._create_engine"
        ) as mock_eng_factory:
            mock_engine = MagicMock()
            mock_engine.provision_ont.side_effect = _fake_provision
            mock_engine.deprovision_ont.side_effect = _fake_deprovision
            mock_eng_factory.return_value = mock_engine

            report = svc.run_migration()

        p1_serials = {r.serial_number for r in report.phase1_provision.results}
        p2_serials = {r.serial_number for r in report.phase2_deprovision.results}
        p3_serials = {r.serial_number for r in report.phase3_reprovision.results}

        assert p1_serials == p2_serials == p3_serials
        assert len(p1_serials) == 3


class TestMigrationServiceTiming:
    """Tests for timing and migration window calculation."""

    @patch("olt_perf_tester.service.SNMPClient")
    @patch("olt_perf_tester.service.setup_logging")
    def test_migration_window_calculation(self, _mock_log, mock_snmp_cls):
        """migration_window_time_s = phase2.wall_clock + phase3.wall_clock."""
        mock_client = MagicMock()
        mock_client.get.return_value = SNMPResponse(
            success=True, var_binds=[("1.3.6.1.2.1.1.1.0", "OLT")]
        )
        mock_snmp_cls.return_value = mock_client

        config = _make_config()
        emitter = EventEmitter()
        svc = MigrationService(config, emitter)

        with patch(
            "olt_perf_tester.service.ProvisioningService._create_engine"
        ) as mock_eng_factory:
            mock_engine = MagicMock()
            mock_engine.provision_ont.side_effect = _fake_provision
            mock_engine.deprovision_ont.side_effect = _fake_deprovision
            mock_eng_factory.return_value = mock_engine

            report = svc.run_migration()

        expected_window = (
            report.phase2_deprovision.wall_clock_time_s
            + report.phase3_reprovision.wall_clock_time_s
        )
        assert abs(report.migration_window_time_s - expected_window) < 0.001

    @patch("olt_perf_tester.service.SNMPClient")
    @patch("olt_perf_tester.service.setup_logging")
    def test_phases_are_sequential(self, _mock_log, mock_snmp_cls):
        """Phase end_time <= next phase start_time."""
        mock_client = MagicMock()
        mock_client.get.return_value = SNMPResponse(
            success=True, var_binds=[("1.3.6.1.2.1.1.1.0", "OLT")]
        )
        mock_snmp_cls.return_value = mock_client

        config = _make_config()
        emitter = EventEmitter()
        svc = MigrationService(config, emitter)

        with patch(
            "olt_perf_tester.service.ProvisioningService._create_engine"
        ) as mock_eng_factory:
            mock_engine = MagicMock()
            mock_engine.provision_ont.side_effect = _fake_provision
            mock_engine.deprovision_ont.side_effect = _fake_deprovision
            mock_eng_factory.return_value = mock_engine

            report = svc.run_migration()

        assert report.phase1_provision.end_time <= report.phase2_deprovision.start_time
        assert report.phase2_deprovision.end_time <= report.phase3_reprovision.start_time

    @patch("olt_perf_tester.service.SNMPClient")
    @patch("olt_perf_tester.service.setup_logging")
    def test_total_time_positive(self, _mock_log, mock_snmp_cls):
        """total_time_s > 0 and each phase wall_clock > 0."""
        mock_client = MagicMock()
        mock_client.get.return_value = SNMPResponse(
            success=True, var_binds=[("1.3.6.1.2.1.1.1.0", "OLT")]
        )
        mock_snmp_cls.return_value = mock_client

        config = _make_config()
        emitter = EventEmitter()
        svc = MigrationService(config, emitter)

        with patch(
            "olt_perf_tester.service.ProvisioningService._create_engine"
        ) as mock_eng_factory:
            mock_engine = MagicMock()
            mock_engine.provision_ont.side_effect = _fake_provision
            mock_engine.deprovision_ont.side_effect = _fake_deprovision
            mock_eng_factory.return_value = mock_engine

            report = svc.run_migration()

        assert report.total_time_s > 0
        assert report.phase1_provision.wall_clock_time_s > 0
        assert report.phase2_deprovision.wall_clock_time_s > 0
        assert report.phase3_reprovision.wall_clock_time_s > 0


class TestMigrationServiceEvents:
    """Tests for migration event emission."""

    @patch("olt_perf_tester.service.SNMPClient")
    @patch("olt_perf_tester.service.setup_logging")
    def test_emits_migration_events(self, _mock_log, mock_snmp_cls):
        """Migration emits start, phase_start/complete, and complete events."""
        mock_client = MagicMock()
        mock_client.get.return_value = SNMPResponse(
            success=True, var_binds=[("1.3.6.1.2.1.1.1.0", "OLT")]
        )
        mock_snmp_cls.return_value = mock_client

        config = _make_config()
        emitter = EventEmitter()
        events: list[tuple[str, dict]] = []

        for evt in (
            "migration_start",
            "migration_phase_start",
            "migration_phase_complete",
            "migration_complete",
        ):
            emitter.on(evt, lambda data, e=evt: events.append((e, data)))

        svc = MigrationService(config, emitter)

        with patch(
            "olt_perf_tester.service.ProvisioningService._create_engine"
        ) as mock_eng_factory:
            mock_engine = MagicMock()
            mock_engine.provision_ont.side_effect = _fake_provision
            mock_engine.deprovision_ont.side_effect = _fake_deprovision
            mock_eng_factory.return_value = mock_engine

            svc.run_migration()

        event_types = [e[0] for e in events]
        assert event_types[0] == "migration_start"
        assert event_types[-1] == "migration_complete"

        phase_starts = [e for e in events if e[0] == "migration_phase_start"]
        phase_completes = [e for e in events if e[0] == "migration_phase_complete"]
        assert len(phase_starts) == 3
        assert len(phase_completes) == 3

        # Verify phase numbers in order
        assert phase_starts[0][1]["phase_number"] == 1
        assert phase_starts[1][1]["phase_number"] == 2
        assert phase_starts[2][1]["phase_number"] == 3


class TestMigrationServiceConcurrency:
    """Tests for concurrency level consistency."""

    @patch("olt_perf_tester.service.SNMPClient")
    @patch("olt_perf_tester.service.setup_logging")
    def test_concurrency_level_in_report(self, _mock_log, mock_snmp_cls):
        """Report concurrency_level matches config."""
        mock_client = MagicMock()
        mock_client.get.return_value = SNMPResponse(
            success=True, var_binds=[("1.3.6.1.2.1.1.1.0", "OLT")]
        )
        mock_snmp_cls.return_value = mock_client

        config = _make_config(concurrency_level=4)
        emitter = EventEmitter()
        svc = MigrationService(config, emitter)

        with patch(
            "olt_perf_tester.service.ProvisioningService._create_engine"
        ) as mock_eng_factory:
            mock_engine = MagicMock()
            mock_engine.provision_ont.side_effect = _fake_provision
            mock_engine.deprovision_ont.side_effect = _fake_deprovision
            mock_eng_factory.return_value = mock_engine

            with patch("olt_perf_tester.service.ConcurrencyExecutor") as mock_exec_cls:
                mock_executor = MagicMock()
                mock_executor.execute.return_value = [
                    ProvisionResult(
                        pon_port=0,
                        ont_id=i,
                        serial_number=f"TEST0000000{i}",
                        trace_id=f"trace-{i}",
                        success=True,
                        total_duration_ms=1.0,
                    )
                    for i in range(2)
                ]
                mock_executor.execute_deprovision.return_value = [
                    DeprovisionResult(
                        pon_port=0,
                        ont_id=i,
                        serial_number=f"TEST0000000{i}",
                        trace_id=f"trace-{i}",
                        success=True,
                        total_duration_ms=1.0,
                    )
                    for i in range(2)
                ]
                mock_exec_cls.return_value = mock_executor

                report = svc.run_migration()

        assert report.concurrency_level == 4
