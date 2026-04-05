# Feature: migration-workflow-enhancements, Property 7: Recolección thread-safe de desaprovisionamiento concurrente
"""
Propiedad 7: Recolección thread-safe de desaprovisionamiento concurrente.

Para cualquier nivel de concurrencia N >= 1 y M ONTs a desaprovisionar,
la lista de resultados debe contener exactamente M elementos sin duplicados
ni faltantes, y cada DeprovisionResult debe tener campos consistentes con
sus parámetros de entrada (serial_number, pon_port, ont_id).

**Validates: Requirement 4.4**
"""

from __future__ import annotations

import threading
import time
from unittest.mock import MagicMock

from hypothesis import given, settings
from hypothesis import strategies as st

from olt_perf_tester.concurrency import ConcurrencyExecutor
from olt_perf_tester.events import EventEmitter
from olt_perf_tester.models import DeprovisionResult, OntParams, OperationResult


# ---------------------------------------------------------------------------
# Strategies
# ---------------------------------------------------------------------------

concurrency_levels = st.integers(min_value=1, max_value=8)
ont_counts = st.integers(min_value=1, max_value=20)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_ont_params(ont_id: int, pon_port: int = 0) -> OntParams:
    return OntParams(
        pon_port=pon_port,
        ont_id=ont_id,
        serial_number=f"TEST{ont_id:08d}",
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
        trace_id="",
    )


def _build_deprovision_engine():
    """Return an engine mock whose deprovision_ont produces valid DeprovisionResults."""
    lock = threading.Lock()

    def deprovision_side_effect(params: OntParams) -> DeprovisionResult:
        start = time.perf_counter()
        time.sleep(0.005)  # small delay to create overlap window
        end = time.perf_counter()

        duration_ms = (end - start) * 1000
        return DeprovisionResult(
            pon_port=params.pon_port,
            ont_id=params.ont_id,
            serial_number=params.serial_number,
            trace_id=params.trace_id,
            operations=[
                OperationResult(
                    operation="delete_hsi",
                    success=True,
                    start_time=start,
                    end_time=end,
                    duration_ms=duration_ms * 0.4,
                ),
                OperationResult(
                    operation="delete_management",
                    success=True,
                    start_time=start,
                    end_time=end,
                    duration_ms=duration_ms * 0.3,
                ),
                OperationResult(
                    operation="delete_ont",
                    success=True,
                    start_time=start,
                    end_time=end,
                    duration_ms=duration_ms * 0.3,
                ),
            ],
            total_duration_ms=duration_ms,
            success=True,
        )

    engine = MagicMock()
    engine.deprovision_ont.side_effect = deprovision_side_effect
    return engine


# ---------------------------------------------------------------------------
# Property 7 — Thread-safe deprovision result collection
# ---------------------------------------------------------------------------

@settings(max_examples=100)
@given(
    max_workers=concurrency_levels,
    num_onts=ont_counts,
)
def test_property_7_thread_safe_deprovision_results(max_workers: int, num_onts: int) -> None:
    """Result list must contain exactly M elements without duplicates or missing entries.

    Each DeprovisionResult must have fields consistent with its input parameters
    (serial_number, pon_port, ont_id).

    **Validates: Requirement 4.4**
    """
    engine = _build_deprovision_engine()
    emitter = EventEmitter()
    executor = ConcurrencyExecutor(engine, max_workers=max_workers, event_emitter=emitter)

    params_list = [_make_ont_params(ont_id=i, pon_port=i % 3) for i in range(num_onts)]
    results = executor.execute_deprovision(params_list)

    # Exactly M results
    assert len(results) == num_onts, (
        f"Expected {num_onts} results, got {len(results)}"
    )

    # No duplicates (by ont_id)
    result_ont_ids = [r.ont_id for r in results]
    assert len(set(result_ont_ids)) == num_onts, "Duplicate ont_ids in results"

    # Each result has fields consistent with input params
    expected_keys = {(p.ont_id, p.pon_port, p.serial_number) for p in params_list}
    actual_keys = set()

    for r in results:
        assert isinstance(r, DeprovisionResult), (
            f"Expected DeprovisionResult, got {type(r).__name__}"
        )

        # Valid timing on operations
        for op in r.operations:
            assert op.start_time < op.end_time, (
                f"ONT {r.ont_id}: start_time >= end_time"
            )
            assert op.duration_ms > 0, (
                f"ONT {r.ont_id}: duration_ms <= 0"
            )

        assert r.total_duration_ms > 0, (
            f"ONT {r.ont_id}: total_duration_ms <= 0"
        )

        # trace_id must be non-empty (assigned by executor)
        assert r.trace_id, f"ONT {r.ont_id}: empty trace_id"

        actual_keys.add((r.ont_id, r.pon_port, r.serial_number))

    assert actual_keys == expected_keys, (
        "Result keys do not match input params"
    )
