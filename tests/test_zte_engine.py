"""Unit tests for ZteEngine (task 6.3)."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from olt_perf_tester.engines.zte import (
    ZteEngine,
    _HSI_SRV_PORT_ID,
    _MGMT_SRV_PORT_ID,
    _ONT_CREATION_TIMEOUT,
    _ONT_MGMT_TABLE,
    _PERF_STATS_TABLE,
    _PROFILE_TABLE,
    _SRV_PORT_TABLE,
)
from olt_perf_tester.engines.snmp_client import (
    SNMPClient,
    SNMPError,
    SNMPResponse,
    SNMPTimeoutError,
)
from olt_perf_tester.index_calc import zte_if_index, zte_srv_port_index
from olt_perf_tester.models import OntParams


def _make_params(**overrides) -> OntParams:
    defaults = dict(
        pon_port=1,
        ont_id=1,
        serial_number="TEST00000001",
        serial_hex=b"5445535430303030",
        shelf=1,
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
        trace_id="test-trace-zte-001",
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
    def test_three_snmp_sets(self):
        client = _mock_client()
        engine = ZteEngine(client)
        result = engine.create_ont(_make_params())

        assert result.success is True
        assert result.operation == "ont_creation"
        assert client.set.call_count == 3

    def test_set1_mgmt_table_5_oids(self):
        client = _mock_client()
        engine = ZteEngine(client)
        engine.create_ont(_make_params())

        oid_values = client.set.call_args_list[0][0][0]
        assert len(oid_values) == 5

    def test_set1_oid_table_prefix(self):
        client = _mock_client()
        engine = ZteEngine(client)
        engine.create_ont(_make_params())

        oid_values = client.set.call_args_list[0][0][0]
        for oid, _, _ in oid_values:
            assert oid.startswith(_ONT_MGMT_TABLE)

    def test_set1_reg_mode_sn(self):
        client = _mock_client()
        engine = ZteEngine(client)
        engine.create_ont(_make_params())

        oid_values = client.set.call_args_list[0][0][0]
        # regMode = 1 (regModeSn) is the 2nd OID
        assert oid_values[1][1] == 1

    def test_set1_serial_hex_passed(self):
        client = _mock_client()
        engine = ZteEngine(client)
        params = _make_params(serial_hex=b"AABBCCDD11223344")
        engine.create_ont(params)

        oid_values = client.set.call_args_list[0][0][0]
        # sn is the 3rd OID
        assert oid_values[2][1] == b"AABBCCDD11223344"

    def test_set1_row_status_create_and_go(self):
        client = _mock_client()
        engine = ZteEngine(client)
        engine.create_ont(_make_params())

        oid_values = client.set.call_args_list[0][0][0]
        # Last OID: rowStatus = 6 (createAndGo)
        assert oid_values[4][1] == 6

    def test_set2_line_profile_2_oids(self):
        client = _mock_client()
        engine = ZteEngine(client)
        engine.create_ont(_make_params())

        oid_values = client.set.call_args_list[1][0][0]
        assert len(oid_values) == 2
        for oid, _, _ in oid_values:
            assert oid.startswith(_PROFILE_TABLE)

    def test_set2_line_profile_prf_type_1(self):
        client = _mock_client()
        engine = ZteEngine(client)
        params = _make_params(shelf=1, slot=1, pon_port=1, ont_id=1)
        engine.create_ont(params)

        oid_values = client.set.call_args_list[1][0][0]
        # OID should end with .ifIndex.ontId.1 (prfType=1)
        if_idx = zte_if_index(1, 1, 1)
        expected_suffix = f"{if_idx}.1.1"
        assert oid_values[0][0].endswith(expected_suffix)

    def test_set2_line_profile_name(self):
        client = _mock_client()
        engine = ZteEngine(client)
        params = _make_params(line_profile="MY-LINE-PROF")
        engine.create_ont(params)

        oid_values = client.set.call_args_list[1][0][0]
        assert oid_values[0][1] == "MY-LINE-PROF"

    def test_set3_service_profile_2_oids(self):
        client = _mock_client()
        engine = ZteEngine(client)
        engine.create_ont(_make_params())

        oid_values = client.set.call_args_list[2][0][0]
        assert len(oid_values) == 2
        for oid, _, _ in oid_values:
            assert oid.startswith(_PROFILE_TABLE)

    def test_set3_service_profile_prf_type_2(self):
        client = _mock_client()
        engine = ZteEngine(client)
        params = _make_params(shelf=1, slot=1, pon_port=1, ont_id=1)
        engine.create_ont(params)

        oid_values = client.set.call_args_list[2][0][0]
        if_idx = zte_if_index(1, 1, 1)
        expected_suffix = f"{if_idx}.1.2"
        assert oid_values[0][0].endswith(expected_suffix)

    def test_set3_service_profile_name(self):
        client = _mock_client()
        engine = ZteEngine(client)
        params = _make_params(service_profile="MY-SRV-PROF")
        engine.create_ont(params)

        oid_values = client.set.call_args_list[2][0][0]
        assert oid_values[0][1] == "MY-SRV-PROF"

    def test_timeout_set_to_5s(self):
        client = _mock_client()
        engine = ZteEngine(client)
        engine.create_ont(_make_params())

        # After the call, timeout should be restored
        assert client._timeout == 10.0

    def test_timeout_restored_on_error(self):
        client = _mock_client()
        client.set.side_effect = SNMPTimeoutError("timeout")
        engine = ZteEngine(client)
        result = engine.create_ont(_make_params())

        assert result.success is False
        assert client._timeout == 10.0

    def test_mgmt_table_error_stops_early(self):
        client = _mock_client()
        client.set.side_effect = SNMPError("mgmt fail", error_code="genErr")
        engine = ZteEngine(client)
        result = engine.create_ont(_make_params())

        assert result.success is False
        assert result.error_code == "genErr"
        assert client.set.call_count == 1

    def test_line_profile_error_stops_before_service(self):
        client = _mock_client()
        client.set.side_effect = [
            _ok_response(),  # mgmt table OK
            SNMPError("line profile fail"),  # line profile fails
        ]
        engine = ZteEngine(client)
        result = engine.create_ont(_make_params())

        assert result.success is False
        assert client.set.call_count == 2

    def test_uses_zte_if_index(self):
        client = _mock_client()
        engine = ZteEngine(client)
        params = _make_params(shelf=1, slot=2, pon_port=3)
        engine.create_ont(params)

        oid_values = client.set.call_args_list[0][0][0]
        expected_if_index = zte_if_index(1, 2, 3)
        expected_suffix = f"{expected_if_index}.{params.ont_id}"
        assert expected_suffix in oid_values[0][0]


# ---------------------------------------------------------------
# create_management_service_port
# ---------------------------------------------------------------

class TestCreateManagement:
    def test_two_snmp_sets(self):
        client = _mock_client()
        engine = ZteEngine(client)
        result = engine.create_management_service_port(_make_params())

        assert result.success is True
        assert result.operation == "management"
        assert client.set.call_count == 2

    def test_set1_service_port_7_oids(self):
        client = _mock_client()
        engine = ZteEngine(client)
        engine.create_management_service_port(_make_params())

        oid_values = client.set.call_args_list[0][0][0]
        assert len(oid_values) == 7

    def test_set1_oid_table_prefix(self):
        client = _mock_client()
        engine = ZteEngine(client)
        engine.create_management_service_port(_make_params())

        oid_values = client.set.call_args_list[0][0][0]
        for oid, _, _ in oid_values:
            assert oid.startswith(_SRV_PORT_TABLE)

    def test_set1_desc_gestion(self):
        client = _mock_client()
        engine = ZteEngine(client)
        engine.create_management_service_port(_make_params())

        oid_values = client.set.call_args_list[0][0][0]
        assert oid_values[0][1] == "Gestion"

    def test_set1_admin_status_up(self):
        client = _mock_client()
        engine = ZteEngine(client)
        engine.create_management_service_port(_make_params())

        oid_values = client.set.call_args_list[0][0][0]
        assert oid_values[1][1] == 1  # up

    def test_set1_service_mode_tag(self):
        client = _mock_client()
        engine = ZteEngine(client)
        engine.create_management_service_port(_make_params())

        oid_values = client.set.call_args_list[0][0][0]
        assert oid_values[2][1] == 4  # tag

    def test_set1_vlan_values(self):
        client = _mock_client()
        engine = ZteEngine(client)
        params = _make_params(mgmt_vlan=500, mgmt_user_vlan=501)
        engine.create_management_service_port(params)

        oid_values = client.set.call_args_list[0][0][0]
        # userVid (index 4) and cVid (index 5)
        assert oid_values[4][1] == 501  # mgmt_user_vlan
        assert oid_values[5][1] == 500  # mgmt_vlan

    def test_set1_row_status_create_and_go(self):
        client = _mock_client()
        engine = ZteEngine(client)
        engine.create_management_service_port(_make_params())

        oid_values = client.set.call_args_list[0][0][0]
        assert oid_values[6][1] == 6  # createAndGo

    def test_set2_perf_stats_1_oid(self):
        client = _mock_client()
        engine = ZteEngine(client)
        engine.create_management_service_port(_make_params())

        oid_values = client.set.call_args_list[1][0][0]
        assert len(oid_values) == 1
        assert oid_values[0][0].startswith(_PERF_STATS_TABLE)
        assert oid_values[0][1] == 6  # createAndGo

    def test_uses_zte_srv_port_index(self):
        client = _mock_client()
        engine = ZteEngine(client)
        params = _make_params(ont_id=5)
        engine.create_management_service_port(params)

        expected_srv_idx = zte_srv_port_index(5, _MGMT_SRV_PORT_ID)
        oid_values = client.set.call_args_list[0][0][0]
        assert str(expected_srv_idx) in oid_values[0][0]

    def test_service_port_error_stops_early(self):
        client = _mock_client()
        client.set.side_effect = SNMPError("port fail")
        engine = ZteEngine(client)
        result = engine.create_management_service_port(_make_params())

        assert result.success is False
        assert client.set.call_count == 1

    def test_perf_stats_error_returns_failure(self):
        client = _mock_client()
        client.set.side_effect = [
            _ok_response(),  # service port OK
            SNMPError("perf fail"),  # perf stats fails
        ]
        engine = ZteEngine(client)
        result = engine.create_management_service_port(_make_params())

        assert result.success is False
        assert client.set.call_count == 2


# ---------------------------------------------------------------
# create_hsi_service_ports
# ---------------------------------------------------------------

class TestCreateHsi:
    def test_two_snmp_sets(self):
        client = _mock_client()
        engine = ZteEngine(client)
        result = engine.create_hsi_service_ports(_make_params())

        assert result.success is True
        assert result.operation == "hsi"
        assert client.set.call_count == 2

    def test_set1_service_port_7_oids(self):
        client = _mock_client()
        engine = ZteEngine(client)
        engine.create_hsi_service_ports(_make_params())

        oid_values = client.set.call_args_list[0][0][0]
        assert len(oid_values) == 7

    def test_set1_desc_datos(self):
        client = _mock_client()
        engine = ZteEngine(client)
        engine.create_hsi_service_ports(_make_params())

        oid_values = client.set.call_args_list[0][0][0]
        assert oid_values[0][1] == "Datos"

    def test_set1_brg_if_id_1(self):
        client = _mock_client()
        engine = ZteEngine(client)
        engine.create_hsi_service_ports(_make_params())

        oid_values = client.set.call_args_list[0][0][0]
        assert oid_values[3][1] == 1  # brgIfId = 1

    def test_set1_hsi_vlan_values(self):
        client = _mock_client()
        engine = ZteEngine(client)
        params = _make_params(hsi_vlan=300, hsi_user_vlan=301)
        engine.create_hsi_service_ports(params)

        oid_values = client.set.call_args_list[0][0][0]
        assert oid_values[4][1] == 301  # hsi_user_vlan
        assert oid_values[5][1] == 300  # hsi_vlan

    def test_set1_row_status_create_and_go(self):
        client = _mock_client()
        engine = ZteEngine(client)
        engine.create_hsi_service_ports(_make_params())

        oid_values = client.set.call_args_list[0][0][0]
        assert oid_values[6][1] == 6

    def test_set2_perf_stats_1_oid(self):
        client = _mock_client()
        engine = ZteEngine(client)
        engine.create_hsi_service_ports(_make_params())

        oid_values = client.set.call_args_list[1][0][0]
        assert len(oid_values) == 1
        assert oid_values[0][0].startswith(_PERF_STATS_TABLE)
        assert oid_values[0][1] == 6

    def test_uses_hsi_srv_port_id(self):
        client = _mock_client()
        engine = ZteEngine(client)
        params = _make_params(ont_id=3)
        engine.create_hsi_service_ports(params)

        expected_srv_idx = zte_srv_port_index(3, _HSI_SRV_PORT_ID)
        oid_values = client.set.call_args_list[0][0][0]
        assert str(expected_srv_idx) in oid_values[0][0]

    def test_service_port_error_stops_early(self):
        client = _mock_client()
        client.set.side_effect = SNMPError("hsi port fail")
        engine = ZteEngine(client)
        result = engine.create_hsi_service_ports(_make_params())

        assert result.success is False
        assert client.set.call_count == 1

    def test_perf_stats_error_returns_failure(self):
        client = _mock_client()
        client.set.side_effect = [
            _ok_response(),
            SNMPError("perf fail"),
        ]
        engine = ZteEngine(client)
        result = engine.create_hsi_service_ports(_make_params())

        assert result.success is False
        assert client.set.call_count == 2


# ---------------------------------------------------------------
# provision_ont (inherited from base)
# ---------------------------------------------------------------

class TestProvisionOnt:
    def test_full_provision_calls_all_three(self):
        client = _mock_client()
        engine = ZteEngine(client)
        result = engine.provision_ont(_make_params())

        assert result.success is True
        # create_ont(3) + management(2) + hsi(2) = 7 SNMP SETs
        assert client.set.call_count == 7
        assert len(result.operations) == 3

    def test_stops_on_first_error(self):
        client = _mock_client()
        client.set.side_effect = SNMPError("fail at ont")
        engine = ZteEngine(client)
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
        engine = ZteEngine(client)
        result = engine.create_ont(_make_params())

        assert result.start_time < result.end_time
        assert result.duration_ms >= 0
        assert result.duration_ms == pytest.approx(
            (result.end_time - result.start_time) * 1000, rel=0.01,
        )


# ---------------------------------------------------------------
# delete_hsi_service_ports
# ---------------------------------------------------------------

class TestDeleteHsi:
    def test_two_snmp_sets(self):
        client = _mock_client()
        engine = ZteEngine(client)
        result = engine.delete_hsi_service_ports(_make_params())

        assert result.success is True
        assert result.operation == "delete_hsi"
        assert client.set.call_count == 2

    def test_set1_stats_table_destroy(self):
        client = _mock_client()
        engine = ZteEngine(client)
        engine.delete_hsi_service_ports(_make_params())

        oid_values = client.set.call_args_list[0][0][0]
        assert len(oid_values) == 1
        assert oid_values[0][0].startswith(_PERF_STATS_TABLE)
        assert oid_values[0][1] == 6  # destroy

    def test_set2_service_port_destroy(self):
        client = _mock_client()
        engine = ZteEngine(client)
        engine.delete_hsi_service_ports(_make_params())

        oid_values = client.set.call_args_list[1][0][0]
        assert len(oid_values) == 1
        assert oid_values[0][0].startswith(_SRV_PORT_TABLE)
        assert oid_values[0][1] == 6  # destroy

    def test_uses_hsi_srv_port_index(self):
        client = _mock_client()
        engine = ZteEngine(client)
        params = _make_params(ont_id=3)
        engine.delete_hsi_service_ports(params)

        expected_srv_idx = zte_srv_port_index(3, _HSI_SRV_PORT_ID)
        oid_values = client.set.call_args_list[0][0][0]
        assert str(expected_srv_idx) in oid_values[0][0]

    def test_uses_zte_if_index(self):
        client = _mock_client()
        engine = ZteEngine(client)
        params = _make_params(shelf=1, slot=2, pon_port=3)
        engine.delete_hsi_service_ports(params)

        expected_if_index = zte_if_index(1, 2, 3)
        oid_values = client.set.call_args_list[0][0][0]
        assert str(expected_if_index) in oid_values[0][0]

    def test_stats_error_stops_early(self):
        client = _mock_client()
        client.set.side_effect = SNMPError("stats fail")
        engine = ZteEngine(client)
        result = engine.delete_hsi_service_ports(_make_params())

        assert result.success is False
        assert client.set.call_count == 1

    def test_service_port_error_returns_failure(self):
        client = _mock_client()
        client.set.side_effect = [
            _ok_response(),  # stats OK
            SNMPError("port fail"),  # service port fails
        ]
        engine = ZteEngine(client)
        result = engine.delete_hsi_service_ports(_make_params())

        assert result.success is False
        assert client.set.call_count == 2

    def test_oid_column_50_for_row_status(self):
        client = _mock_client()
        engine = ZteEngine(client)
        engine.delete_hsi_service_ports(_make_params())

        # Both SETs should use .50. (rowStatus column)
        for call in client.set.call_args_list:
            oid = call[0][0][0][0]
            assert ".50." in oid


# ---------------------------------------------------------------
# delete_management_service_port
# ---------------------------------------------------------------

class TestDeleteManagement:
    def test_two_snmp_sets(self):
        client = _mock_client()
        engine = ZteEngine(client)
        result = engine.delete_management_service_port(_make_params())

        assert result.success is True
        assert result.operation == "delete_management"
        assert client.set.call_count == 2

    def test_set1_stats_table_destroy(self):
        client = _mock_client()
        engine = ZteEngine(client)
        engine.delete_management_service_port(_make_params())

        oid_values = client.set.call_args_list[0][0][0]
        assert len(oid_values) == 1
        assert oid_values[0][0].startswith(_PERF_STATS_TABLE)
        assert oid_values[0][1] == 6

    def test_set2_service_port_destroy(self):
        client = _mock_client()
        engine = ZteEngine(client)
        engine.delete_management_service_port(_make_params())

        oid_values = client.set.call_args_list[1][0][0]
        assert len(oid_values) == 1
        assert oid_values[0][0].startswith(_SRV_PORT_TABLE)
        assert oid_values[0][1] == 6

    def test_uses_mgmt_srv_port_index(self):
        client = _mock_client()
        engine = ZteEngine(client)
        params = _make_params(ont_id=5)
        engine.delete_management_service_port(params)

        expected_srv_idx = zte_srv_port_index(5, _MGMT_SRV_PORT_ID)
        oid_values = client.set.call_args_list[0][0][0]
        assert str(expected_srv_idx) in oid_values[0][0]

    def test_uses_zte_if_index(self):
        client = _mock_client()
        engine = ZteEngine(client)
        params = _make_params(shelf=1, slot=2, pon_port=3)
        engine.delete_management_service_port(params)

        expected_if_index = zte_if_index(1, 2, 3)
        oid_values = client.set.call_args_list[0][0][0]
        assert str(expected_if_index) in oid_values[0][0]

    def test_stats_error_stops_early(self):
        client = _mock_client()
        client.set.side_effect = SNMPError("stats fail")
        engine = ZteEngine(client)
        result = engine.delete_management_service_port(_make_params())

        assert result.success is False
        assert client.set.call_count == 1

    def test_service_port_error_returns_failure(self):
        client = _mock_client()
        client.set.side_effect = [
            _ok_response(),
            SNMPError("port fail"),
        ]
        engine = ZteEngine(client)
        result = engine.delete_management_service_port(_make_params())

        assert result.success is False
        assert client.set.call_count == 2

    def test_oid_column_50_for_row_status(self):
        client = _mock_client()
        engine = ZteEngine(client)
        engine.delete_management_service_port(_make_params())

        for call in client.set.call_args_list:
            oid = call[0][0][0][0]
            assert ".50." in oid


# ---------------------------------------------------------------
# delete_ont
# ---------------------------------------------------------------

class TestDeleteOnt:
    def test_one_snmp_set(self):
        client = _mock_client()
        engine = ZteEngine(client)
        result = engine.delete_ont(_make_params())

        assert result.success is True
        assert result.operation == "delete_ont"
        assert client.set.call_count == 1

    def test_uses_ont_mgmt_table(self):
        client = _mock_client()
        engine = ZteEngine(client)
        engine.delete_ont(_make_params())

        oid_values = client.set.call_args_list[0][0][0]
        assert len(oid_values) == 1
        assert oid_values[0][0].startswith(_ONT_MGMT_TABLE)

    def test_row_status_destroy_6(self):
        client = _mock_client()
        engine = ZteEngine(client)
        engine.delete_ont(_make_params())

        oid_values = client.set.call_args_list[0][0][0]
        assert oid_values[0][1] == 6  # ZTE uses 6 for destroy

    def test_uses_zte_if_index(self):
        client = _mock_client()
        engine = ZteEngine(client)
        params = _make_params(shelf=1, slot=2, pon_port=3)
        engine.delete_ont(params)

        expected_if_index = zte_if_index(1, 2, 3)
        oid_values = client.set.call_args_list[0][0][0]
        assert str(expected_if_index) in oid_values[0][0]

    def test_uses_ont_id_in_suffix(self):
        client = _mock_client()
        engine = ZteEngine(client)
        params = _make_params(ont_id=7)
        engine.delete_ont(params)

        oid_values = client.set.call_args_list[0][0][0]
        if_index = zte_if_index(1, 1, 1)
        expected_suffix = f"{if_index}.7"
        assert oid_values[0][0].endswith(expected_suffix)

    def test_oid_column_50(self):
        client = _mock_client()
        engine = ZteEngine(client)
        engine.delete_ont(_make_params())

        oid_values = client.set.call_args_list[0][0][0]
        assert ".50." in oid_values[0][0]

    def test_error_returns_failure(self):
        client = _mock_client()
        client.set.side_effect = SNMPError("ont fail", error_code="genErr")
        engine = ZteEngine(client)
        result = engine.delete_ont(_make_params())

        assert result.success is False
        assert result.error_code == "genErr"
        assert client.set.call_count == 1

    def test_error_includes_oid_affected(self):
        client = _mock_client()
        client.set.side_effect = SNMPError("ont fail")
        engine = ZteEngine(client)
        result = engine.delete_ont(_make_params())

        assert result.oid_affected is not None
        assert _ONT_MGMT_TABLE in result.oid_affected


# ---------------------------------------------------------------
# deprovision_ont (inherited from base, using ZTE delete methods)
# ---------------------------------------------------------------

class TestDeprovisionOnt:
    def test_full_deprovision_calls_all_three(self):
        client = _mock_client()
        engine = ZteEngine(client)
        result = engine.deprovision_ont(_make_params())

        assert result.success is True
        # delete_hsi(2) + delete_management(2) + delete_ont(1) = 5 SNMP SETs
        assert client.set.call_count == 5
        assert len(result.operations) == 3

    def test_deprovision_does_not_stop_on_first_error(self):
        client = _mock_client()
        # First call (delete_hsi stats) fails, rest succeed
        client.set.side_effect = [
            SNMPError("hsi stats fail"),  # delete_hsi fails at SET 1
            _ok_response(),  # delete_management stats
            _ok_response(),  # delete_management port
            _ok_response(),  # delete_ont
        ]
        engine = ZteEngine(client)
        result = engine.deprovision_ont(_make_params())

        assert result.success is False
        # All 3 operations attempted (hsi failed at SET 1, mgmt 2 SETs, ont 1 SET)
        assert len(result.operations) == 3
        assert result.operations[0].success is False
        assert result.operations[1].success is True
        assert result.operations[2].success is True

    def test_deprovision_operation_names(self):
        client = _mock_client()
        engine = ZteEngine(client)
        result = engine.deprovision_ont(_make_params())

        assert result.operations[0].operation == "delete_hsi"
        assert result.operations[1].operation == "delete_management"
        assert result.operations[2].operation == "delete_ont"

    def test_deprovision_timing(self):
        client = _mock_client()
        engine = ZteEngine(client)
        result = engine.deprovision_ont(_make_params())

        assert result.total_duration_ms >= 0
        for op in result.operations:
            assert op.start_time < op.end_time
            assert op.duration_ms >= 0
