# Feature: migration-workflow-enhancements, Property 3: Orden inverso de operaciones de desaprovisionamiento
"""
Propiedad 3: Orden inverso de operaciones de desaprovisionamiento.

Para cualquier DeprovisionResult generado por cualquier motor (Huawei o ZTE),
la lista de operaciones debe seguir el orden inverso al aprovisionamiento:
las operaciones delete_hsi deben aparecer antes que delete_management,
y delete_management antes que delete_ont.

**Validates: Requirements 2.4, 3.4, 10.2**
"""

from __future__ import annotations

from unittest.mock import MagicMock

from hypothesis import given, settings
from hypothesis import strategies as st

from olt_perf_tester.engines.huawei import HuaweiEngine
from olt_perf_tester.engines.snmp_client import SNMPClient, SNMPResponse
from olt_perf_tester.engines.zte import ZteEngine
from olt_perf_tester.models import OntParams


# --- Strategies ---

_common_fields = dict(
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

# Huawei allows shelf/slot/pon_port/ont_id starting from 0
huawei_ont_params_strategy = st.builds(
    OntParams,
    shelf=st.integers(min_value=0, max_value=15),
    slot=st.integers(min_value=0, max_value=15),
    pon_port=st.integers(min_value=0, max_value=15),
    ont_id=st.integers(min_value=0, max_value=127),
    **_common_fields,
)

# ZTE requires shelf/slot/pon_port/ont_id >= 1 (zte_if_index / zte_srv_port_index validation)
zte_ont_params_strategy = st.builds(
    OntParams,
    shelf=st.integers(min_value=1, max_value=15),
    slot=st.integers(min_value=1, max_value=15),
    pon_port=st.integers(min_value=1, max_value=15),
    ont_id=st.integers(min_value=1, max_value=127),
    **_common_fields,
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
@given(params=huawei_ont_params_strategy)
def test_huawei_deprovision_operation_order(params: OntParams) -> None:
    """Huawei deprovisioning operations must follow inverse provisioning order:
    delete_hsi → delete_management → delete_ont.

    Provision first to populate internal indices, then deprovision.

    **Validates: Requirements 2.4, 3.4, 10.2**
    """
    client = _mock_client()
    engine = HuaweiEngine(client)

    # Provision first to populate _provision_indices
    prov = engine.provision_ont(params)
    assert prov.success is True

    # Reset mock for deprovision
    client.set.reset_mock()
    client.set.return_value = _ok_response()

    result = engine.deprovision_ont(params)

    assert result.success is True
    assert len(result.operations) == 3

    # Verify inverse order: delete_hsi → delete_management → delete_ont
    op_names = [op.operation for op in result.operations]
    assert op_names == ["delete_hsi", "delete_management", "delete_ont"]

    # Verify delete_hsi appears before delete_management
    hsi_idx = op_names.index("delete_hsi")
    mgmt_idx = op_names.index("delete_management")
    ont_idx = op_names.index("delete_ont")
    assert hsi_idx < mgmt_idx < ont_idx


@settings(max_examples=100)
@given(params=zte_ont_params_strategy)
def test_zte_deprovision_operation_order(params: OntParams) -> None:
    """ZTE deprovisioning operations must follow inverse provisioning order:
    delete_hsi → delete_management → delete_ont.

    ZTE indices are deterministic, so deprovision directly without provisioning.

    **Validates: Requirements 2.4, 3.4, 10.2**
    """
    client = _mock_client()
    engine = ZteEngine(client)

    result = engine.deprovision_ont(params)

    assert result.success is True
    assert len(result.operations) == 3

    # Verify inverse order: delete_hsi → delete_management → delete_ont
    op_names = [op.operation for op in result.operations]
    assert op_names == ["delete_hsi", "delete_management", "delete_ont"]

    # Verify delete_hsi appears before delete_management
    hsi_idx = op_names.index("delete_hsi")
    mgmt_idx = op_names.index("delete_management")
    ont_idx = op_names.index("delete_ont")
    assert hsi_idx < mgmt_idx < ont_idx
