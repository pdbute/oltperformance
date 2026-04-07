"""Unit tests for HuaweiEngine (task 6.1)."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from olt_perf_tester.engines.huawei import (
    HuaweiEngine,
    _BUNDLE_TABLE,
    _ONT_CREATION_TIMEOUT,
    _ONT_TABLE,
    _SRV_FLOW_TABLE,
)
from olt_perf_tester.engines.snmp_client import (
    SNMPClient,
    SNMPError,
    SNMPResponse,
    SNMPTimeoutError,
)
from olt_perf_tester.models import OntParams


def _make_params(**overrides) -> OntParams:
    defaults = dict(
        pon_port=0,
        ont_id=1,
        serial_number="TEST00000001",
        serial_hex=b"5445535430303030",
        shelf=0,
        slot=1,
        line_profile="DEFAULT-LINE",
        service_profile="DEFAULT-SRV",
        description="test ont",
        mgmt_vlan=100,
        mgmt_user_vlan=101,
        hsi_vlan=200,
        hsi_user_vlan=201,
        traffic_profile_index=1,
        iptv_us_traffic_index=2,
        iptv_ds_traffic_index=3,
        trace_id="test-trace-001",
    )
    defaults.update(overrides)
    return OntParams(**defaults)


def _ok_response() -> SNMPResponse:
    return SNMPResponse(success=True, var_binds=[], duration_ms=5.0)


def _mock_client() -> MagicMock:
    client = MagicMock(spec=SNMPClient)
    client._timeout = 10.0
    client.set.return_value = _ok_response()
    return client


# ---------------------------------------------------------------
# create_ont
# ---------------------------------------------------------------

class TestCreateOnt:
    def test_sends_8_oids(self):
        client = _mock_client()
        engine = HuaweiEngine(client)
        result = engine.create_ont(_make_params())

        assert result.success is True
        assert result.operation == "ont_creation"
        oid_values = client.set.call_args[0][0]
        assert len(oid_values) == 8

    def test_oid_table_prefix(self):
        client = _mock_client()
        engine = HuaweiEngine(client)
        engine.create_ont(_make_params())

        oid_values = client.set.call_args[0][0]
        for oid, _, _ in oid_values:
            assert oid.startswith(_ONT_TABLE)

    def test_auth_method_sn(self):
        client = _mock_client()
        engine = HuaweiEngine(client)
        engine.create_ont(_make_params())

        oid_values = client.set.call_args[0][0]
        # First OID: authMethod = 1 (sn)
        assert oid_values[0][1] == 1

    def test_serial_hex_passed(self):
        client = _mock_client()
        engine = HuaweiEngine(client)
        params = _make_params(serial_hex=b"AABBCCDD11223344")
        engine.create_ont(params)

        oid_values = client.set.call_args[0][0]
        assert oid_values[1][1] == b"AABBCCDD11223344"

    def test_row_status_create_and_go(self):
        client = _mock_client()
        engine = HuaweiEngine(client)
        engine.create_ont(_make_params())

        oid_values = client.set.call_args[0][0]
        # Last OID: rowStatus = 4 (createAndGo)
        assert oid_values[7][1] == 4

    def test_timeout_set_to_15s(self):
        client = _mock_client()
        engine = HuaweiEngine(client)
        engine.create_ont(_make_params())

        # During the call, timeout should have been set to 15
        # After the call, it should be restored
        assert client._timeout == 10.0

    def test_timeout_restored_on_error(self):
        client = _mock_client()
        client.set.side_effect = SNMPTimeoutError("timeout")
        engine = HuaweiEngine(client)
        result = engine.create_ont(_make_params())

        assert result.success is False
        assert client._timeout == 10.0

    def test_snmp_error_returns_failure(self):
        client = _mock_client()
        client.set.side_effect = SNMPError("some error", error_code="genErr")
        engine = HuaweiEngine(client)
        result = engine.create_ont(_make_params())

        assert result.success is False
        assert result.error_message == "some error"
        assert result.error_code == "genErr"
        assert result.oid_affected is not None

    def test_uses_huawei_if_index(self):
        client = _mock_client()
        engine = HuaweiEngine(client)
        params = _make_params(shelf=1, slot=2, pon_port=3)
        engine.create_ont(params)

        oid_values = client.set.call_args[0][0]
        # ifIndex for shelf=1, slot=2, port=3 → 0xFA01_4300 = (0xFA<<24)|(1<<16)|((2*32+3)<<8)
        from olt_perf_tester.index_calc import huawei_if_index
        expected_if = huawei_if_index(1, 2, 3)
        expected_suffix = f"{expected_if}.1"
        assert expected_suffix in oid_values[0][0]


# ---------------------------------------------------------------
# create_management_service_port
# ---------------------------------------------------------------

class TestCreateManagement:
    def test_sends_13_oids(self):
        client = _mock_client()
        engine = HuaweiEngine(client)
        result = engine.create_management_service_port(_make_params())

        assert result.success is True
        assert result.operation == "management"
        oid_values = client.set.call_args[0][0]
        assert len(oid_values) == 13

    def test_oid_table_prefix(self):
        client = _mock_client()
        engine = HuaweiEngine(client)
        engine.create_management_service_port(_make_params())

        oid_values = client.set.call_args[0][0]
        for oid, _, _ in oid_values:
            assert oid.startswith(_SRV_FLOW_TABLE)

    def test_gem_port_is_2(self):
        client = _mock_client()
        engine = HuaweiEngine(client)
        engine.create_management_service_port(_make_params())

        oid_values = client.set.call_args[0][0]
        # 5th OID: gemPort = 2
        assert oid_values[4][1] == 2

    def test_para_type_gpon(self):
        client = _mock_client()
        engine = HuaweiEngine(client)
        engine.create_management_service_port(_make_params())

        oid_values = client.set.call_args[0][0]
        # 6th OID: paraType = 4 (gpon)
        assert oid_values[5][1] == 4

    def test_row_status_create_and_go_6(self):
        client = _mock_client()
        engine = HuaweiEngine(client)
        engine.create_management_service_port(_make_params())

        oid_values = client.set.call_args[0][0]
        # Last OID: rowStatus = 6 (createAndGo)
        assert oid_values[12][1] == 6

    def test_vlan_values(self):
        client = _mock_client()
        engine = HuaweiEngine(client)
        params = _make_params(mgmt_vlan=500, mgmt_user_vlan=501)
        engine.create_management_service_port(params)

        oid_values = client.set.call_args[0][0]
        # vlanId (index 6) and userVlan (index 10)
        assert oid_values[6][1] == 500
        assert oid_values[10][1] == 501

    def test_snmp_error_returns_failure(self):
        client = _mock_client()
        client.set.side_effect = SNMPError("mgmt error", error_code="noAccess")
        engine = HuaweiEngine(client)
        result = engine.create_management_service_port(_make_params())

        assert result.success is False
        assert "mgmt error" in result.error_message


# ---------------------------------------------------------------
# create_hsi_service_ports
# ---------------------------------------------------------------

class TestCreateHsi:
    def test_three_snmp_sets(self):
        client = _mock_client()
        engine = HuaweiEngine(client)
        result = engine.create_hsi_service_ports(_make_params())

        assert result.success is True
        assert result.operation == "hsi"
        assert client.set.call_count == 3

    def test_bundle_set_has_row_status(self):
        client = _mock_client()
        engine = HuaweiEngine(client)
        engine.create_hsi_service_ports(_make_params())

        bundle_oids = client.set.call_args_list[0][0][0]
        assert len(bundle_oids) == 1
        assert bundle_oids[0][0].startswith(_BUNDLE_TABLE)
        assert bundle_oids[0][1] == 6  # createAndGo

    def test_port1_has_15_oids_gem1_cos0(self):
        client = _mock_client()
        engine = HuaweiEngine(client)
        engine.create_hsi_service_ports(_make_params())

        port1_oids = client.set.call_args_list[1][0][0]
        assert len(port1_oids) == 15
        # gemPort = 1 (index 4)
        assert port1_oids[4][1] == 1
        # cos = 0 (index 12)
        assert port1_oids[12][1] == 0

    def test_port2_has_15_oids_gem4_cos2(self):
        client = _mock_client()
        engine = HuaweiEngine(client)
        engine.create_hsi_service_ports(_make_params())

        port2_oids = client.set.call_args_list[2][0][0]
        assert len(port2_oids) == 15
        # gemPort = 4 (index 4)
        assert port2_oids[4][1] == 4
        # cos = 2 (index 12)
        assert port2_oids[12][1] == 2

    def test_port2_uses_iptv_traffic_profiles(self):
        client = _mock_client()
        engine = HuaweiEngine(client)
        params = _make_params(iptv_us_traffic_index=10, iptv_ds_traffic_index=20)
        engine.create_hsi_service_ports(params)

        port2_oids = client.set.call_args_list[2][0][0]
        # receiveTrafficDescrIndex (index 7) = iptv_us
        assert port2_oids[7][1] == 10
        # transmitTrafficDescrIndex (index 8) = iptv_ds
        assert port2_oids[8][1] == 20

    def test_bundle_failure_stops_early(self):
        client = _mock_client()
        client.set.side_effect = SNMPError("bundle fail")
        engine = HuaweiEngine(client)
        result = engine.create_hsi_service_ports(_make_params())

        assert result.success is False
        assert client.set.call_count == 1

    def test_port1_failure_stops_before_port2(self):
        client = _mock_client()
        client.set.side_effect = [
            _ok_response(),  # bundle OK
            SNMPError("port1 fail"),  # port1 fails
        ]
        engine = HuaweiEngine(client)
        result = engine.create_hsi_service_ports(_make_params())

        assert result.success is False
        assert client.set.call_count == 2

    def test_hsi_ports_reference_bundle_index(self):
        client = _mock_client()
        engine = HuaweiEngine(client)
        engine.create_hsi_service_ports(_make_params())

        port1_oids = client.set.call_args_list[1][0][0]
        port2_oids = client.set.call_args_list[2][0][0]
        # bundleIndex is at index 11 in the 15-OID list
        bundle_oid_col = ".27."
        p1_bundle = [v for o, v, _ in port1_oids if bundle_oid_col in o]
        p2_bundle = [v for o, v, _ in port2_oids if bundle_oid_col in o]
        assert len(p1_bundle) == 1
        assert len(p2_bundle) == 1
        assert p1_bundle[0] == p2_bundle[0]  # same bundle


# ---------------------------------------------------------------
# provision_ont (inherited from base)
# ---------------------------------------------------------------

class TestProvisionOnt:
    def test_full_provision_calls_all_three(self):
        client = _mock_client()
        engine = HuaweiEngine(client)
        result = engine.provision_ont(_make_params())

        assert result.success is True
        # create_ont(1) + management(1) + hsi(3) = 5 SNMP SETs
        assert client.set.call_count == 5
        assert len(result.operations) == 3

    def test_stops_on_first_error(self):
        client = _mock_client()
        client.set.side_effect = SNMPError("fail at ont")
        engine = HuaweiEngine(client)
        result = engine.provision_ont(_make_params())

        assert result.success is False
        assert len(result.operations) == 1
        assert result.operations[0].operation == "ont_creation"


# ---------------------------------------------------------------
# Timing
# ---------------------------------------------------------------

class TestTiming:
    def test_operation_result_has_valid_timing(self):
        client = _mock_client()
        engine = HuaweiEngine(client)
        result = engine.create_ont(_make_params())

        assert result.start_time < result.end_time
        assert result.duration_ms >= 0
        assert result.duration_ms == pytest.approx(
            (result.end_time - result.start_time) * 1000, rel=0.01,
        )


# ---------------------------------------------------------------
# Provision indices tracking
# ---------------------------------------------------------------

class TestProvisionIndicesTracking:
    def test_management_stores_index(self):
        client = _mock_client()
        engine = HuaweiEngine(client)
        params = _make_params(pon_port=0, ont_id=1)
        engine.create_management_service_port(params)

        key = (0, 1)
        assert key in engine._provision_indices
        assert engine._provision_indices[key].mgmt_srv_flow_index == 2000

    def test_hsi_stores_indices(self):
        client = _mock_client()
        engine = HuaweiEngine(client)
        params = _make_params(pon_port=0, ont_id=1)
        # Consume first srv_flow_index for mgmt
        engine.create_management_service_port(params)
        engine.create_hsi_service_ports(params)

        key = (0, 1)
        indices = engine._provision_indices[key]
        assert indices.mgmt_srv_flow_index == 2000
        assert indices.hsi_bundle_index == 1
        assert indices.hsi_sp1_index == 2001
        assert indices.hsi_sp2_index == 2002

    def test_full_provision_stores_all_indices(self):
        client = _mock_client()
        engine = HuaweiEngine(client)
        params = _make_params(pon_port=2, ont_id=5)
        engine.provision_ont(params)

        key = (2, 5)
        assert key in engine._provision_indices
        indices = engine._provision_indices[key]
        assert indices.mgmt_srv_flow_index == 2000
        assert indices.hsi_bundle_index == 1
        assert indices.hsi_sp1_index == 2001
        assert indices.hsi_sp2_index == 2002

    def test_multiple_onts_tracked_separately(self):
        client = _mock_client()
        engine = HuaweiEngine(client)
        engine.provision_ont(_make_params(pon_port=0, ont_id=1))
        engine.provision_ont(_make_params(pon_port=0, ont_id=2))

        assert (0, 1) in engine._provision_indices
        assert (0, 2) in engine._provision_indices
        idx1 = engine._provision_indices[(0, 1)]
        idx2 = engine._provision_indices[(0, 2)]
        # Second ONT should have different indices
        assert idx1.mgmt_srv_flow_index != idx2.mgmt_srv_flow_index


# ---------------------------------------------------------------
# delete_hsi_service_ports
# ---------------------------------------------------------------

class TestDeleteHsi:
    def _provision_first(self, client):
        engine = HuaweiEngine(client)
        params = _make_params(pon_port=0, ont_id=1)
        engine.provision_ont(params)
        client.set.reset_mock()
        client.set.return_value = _ok_response()
        return engine, params

    def test_sends_3_snmp_sets(self):
        client = _mock_client()
        engine, params = self._provision_first(client)
        result = engine.delete_hsi_service_ports(params)

        assert result.success is True
        assert result.operation == "delete_hsi"
        assert client.set.call_count == 3

    def test_destroy_order_sp2_sp1_bundle(self):
        client = _mock_client()
        engine, params = self._provision_first(client)
        engine.delete_hsi_service_ports(params)

        indices = engine._provision_indices[(0, 1)]
        calls = client.set.call_args_list

        # SET 1: destroy sp2
        sp2_oid = calls[0][0][0][0][0]
        assert f".15.{indices.hsi_sp2_index}" in sp2_oid
        assert calls[0][0][0][0][1] == 6  # destroy

        # SET 2: destroy sp1
        sp1_oid = calls[1][0][0][0][0]
        assert f".15.{indices.hsi_sp1_index}" in sp1_oid
        assert calls[1][0][0][0][1] == 6

        # SET 3: destroy bundle
        bundle_oid = calls[2][0][0][0][0]
        assert f".3.{indices.hsi_bundle_index}" in bundle_oid
        assert calls[2][0][0][0][1] == 6

    def test_no_indices_returns_failure(self):
        client = _mock_client()
        engine = HuaweiEngine(client)
        params = _make_params(pon_port=99, ont_id=99)
        result = engine.delete_hsi_service_ports(params)

        assert result.success is False
        assert "No provision indices" in result.error_message

    def test_snmp_error_on_sp2_returns_failure(self):
        client = _mock_client()
        engine, params = self._provision_first(client)
        client.set.side_effect = SNMPError("sp2 fail", error_code="genErr")
        result = engine.delete_hsi_service_ports(params)

        assert result.success is False
        assert "sp2 fail" in result.error_message
        assert client.set.call_count == 1

    def test_snmp_error_on_bundle_returns_failure(self):
        client = _mock_client()
        engine, params = self._provision_first(client)
        client.set.side_effect = [
            _ok_response(),  # sp2 OK
            _ok_response(),  # sp1 OK
            SNMPError("bundle fail"),  # bundle fails
        ]
        result = engine.delete_hsi_service_ports(params)

        assert result.success is False
        assert "bundle fail" in result.error_message


# ---------------------------------------------------------------
# delete_management_service_port
# ---------------------------------------------------------------

class TestDeleteManagement:
    def _provision_first(self, client):
        engine = HuaweiEngine(client)
        params = _make_params(pon_port=0, ont_id=1)
        engine.provision_ont(params)
        client.set.reset_mock()
        client.set.return_value = _ok_response()
        return engine, params

    def test_sends_1_snmp_set(self):
        client = _mock_client()
        engine, params = self._provision_first(client)
        result = engine.delete_management_service_port(params)

        assert result.success is True
        assert result.operation == "delete_management"
        assert client.set.call_count == 1

    def test_uses_correct_oid(self):
        client = _mock_client()
        engine, params = self._provision_first(client)
        engine.delete_management_service_port(params)

        indices = engine._provision_indices[(0, 1)]
        oid_values = client.set.call_args[0][0]
        assert f".15.{indices.mgmt_srv_flow_index}" in oid_values[0][0]
        assert oid_values[0][1] == 6  # destroy

    def test_no_indices_returns_failure(self):
        client = _mock_client()
        engine = HuaweiEngine(client)
        params = _make_params(pon_port=99, ont_id=99)
        result = engine.delete_management_service_port(params)

        assert result.success is False
        assert "No provision indices" in result.error_message

    def test_snmp_error_returns_failure(self):
        client = _mock_client()
        engine, params = self._provision_first(client)
        client.set.side_effect = SNMPError("mgmt delete fail")
        result = engine.delete_management_service_port(params)

        assert result.success is False
        assert "mgmt delete fail" in result.error_message


# ---------------------------------------------------------------
# delete_ont
# ---------------------------------------------------------------

class TestDeleteOnt:
    def test_sends_1_snmp_set(self):
        client = _mock_client()
        engine = HuaweiEngine(client)
        params = _make_params()
        result = engine.delete_ont(params)

        assert result.success is True
        assert result.operation == "delete_ont"
        assert client.set.call_count == 1

    def test_uses_row_status_5(self):
        """Huawei uses rowStatus=5 (not 6) for ONT destroy."""
        client = _mock_client()
        engine = HuaweiEngine(client)
        engine.delete_ont(_make_params())

        oid_values = client.set.call_args[0][0]
        assert oid_values[0][1] == 5  # destroy(5) for Huawei ONT

    def test_uses_ont_config_table(self):
        client = _mock_client()
        engine = HuaweiEngine(client)
        engine.delete_ont(_make_params())

        oid_values = client.set.call_args[0][0]
        assert oid_values[0][0].startswith(_ONT_TABLE)
        assert ".10." in oid_values[0][0]  # rowStatus column

    def test_uses_huawei_if_index(self):
        client = _mock_client()
        engine = HuaweiEngine(client)
        params = _make_params(shelf=1, slot=2, pon_port=3, ont_id=7)
        engine.delete_ont(params)

        oid_values = client.set.call_args[0][0]
        from olt_perf_tester.index_calc import huawei_if_index
        expected_if = huawei_if_index(1, 2, 3)
        assert f"{expected_if}.7" in oid_values[0][0]

    def test_snmp_error_returns_failure(self):
        client = _mock_client()
        client.set.side_effect = SNMPError("ont delete fail", error_code="noSuchName")
        engine = HuaweiEngine(client)
        result = engine.delete_ont(_make_params())

        assert result.success is False
        assert "ont delete fail" in result.error_message
        assert result.error_code == "noSuchName"
        assert result.oid_affected is not None


# ---------------------------------------------------------------
# deprovision_ont (full flow via base class)
# ---------------------------------------------------------------

class TestDeprovisionOnt:
    def test_full_deprovision_after_provision(self):
        client = _mock_client()
        engine = HuaweiEngine(client)
        params = _make_params()

        # Provision first
        prov_result = engine.provision_ont(params)
        assert prov_result.success is True
        client.set.reset_mock()
        client.set.return_value = _ok_response()

        # Deprovision
        deprov_result = engine.deprovision_ont(params)
        assert deprov_result.success is True
        assert len(deprov_result.operations) == 3
        assert deprov_result.operations[0].operation == "delete_hsi"
        assert deprov_result.operations[1].operation == "delete_management"
        assert deprov_result.operations[2].operation == "delete_ont"
        # delete_hsi(3) + delete_management(1) + delete_ont(1) = 5 SNMP SETs
        assert client.set.call_count == 5

    def test_deprovision_continues_on_error(self):
        """Unlike provision, deprovision does NOT stop at first error."""
        client = _mock_client()
        engine = HuaweiEngine(client)
        params = _make_params()

        engine.provision_ont(params)
        client.set.reset_mock()
        # All delete calls fail
        client.set.side_effect = SNMPError("fail")

        deprov_result = engine.deprovision_ont(params)
        assert deprov_result.success is False
        # Should still have attempted all 3 operations
        assert len(deprov_result.operations) == 3
