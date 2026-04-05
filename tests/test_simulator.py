"""Tests for the OLT simulator: server, huawei_handler, zte_handler."""

from __future__ import annotations

import pytest

from olt_perf_tester.config import SimulatorConfig
from olt_perf_tester.simulator.huawei_handler import HuaweiOIDHandler, SetResponse
from olt_perf_tester.simulator.server import OLTSimulator
from olt_perf_tester.simulator.zte_handler import ZteOIDHandler


# -----------------------------------------------------------------------
# OID constants (mirrors from engine modules)
# -----------------------------------------------------------------------
# Huawei
HW_ONT_TABLE = "1.3.6.1.4.1.2011.6.128.1.1.2.43.1"
HW_SRV_FLOW_TABLE = "1.3.6.1.4.1.2011.5.14.5.2.1"
HW_BUNDLE_TABLE = "1.3.6.1.4.1.2011.5.14.5.6.1"

# ZTE
ZTE_ONT_MGMT_TABLE = "1.3.6.1.4.1.3902.1082.500.10.2.3.3.1"
ZTE_PROFILE_TABLE = "1.3.6.1.4.1.3902.1082.500.2.2.1.5.1"
ZTE_SRV_PORT_TABLE = "1.3.6.1.4.1.3902.1082.110.5.2.2.1"
ZTE_PERF_STATS_TABLE = "1.3.6.1.4.1.3902.1082.110.21.2.2.1"


# =======================================================================
# HuaweiOIDHandler tests
# =======================================================================

class TestHuaweiOIDHandler:
    def setup_method(self) -> None:
        self.handler = HuaweiOIDHandler()

    def test_recognizes_ont_table(self) -> None:
        assert self.handler.recognizes(f"{HW_ONT_TABLE}.2.100.1")

    def test_recognizes_srv_flow_table(self) -> None:
        assert self.handler.recognizes(f"{HW_SRV_FLOW_TABLE}.2.1")

    def test_recognizes_bundle_table(self) -> None:
        assert self.handler.recognizes(f"{HW_BUNDLE_TABLE}.3.1")

    def test_does_not_recognize_unknown_oid(self) -> None:
        assert not self.handler.recognizes("1.3.6.1.2.1.1.1.0")

    def test_table_for_oid_ont(self) -> None:
        assert self.handler.table_for_oid(f"{HW_ONT_TABLE}.10.100.1") == "hwGponDeviceOntConfigInfoTable"

    def test_table_for_oid_unknown(self) -> None:
        assert self.handler.table_for_oid("1.2.3.4") is None

    def test_handle_set_success(self) -> None:
        oid_values = [
            (f"{HW_ONT_TABLE}.2.100.1", 1, "integer"),
            (f"{HW_ONT_TABLE}.10.100.1", 4, "integer"),  # rowStatus
        ]
        resp = self.handler.handle_set(oid_values)
        assert resp.success
        assert resp.oid_values == oid_values

    def test_handle_set_empty(self) -> None:
        resp = self.handler.handle_set([])
        assert not resp.success
        assert resp.error_code == "genErr"

    def test_handle_set_unrecognized_oid(self) -> None:
        oid_values = [("1.2.3.4.5", 1, "integer")]
        resp = self.handler.handle_set(oid_values)
        assert not resp.success
        assert resp.error_code == "noAccess"


# =======================================================================
# ZteOIDHandler tests
# =======================================================================

class TestZteOIDHandler:
    def setup_method(self) -> None:
        self.handler = ZteOIDHandler()

    def test_recognizes_ont_mgmt_table(self) -> None:
        assert self.handler.recognizes(f"{ZTE_ONT_MGMT_TABLE}.1.100.1")

    def test_recognizes_profile_table(self) -> None:
        assert self.handler.recognizes(f"{ZTE_PROFILE_TABLE}.1.100.1.1")

    def test_recognizes_srv_port_table(self) -> None:
        assert self.handler.recognizes(f"{ZTE_SRV_PORT_TABLE}.1.100.200")

    def test_recognizes_perf_stats_table(self) -> None:
        assert self.handler.recognizes(f"{ZTE_PERF_STATS_TABLE}.50.100.200")

    def test_does_not_recognize_unknown_oid(self) -> None:
        assert not self.handler.recognizes("1.3.6.1.2.1.1.1.0")

    def test_table_for_oid_mgmt(self) -> None:
        assert self.handler.table_for_oid(f"{ZTE_ONT_MGMT_TABLE}.5.100.1") == "ZxAnGponSrvOnuMgmtTable"

    def test_table_for_oid_srv_port(self) -> None:
        assert self.handler.table_for_oid(f"{ZTE_SRV_PORT_TABLE}.1.100.200") == "ZxAnSrvPortConfTable"

    def test_handle_set_success(self) -> None:
        oid_values = [
            (f"{ZTE_ONT_MGMT_TABLE}.1.100.1", "ONT-1", "octetstring"),
            (f"{ZTE_ONT_MGMT_TABLE}.50.100.1", 6, "integer"),  # rowStatus
        ]
        resp = self.handler.handle_set(oid_values)
        assert resp.success
        assert resp.oid_values == oid_values

    def test_handle_set_empty(self) -> None:
        resp = self.handler.handle_set([])
        assert not resp.success
        assert resp.error_code == "genErr"

    def test_handle_set_unrecognized_oid(self) -> None:
        oid_values = [("1.2.3.4.5", 1, "integer")]
        resp = self.handler.handle_set(oid_values)
        assert not resp.success
        assert resp.error_code == "noAccess"


# =======================================================================
# OLTSimulator tests
# =======================================================================

class TestOLTSimulator:
    # --- Construction ---

    def test_default_config(self) -> None:
        sim = OLTSimulator()
        assert sim.host == "127.0.0.1"
        assert sim.port == 161
        assert sim.community == "public"
        assert sim.olt_model == "huawei"
        assert sim.scenario == "success"

    def test_huawei_model(self) -> None:
        sim = OLTSimulator(SimulatorConfig(olt_model="huawei"))
        assert sim.olt_model == "huawei"

    def test_zte_model(self) -> None:
        sim = OLTSimulator(SimulatorConfig(olt_model="zte"))
        assert sim.olt_model == "zte"

    def test_invalid_model_raises(self) -> None:
        with pytest.raises(ValueError, match="no soportado"):
            OLTSimulator(SimulatorConfig(olt_model="nokia"))

    # --- Success scenario (Huawei) ---

    def test_success_huawei_ont_creation(self) -> None:
        sim = OLTSimulator(SimulatorConfig(olt_model="huawei"))
        oid_values = [
            (f"{HW_ONT_TABLE}.2.100.1", 1, "integer"),
            (f"{HW_ONT_TABLE}.10.100.1", 4, "integer"),  # rowStatus=createAndGo(4)
        ]
        resp = sim.handle_set(oid_values)
        assert resp.success
        assert resp.oid_values == oid_values

    def test_success_huawei_srv_flow(self) -> None:
        sim = OLTSimulator(SimulatorConfig(olt_model="huawei"))
        oid_values = [
            (f"{HW_SRV_FLOW_TABLE}.2.1", 0, "integer32"),
            (f"{HW_SRV_FLOW_TABLE}.15.1", 6, "integer"),  # rowStatus=createAndGo(6)
        ]
        resp = sim.handle_set(oid_values)
        assert resp.success

    # --- Success scenario (ZTE) ---

    def test_success_zte_ont_creation(self) -> None:
        sim = OLTSimulator(SimulatorConfig(olt_model="zte"))
        oid_values = [
            (f"{ZTE_ONT_MGMT_TABLE}.1.100.1", "ONT-1", "octetstring"),
            (f"{ZTE_ONT_MGMT_TABLE}.50.100.1", 6, "integer"),  # rowStatus
        ]
        resp = sim.handle_set(oid_values)
        assert resp.success
        assert resp.oid_values == oid_values

    def test_success_zte_srv_port(self) -> None:
        sim = OLTSimulator(SimulatorConfig(olt_model="zte"))
        oid_values = [
            (f"{ZTE_SRV_PORT_TABLE}.1.100.200", "Gestion", "octetstring"),
            (f"{ZTE_SRV_PORT_TABLE}.50.100.200", 6, "integer"),  # rowStatus
        ]
        resp = sim.handle_set(oid_values)
        assert resp.success

    # --- Destroy scenario (Huawei) ---

    def test_success_huawei_ont_destroy_value5(self) -> None:
        """Huawei ONT table uses rowStatus=5 for destroy."""
        sim = OLTSimulator(SimulatorConfig(olt_model="huawei"))
        oid_values = [
            (f"{HW_ONT_TABLE}.10.100.1", 5, "integer"),  # rowStatus=destroy(5)
        ]
        resp = sim.handle_set(oid_values)
        assert resp.success
        assert resp.oid_values == oid_values

    def test_success_huawei_srv_flow_destroy(self) -> None:
        """Huawei service flow table uses rowStatus=6 for destroy."""
        sim = OLTSimulator(SimulatorConfig(olt_model="huawei"))
        oid_values = [
            (f"{HW_SRV_FLOW_TABLE}.15.1", 6, "integer"),  # rowStatus=destroy(6)
        ]
        resp = sim.handle_set(oid_values)
        assert resp.success

    def test_success_huawei_bundle_destroy(self) -> None:
        """Huawei bundle table uses rowStatus=6 for destroy."""
        sim = OLTSimulator(SimulatorConfig(olt_model="huawei"))
        oid_values = [
            (f"{HW_BUNDLE_TABLE}.3.1", 6, "integer"),  # rowStatus=destroy(6)
        ]
        resp = sim.handle_set(oid_values)
        assert resp.success

    # --- Destroy scenario (ZTE) ---

    def test_success_zte_ont_destroy(self) -> None:
        """ZTE ONT table uses rowStatus=6 for destroy."""
        sim = OLTSimulator(SimulatorConfig(olt_model="zte"))
        oid_values = [
            (f"{ZTE_ONT_MGMT_TABLE}.50.100.1", 6, "integer"),  # rowStatus=destroy(6)
        ]
        resp = sim.handle_set(oid_values)
        assert resp.success

    def test_success_zte_srv_port_destroy(self) -> None:
        """ZTE service port table uses rowStatus=6 for destroy."""
        sim = OLTSimulator(SimulatorConfig(olt_model="zte"))
        oid_values = [
            (f"{ZTE_SRV_PORT_TABLE}.50.100.200", 6, "integer"),  # rowStatus=destroy(6)
        ]
        resp = sim.handle_set(oid_values)
        assert resp.success

    # --- Destroy with timeout/error scenarios ---

    def test_timeout_scenario_destroy(self) -> None:
        sim = OLTSimulator(SimulatorConfig(scenario="timeout"))
        oid_values = [
            (f"{HW_ONT_TABLE}.10.100.1", 5, "integer"),  # destroy
        ]
        resp = sim.handle_set(oid_values)
        assert not resp.success
        assert resp.error_code == "timeout"

    def test_error_scenario_destroy(self) -> None:
        sim = OLTSimulator(SimulatorConfig(scenario="error"))
        oid_values = [
            (f"{HW_ONT_TABLE}.10.100.1", 5, "integer"),  # destroy
        ]
        resp = sim.handle_set(oid_values)
        assert not resp.success
        assert resp.error_code == "genErr"

    def test_error_scenario_destroy_custom_code(self) -> None:
        sim = OLTSimulator(
            SimulatorConfig(scenario="error", error_code="resourceUnavailable")
        )
        oid_values = [
            (f"{ZTE_ONT_MGMT_TABLE}.50.100.1", 6, "integer"),  # destroy
        ]
        resp = sim.handle_set(oid_values)
        assert not resp.success
        assert resp.error_code == "resourceUnavailable"

    # --- rowStatus validation ---

    def test_missing_row_status_fails(self) -> None:
        sim = OLTSimulator(SimulatorConfig(olt_model="huawei"))
        oid_values = [
            (f"{HW_ONT_TABLE}.2.100.1", 1, "integer"),
            (f"{HW_ONT_TABLE}.3.100.1", "AABB", "octetstring"),
        ]
        resp = sim.handle_set(oid_values)
        assert not resp.success
        assert resp.error_code == "inconsistentValue"
        assert "rowStatus" in (resp.error_message or "")

    # --- Timeout scenario ---

    def test_timeout_scenario(self) -> None:
        sim = OLTSimulator(SimulatorConfig(scenario="timeout"))
        oid_values = [
            (f"{HW_ONT_TABLE}.10.100.1", 4, "integer"),
        ]
        resp = sim.handle_set(oid_values)
        assert not resp.success
        assert resp.error_code == "timeout"

    # --- Error scenario ---

    def test_error_scenario_default_code(self) -> None:
        sim = OLTSimulator(SimulatorConfig(scenario="error"))
        oid_values = [
            (f"{HW_ONT_TABLE}.10.100.1", 4, "integer"),
        ]
        resp = sim.handle_set(oid_values)
        assert not resp.success
        assert resp.error_code == "genErr"

    def test_error_scenario_custom_code(self) -> None:
        sim = OLTSimulator(
            SimulatorConfig(scenario="error", error_code="resourceUnavailable")
        )
        resp = sim.handle_set([
            (f"{HW_ONT_TABLE}.10.100.1", 4, "integer"),
        ])
        assert not resp.success
        assert resp.error_code == "resourceUnavailable"

    # --- Empty OID list ---

    def test_empty_oid_list(self) -> None:
        sim = OLTSimulator()
        resp = sim.handle_set([])
        assert not resp.success
        assert resp.error_code == "genErr"


# =======================================================================
# Static helper method tests
# =======================================================================

class TestRowStatusHelpers:
    def test_has_row_status_create_and_go_value6(self) -> None:
        oid_values = [("1.2.3.4", 6, "integer")]
        assert OLTSimulator._has_row_status_create_and_go(oid_values)

    def test_has_row_status_create_and_go_value4(self) -> None:
        oid_values = [("1.2.3.4", 4, "integer")]
        assert OLTSimulator._has_row_status_create_and_go(oid_values)

    def test_has_row_status_create_and_go_absent(self) -> None:
        oid_values = [("1.2.3.4", 1, "integer")]
        assert not OLTSimulator._has_row_status_create_and_go(oid_values)

    def test_has_row_status_destroy_value6(self) -> None:
        oid_values = [("1.2.3.4", 6, "integer")]
        assert OLTSimulator._has_row_status_destroy(oid_values)

    def test_has_row_status_destroy_value5(self) -> None:
        oid_values = [("1.2.3.4", 5, "integer")]
        assert OLTSimulator._has_row_status_destroy(oid_values)

    def test_has_row_status_destroy_absent(self) -> None:
        oid_values = [("1.2.3.4", 1, "integer")]
        assert not OLTSimulator._has_row_status_destroy(oid_values)

    def test_has_row_status_destroy_empty(self) -> None:
        assert not OLTSimulator._has_row_status_destroy([])
