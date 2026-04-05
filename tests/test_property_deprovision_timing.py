# Feature: migration-workflow-enhancements, Property 4: Consistencia de tiempos de desaprovisionamiento
"""
Propiedad 4: Consistencia de tiempos de desaprovisionamiento.

Para cualquier DeprovisionResult, el total_duration_ms debe ser mayor o igual
a la suma de los duration_ms de todas sus OperationResult, y cada OperationResult
debe tener start_time < end_time y duration_ms ≈ (end_time - start_time) * 1000.

**Validates: Requirements 2.5, 3.5**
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

huawei_ont_params_strategy = st.builds(
    OntParams,
    shelf=st.integers(min_value=0, max_value=15),
    slot=st.integers(min_value=0, max_value=15),
    pon_port=st.integers(min_value=0, max_value=15),
    ont_id=st.integers(min_value=0, max_value=127),
    **_common_fields,
)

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


# Tolerance for duration_ms vs (end_time - start_time) * 1000 comparison.
# perf_counter-based measurements can have tiny floating-point drift.
_DURATION_TOLERANCE_MS = 0.5


# --- Tests ---


@settings(max_examples=100)
@given(params=huawei_ont_params_strategy)
def test_huawei_deprovision_timing_consistency(params: OntParams) -> None:
    """Huawei deprovisioning timing: total_duration_ms >= sum(op.duration_ms),
    each op has start_time < end_time, and duration_ms ≈ (end-start)*1000.

    Provision first to populate internal indices, then deprovision.

    **Validates: Requirements 2.5, 3.5**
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

    # total_duration_ms >= sum of individual operation durations
    sum_ops_ms = sum(op.duration_ms for op in result.operations)
    assert result.total_duration_ms >= sum_ops_ms, (
        f"total_duration_ms ({result.total_duration_ms}) < "
        f"sum of ops ({sum_ops_ms})"
    )

    for op in result.operations:
        # Each operation must have start_time < end_time
        assert op.start_time < op.end_time, (
            f"Operation {op.operation}: start_time ({op.start_time}) "
            f">= end_time ({op.end_time})"
        )

        # duration_ms ≈ (end_time - start_time) * 1000
        expected_ms = (op.end_time - op.start_time) * 1000
        assert abs(op.duration_ms - expected_ms) < _DURATION_TOLERANCE_MS, (
            f"Operation {op.operation}: duration_ms ({op.duration_ms}) != "
            f"(end-start)*1000 ({expected_ms}), diff={abs(op.duration_ms - expected_ms)}"
        )


@settings(max_examples=100)
@given(params=zte_ont_params_strategy)
def test_zte_deprovision_timing_consistency(params: OntParams) -> None:
    """ZTE deprovisioning timing: total_duration_ms >= sum(op.duration_ms),
    each op has start_time < end_time, and duration_ms ≈ (end-start)*1000.

    ZTE indices are deterministic, so deprovision directly.

    **Validates: Requirements 2.5, 3.5**
    """
    client = _mock_client()
    engine = ZteEngine(client)

    result = engine.deprovision_ont(params)

    # total_duration_ms >= sum of individual operation durations
    sum_ops_ms = sum(op.duration_ms for op in result.operations)
    assert result.total_duration_ms >= sum_ops_ms, (
        f"total_duration_ms ({result.total_duration_ms}) < "
        f"sum of ops ({sum_ops_ms})"
    )

    for op in result.operations:
        # Each operation must have start_time < end_time
        assert op.start_time < op.end_time, (
            f"Operation {op.operation}: start_time ({op.start_time}) "
            f">= end_time ({op.end_time})"
        )

        # duration_ms ≈ (end_time - start_time) * 1000
        expected_ms = (op.end_time - op.start_time) * 1000
        assert abs(op.duration_ms - expected_ms) < _DURATION_TOLERANCE_MS, (
            f"Operation {op.operation}: duration_ms ({op.duration_ms}) != "
            f"(end-start)*1000 ({expected_ms}), diff={abs(op.duration_ms - expected_ms)}"
        )
