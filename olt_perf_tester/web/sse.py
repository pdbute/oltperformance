"""Server-Sent Events endpoint para progreso en tiempo real."""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any, AsyncGenerator

from fastapi import APIRouter
from sse_starlette.sse import EventSourceResponse

from olt_perf_tester.web.routes import get_test_state, TestStatus

logger = logging.getLogger("olt_perf_tester.web.sse")

sse_router = APIRouter()


async def _event_generator() -> AsyncGenerator[dict[str, str], None]:
    """Genera eventos SSE suscribiéndose al EventEmitter activo."""
    state = get_test_state()
    queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
    loop = asyncio.get_event_loop()

    def _on_event(event_type: str):
        def handler(data: Any) -> None:
            loop.call_soon_threadsafe(
                queue.put_nowait,
                {"event": event_type, "data": data},
            )
        return handler

    # Suscribir a todos los tipos de eventos relevantes
    event_types = [
        "ont_start", "ont_complete",
        "port_start", "port_complete",
        "test_progress", "error",
        "migration_start", "migration_phase_start",
        "migration_phase_complete", "migration_complete",
        "deprovision_ont_start", "deprovision_ont_complete",
        "snmp_operation",
    ]

    emitter = state.event_emitter
    if emitter is not None:
        for et in event_types:
            emitter.on(et, _on_event(et))

    try:
        while True:
            # Check if test finished
            if state.status != TestStatus.RUNNING and queue.empty():
                # Send final status and close
                yield {
                    "event": "test_end",
                    "data": json.dumps({"status": state.status.value}),
                }
                break

            try:
                item = await asyncio.wait_for(queue.get(), timeout=1.0)
                yield {
                    "event": item["event"],
                    "data": json.dumps(item["data"], default=str),
                }
            except asyncio.TimeoutError:
                # Send keepalive ping
                yield {"event": "ping", "data": ""}
    except asyncio.CancelledError:
        return


@sse_router.get("/api/events")
async def event_stream() -> EventSourceResponse:
    """Stream Server-Sent Events de progreso en tiempo real."""
    return EventSourceResponse(_event_generator())
