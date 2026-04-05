"""Tests para olt_perf_tester/cli.py."""

from __future__ import annotations

import argparse
import csv
import os
import tempfile
from unittest.mock import MagicMock, patch

import pytest

from olt_perf_tester.cli import (
    _build_config,
    _build_parser,
    _migration_phase_complete_handler,
    _migration_phase_handler,
    _parse_ports,
    _progress_handler,
    main,
)
from olt_perf_tester.models import MigrationReport, ProvisionResult, TestReport


# ---------------------------------------------------------------
# _parse_ports
# ---------------------------------------------------------------

class TestParsePorts:
    def test_single_port(self):
        assert _parse_ports("0") == [0]

    def test_multiple_ports(self):
        assert _parse_ports("0,1,2") == [0, 1, 2]

    def test_ports_with_spaces(self):
        assert _parse_ports(" 0 , 1 , 2 ") == [0, 1, 2]

    def test_empty_string_raises(self):
        with pytest.raises(argparse.ArgumentTypeError):
            _parse_ports("")

    def test_non_numeric_raises(self):
        with pytest.raises(argparse.ArgumentTypeError, match="Puerto inválido"):
            _parse_ports("0,abc,2")


# ---------------------------------------------------------------
# _build_parser
# ---------------------------------------------------------------

class TestBuildParser:
    def test_required_args(self):
        parser = _build_parser()
        args = parser.parse_args(["--model", "huawei", "--host", "10.0.0.1", "--community", "public"])
        assert args.model == "huawei"
        assert args.host == "10.0.0.1"
        assert args.community == "public"

    def test_defaults(self):
        parser = _build_parser()
        args = parser.parse_args(["--model", "zte", "--host", "10.0.0.1", "--community", "pub"])
        assert args.shelf == 0
        assert args.slot == 0
        assert args.ports == "0"
        assert args.onts_per_port == 64
        assert args.serial_prefix == "TEST"
        assert args.concurrency == 1
        assert args.cpu_monitor is False
        assert args.log_level == "INFO"
        assert args.csv_output is None
        assert args.mode == "provision"

    def test_mode_provision(self):
        parser = _build_parser()
        args = parser.parse_args(["--model", "huawei", "--host", "10.0.0.1", "--community", "pub", "--mode", "provision"])
        assert args.mode == "provision"

    def test_mode_migration(self):
        parser = _build_parser()
        args = parser.parse_args(["--model", "huawei", "--host", "10.0.0.1", "--community", "pub", "--mode", "migration"])
        assert args.mode == "migration"

    def test_invalid_mode_rejected(self):
        parser = _build_parser()
        with pytest.raises(SystemExit):
            parser.parse_args(["--model", "huawei", "--host", "10.0.0.1", "--community", "pub", "--mode", "invalid"])

    def test_optional_args(self):
        parser = _build_parser()
        args = parser.parse_args([
            "--model", "huawei",
            "--host", "10.0.0.1",
            "--community", "public",
            "--shelf", "1",
            "--slot", "2",
            "--ports", "0,1,2",
            "--onts-per-port", "32",
            "--serial-prefix", "ABCD",
            "--concurrency", "4",
            "--cpu-monitor",
            "--cpu-interval", "2.5",
            "--log-level", "DEBUG",
            "--log-file", "/tmp/test.log",
            "--csv-output", "/tmp/out.csv",
        ])
        assert args.shelf == 1
        assert args.slot == 2
        assert args.ports == "0,1,2"
        assert args.onts_per_port == 32
        assert args.serial_prefix == "ABCD"
        assert args.concurrency == 4
        assert args.cpu_monitor is True
        assert args.cpu_interval == 2.5
        assert args.log_level == "DEBUG"
        assert args.log_file == "/tmp/test.log"
        assert args.csv_output == "/tmp/out.csv"

    def test_invalid_model_rejected(self):
        parser = _build_parser()
        with pytest.raises(SystemExit):
            parser.parse_args(["--model", "nokia", "--host", "10.0.0.1", "--community", "pub"])

    def test_missing_required_args(self):
        parser = _build_parser()
        with pytest.raises(SystemExit):
            parser.parse_args([])


# ---------------------------------------------------------------
# _build_config
# ---------------------------------------------------------------

class TestBuildConfig:
    def test_valid_config(self):
        parser = _build_parser()
        args = parser.parse_args([
            "--model", "huawei",
            "--host", "192.168.1.1",
            "--community", "public",
            "--ports", "0,1",
            "--concurrency", "2",
        ])
        config = _build_config(args)
        assert config.olt_model == "huawei"
        assert config.olt_host == "192.168.1.1"
        assert config.snmp_community == "public"
        assert config.pon_ports == [0, 1]
        assert config.concurrency_level == 2

    def test_invalid_ip_raises(self):
        parser = _build_parser()
        args = parser.parse_args([
            "--model", "huawei",
            "--host", "999.999.999.999",
            "--community", "public",
        ])
        with pytest.raises(ValueError, match="inválida"):
            _build_config(args)

    def test_logging_config_from_args(self):
        parser = _build_parser()
        args = parser.parse_args([
            "--model", "zte",
            "--host", "10.0.0.1",
            "--community", "pub",
            "--log-level", "DEBUG",
            "--log-file", "/tmp/custom.log",
        ])
        config = _build_config(args)
        assert config.logging.log_level == "DEBUG"
        assert config.logging.log_file_path == "/tmp/custom.log"

    def test_mode_passed_to_config(self):
        parser = _build_parser()
        args = parser.parse_args([
            "--model", "huawei",
            "--host", "10.0.0.1",
            "--community", "pub",
            "--mode", "migration",
        ])
        config = _build_config(args)
        assert config.mode == "migration"

    def test_default_mode_in_config(self):
        parser = _build_parser()
        args = parser.parse_args([
            "--model", "huawei",
            "--host", "10.0.0.1",
            "--community", "pub",
        ])
        config = _build_config(args)
        assert config.mode == "provision"


# ---------------------------------------------------------------
# _progress_handler
# ---------------------------------------------------------------

class TestProgressHandler:
    def test_prints_progress(self, capsys):
        _progress_handler({"completed_onts": 5, "total_onts": 10, "percent_complete": 50.0})
        captured = capsys.readouterr()
        assert "5/10" in captured.out
        assert "50.0%" in captured.out

    def test_none_data_no_crash(self):
        # Should not raise
        _progress_handler(None)


# ---------------------------------------------------------------
# _migration_phase_handler / _migration_phase_complete_handler
# ---------------------------------------------------------------

class TestMigrationPhaseHandlers:
    def test_phase_start_prints_phase(self, capsys):
        _migration_phase_handler({"phase": "provision", "phase_number": 1})
        captured = capsys.readouterr()
        assert "Fase 1" in captured.out
        assert "Provision" in captured.out

    def test_phase_start_none_no_crash(self):
        _migration_phase_handler(None)

    def test_phase_complete_prints_summary(self, capsys):
        _migration_phase_complete_handler({
            "phase": "deprovision",
            "phase_number": 2,
            "wall_clock_time_s": 3.14,
            "success_count": 10,
            "error_count": 2,
        })
        captured = capsys.readouterr()
        assert "Fase 2" in captured.out
        assert "deprovision" in captured.out
        assert "3.14" in captured.out
        assert "10 ok" in captured.out
        assert "2 errores" in captured.out

    def test_phase_complete_none_no_crash(self):
        _migration_phase_complete_handler(None)


# ---------------------------------------------------------------
# main() integration
# ---------------------------------------------------------------

class TestMain:
    @patch("olt_perf_tester.cli.ProvisioningService")
    def test_success_returns_0(self, mock_svc_cls):
        """main() returns 0 on successful run."""
        mock_report = MagicMock(spec=TestReport)
        mock_report.results = []
        mock_report.total_duration_s = 1.0
        mock_report.wall_clock_time_s = 1.0
        mock_report.concurrency_level = 1
        mock_report.success_count = 0
        mock_report.error_count = 0
        mock_report.avg_ont_time_ms = 0.0
        mock_report.min_ont_time_ms = 0.0
        mock_report.max_ont_time_ms = 0.0
        mock_report.port_summaries = {}

        mock_svc_cls.return_value.run_test.return_value = mock_report

        rc = main(["--model", "huawei", "--host", "10.0.0.1", "--community", "pub"])
        assert rc == 0

    def test_invalid_ip_returns_1(self):
        rc = main(["--model", "huawei", "--host", "bad-ip", "--community", "pub"])
        assert rc == 1

    @patch("olt_perf_tester.cli.ProvisioningService")
    def test_snmp_error_returns_1(self, mock_svc_cls):
        from olt_perf_tester.engines.snmp_client import SNMPError

        mock_svc_cls.return_value.run_test.side_effect = SNMPError("connection failed")

        rc = main(["--model", "huawei", "--host", "10.0.0.1", "--community", "pub"])
        assert rc == 1

    @patch("olt_perf_tester.cli.ProvisioningService")
    def test_csv_export(self, mock_svc_cls):
        """main() exports CSV when --csv-output is given."""
        mock_report = MagicMock(spec=TestReport)
        mock_report.results = []
        mock_report.total_duration_s = 0.5
        mock_report.wall_clock_time_s = 0.5
        mock_report.concurrency_level = 1
        mock_report.success_count = 0
        mock_report.error_count = 0
        mock_report.avg_ont_time_ms = 0.0
        mock_report.min_ont_time_ms = 0.0
        mock_report.max_ont_time_ms = 0.0
        mock_report.port_summaries = {}

        mock_svc_cls.return_value.run_test.return_value = mock_report

        with tempfile.NamedTemporaryFile(suffix=".csv", delete=False) as f:
            csv_path = f.name

        try:
            rc = main([
                "--model", "huawei",
                "--host", "10.0.0.1",
                "--community", "pub",
                "--csv-output", csv_path,
            ])
            assert rc == 0
            # CSV file should exist and have a header
            with open(csv_path) as fh:
                reader = csv.reader(fh)
                header = next(reader)
                assert "pon_port" in header
        finally:
            os.unlink(csv_path)

    @patch("olt_perf_tester.cli.MigrationService")
    def test_migration_mode_returns_0(self, mock_mig_cls):
        """main() returns 0 on successful migration run."""
        mock_report = MagicMock(spec=MigrationReport)
        mock_report.migration_window_time_s = 2.0
        mock_report.total_time_s = 5.0
        mock_report.concurrency_level = 1
        mock_report.total_onts = 0

        # Phase mocks
        for attr in ("phase1_provision", "phase2_deprovision", "phase3_reprovision"):
            phase = MagicMock()
            phase.phase_number = 1
            phase.phase = "provision"
            phase.wall_clock_time_s = 1.0
            phase.total_duration_s = 1.0
            phase.success_count = 0
            phase.error_count = 0
            phase.results = []
            phase.avg_ont_time_ms = 0.0
            phase.min_ont_time_ms = 0.0
            phase.max_ont_time_ms = 0.0
            setattr(mock_report, attr, phase)

        mock_mig_cls.return_value.run_migration.return_value = mock_report

        rc = main([
            "--model", "huawei",
            "--host", "10.0.0.1",
            "--community", "pub",
            "--mode", "migration",
        ])
        assert rc == 0
        mock_mig_cls.return_value.run_migration.assert_called_once()

    @patch("olt_perf_tester.cli.MigrationService")
    def test_migration_snmp_error_returns_1(self, mock_mig_cls):
        """main() returns 1 on SNMP error in migration mode."""
        from olt_perf_tester.engines.snmp_client import SNMPError

        mock_mig_cls.return_value.run_migration.side_effect = SNMPError("connection failed")

        rc = main([
            "--model", "huawei",
            "--host", "10.0.0.1",
            "--community", "pub",
            "--mode", "migration",
        ])
        assert rc == 1

    @patch("olt_perf_tester.cli.MigrationService")
    def test_migration_csv_export(self, mock_mig_cls):
        """main() exports migration CSV when --csv-output is given in migration mode."""
        mock_report = MagicMock(spec=MigrationReport)
        mock_report.migration_window_time_s = 2.0
        mock_report.total_time_s = 5.0
        mock_report.concurrency_level = 1
        mock_report.total_onts = 0

        for attr in ("phase1_provision", "phase2_deprovision", "phase3_reprovision"):
            phase = MagicMock()
            phase.phase_number = 1
            phase.phase = "provision"
            phase.wall_clock_time_s = 1.0
            phase.total_duration_s = 1.0
            phase.success_count = 0
            phase.error_count = 0
            phase.results = []
            phase.avg_ont_time_ms = 0.0
            phase.min_ont_time_ms = 0.0
            phase.max_ont_time_ms = 0.0
            setattr(mock_report, attr, phase)

        mock_mig_cls.return_value.run_migration.return_value = mock_report

        with tempfile.NamedTemporaryFile(suffix=".csv", delete=False) as f:
            csv_path = f.name

        try:
            rc = main([
                "--model", "huawei",
                "--host", "10.0.0.1",
                "--community", "pub",
                "--mode", "migration",
                "--csv-output", csv_path,
            ])
            assert rc == 0
            # CSV file should exist and have a header
            with open(csv_path) as fh:
                reader = csv.reader(fh)
                header = next(reader)
                assert "pon_port" in header
                assert "migration_window_ms" in header
        finally:
            os.unlink(csv_path)

    @patch("olt_perf_tester.cli.ProvisioningService")
    def test_provision_mode_explicit(self, mock_svc_cls):
        """main() with --mode provision uses ProvisioningService."""
        mock_report = MagicMock(spec=TestReport)
        mock_report.results = []
        mock_report.total_duration_s = 1.0
        mock_report.wall_clock_time_s = 1.0
        mock_report.concurrency_level = 1
        mock_report.success_count = 0
        mock_report.error_count = 0
        mock_report.avg_ont_time_ms = 0.0
        mock_report.min_ont_time_ms = 0.0
        mock_report.max_ont_time_ms = 0.0
        mock_report.port_summaries = {}

        mock_svc_cls.return_value.run_test.return_value = mock_report

        rc = main([
            "--model", "huawei",
            "--host", "10.0.0.1",
            "--community", "pub",
            "--mode", "provision",
        ])
        assert rc == 0
        mock_svc_cls.return_value.run_test.assert_called_once()
