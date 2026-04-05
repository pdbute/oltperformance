"""Tests for ProvisioningEngine ABC and provision_ont logic."""

from __future__ import annotations

import logging
import time

from olt_perf_tester.engines.base import ProvisioningEngine
from olt_perf_tester.engines.snmp_client import SNMPClient
from olt_perf_tester.models import OntParams, OperationResult


# ---------------------------------------------------------------------------
# Concrete stub for testing the ABC
# ---------------------------------------------------------------------------

class _StubEngine(ProvisioningEngine):
    """Minimal concrete engine that records calls and returns preset results."""

    def __init__(
        self,
        snmp_client: SNMPClient,
        *,
        ont_result: OperationResult | None = None,
        mgmt_result: OperationResult | None = None,
        hsi_result: OperationResult | None = None,
        del_hsi_result: OperationResult | None = None,
        del_mgmt_result: OperationResult | None = None,
        del_ont_result: OperationResult | None = None,
    ) -> None:
        super().__init__(snmp_client)
        self._ont_result = ont_result or _ok("ont_creation")
        self._mgmt_result = mgmt_result or _ok("management")
        self._hsi_result = hsi_result or _ok("hsi")
        self._del_hsi_result = del_hsi_result or _ok("delete_hsi")
        self._del_mgmt_result = del_mgmt_result or _ok("delete_management")
        self._del_ont_result = del_ont_result or _ok("delete_ont")
        self.calls: list[str] = []

    def create_ont(self, ont_params: OntParams) -> OperationResult:
        self.calls.append("create_ont")
        return self._ont_result

    def create_management_service_port(self, ont_params: OntParams) -> OperationResult:
        self.calls.append("create_management_service_port")
        return self._mgmt_result

    def create_hsi_service_ports(self, ont_params: OntParams) -> OperationResult:
        self.calls.append("create_hsi_service_ports")
        return self._hsi_result

    def delete_hsi_service_ports(self, ont_params: OntParams) -> OperationResult:
        self.calls.append("delete_hsi_service_ports")
        return self._del_hsi_result

    def delete_management_service_port(self, ont_params: OntParams) -> OperationResult:
        self.calls.append("delete_management_service_port")
        return self._del_mgmt_result

    def delete_ont(self, ont_params: OntParams) -> OperationResult:
        self.calls.append("delete_ont")
        return self._del_ont_result


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _ok(operation: str) -> OperationResult:
    now = time.time()
    return OperationResult(
        operation=operation,
        success=True,
        start_time=now,
        end_time=now + 0.01,
        duration_ms=10.0,
    )


def _fail(operation: str) -> OperationResult:
    now = time.time()
    return OperationResult(
        operation=operation,
        success=False,
        start_time=now,
        end_time=now + 0.01,
        duration_ms=10.0,
        error_message="simulated error",
        error_code="genErr",
        oid_affected="1.3.6.1.4.1.2011.6.128.1.1.2.43.1.1",
    )


def _make_params(**overrides) -> OntParams:
    defaults = dict(
        pon_port=0,
        ont_id=1,
        serial_number="TEST00000001",
        serial_hex=b"5445535430303030",
        shelf=0,
        slot=0,
        line_profile="DEFAULT-LINE",
        service_profile="DEFAULT-SRV",
        description="test",
        mgmt_vlan=100,
        mgmt_user_vlan=101,
        hsi_vlan=200,
        hsi_user_vlan=201,
        traffic_profile_index=1,
        iptv_us_traffic_index=2,
        iptv_ds_traffic_index=3,
        trace_id="aaaa-bbbb-cccc",
    )
    defaults.update(overrides)
    return OntParams(**defaults)


_DUMMY_CLIENT = SNMPClient(
    host="127.0.0.1", port=161, community="public", timeout=5.0
)


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestProvisionOntSuccess:
    """All three steps succeed."""

    def test_returns_success(self):
        engine = _StubEngine(_DUMMY_CLIENT)
        result = engine.provision_ont(_make_params())
        assert result.success is True

    def test_all_three_steps_called(self):
        engine = _StubEngine(_DUMMY_CLIENT)
        engine.provision_ont(_make_params())
        assert engine.calls == [
            "create_ont",
            "create_management_service_port",
            "create_hsi_service_ports",
        ]

    def test_operations_count(self):
        engine = _StubEngine(_DUMMY_CLIENT)
        result = engine.provision_ont(_make_params())
        assert len(result.operations) == 3

    def test_total_duration_positive(self):
        engine = _StubEngine(_DUMMY_CLIENT)
        result = engine.provision_ont(_make_params())
        assert result.total_duration_ms > 0

    def test_result_fields_match_params(self):
        params = _make_params(pon_port=5, ont_id=42, serial_number="ABCD00000099")
        engine = _StubEngine(_DUMMY_CLIENT)
        result = engine.provision_ont(params)
        assert result.pon_port == 5
        assert result.ont_id == 42
        assert result.serial_number == "ABCD00000099"
        assert result.trace_id == "aaaa-bbbb-cccc"


class TestProvisionOntStopsAtFirstError:
    """Stops at first error and doesn't call subsequent steps."""

    def test_ont_creation_fails(self):
        engine = _StubEngine(
            _DUMMY_CLIENT, ont_result=_fail("ont_creation")
        )
        result = engine.provision_ont(_make_params())
        assert result.success is False
        assert engine.calls == ["create_ont"]
        assert len(result.operations) == 1

    def test_management_fails(self):
        engine = _StubEngine(
            _DUMMY_CLIENT, mgmt_result=_fail("management")
        )
        result = engine.provision_ont(_make_params())
        assert result.success is False
        assert engine.calls == ["create_ont", "create_management_service_port"]
        assert len(result.operations) == 2

    def test_hsi_fails(self):
        engine = _StubEngine(
            _DUMMY_CLIENT, hsi_result=_fail("hsi")
        )
        result = engine.provision_ont(_make_params())
        assert result.success is False
        assert engine.calls == [
            "create_ont",
            "create_management_service_port",
            "create_hsi_service_ports",
        ]
        assert len(result.operations) == 3


class TestProvisionOntLogging:
    """Verify INFO and ERROR log messages."""

    def test_info_at_start_and_end_on_success(self, caplog):
        engine = _StubEngine(_DUMMY_CLIENT)
        with caplog.at_level(logging.INFO, logger="olt_perf_tester"):
            engine.provision_ont(_make_params(trace_id="trace-123"))

        info_msgs = [r.message for r in caplog.records if r.levelno == logging.INFO]
        assert any("ONT provisioning start" in m and "trace-123" in m for m in info_msgs)
        assert any("ONT provisioning complete" in m and "result=success" in m for m in info_msgs)

    def test_error_logged_on_failure(self, caplog):
        engine = _StubEngine(
            _DUMMY_CLIENT, ont_result=_fail("ont_creation")
        )
        with caplog.at_level(logging.ERROR, logger="olt_perf_tester"):
            engine.provision_ont(_make_params(trace_id="trace-err"))

        error_msgs = [r.message for r in caplog.records if r.levelno == logging.ERROR]
        assert len(error_msgs) >= 1
        msg = error_msgs[0]
        assert "ont_creation" in msg
        assert "genErr" in msg
        assert "trace-err" in msg

    def test_info_complete_shows_error_on_failure(self, caplog):
        engine = _StubEngine(
            _DUMMY_CLIENT, mgmt_result=_fail("management")
        )
        with caplog.at_level(logging.INFO, logger="olt_perf_tester"):
            engine.provision_ont(_make_params())

        info_msgs = [r.message for r in caplog.records if r.levelno == logging.INFO]
        assert any("result=error" in m for m in info_msgs)


# ---------------------------------------------------------------------------
# Deprovision tests
# ---------------------------------------------------------------------------


class TestDeprovisionOntSuccess:
    """All three delete steps succeed."""

    def test_returns_success(self):
        engine = _StubEngine(_DUMMY_CLIENT)
        result = engine.deprovision_ont(_make_params())
        assert result.success is True

    def test_all_three_steps_called_in_order(self):
        engine = _StubEngine(_DUMMY_CLIENT)
        engine.deprovision_ont(_make_params())
        assert engine.calls == [
            "delete_hsi_service_ports",
            "delete_management_service_port",
            "delete_ont",
        ]

    def test_operations_count(self):
        engine = _StubEngine(_DUMMY_CLIENT)
        result = engine.deprovision_ont(_make_params())
        assert len(result.operations) == 3

    def test_total_duration_positive(self):
        engine = _StubEngine(_DUMMY_CLIENT)
        result = engine.deprovision_ont(_make_params())
        assert result.total_duration_ms > 0

    def test_result_fields_match_params(self):
        params = _make_params(pon_port=5, ont_id=42, serial_number="ABCD00000099")
        engine = _StubEngine(_DUMMY_CLIENT)
        result = engine.deprovision_ont(params)
        assert result.pon_port == 5
        assert result.ont_id == 42
        assert result.serial_number == "ABCD00000099"
        assert result.trace_id == "aaaa-bbbb-cccc"


class TestDeprovisionOntDoesNotStopAtFirstError:
    """Unlike provision_ont, deprovision_ont continues on errors."""

    def test_hsi_fails_still_calls_all(self):
        engine = _StubEngine(
            _DUMMY_CLIENT, del_hsi_result=_fail("delete_hsi")
        )
        result = engine.deprovision_ont(_make_params())
        assert result.success is False
        assert engine.calls == [
            "delete_hsi_service_ports",
            "delete_management_service_port",
            "delete_ont",
        ]
        assert len(result.operations) == 3

    def test_mgmt_fails_still_calls_delete_ont(self):
        engine = _StubEngine(
            _DUMMY_CLIENT, del_mgmt_result=_fail("delete_management")
        )
        result = engine.deprovision_ont(_make_params())
        assert result.success is False
        assert engine.calls == [
            "delete_hsi_service_ports",
            "delete_management_service_port",
            "delete_ont",
        ]
        assert len(result.operations) == 3

    def test_all_fail_still_returns_all_operations(self):
        engine = _StubEngine(
            _DUMMY_CLIENT,
            del_hsi_result=_fail("delete_hsi"),
            del_mgmt_result=_fail("delete_management"),
            del_ont_result=_fail("delete_ont"),
        )
        result = engine.deprovision_ont(_make_params())
        assert result.success is False
        assert len(result.operations) == 3
        assert all(not op.success for op in result.operations)


class TestDeprovisionOntLogging:
    """Verify INFO and ERROR log messages for deprovision."""

    def test_info_at_start_and_end_on_success(self, caplog):
        engine = _StubEngine(_DUMMY_CLIENT)
        with caplog.at_level(logging.INFO, logger="olt_perf_tester"):
            engine.deprovision_ont(_make_params(trace_id="trace-dep"))

        info_msgs = [r.message for r in caplog.records if r.levelno == logging.INFO]
        assert any("ONT deprovision start" in m and "trace-dep" in m for m in info_msgs)
        assert any("ONT deprovision complete" in m and "result=success" in m for m in info_msgs)

    def test_error_logged_on_failure(self, caplog):
        engine = _StubEngine(
            _DUMMY_CLIENT, del_hsi_result=_fail("delete_hsi")
        )
        with caplog.at_level(logging.ERROR, logger="olt_perf_tester"):
            engine.deprovision_ont(_make_params(trace_id="trace-dep-err"))

        error_msgs = [r.message for r in caplog.records if r.levelno == logging.ERROR]
        assert len(error_msgs) >= 1
        assert any("delete_hsi" in m and "trace-dep-err" in m for m in error_msgs)

    def test_info_complete_shows_error_on_failure(self, caplog):
        engine = _StubEngine(
            _DUMMY_CLIENT, del_mgmt_result=_fail("delete_management")
        )
        with caplog.at_level(logging.INFO, logger="olt_perf_tester"):
            engine.deprovision_ont(_make_params())

        info_msgs = [r.message for r in caplog.records if r.levelno == logging.INFO]
        assert any("result=error" in m for m in info_msgs)

    def test_start_log_contains_deprovision_operation(self, caplog):
        engine = _StubEngine(_DUMMY_CLIENT)
        with caplog.at_level(logging.INFO, logger="olt_perf_tester"):
            engine.deprovision_ont(_make_params())

        info_msgs = [r.message for r in caplog.records if r.levelno == logging.INFO]
        assert any("operation=deprovision" in m for m in info_msgs)
