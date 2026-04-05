# Feature: olt-provision-performance, Property 6: Estructura de operaciones SNMP para ZTE
"""
Propiedad 6: Estructura de operaciones SNMP para ZTE.

Para cualquier conjunto válido de OntParams, el motor ZTE debe generar
exactamente 7 SNMP SET calls para el aprovisionamiento completo:
3 SETs para creación de ONT (mgmt table + line profile + service profile),
2 SETs para Management (service port + performance stats),
y 2 SETs para HSI (service port + performance stats).

provision_ont retorna 3 OperationResults (ont_creation, management, hsi).

**Validates: Requirements 4.1, 4.2, 4.3**
"""

from __future__ import annotations

from unittest.mock import MagicMock

from hypothesis import given, settings
from hypothesis import strategies as st

from olt_perf_tester.engines.zte import (
    ZteEngine,
    _ONT_MGMT_TABLE,
    _PERF_STATS_TABLE,
    _PROFILE_TABLE,
    _SRV_PORT_TABLE,
)
from olt_perf_tester.engines.snmp_client import SNMPClient, SNMPResponse
from olt_perf_tester.models import OntParams


# --- Strategies ---

ont_params_strategy = st.builds(
    OntParams,
    shelf=st.integers(min_value=1, max_value=15),
    slot=st.integers(min_value=1, max_value=15),
    pon_port=st.integers(min_value=1, max_value=15),
    ont_id=st.integers(min_value=1, max_value=127),
    serial_number=st.text(
        alphabet=st.sampled_from("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"),
        min_size=12,
        max_size=12,
    ),
    serial_hex=st.binary(min_size=16, max_size=16),
    line_profile=st.text(min_size=1, max_size=20).filter(lambda s: s.strip()),
    service_profile=st.text(min_size=1, max_size=20).filter(lambda s: s.strip()),
    description=st.text(min_size=1, max_size=30).filter(lambda s: s.strip()),
    mgmt_vlan=st.integers(min_value=1, max_value=4094),
    mgmt_user_vlan=st.integers(min_value=1, max_value=4094),
    hsi_vlan=st.integers(min_value=1, max_value=4094),
    hsi_user_vlan=st.integers(min_value=1, max_value=4094),
    traffic_profile_index=st.integers(min_value=1, max_value=255),
    iptv_us_traffic_index=st.integers(min_value=1, max_value=255),
    iptv_ds_traffic_index=st.integers(min_value=1, max_value=255),
    trace_id=st.just("test-trace"),
)


def _ok_response() -> SNMPResponse:
    return SNMPResponse(success=True, var_binds=[], duration_ms=5.0)


def _mock_client() -> MagicMock:
    client = MagicMock(spec=SNMPClient)
    client._timeout = 10.0
    client.set.return_value = _ok_response()
    return client


# --- Tests ---


@settings(max_examples=100)
@given(params=ont_params_strategy)
def test_provision_ont_makes_exactly_7_snmp_set_calls(params: OntParams) -> None:
    """Full provisioning must issue exactly 7 SNMP SET calls.

    3 ONT creation + 2 Management + 2 HSI = 7 SETs.

    **Validates: Requirements 4.1, 4.2, 4.3**
    """
    client = _mock_client()
    engine = ZteEngine(client)

    result = engine.provision_ont(params)

    assert result.success is True
    assert client.set.call_count == 7


@settings(max_examples=100)
@given(params=ont_params_strategy)
def test_provision_ont_returns_3_operation_results(params: OntParams) -> None:
    """provision_ont returns exactly 3 OperationResults: ont_creation, management, hsi.

    **Validates: Requirements 4.1, 4.2, 4.3**
    """
    client = _mock_client()
    engine = ZteEngine(client)

    result = engine.provision_ont(params)

    assert result.success is True
    assert len(result.operations) == 3
    assert result.operations[0].operation == "ont_creation"
    assert result.operations[1].operation == "management"
    assert result.operations[2].operation == "hsi"


@settings(max_examples=100)
@given(params=ont_params_strategy)
def test_first_3_sets_are_ont_creation(params: OntParams) -> None:
    """First 3 SNMP SETs are for ONT creation:
    SET 1: 5 OIDs on ZxAnGponSrvOnuMgmtTable
    SET 2: 2 OIDs on line profile (ZxAnPonSrvOnuSepPrfConfTable)
    SET 3: 2 OIDs on service profile (ZxAnPonSrvOnuSepPrfConfTable)

    **Validates: Requirement 4.1**
    """
    client = _mock_client()
    engine = ZteEngine(client)

    engine.provision_ont(params)

    calls = client.set.call_args_list

    # SET 1: mgmt table – 5 OIDs
    mgmt_oids = calls[0][0][0]
    assert len(mgmt_oids) == 5
    for oid, _, _ in mgmt_oids:
        assert oid.startswith(_ONT_MGMT_TABLE), (
            f"OID {oid} does not start with ONT mgmt table prefix {_ONT_MGMT_TABLE}"
        )

    # SET 2: line profile – 2 OIDs
    line_oids = calls[1][0][0]
    assert len(line_oids) == 2
    for oid, _, _ in line_oids:
        assert oid.startswith(_PROFILE_TABLE), (
            f"OID {oid} does not start with profile table prefix {_PROFILE_TABLE}"
        )

    # SET 3: service profile – 2 OIDs
    srv_oids = calls[2][0][0]
    assert len(srv_oids) == 2
    for oid, _, _ in srv_oids:
        assert oid.startswith(_PROFILE_TABLE), (
            f"OID {oid} does not start with profile table prefix {_PROFILE_TABLE}"
        )


@settings(max_examples=100)
@given(params=ont_params_strategy)
def test_management_sets_are_service_port_and_perf_stats(params: OntParams) -> None:
    """SETs 4-5 are for Management:
    SET 4: 7 OIDs on ZxAnSrvPortConfTable (service port)
    SET 5: 1 OID on ZxAnSrvPortCurrStatsTable (perf stats)

    **Validates: Requirement 4.2**
    """
    client = _mock_client()
    engine = ZteEngine(client)

    engine.provision_ont(params)

    calls = client.set.call_args_list

    # SET 4: service port – 7 OIDs
    port_oids = calls[3][0][0]
    assert len(port_oids) == 7
    for oid, _, _ in port_oids:
        assert oid.startswith(_SRV_PORT_TABLE), (
            f"OID {oid} does not start with srv port table prefix {_SRV_PORT_TABLE}"
        )

    # SET 5: perf stats – 1 OID
    perf_oids = calls[4][0][0]
    assert len(perf_oids) == 1
    for oid, _, _ in perf_oids:
        assert oid.startswith(_PERF_STATS_TABLE), (
            f"OID {oid} does not start with perf stats table prefix {_PERF_STATS_TABLE}"
        )


@settings(max_examples=100)
@given(params=ont_params_strategy)
def test_hsi_sets_are_service_port_and_perf_stats(params: OntParams) -> None:
    """SETs 6-7 are for HSI:
    SET 6: 7 OIDs on ZxAnSrvPortConfTable (service port datos)
    SET 7: 1 OID on ZxAnSrvPortCurrStatsTable (perf stats)

    **Validates: Requirement 4.3**
    """
    client = _mock_client()
    engine = ZteEngine(client)

    engine.provision_ont(params)

    calls = client.set.call_args_list

    # SET 6: HSI service port – 7 OIDs
    hsi_port_oids = calls[5][0][0]
    assert len(hsi_port_oids) == 7
    for oid, _, _ in hsi_port_oids:
        assert oid.startswith(_SRV_PORT_TABLE), (
            f"OID {oid} does not start with srv port table prefix {_SRV_PORT_TABLE}"
        )

    # SET 7: HSI perf stats – 1 OID
    hsi_perf_oids = calls[6][0][0]
    assert len(hsi_perf_oids) == 1
    for oid, _, _ in hsi_perf_oids:
        assert oid.startswith(_PERF_STATS_TABLE), (
            f"OID {oid} does not start with perf stats table prefix {_PERF_STATS_TABLE}"
        )


# Feature: migration-workflow-enhancements, Property 2: Estructura SNMP de desaprovisionamiento ZTE
"""
Propiedad 2: Estructura SNMP de desaprovisionamiento ZTE.

Para cualquier conjunto válido de OntParams, el motor ZTE debe generar
exactamente 5 operaciones SNMP SET de destroy para el desaprovisionamiento
completo:
  1 SET con rowStatus=destroy(6) sobre ZxAnSrvPortCurrStatsTable (OID .50)
    para stats HSI,
  1 SET con rowStatus=destroy(6) sobre ZxAnSrvPortConfTable (OID .50)
    para el service port HSI,
  1 SET con rowStatus=destroy(6) sobre ZxAnSrvPortCurrStatsTable para
    stats Management,
  1 SET con rowStatus=destroy(6) sobre ZxAnSrvPortConfTable para el
    service port Management,
  1 SET con rowStatus=destroy(6) sobre ZxAnGponSrvOnuMgmtTable (OID .50)
    para la ONT.

**Validates: Requirements 3.1, 3.2, 3.3, 10.4**
"""

from olt_perf_tester.index_calc import zte_if_index, zte_srv_port_index


# ZTE-specific constants for index calculation
_ZTE_HSI_SRV_PORT_ID = 1
_ZTE_MGMT_SRV_PORT_ID = 2


@settings(max_examples=100)
@given(params=ont_params_strategy)
def test_deprovision_ont_makes_exactly_5_snmp_set_calls_zte(params: OntParams) -> None:
    """Full ZTE deprovisioning must issue exactly 5 SNMP SET destroy calls.

    2 from delete_hsi (stats + port) + 2 from delete_management (stats + port)
    + 1 from delete_ont = 5.

    **Validates: Requirements 3.1, 3.2, 3.3, 10.4**
    """
    client = _mock_client()
    engine = ZteEngine(client)

    result = engine.deprovision_ont(params)

    assert result.success is True
    assert client.set.call_count == 5


@settings(max_examples=100)
@given(params=ont_params_strategy)
def test_deprovision_oid_structure_and_row_status_zte(params: OntParams) -> None:
    """Verify OID structure and rowStatus=6 for each ZTE deprovisioning call.

    Call 0: HSI stats destroy → _PERF_STATS_TABLE .50.{ifIndex}.{hsi_idx} = 6
    Call 1: HSI port destroy  → _SRV_PORT_TABLE  .50.{ifIndex}.{hsi_idx} = 6
    Call 2: Mgmt stats destroy → _PERF_STATS_TABLE .50.{ifIndex}.{mgmt_idx} = 6
    Call 3: Mgmt port destroy  → _SRV_PORT_TABLE  .50.{ifIndex}.{mgmt_idx} = 6
    Call 4: ONT destroy        → _ONT_MGMT_TABLE  .50.{ifIndex}.{ontId} = 6

    **Validates: Requirements 3.1, 3.2, 3.3, 10.4**
    """
    client = _mock_client()
    engine = ZteEngine(client)

    result = engine.deprovision_ont(params)
    assert result.success is True

    calls = client.set.call_args_list

    # Compute expected indices
    if_index = zte_if_index(params.shelf, params.slot, params.pon_port)
    hsi_idx = zte_srv_port_index(params.ont_id, _ZTE_HSI_SRV_PORT_ID)
    mgmt_idx = zte_srv_port_index(params.ont_id, _ZTE_MGMT_SRV_PORT_ID)
    hsi_suffix = f"{if_index}.{hsi_idx}"
    mgmt_suffix = f"{if_index}.{mgmt_idx}"
    ont_suffix = f"{if_index}.{params.ont_id}"

    # --- Call 0: destroy HSI stats on ZxAnSrvPortCurrStatsTable ---
    hsi_stats_oids = calls[0][0][0]
    assert len(hsi_stats_oids) == 1
    assert hsi_stats_oids[0][0] == f"{_PERF_STATS_TABLE}.50.{hsi_suffix}"
    assert hsi_stats_oids[0][1] == 6  # rowStatus=destroy(6)

    # --- Call 1: destroy HSI port on ZxAnSrvPortConfTable ---
    hsi_port_oids = calls[1][0][0]
    assert len(hsi_port_oids) == 1
    assert hsi_port_oids[0][0] == f"{_SRV_PORT_TABLE}.50.{hsi_suffix}"
    assert hsi_port_oids[0][1] == 6  # rowStatus=destroy(6)

    # --- Call 2: destroy Management stats on ZxAnSrvPortCurrStatsTable ---
    mgmt_stats_oids = calls[2][0][0]
    assert len(mgmt_stats_oids) == 1
    assert mgmt_stats_oids[0][0] == f"{_PERF_STATS_TABLE}.50.{mgmt_suffix}"
    assert mgmt_stats_oids[0][1] == 6  # rowStatus=destroy(6)

    # --- Call 3: destroy Management port on ZxAnSrvPortConfTable ---
    mgmt_port_oids = calls[3][0][0]
    assert len(mgmt_port_oids) == 1
    assert mgmt_port_oids[0][0] == f"{_SRV_PORT_TABLE}.50.{mgmt_suffix}"
    assert mgmt_port_oids[0][1] == 6  # rowStatus=destroy(6)

    # --- Call 4: destroy ONT on ZxAnGponSrvOnuMgmtTable ---
    ont_oids = calls[4][0][0]
    assert len(ont_oids) == 1
    assert ont_oids[0][0] == f"{_ONT_MGMT_TABLE}.50.{ont_suffix}"
    assert ont_oids[0][1] == 6  # rowStatus=destroy(6)


@settings(max_examples=100)
@given(params=ont_params_strategy)
def test_deprovision_order_hsi_management_ont_zte(params: OntParams) -> None:
    """Verify ZTE deprovisioning order: HSI (stats, port) → Management (stats, port) → ONT.

    **Validates: Requirements 3.1, 3.2, 3.3, 10.4**
    """
    client = _mock_client()
    engine = ZteEngine(client)

    result = engine.deprovision_ont(params)
    assert result.success is True

    # 3 OperationResults: delete_hsi, delete_management, delete_ont
    assert len(result.operations) == 3
    assert result.operations[0].operation == "delete_hsi"
    assert result.operations[1].operation == "delete_management"
    assert result.operations[2].operation == "delete_ont"

    calls = client.set.call_args_list

    # Calls 0-1 are HSI (stats on _PERF_STATS_TABLE, port on _SRV_PORT_TABLE)
    assert calls[0][0][0][0][0].startswith(_PERF_STATS_TABLE)
    assert calls[1][0][0][0][0].startswith(_SRV_PORT_TABLE)
    # Calls 2-3 are Management (stats on _PERF_STATS_TABLE, port on _SRV_PORT_TABLE)
    assert calls[2][0][0][0][0].startswith(_PERF_STATS_TABLE)
    assert calls[3][0][0][0][0].startswith(_SRV_PORT_TABLE)
    # Call 4 is ONT on _ONT_MGMT_TABLE
    assert calls[4][0][0][0][0].startswith(_ONT_MGMT_TABLE)
