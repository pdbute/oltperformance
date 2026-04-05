# Feature: migration-workflow-enhancements, Property 8: Eventos de progreso de desaprovisionamiento
"""
Propiedad 8: Eventos de progreso de desaprovisionamiento.

Para cualquier ejecución de desaprovisionamiento de N ONTs, el sistema debe
emitir exactamente N eventos ``deprovision_ont_start`` y N eventos
``deprovision_ont_complete``, y cada evento ``deprovision_ont_complete`` debe
ocurrir después de su correspondiente ``deprovision_ont_start``.

**Validates: Requirement 4.5**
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

    def deprovision_side_effect(params: OntParams) -> DeprovisionResult:
        start = time.perf_counter()
        time.sleep(0.005)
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
# Property 8 — Deprovision progress events
# ---------------------------------------------------------------------------

@settings(max_examples=100)
@given(
    max_workers=concurrency_levels,
    num_onts=ont_counts,
)
def test_property_8_deprovision_progress_events(max_workers: int, num_onts: int) -> None:
    """System must emit exactly N deprovision_ont_start and N deprovision_ont_complete
    events, and each complete must occur after its corresponding start.

    **Validates: Requirement 4.5**
    """
    engine = _build_deprovision_engine()
    emitter = EventEmitter()

    # Collect events with timestamps in a thread-safe manner
    events_lock = threading.Lock()
    recorded_events: list[tuple[str, dict, float]] = []

    def record(event_type: str):
        def handler(data):
            ts = time.perf_counter()
            with events_lock:
                recorded_events.append((event_type, dict(data), ts))
        return handler

    emitter.on("deprovision_ont_start", record("deprovision_ont_start"))
    emitter.on("deprovision_ont_complete", record("deprovision_ont_complete"))

    executor = ConcurrencyExecutor(engine, max_workers=max_workers, event_emitter=emitter)
    params_list = [_make_ont_params(ont_id=i, pon_port=i % 3) for i in range(num_onts)]

    executor.execute_deprovision(params_list)

    # --- Count events ---
    start_events = [e for e in recorded_events if e[0] == "deprovision_ont_start"]
    complete_events = [e for e in recorded_events if e[0] == "deprovision_ont_complete"]

    assert len(start_events) == num_onts, (
        f"Expected {num_onts} deprovision_ont_start events, got {len(start_events)}"
    )
    assert len(complete_events) == num_onts, (
        f"Expected {num_onts} deprovision_ont_complete events, got {len(complete_events)}"
    )

    # --- Each complete must occur after its corresponding start ---
    # Build lookup: trace_id -> start timestamp
    start_by_trace: dict[str, float] = {}
    for _, data, ts in start_events:
        trace_id = data["trace_id"]
        assert trace_id not in start_by_trace, (
            f"Duplicate deprovision_ont_start for trace_id={trace_id}"
        )
        start_by_trace[trace_id] = ts

    for _, data, ts in complete_events:
        trace_id = data["trace_id"]
        assert trace_id in start_by_trace, (
            f"deprovision_ont_complete for trace_id={trace_id} without matching start"
        )
        assert ts >= start_by_trace[trace_id], (
            f"deprovision_ont_complete for trace_id={trace_id} occurred before its start"
        )
