# Feature: olt-provision-performance, Property 23: Límite de concurrencia
# Feature: olt-provision-performance, Property 24: Recolección thread-safe de resultados
# Feature: olt-provision-performance, Property 25: Comportamiento secuencial cuando concurrency=1
# Feature: olt-provision-performance, Property 22: Unicidad y propagación del trace ID
"""
Property tests for ConcurrencyExecutor.

- Property 23: Concurrency limit — at no point should more than N operations run simultaneously.
- Property 24: Thread-safe result collection — exactly M results, valid timing, no corruption.
- Property 25: Sequential behaviour when concurrency=1 — no overlapping time intervals.
- Property 22: Unique trace_id per ONT.

**Validates: Requirements 12.11, 13.2, 13.3, 13.4, 13.5, 13.6**
"""

from __future__ import annotations

import threading
import time
import uuid
from unittest.mock import MagicMock

from hypothesis import given, settings
from hypothesis import strategies as st

from olt_perf_tester.concurrency import ConcurrencyExecutor
from olt_perf_tester.events import EventEmitter
from olt_perf_tester.models import OntParams, OperationResult, ProvisionResult


# ---------------------------------------------------------------------------
# Strategies
# ---------------------------------------------------------------------------

concurrency_levels = st.integers(min_value=2, max_value=8)
ont_counts = st.integers(min_value=4, max_value=20)
sequential_ont_counts = st.integers(min_value=2, max_value=12)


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


def _build_engine_with_tracking():
    """Return (engine_mock, peak_counter_dict, results_timing_list).

    The mock engine records concurrency peaks and per-ONT timing.
    """
    lock = threading.Lock()
    state = {"active": 0, "peak": 0}
    timings: list[dict] = []

    def provision_side_effect(params: OntParams) -> ProvisionResult:
        with lock:
            state["active"] += 1
            if state["active"] > state["peak"]:
                state["peak"] = state["active"]

        start = time.perf_counter()
        time.sleep(0.01)  # small delay to create overlap window
        end = time.perf_counter()

        with lock:
            state["active"] -= 1

        duration_ms = (end - start) * 1000
        result = ProvisionResult(
            pon_port=params.pon_port,
            ont_id=params.ont_id,
            serial_number=params.serial_number,
            trace_id=params.trace_id,
            operations=[
                OperationResult(
                    operation="ont_creation",
                    success=True,
                    start_time=start,
                    end_time=end,
                    duration_ms=duration_ms,
                )
            ],
            total_duration_ms=duration_ms,
            success=True,
        )
        with lock:
            timings.append({
                "ont_id": params.ont_id,
                "pon_port": params.pon_port,
                "serial_number": params.serial_number,
                "trace_id": params.trace_id,
                "start": start,
                "end": end,
            })
        return result

    engine = MagicMock()
    engine.provision_ont.side_effect = provision_side_effect
    return engine, state, timings


# ---------------------------------------------------------------------------
# Property 23 — Concurrency limit
# ---------------------------------------------------------------------------

@settings(max_examples=100)
@given(max_workers=concurrency_levels, num_onts=ont_counts)
def test_property_23_concurrency_limit(max_workers: int, num_onts: int) -> None:
    """At no point should more than N provisioning operations run simultaneously.

    **Validates: Requirements 13.3, 13.4**
    """
    engine, state, _ = _build_engine_with_tracking()
    emitter = EventEmitter()
    executor = ConcurrencyExecutor(engine, max_workers=max_workers, event_emitter=emitter)

    params_list = [_make_ont_params(ont_id=i) for i in range(num_onts)]
    executor.execute(params_list)

    assert state["peak"] <= max_workers, (
        f"Peak concurrency {state['peak']} exceeded max_workers={max_workers}"
    )


# ---------------------------------------------------------------------------
# Property 24 — Thread-safe result collection
# ---------------------------------------------------------------------------

@settings(max_examples=100)
@given(
    max_workers=st.integers(min_value=1, max_value=8),
    num_onts=ont_counts,
)
def test_property_24_thread_safe_results(max_workers: int, num_onts: int) -> None:
    """Result list must contain exactly M elements with valid timing and no corruption.

    Each result must have start_time < end_time, duration_ms > 0, and
    serial_number / pon_port / ont_id matching the input params.

    **Validates: Requirements 13.5, 13.6**
    """
    engine, _, timings = _build_engine_with_tracking()
    emitter = EventEmitter()
    executor = ConcurrencyExecutor(engine, max_workers=max_workers, event_emitter=emitter)

    params_list = [_make_ont_params(ont_id=i, pon_port=i % 3) for i in range(num_onts)]
    results = executor.execute(params_list)

    # Exactly M results
    assert len(results) == num_onts, (
        f"Expected {num_onts} results, got {len(results)}"
    )

    # No duplicates (by ont_id)
    result_ont_ids = [r.ont_id for r in results]
    assert len(set(result_ont_ids)) == num_onts, "Duplicate ont_ids in results"

    # Each result has valid timing and matches input
    expected_keys = {(p.ont_id, p.pon_port, p.serial_number) for p in params_list}
    actual_keys = set()

    for r in results:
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

        actual_keys.add((r.ont_id, r.pon_port, r.serial_number))

    assert actual_keys == expected_keys, (
        "Result keys do not match input params"
    )


# ---------------------------------------------------------------------------
# Property 25 — Sequential when concurrency=1
# ---------------------------------------------------------------------------

@settings(max_examples=100)
@given(num_onts=sequential_ont_counts)
def test_property_25_sequential_no_overlap(num_onts: int) -> None:
    """With concurrency_level=1, consecutive ONTs on the same PON port must not overlap.

    end_time(i) <= start_time(i+1) for consecutive ONTs.

    **Validates: Requirement 13.2**
    """
    engine, _, timings = _build_engine_with_tracking()
    emitter = EventEmitter()
    executor = ConcurrencyExecutor(engine, max_workers=1, event_emitter=emitter)

    # All ONTs on the same PON port
    params_list = [_make_ont_params(ont_id=i, pon_port=0) for i in range(num_onts)]
    executor.execute(params_list)

    # Sort timings by start time to get execution order
    sorted_timings = sorted(timings, key=lambda t: t["start"])

    for i in range(len(sorted_timings) - 1):
        current = sorted_timings[i]
        next_t = sorted_timings[i + 1]
        assert current["end"] <= next_t["start"], (
            f"Overlap detected: ONT {current['ont_id']} end={current['end']:.6f} > "
            f"ONT {next_t['ont_id']} start={next_t['start']:.6f}"
        )


# ---------------------------------------------------------------------------
# Property 22 — Unique trace_id propagation
# ---------------------------------------------------------------------------

@settings(max_examples=100)
@given(
    max_workers=st.integers(min_value=1, max_value=8),
    num_onts=ont_counts,
)
def test_property_22_unique_trace_ids(max_workers: int, num_onts: int) -> None:
    """Each ONT must receive a unique trace_id (N distinct trace_ids).

    **Validates: Requirement 12.11**
    """
    engine, _, timings = _build_engine_with_tracking()
    emitter = EventEmitter()
    executor = ConcurrencyExecutor(engine, max_workers=max_workers, event_emitter=emitter)

    params_list = [_make_ont_params(ont_id=i) for i in range(num_onts)]
    results = executor.execute(params_list)

    trace_ids = [r.trace_id for r in results]

    # All trace_ids must be non-empty
    assert all(tid for tid in trace_ids), "Found empty trace_id"

    # All trace_ids must be unique
    assert len(set(trace_ids)) == num_onts, (
        f"Expected {num_onts} unique trace_ids, got {len(set(trace_ids))}"
    )

    # Each trace_id should be a valid UUID
    for tid in trace_ids:
        uuid.UUID(tid)  # raises ValueError if invalid
