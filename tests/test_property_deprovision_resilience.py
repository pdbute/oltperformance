# Feature: migration-workflow-enhancements, Property 6: Resiliencia ante errores de desaprovisionamiento
"""
Propiedad 6: Resiliencia ante errores de desaprovisionamiento.

Para cualquier ejecución de desaprovisionamiento donde una o más operaciones
SNMP DELETE fallan, el sistema debe producir un DeprovisionResult para cada ONT
(no detenerse al primer error global), y cada OperationResult fallida debe tener
error_message no nulo y oid_affected no nulo.

**Validates: Requirements 4.3, 6.5**
"""

from __future__ import annotations

import time
from unittest.mock import MagicMock, patch

from hypothesis import given, settings
from hypothesis import strategies as st

from olt_perf_tester.config import TestConfig
from olt_perf_tester.engines.base import ProvisioningEngine
from olt_perf_tester.engines.snmp_client import SNMPClient, SNMPError
from olt_perf_tester.events import EventEmitter
from olt_perf_tester.models import DeprovisionResult, OntParams, OperationResult
from olt_perf_tester.service import ProvisioningService


# ---------------------------------------------------------------------------
# Strategies
# ---------------------------------------------------------------------------

pon_ports_st = st.lists(
    st.integers(min_value=0, max_value=15),
    min_size=1,
    max_size=4,
    unique=True,
)

onts_per_port_st = st.integers(min_value=1, max_value=8)

concurrency_st = st.sampled_from([1, 2, 4])

# Strategy for choosing which operations fail per ONT (at least one must fail)
fail_subset_st = st.frozensets(
    st.sampled_from(["delete_hsi", "delete_management", "delete_ont"]),
    min_size=1,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_ont_params(ont_id: int, pon_port: int, serial: str) -> OntParams:
    return OntParams(
        pon_port=pon_port,
        ont_id=ont_id,
        serial_number=serial,
        serial_hex=b"5445535430303030",
        shelf=0,
        slot=0,
        line_profile="LP",
        service_profile="SP",
        description=f"ONT-{ont_id}",
        mgmt_vlan=100,
        mgmt_user_vlan=101,
        hsi_vlan=200,
        hsi_user_vlan=201,
        traffic_profile_index=1,
        iptv_us_traffic_index=2,
        iptv_ds_traffic_index=3,
        trace_id=f"trace-{pon_port}-{ont_id}",
    )


def _build_engine_mock(fail_ops: dict[tuple[int, int], set[str]]):
    """Build an engine mock whose deprovision_ont produces DeprovisionResults.

    Failed operations include error_message and oid_affected (non-null).
    The mock does NOT stop at first error — it attempts all operations.
    """

    def deprovision_side_effect(params: OntParams) -> DeprovisionResult:
        key = (params.pon_port, params.ont_id)
        failing = fail_ops.get(key, set())

        start = time.perf_counter()
        operations: list[OperationResult] = []
        all_success = True

        for op_name in ("delete_hsi", "delete_management", "delete_ont"):
            op_start = time.perf_counter()
            op_success = op_name not in failing
            op_end = time.perf_counter()

            if not op_success:
                all_success = False

            operations.append(
                OperationResult(
                    operation=op_name,
                    success=op_success,
                    start_time=op_start,
                    end_time=op_end,
                    duration_ms=(op_end - op_start) * 1000,
                    error_message=None if op_success else f"SNMP error on {op_name}",
                    error_code=None if op_success else "genErr",
                    oid_affected=None if op_success else f"1.3.6.1.{op_name}",
                )
            )

        end = time.perf_counter()

        return DeprovisionResult(
            pon_port=params.pon_port,
            ont_id=params.ont_id,
            serial_number=params.serial_number,
            trace_id=params.trace_id,
            operations=operations,
            total_duration_ms=(end - start) * 1000,
            success=all_success,
        )

    engine = MagicMock()
    engine.deprovision_ont.side_effect = deprovision_side_effect
    return engine


def _make_config(pon_ports: list[int], onts_per_port: int, concurrency: int) -> TestConfig:
    return TestConfig(
        olt_model="huawei",
        olt_host="127.0.0.1",
        snmp_community="public",
        pon_ports=pon_ports,
        onts_per_port=onts_per_port,
        concurrency_level=concurrency,
    )


# ---------------------------------------------------------------------------
# Property 6 — Resiliencia ante errores de desaprovisionamiento
# ---------------------------------------------------------------------------

@settings(max_examples=100)
@given(
    pon_ports=pon_ports_st,
    onts_per_port=onts_per_port_st,
    concurrency=concurrency_st,
    data=st.data(),
)
def test_property_6_deprovision_error_resilience(
    pon_ports: list[int],
    onts_per_port: int,
    concurrency: int,
    data: st.DataObject,
) -> None:
    """For any deprovision execution where one or more SNMP DELETE operations
    fail, the system must produce a DeprovisionResult for each ONT (not stop
    at first global error). Each failed OperationResult must have error_message
    not null and oid_affected not null.

    **Validates: Requirements 4.3, 6.5**
    """
    config = _make_config(pon_ports, onts_per_port, concurrency)
    emitter = EventEmitter()
    service = ProvisioningService(config, emitter)

    # Build ONT params — ensure at least one ONT has at least one failing op
    ont_params_list: list[OntParams] = []
    fail_ops: dict[tuple[int, int], set[str]] = {}

    for port in pon_ports:
        for ont_id in range(onts_per_port):
            serial = f"TEST{port:04d}{ont_id:04d}"
            ont_params_list.append(_make_ont_params(ont_id, port, serial))

            # Draw a random subset of ops to fail (may be empty for some ONTs)
            failing = data.draw(
                st.frozensets(
                    st.sampled_from(["delete_hsi", "delete_management", "delete_ont"]),
                    min_size=0,
                ),
                label=f"fail_{port}_{ont_id}",
            )
            if failing:
                fail_ops[(port, ont_id)] = set(failing)

    # Guarantee at least one ONT has a failure to actually test resilience
    if not fail_ops:
        first = ont_params_list[0]
        fail_ops[(first.pon_port, first.ont_id)] = {"delete_hsi"}

    total_n = len(ont_params_list)
    engine = _build_engine_mock(fail_ops)

    with patch.object(ProvisioningService, "_create_engine", return_value=engine), \
         patch.object(ProvisioningService, "_check_connectivity"):
        results = service.run_deprovision(ont_params_list)

    # --- Must produce exactly N results (no early stop) ---
    assert len(results) == total_n, (
        f"Expected {total_n} DeprovisionResults, got {len(results)}. "
        "System may have stopped at first error."
    )

    # --- Every ONT from input must have a result ---
    input_keys = {(p.pon_port, p.ont_id) for p in ont_params_list}
    result_keys = {(r.pon_port, r.ont_id) for r in results}
    assert result_keys == input_keys, (
        f"Missing ONTs in results: {input_keys - result_keys}"
    )

    # --- Each failed OperationResult must have error_message and oid_affected ---
    for r in results:
        for op in r.operations:
            if not op.success:
                assert op.error_message is not None, (
                    f"ONT ({r.pon_port}, {r.ont_id}), op={op.operation}: "
                    "failed operation has error_message=None"
                )
                assert op.oid_affected is not None, (
                    f"ONT ({r.pon_port}, {r.ont_id}), op={op.operation}: "
                    "failed operation has oid_affected=None"
                )

    # --- All 3 operations must be attempted for every ONT (no short-circuit) ---
    for r in results:
        op_names = [op.operation for op in r.operations]
        assert "delete_hsi" in op_names, (
            f"ONT ({r.pon_port}, {r.ont_id}): delete_hsi not attempted"
        )
        assert "delete_management" in op_names, (
            f"ONT ({r.pon_port}, {r.ont_id}): delete_management not attempted"
        )
        assert "delete_ont" in op_names, (
            f"ONT ({r.pon_port}, {r.ont_id}): delete_ont not attempted"
        )
