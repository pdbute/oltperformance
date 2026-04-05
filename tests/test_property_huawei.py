# Feature: olt-provision-performance, Property 5: Estructura de operaciones SNMP para Huawei
"""
Propiedad 5: Estructura de operaciones SNMP para Huawei.

Para cualquier conjunto válido de OntParams, el motor Huawei debe generar
exactamente 5 SNMP SET calls para el aprovisionamiento completo:
1 SET con 8 OIDs para creación de ONT (hwGponDeviceOntConfigInfoTable),
1 SET con 13 OIDs para Management (hwExtSrvFlowTable),
1 SET para bundle HSI (hwExtSrvFlowBundleTable),
y 2 SETs con 15 OIDs cada uno para los service ports HSI con GEM ports 1 y 4.

provision_ont retorna 3 OperationResults (ont_creation, management, hsi).

**Validates: Requirements 3.1, 3.2, 3.3**
"""

from __future__ import annotations

from unittest.mock import MagicMock

from hypothesis import given, settings
from hypothesis import strategies as st

from olt_perf_tester.engines.huawei import (
    HuaweiEngine,
    _BUNDLE_TABLE,
    _ONT_TABLE,
    _SRV_FLOW_TABLE,
)
from olt_perf_tester.engines.snmp_client import SNMPClient, SNMPResponse
from olt_perf_tester.models import OntParams


# --- Strategies ---

ont_params_strategy = st.builds(
    OntParams,
    shelf=st.integers(min_value=0, max_value=15),
    slot=st.integers(min_value=0, max_value=15),
    pon_port=st.integers(min_value=0, max_value=15),
    ont_id=st.integers(min_value=0, max_value=127),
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
def test_provision_ont_makes_exactly_5_snmp_set_calls(params: OntParams) -> None:
    """Full provisioning must issue exactly 5 SNMP SET calls.

    1 ONT creation + 1 Management + 1 bundle + 2 HSI ports = 5 SETs.

    **Validates: Requirements 3.1, 3.2, 3.3**
    """
    client = _mock_client()
    engine = HuaweiEngine(client)

    result = engine.provision_ont(params)

    assert result.success is True
    assert client.set.call_count == 5


@settings(max_examples=100)
@given(params=ont_params_strategy)
def test_provision_ont_returns_3_operation_results(params: OntParams) -> None:
    """provision_ont returns exactly 3 OperationResults: ont_creation, management, hsi.

    **Validates: Requirements 3.1, 3.2, 3.3**
    """
    client = _mock_client()
    engine = HuaweiEngine(client)

    result = engine.provision_ont(params)

    assert result.success is True
    assert len(result.operations) == 3
    assert result.operations[0].operation == "ont_creation"
    assert result.operations[1].operation == "management"
    assert result.operations[2].operation == "hsi"


@settings(max_examples=100)
@given(params=ont_params_strategy)
def test_first_set_has_8_oids_on_ont_table(params: OntParams) -> None:
    """First SNMP SET must have 8 OIDs on hwGponDeviceOntConfigInfoTable.

    **Validates: Requirements 3.1**
    """
    client = _mock_client()
    engine = HuaweiEngine(client)

    engine.provision_ont(params)

    first_call_oids = client.set.call_args_list[0][0][0]
    assert len(first_call_oids) == 8
    for oid, _, _ in first_call_oids:
        assert oid.startswith(_ONT_TABLE), (
            f"OID {oid} does not start with ONT table prefix {_ONT_TABLE}"
        )


@settings(max_examples=100)
@given(params=ont_params_strategy)
def test_second_set_has_13_oids_on_srv_flow_table(params: OntParams) -> None:
    """Second SNMP SET must have 13 OIDs on hwExtSrvFlowTable.

    **Validates: Requirements 3.2**
    """
    client = _mock_client()
    engine = HuaweiEngine(client)

    engine.provision_ont(params)

    second_call_oids = client.set.call_args_list[1][0][0]
    assert len(second_call_oids) == 13
    for oid, _, _ in second_call_oids:
        assert oid.startswith(_SRV_FLOW_TABLE), (
            f"OID {oid} does not start with SRV_FLOW table prefix {_SRV_FLOW_TABLE}"
        )


@settings(max_examples=100)
@given(params=ont_params_strategy)
def test_third_set_is_bundle_on_bundle_table(params: OntParams) -> None:
    """Third SNMP SET must be bundle creation on hwExtSrvFlowBundleTable.

    **Validates: Requirements 3.3**
    """
    client = _mock_client()
    engine = HuaweiEngine(client)

    engine.provision_ont(params)

    bundle_call_oids = client.set.call_args_list[2][0][0]
    assert len(bundle_call_oids) == 1
    assert bundle_call_oids[0][0].startswith(_BUNDLE_TABLE), (
        f"Bundle OID {bundle_call_oids[0][0]} does not start with {_BUNDLE_TABLE}"
    )
    # rowStatus = createAndGo (6)
    assert bundle_call_oids[0][1] == 6


@settings(max_examples=100)
@given(params=ont_params_strategy)
def test_fourth_set_has_15_oids_gem1_cos0(params: OntParams) -> None:
    """Fourth SNMP SET: HSI port 1 with 15 OIDs, GEM=1, cos=0.

    **Validates: Requirements 3.3**
    """
    client = _mock_client()
    engine = HuaweiEngine(client)

    engine.provision_ont(params)

    port1_oids = client.set.call_args_list[3][0][0]
    assert len(port1_oids) == 15

    # All OIDs on SRV_FLOW_TABLE
    for oid, _, _ in port1_oids:
        assert oid.startswith(_SRV_FLOW_TABLE)

    # gemPort = 1 (index 4 in the 15-OID list)
    assert port1_oids[4][1] == 1
    # cos = 0 (index 12 in the 15-OID list)
    assert port1_oids[12][1] == 0


@settings(max_examples=100)
@given(params=ont_params_strategy)
def test_fifth_set_has_15_oids_gem4_cos2(params: OntParams) -> None:
    """Fifth SNMP SET: HSI port 2 with 15 OIDs, GEM=4, cos=2.

    **Validates: Requirements 3.3**
    """
    client = _mock_client()
    engine = HuaweiEngine(client)

    engine.provision_ont(params)

    port2_oids = client.set.call_args_list[4][0][0]
    assert len(port2_oids) == 15

    # All OIDs on SRV_FLOW_TABLE
    for oid, _, _ in port2_oids:
        assert oid.startswith(_SRV_FLOW_TABLE)

    # gemPort = 4 (index 4 in the 15-OID list)
    assert port2_oids[4][1] == 4
    # cos = 2 (index 12 in the 15-OID list)
    assert port2_oids[12][1] == 2


# Feature: migration-workflow-enhancements, Property 1: Estructura SNMP de desaprovisionamiento Huawei
"""
Propiedad 1: Estructura SNMP de desaprovisionamiento Huawei.

Para cualquier conjunto válido de OntParams y sus índices de aprovisionamiento
asociados, el motor Huawei debe generar exactamente 5 operaciones SNMP SET de
destroy para el desaprovisionamiento completo:
  2 SETs con rowStatus=destroy(6) sobre hwExtSrvFlowTable (OID .15) para los
    service ports HSI (sp2 primero, sp1 después),
  1 SET con rowStatus=destroy(6) sobre hwExtSrvFlowBundleTable (OID .3) para
    el bundle,
  1 SET con rowStatus=destroy(6) sobre hwExtSrvFlowTable para el service port
    Management,
  1 SET con rowStatus=destroy(5) sobre hwGponDeviceOntConfigInfoTable (OID .10)
    para la ONT.

**Validates: Requirements 2.1, 2.2, 2.3, 10.3**
"""


@settings(max_examples=100)
@given(params=ont_params_strategy)
def test_deprovision_ont_makes_exactly_5_snmp_set_calls(params: OntParams) -> None:
    """Full deprovisioning must issue exactly 5 SNMP SET destroy calls.

    3 from delete_hsi (sp2 + sp1 + bundle) + 1 from delete_management + 1 from delete_ont = 5.

    **Validates: Requirements 2.1, 2.2, 2.3, 10.3**
    """
    client = _mock_client()
    engine = HuaweiEngine(client)

    # Provision first to populate _provision_indices
    prov = engine.provision_ont(params)
    assert prov.success is True

    # Reset mock and call deprovision
    client.set.reset_mock()
    client.set.return_value = _ok_response()

    result = engine.deprovision_ont(params)

    assert result.success is True
    assert client.set.call_count == 5


@settings(max_examples=100)
@given(params=ont_params_strategy)
def test_deprovision_oid_structure_and_row_status(params: OntParams) -> None:
    """Verify OID structure and rowStatus values for each deprovisioning call.

    Call 0: HSI sp2 destroy → _SRV_FLOW_TABLE .15.{sp2_idx} = 6
    Call 1: HSI sp1 destroy → _SRV_FLOW_TABLE .15.{sp1_idx} = 6
    Call 2: HSI bundle destroy → _BUNDLE_TABLE .3.{bundle_idx} = 6
    Call 3: Management destroy → _SRV_FLOW_TABLE .15.{mgmt_idx} = 6
    Call 4: ONT destroy → _ONT_TABLE .10.{suffix} = 5

    **Validates: Requirements 2.1, 2.2, 2.3, 10.3**
    """
    client = _mock_client()
    engine = HuaweiEngine(client)

    prov = engine.provision_ont(params)
    assert prov.success is True

    # Capture indices stored during provisioning
    key = (params.pon_port, params.ont_id)
    indices = engine._provision_indices[key]

    client.set.reset_mock()
    client.set.return_value = _ok_response()

    result = engine.deprovision_ont(params)
    assert result.success is True

    calls = client.set.call_args_list

    # --- Call 0: destroy HSI sp2 on hwExtSrvFlowTable ---
    sp2_oids = calls[0][0][0]
    assert len(sp2_oids) == 1
    assert sp2_oids[0][0].startswith(_SRV_FLOW_TABLE)
    assert f".15.{indices.hsi_sp2_index}" in sp2_oids[0][0]
    assert sp2_oids[0][1] == 6  # rowStatus=destroy(6)

    # --- Call 1: destroy HSI sp1 on hwExtSrvFlowTable ---
    sp1_oids = calls[1][0][0]
    assert len(sp1_oids) == 1
    assert sp1_oids[0][0].startswith(_SRV_FLOW_TABLE)
    assert f".15.{indices.hsi_sp1_index}" in sp1_oids[0][0]
    assert sp1_oids[0][1] == 6  # rowStatus=destroy(6)

    # --- Call 2: destroy HSI bundle on hwExtSrvFlowBundleTable ---
    bundle_oids = calls[2][0][0]
    assert len(bundle_oids) == 1
    assert bundle_oids[0][0].startswith(_BUNDLE_TABLE)
    assert f".3.{indices.hsi_bundle_index}" in bundle_oids[0][0]
    assert bundle_oids[0][1] == 6  # rowStatus=destroy(6)

    # --- Call 3: destroy Management on hwExtSrvFlowTable ---
    mgmt_oids = calls[3][0][0]
    assert len(mgmt_oids) == 1
    assert mgmt_oids[0][0].startswith(_SRV_FLOW_TABLE)
    assert f".15.{indices.mgmt_srv_flow_index}" in mgmt_oids[0][0]
    assert mgmt_oids[0][1] == 6  # rowStatus=destroy(6)

    # --- Call 4: destroy ONT on hwGponDeviceOntConfigInfoTable ---
    ont_oids = calls[4][0][0]
    assert len(ont_oids) == 1
    assert ont_oids[0][0].startswith(_ONT_TABLE)
    assert ".10." in ont_oids[0][0]  # rowStatus column
    assert ont_oids[0][1] == 5  # Huawei ONT uses rowStatus=destroy(5)


@settings(max_examples=100)
@given(params=ont_params_strategy)
def test_deprovision_order_hsi_management_ont(params: OntParams) -> None:
    """Verify deprovisioning order: HSI (sp2, sp1, bundle) → Management → ONT.

    **Validates: Requirements 2.1, 2.2, 2.3, 10.3**
    """
    client = _mock_client()
    engine = HuaweiEngine(client)

    prov = engine.provision_ont(params)
    assert prov.success is True

    client.set.reset_mock()
    client.set.return_value = _ok_response()

    result = engine.deprovision_ont(params)
    assert result.success is True
    assert len(result.operations) == 3

    # Operation order: delete_hsi → delete_management → delete_ont
    assert result.operations[0].operation == "delete_hsi"
    assert result.operations[1].operation == "delete_management"
    assert result.operations[2].operation == "delete_ont"

    calls = client.set.call_args_list

    # First 3 calls are HSI (sp2, sp1, bundle) - all from delete_hsi
    # Calls 0,1 target _SRV_FLOW_TABLE (service ports)
    assert calls[0][0][0][0][0].startswith(_SRV_FLOW_TABLE)
    assert calls[1][0][0][0][0].startswith(_SRV_FLOW_TABLE)
    # Call 2 targets _BUNDLE_TABLE
    assert calls[2][0][0][0][0].startswith(_BUNDLE_TABLE)
    # Call 3 is Management on _SRV_FLOW_TABLE
    assert calls[3][0][0][0][0].startswith(_SRV_FLOW_TABLE)
    # Call 4 is ONT on _ONT_TABLE
    assert calls[4][0][0][0][0].startswith(_ONT_TABLE)
