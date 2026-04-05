# Feature: migration-workflow-enhancements, Property 5: Completitud de DeprovisionResult
"""
Propiedad 5: Completitud de DeprovisionResult.

Para cualquier conjunto de N ONTs desaprovisionadas, el resultado debe contener
exactamente N DeprovisionResult, cada uno con: pon_port, ont_id, serial_number
coincidentes con los parámetros de entrada, trace_id no vacío, al menos una
OperationResult, y success consistente con el estado de sus operaciones individuales.

**Validates: Requirement 4.2**
"""

from __future__ import annotations

import time
from unittest.mock import MagicMock, patch

from hypothesis import given, settings
from hypothesis import strategies as st

from olt_perf_tester.config import TestConfig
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

# Whether each individual deprovision operation succeeds or fails
op_success_st = st.booleans()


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


def _build_engine_mock(fail_ops: dict[tuple[int, int], set[str]] | None = None):
    """Build an engine mock whose deprovision_ont produces valid DeprovisionResults.

    Args:
        fail_ops: Optional dict mapping (pon_port, ont_id) to a set of operation
                  names that should fail (e.g. {"delete_hsi", "delete_ont"}).
    """
    if fail_ops is None:
        fail_ops = {}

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
# Property 5 — Completitud de DeprovisionResult (all success)
# ---------------------------------------------------------------------------

@settings(max_examples=100)
@given(
    pon_ports=pon_ports_st,
    onts_per_port=onts_per_port_st,
    concurrency=concurrency_st,
)
def test_property_5_deprovision_result_completeness(
    pon_ports: list[int],
    onts_per_port: int,
    concurrency: int,
) -> None:
    """For any set of N ONTs deprovisioned, the result must contain exactly N
    DeprovisionResult, each with pon_port, ont_id, serial_number matching input,
    trace_id non-empty, at least one OperationResult, and success consistent
    with individual operations.

    **Validates: Requirement 4.2**
    """
    config = _make_config(pon_ports, onts_per_port, concurrency)
    emitter = EventEmitter()
    service = ProvisioningService(config, emitter)

    # Build ONT params
    ont_params_list: list[OntParams] = []
    for port in pon_ports:
        for ont_id in range(onts_per_port):
            serial = f"TEST{port:04d}{ont_id:04d}"
            ont_params_list.append(_make_ont_params(ont_id, port, serial))

    total_n = len(ont_params_list)
    engine = _build_engine_mock()

    # Patch _create_engine and _check_connectivity to bypass SNMP
    with patch.object(ProvisioningService, "_create_engine", return_value=engine), \
         patch.object(ProvisioningService, "_check_connectivity"):
        results = service.run_deprovision(ont_params_list)

    # --- Exactly N results ---
    assert len(results) == total_n, (
        f"Expected {total_n} results, got {len(results)}"
    )

    # Build lookup of input params
    input_keys = {(p.pon_port, p.ont_id, p.serial_number) for p in ont_params_list}
    result_keys = set()

    for r in results:
        assert isinstance(r, DeprovisionResult)

        # pon_port, ont_id, serial_number match input
        result_keys.add((r.pon_port, r.ont_id, r.serial_number))

        # trace_id non-empty
        assert r.trace_id, f"ONT ({r.pon_port}, {r.ont_id}): empty trace_id"

        # At least one OperationResult
        assert len(r.operations) >= 1, (
            f"ONT ({r.pon_port}, {r.ont_id}): no operations"
        )

        # success consistent with individual operations
        all_ops_ok = all(op.success for op in r.operations)
        assert r.success == all_ops_ok, (
            f"ONT ({r.pon_port}, {r.ont_id}): success={r.success} but "
            f"all_ops_ok={all_ops_ok}"
        )

    assert result_keys == input_keys, (
        f"Result keys do not match input keys.\n"
        f"Missing: {input_keys - result_keys}\n"
        f"Extra: {result_keys - input_keys}"
    )


# ---------------------------------------------------------------------------
# Property 5 — with partial failures
# ---------------------------------------------------------------------------

@settings(max_examples=100)
@given(
    pon_ports=pon_ports_st,
    onts_per_port=onts_per_port_st,
    concurrency=concurrency_st,
    data=st.data(),
)
def test_property_5_deprovision_result_completeness_with_failures(
    pon_ports: list[int],
    onts_per_port: int,
    concurrency: int,
    data: st.DataObject,
) -> None:
    """Same as above but with some operations failing. The result must still
    contain exactly N DeprovisionResult with consistent success flags.

    **Validates: Requirement 4.2**
    """
    config = _make_config(pon_ports, onts_per_port, concurrency)
    emitter = EventEmitter()
    service = ProvisioningService(config, emitter)

    # Build ONT params and decide which ops fail
    ont_params_list: list[OntParams] = []
    fail_ops: dict[tuple[int, int], set[str]] = {}
    op_names = ["delete_hsi", "delete_management", "delete_ont"]

    for port in pon_ports:
        for ont_id in range(onts_per_port):
            serial = f"TEST{port:04d}{ont_id:04d}"
            ont_params_list.append(_make_ont_params(ont_id, port, serial))

            # Randomly decide which ops fail for this ONT
            failing = set()
            for op_name in op_names:
                if data.draw(st.booleans(), label=f"fail_{port}_{ont_id}_{op_name}"):
                    failing.add(op_name)
            if failing:
                fail_ops[(port, ont_id)] = failing

    total_n = len(ont_params_list)
    engine = _build_engine_mock(fail_ops)

    with patch.object(ProvisioningService, "_create_engine", return_value=engine), \
         patch.object(ProvisioningService, "_check_connectivity"):
        results = service.run_deprovision(ont_params_list)

    # --- Exactly N results ---
    assert len(results) == total_n, (
        f"Expected {total_n} results, got {len(results)}"
    )

    input_keys = {(p.pon_port, p.ont_id, p.serial_number) for p in ont_params_list}
    result_keys = set()

    for r in results:
        assert isinstance(r, DeprovisionResult)
        result_keys.add((r.pon_port, r.ont_id, r.serial_number))

        # trace_id non-empty
        assert r.trace_id, f"ONT ({r.pon_port}, {r.ont_id}): empty trace_id"

        # At least one OperationResult
        assert len(r.operations) >= 1, (
            f"ONT ({r.pon_port}, {r.ont_id}): no operations"
        )

        # success consistent with individual operations
        all_ops_ok = all(op.success for op in r.operations)
        assert r.success == all_ops_ok, (
            f"ONT ({r.pon_port}, {r.ont_id}): success={r.success} but "
            f"all_ops_ok={all_ops_ok}"
        )

    assert result_keys == input_keys, (
        f"Result keys do not match input keys.\n"
        f"Missing: {input_keys - result_keys}\n"
        f"Extra: {result_keys - input_keys}"
    )
