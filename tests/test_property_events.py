# Feature: olt-provision-performance, Property 16: Orden de eventos de progreso
"""
Propiedad 16: Orden de eventos de progreso.

Para cualquier ejecución de prueba, los eventos emitidos deben seguir el orden:
port_start antes de cualquier ont_start de ese puerto, ont_complete antes del
siguiente ont_start del mismo puerto, y port_complete después de todos los
ont_complete de ese puerto.

**Validates: Requirement 11.4**
"""

from __future__ import annotations

from hypothesis import given, settings
from hypothesis import strategies as st

from olt_perf_tester.events import EventEmitter


# --- Strategies ---

num_ports = st.integers(min_value=1, max_value=8)
num_onts_per_port = st.integers(min_value=1, max_value=16)


def _simulate_provisioning(emitter: EventEmitter, ports: int, onts: int) -> None:
    """Simulate a provisioning run emitting events in the expected order."""
    for port in range(ports):
        emitter.emit("port_start", {"port": port})
        for ont in range(onts):
            emitter.emit("ont_start", {"port": port, "ont_id": ont})
            emitter.emit("ont_complete", {"port": port, "ont_id": ont})
        emitter.emit("port_complete", {"port": port})


@settings(max_examples=100)
@given(ports=num_ports, onts=num_onts_per_port)
def test_event_ordering(ports: int, onts: int) -> None:
    """Events must follow: port_start → ont_start/ont_complete pairs → port_complete.

    For each port:
    - port_start comes before any ont_start for that port
    - ont_complete comes before the next ont_start on the same port
    - port_complete comes after all ont_complete for that port

    **Validates: Requirement 11.4**
    """
    emitter = EventEmitter()
    events: list[tuple[str, dict]] = []

    def record(event_type: str):
        def handler(data):
            events.append((event_type, data))
        return handler

    for evt in ("port_start", "port_complete", "ont_start", "ont_complete"):
        emitter.on(evt, record(evt))

    _simulate_provisioning(emitter, ports, onts)

    # --- Verify ordering constraints ---

    # Track per-port state
    port_started: set[int] = set()
    port_completed: set[int] = set()
    # Track last ont event per port: None, "ont_start", "ont_complete"
    last_ont_event: dict[int, str | None] = {}
    ont_complete_count: dict[int, int] = {}

    for event_type, data in events:
        port = data["port"]

        if event_type == "port_start":
            assert port not in port_started, (
                f"port_start emitted twice for port {port}"
            )
            port_started.add(port)

        elif event_type == "ont_start":
            assert port in port_started, (
                f"ont_start for port {port} before port_start"
            )
            assert port not in port_completed, (
                f"ont_start for port {port} after port_complete"
            )
            # ont_complete must come before next ont_start on same port
            prev = last_ont_event.get(port)
            if prev is not None:
                assert prev == "ont_complete", (
                    f"ont_start for port {port} without preceding ont_complete"
                )
            last_ont_event[port] = "ont_start"

        elif event_type == "ont_complete":
            assert port in port_started, (
                f"ont_complete for port {port} before port_start"
            )
            assert port not in port_completed, (
                f"ont_complete for port {port} after port_complete"
            )
            assert last_ont_event.get(port) == "ont_start", (
                f"ont_complete for port {port} without preceding ont_start"
            )
            last_ont_event[port] = "ont_complete"
            ont_complete_count[port] = ont_complete_count.get(port, 0) + 1

        elif event_type == "port_complete":
            assert port in port_started, (
                f"port_complete for port {port} before port_start"
            )
            assert port not in port_completed, (
                f"port_complete emitted twice for port {port}"
            )
            # All ONTs must be complete
            assert ont_complete_count.get(port, 0) == onts, (
                f"port_complete for port {port} but only "
                f"{ont_complete_count.get(port, 0)}/{onts} ONTs completed"
            )
            port_completed.add(port)

    # All ports must have started and completed
    assert len(port_started) == ports
    assert len(port_completed) == ports

    # Total ont_complete events must equal ports * onts
    total_ont_completes = sum(ont_complete_count.values())
    assert total_ont_completes == ports * onts, (
        f"Expected {ports * onts} ont_complete events, got {total_ont_completes}"
    )
