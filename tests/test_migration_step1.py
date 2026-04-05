"""Tests for migration_step1 mode — _insert_provisioned_to_store logic."""

from __future__ import annotations

import os
import tempfile
from unittest.mock import patch

import pytest

from olt_perf_tester.config import TestConfig
from olt_perf_tester.models import OntParams, ProvisionResult, TestReport
from olt_perf_tester.store import OntStore
from olt_perf_tester.web.routes import _insert_provisioned_to_store


def _make_config(**overrides) -> TestConfig:
    defaults = dict(
        olt_model="huawei",
        olt_host="10.0.0.1",
        snmp_community="public",
        mode="migration_step1",
        pon_ports=[0],
        onts_per_port=2,
        line_profile="LP1",
        service_profile="SP1",
        mgmt_vlan=100,
        hsi_vlan=200,
    )
    defaults.update(overrides)
    return TestConfig(**defaults)


def _make_ont_params(pon_port: int, ont_id: int, serial: str) -> OntParams:
    return OntParams(
        pon_port=pon_port,
        ont_id=ont_id,
        serial_number=serial,
        serial_hex=b"0000",
        shelf=0,
        slot=0,
        line_profile="LP1",
        service_profile="SP1",
        description=f"PERF-{serial}",
        mgmt_vlan=100,
        mgmt_user_vlan=101,
        hsi_vlan=200,
        hsi_user_vlan=201,
        traffic_profile_index=1,
        iptv_us_traffic_index=0,
        iptv_ds_traffic_index=0,
        trace_id="t1",
    )


def _make_provision_result(pon_port: int, ont_id: int, serial: str, success: bool) -> ProvisionResult:
    return ProvisionResult(
        pon_port=pon_port,
        ont_id=ont_id,
        serial_number=serial,
        trace_id="t1",
        total_duration_ms=50.0,
        success=success,
    )


def _make_report(results: list[ProvisionResult]) -> TestReport:
    cfg = _make_config()
    return TestReport(
        config=cfg,
        start_time=0.0,
        end_time=1.0,
        total_duration_s=1.0,
        wall_clock_time_s=1.0,
        concurrency_level=1,
        results=results,
    )


class TestInsertProvisionedToStore:
    """Tests for _insert_provisioned_to_store helper."""

    def test_inserts_successful_results(self, tmp_path):
        """Only successful provision results are inserted into the store."""
        db_path = str(tmp_path / "test.db")
        params = [
            _make_ont_params(0, 0, "SN000001"),
            _make_ont_params(0, 1, "SN000002"),
        ]
        results = [
            _make_provision_result(0, 0, "SN000001", success=True),
            _make_provision_result(0, 1, "SN000002", success=False),
        ]
        report = _make_report(results)
        config = _make_config()

        with patch("olt_perf_tester.web.routes.OntStore") as MockStore:
            instance = MockStore.return_value
            _insert_provisioned_to_store(report, params, config)

            instance.initialize.assert_called_once()
            instance.insert_provisioned.assert_called_once()
            records = instance.insert_provisioned.call_args[0][0]
            assert len(records) == 1
            assert records[0].serial_number == "SN000001"
            assert records[0].status == "provisioned"
            assert records[0].olt_host == "10.0.0.1"
            assert records[0].olt_model == "huawei"
            instance.close.assert_called_once()

    def test_skips_when_no_params(self):
        """Does nothing when ont_params is None."""
        report = _make_report([])
        config = _make_config()

        with patch("olt_perf_tester.web.routes.OntStore") as MockStore:
            _insert_provisioned_to_store(report, None, config)
            MockStore.assert_not_called()

    def test_store_failure_does_not_raise(self, tmp_path):
        """Store errors are caught — test still completes."""
        params = [_make_ont_params(0, 0, "SN000001")]
        results = [_make_provision_result(0, 0, "SN000001", success=True)]
        report = _make_report(results)
        config = _make_config()

        with patch("olt_perf_tester.web.routes.OntStore") as MockStore:
            MockStore.return_value.initialize.side_effect = RuntimeError("disk full")
            # Should NOT raise
            _insert_provisioned_to_store(report, params, config)

    def test_record_fields_match_params(self, tmp_path):
        """OntRecord fields are populated from OntParams and config."""
        params = [_make_ont_params(3, 7, "ABCD12345678")]
        params[0].line_profile = "MY-LP"
        params[0].service_profile = "MY-SP"
        params[0].mgmt_vlan = 500
        params[0].mgmt_user_vlan = 501
        params[0].hsi_vlan = 600
        params[0].hsi_user_vlan = 601
        results = [_make_provision_result(3, 7, "ABCD12345678", success=True)]
        report = _make_report(results)
        config = _make_config(olt_host="192.168.1.1", olt_model="zte")

        with patch("olt_perf_tester.web.routes.OntStore") as MockStore:
            instance = MockStore.return_value
            _insert_provisioned_to_store(report, params, config)

            records = instance.insert_provisioned.call_args[0][0]
            rec = records[0]
            assert rec.serial_number == "ABCD12345678"
            assert rec.pon_port == 3
            assert rec.ont_id == 7
            assert rec.shelf == 0
            assert rec.slot == 0
            assert rec.line_profile == "MY-LP"
            assert rec.service_profile == "MY-SP"
            assert rec.mgmt_vlan == 500
            assert rec.mgmt_user_vlan == 501
            assert rec.hsi_vlan == 600
            assert rec.hsi_user_vlan == 601
            assert rec.olt_host == "192.168.1.1"
            assert rec.olt_model == "zte"
            assert rec.status == "provisioned"
            assert rec.provisioned_at  # non-empty ISO timestamp

    def test_no_records_when_all_fail(self):
        """No store insert when all results are failures."""
        params = [_make_ont_params(0, 0, "SN000001")]
        results = [_make_provision_result(0, 0, "SN000001", success=False)]
        report = _make_report(results)
        config = _make_config()

        with patch("olt_perf_tester.web.routes.OntStore") as MockStore:
            instance = MockStore.return_value
            _insert_provisioned_to_store(report, params, config)
            # Store is created but insert_provisioned is not called (no records)
            instance.insert_provisioned.assert_not_called()
