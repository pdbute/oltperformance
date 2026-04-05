"""Unit tests for olt_perf_tester.service.ProvisioningService."""

from __future__ import annotations

import time
from unittest.mock import MagicMock, patch

import pytest

from olt_perf_tester.config import LoggingConfig, TestConfig
from olt_perf_tester.engines.snmp_client import SNMPError, SNMPResponse
from olt_perf_tester.events import EventEmitter
from olt_perf_tester.models import OperationResult, OntParams, ProvisionResult
from olt_perf_tester.service import ProvisioningService


def _make_config(**overrides) -> TestConfig:
    defaults = dict(
        olt_model="huawei",
        olt_host="192.168.1.1",
        snmp_community="public",
        snmp_port=161,
        pon_ports=[0],
        onts_per_port=2,
        concurrency_level=1,
        logging=LoggingConfig(log_file_path="/dev/null"),
    )
    defaults.update(overrides)
    return TestConfig(**defaults)


def _fake_provision(params: OntParams) -> ProvisionResult:
    """Simulate a successful provision_ont call."""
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


class TestProvisioningServiceConnectivity:
    """Tests for SNMP connectivity check at start (Req 7.3)."""

    @patch("olt_perf_tester.service.SNMPClient")
    @patch("olt_perf_tester.service.setup_logging")
    def test_connectivity_failure_raises(self, _mock_log, mock_snmp_cls):
        """If SNMP GET fails at start, run_test raises SNMPError."""
        mock_client = MagicMock()
        mock_client.get.side_effect = SNMPError("unreachable")
        mock_snmp_cls.return_value = mock_client

        config = _make_config()
        emitter = EventEmitter()
        svc = ProvisioningService(config, emitter)

        with pytest.raises(SNMPError, match="No se puede establecer conexión"):
            svc.run_test()

    @patch("olt_perf_tester.service.SNMPClient")
    @patch("olt_perf_tester.service.setup_logging")
    def test_connectivity_success_continues(self, _mock_log, mock_snmp_cls):
        """If SNMP GET succeeds, provisioning proceeds."""
        mock_client = MagicMock()
        mock_client.get.return_value = SNMPResponse(
            success=True, var_binds=[("1.3.6.1.2.1.1.1.0", "OLT")]
        )
        mock_snmp_cls.return_value = mock_client

        config = _make_config()
        emitter = EventEmitter()
        svc = ProvisioningService(config, emitter)

        # Patch engine to avoid real SNMP calls during provisioning
        with patch.object(svc, "_create_engine") as mock_eng_factory:
            mock_engine = MagicMock()
            mock_engine.provision_ont.side_effect = _fake_provision
            mock_eng_factory.return_value = mock_engine

            report = svc.run_test()

        assert report is not None
        assert len(report.results) == 2


class TestProvisioningServiceSequential:
    """Tests for sequential execution (concurrency_level=1)."""

    @patch("olt_perf_tester.service.SNMPClient")
    @patch("olt_perf_tester.service.setup_logging")
    def test_sequential_emits_port_events(self, _mock_log, mock_snmp_cls):
        """Sequential run emits port_start and port_complete events."""
        mock_client = MagicMock()
        mock_client.get.return_value = SNMPResponse(success=True, var_binds=[])
        mock_snmp_cls.return_value = mock_client

        config = _make_config(pon_ports=[0, 1], onts_per_port=1)
        emitter = EventEmitter()
        events: list[tuple[str, dict]] = []
        for evt in ("port_start", "port_complete", "ont_start", "ont_complete", "test_progress"):
            emitter.on(evt, lambda data, e=evt: events.append((e, data)))

        svc = ProvisioningService(config, emitter)

        with patch.object(svc, "_create_engine") as mock_eng_factory:
            mock_engine = MagicMock()
            mock_engine.provision_ont.side_effect = _fake_provision
            mock_eng_factory.return_value = mock_engine
            with patch.object(svc, "_check_connectivity"):
                report = svc.run_test()

        # Should have port_start/port_complete for each port
        port_starts = [e for e in events if e[0] == "port_start"]
        port_completes = [e for e in events if e[0] == "port_complete"]
        assert len(port_starts) == 2
        assert len(port_completes) == 2
        assert report.concurrency_level == 1

    @patch("olt_perf_tester.service.SNMPClient")
    @patch("olt_perf_tester.service.setup_logging")
    def test_sequential_ont_events_order(self, _mock_log, mock_snmp_cls):
        """ont_start comes before ont_complete for each ONT."""
        mock_client = MagicMock()
        mock_client.get.return_value = SNMPResponse(success=True, var_binds=[])
        mock_snmp_cls.return_value = mock_client

        config = _make_config(pon_ports=[0], onts_per_port=3)
        emitter = EventEmitter()
        events: list[str] = []
        emitter.on("ont_start", lambda _: events.append("ont_start"))
        emitter.on("ont_complete", lambda _: events.append("ont_complete"))

        svc = ProvisioningService(config, emitter)

        with patch.object(svc, "_create_engine") as mock_eng_factory:
            mock_engine = MagicMock()
            mock_engine.provision_ont.side_effect = _fake_provision
            mock_eng_factory.return_value = mock_engine
            with patch.object(svc, "_check_connectivity"):
                svc.run_test()

        # Pattern: start, complete, start, complete, start, complete
        for i in range(0, len(events), 2):
            assert events[i] == "ont_start"
            assert events[i + 1] == "ont_complete"


class TestProvisioningServiceConcurrent:
    """Tests for concurrent execution (concurrency_level > 1)."""

    @patch("olt_perf_tester.service.SNMPClient")
    @patch("olt_perf_tester.service.setup_logging")
    def test_concurrent_uses_executor(self, _mock_log, mock_snmp_cls):
        """When concurrency > 1, ConcurrencyExecutor is used."""
        mock_client = MagicMock()
        mock_client.get.return_value = SNMPResponse(success=True, var_binds=[])
        mock_snmp_cls.return_value = mock_client

        config = _make_config(concurrency_level=4, onts_per_port=2)
        emitter = EventEmitter()
        svc = ProvisioningService(config, emitter)

        with patch("olt_perf_tester.service.ConcurrencyExecutor") as mock_exec_cls:
            mock_executor = MagicMock()
            mock_executor.execute.return_value = [
                ProvisionResult(
                    pon_port=0, ont_id=i, serial_number=f"TEST0000000{i}",
                    trace_id=f"trace-{i}", success=True, total_duration_ms=1.0,
                )
                for i in range(2)
            ]
            mock_exec_cls.return_value = mock_executor

            with patch.object(svc, "_check_connectivity"):
                report = svc.run_test()

        mock_exec_cls.assert_called_once()
        assert report.concurrency_level == 4
        assert len(report.results) == 2


class TestProvisioningServiceReport:
    """Tests for TestReport generation."""

    @patch("olt_perf_tester.service.SNMPClient")
    @patch("olt_perf_tester.service.setup_logging")
    def test_report_has_port_summaries(self, _mock_log, mock_snmp_cls):
        mock_client = MagicMock()
        mock_client.get.return_value = SNMPResponse(success=True, var_binds=[])
        mock_snmp_cls.return_value = mock_client

        config = _make_config(pon_ports=[0, 1], onts_per_port=2)
        emitter = EventEmitter()
        svc = ProvisioningService(config, emitter)

        with patch.object(svc, "_create_engine") as mock_eng_factory:
            mock_engine = MagicMock()
            mock_engine.provision_ont.side_effect = _fake_provision
            mock_eng_factory.return_value = mock_engine
            with patch.object(svc, "_check_connectivity"):
                report = svc.run_test()

        assert 0 in report.port_summaries
        assert 1 in report.port_summaries
        assert report.port_summaries[0].total_onts == 2
        assert report.port_summaries[1].total_onts == 2
        assert report.wall_clock_time_s > 0


class TestProvisioningServiceProgress:
    """Tests for get_progress()."""

    def test_initial_progress(self):
        config = _make_config(pon_ports=[0, 1], onts_per_port=4)
        emitter = EventEmitter()
        svc = ProvisioningService(config, emitter)

        progress = svc.get_progress()
        assert progress.total_ports == 2
        assert progress.total_onts == 8
        assert progress.completed_onts == 0
        assert progress.percent_complete == 0.0


class TestProvisioningServiceEngineSelection:
    """Tests for engine selection based on olt_model."""

    def test_huawei_engine_selected(self):
        from olt_perf_tester.engines.huawei import HuaweiEngine

        mock_client = MagicMock()
        engine = ProvisioningService._create_engine("huawei", mock_client)
        assert isinstance(engine, HuaweiEngine)

    def test_zte_engine_selected(self):
        from olt_perf_tester.engines.zte import ZteEngine

        mock_client = MagicMock()
        engine = ProvisioningService._create_engine("zte", mock_client)
        assert isinstance(engine, ZteEngine)
