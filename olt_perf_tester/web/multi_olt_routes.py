"""Endpoints para testing multi-OLT en paralelo.

Permite ejecutar pruebas de aprovisionamiento contra múltiples OLTs
simultáneamente, cada una en su propio thread con EventEmitter independiente.
"""

from __future__ import annotations

import json
import logging
import threading
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from olt_perf_tester.config import TestConfig
from olt_perf_tester.events import EventEmitter
from olt_perf_tester.models import MigrationReport, TestReport
from olt_perf_tester.report import MigrationReportGenerator, ReportGenerator
from olt_perf_tester.service import MigrationService, ProvisioningService
from olt_perf_tester.web.olt_routes import get_olt_store
from olt_perf_tester.web.routes import TestConfigRequest

logger = logging.getLogger("olt_perf_tester.web.multi_olt")

multi_olt_router = APIRouter(tags=["Multi-OLT"])


# ---------------------------------------------------------------------------
# Pydantic request model
# ---------------------------------------------------------------------------

class MultiOLTTestRequest(BaseModel):
    """Request para iniciar una prueba multi-OLT en paralelo."""

    olt_ids: list[int]
    config: TestConfigRequest


# ---------------------------------------------------------------------------
# Per-OLT test state
# ---------------------------------------------------------------------------

class OLTTestStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass
class OLTTestState:
    """Estado de la prueba para una OLT individual."""

    olt_id: int
    olt_name: str
    status: OLTTestStatus = OLTTestStatus.PENDING
    progress: dict[str, Any] = field(default_factory=dict)
    result: TestReport | MigrationReport | None = None
    error: str | None = None
    emitter: EventEmitter | None = None


# ---------------------------------------------------------------------------
# Module-level state for multi-OLT tests
# ---------------------------------------------------------------------------

_multi_olt_results: dict[int, OLTTestState] = {}
_multi_olt_lock = threading.Lock()
_multi_olt_running = False


def get_multi_olt_results() -> dict[int, OLTTestState]:
    """Retorna el diccionario de resultados multi-OLT (para tests)."""
    return _multi_olt_results


def reset_multi_olt_state() -> None:
    """Resetea el estado multi-OLT (para tests)."""
    global _multi_olt_results, _multi_olt_running
    with _multi_olt_lock:
        _multi_olt_results = {}
        _multi_olt_running = False


# ---------------------------------------------------------------------------
# Per-OLT test runner (runs in its own thread)
# ---------------------------------------------------------------------------

def _run_single_olt_test(
    olt_id: int,
    config: TestConfig,
    emitter: EventEmitter,
) -> None:
    """Ejecuta la prueba para una OLT individual en un thread."""
    state = _multi_olt_results.get(olt_id)
    if state is None:
        return

    state.status = OLTTestStatus.RUNNING
    state.emitter = emitter

    # Track progress
    def _on_progress(data: Any) -> None:
        state.progress = data

    emitter.on("test_progress", _on_progress)

    try:
        if config.mode == "migration":
            svc = MigrationService(config, emitter)
            result = svc.run_migration()
        else:
            svc = ProvisioningService(config, emitter)
            result = svc.run_test()

        state.result = result
        state.status = OLTTestStatus.COMPLETED
    except Exception as exc:
        import traceback
        tb = traceback.format_exc()
        logger.error("Error en prueba OLT %d:\n%s", olt_id, tb)
        state.error = str(exc)
        state.status = OLTTestStatus.FAILED
        emitter.emit("error", {"message": str(exc), "olt_id": olt_id})


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@multi_olt_router.post("/api/test/multi")
async def start_multi_olt_test(req: MultiOLTTestRequest) -> dict:
    """Inicia una prueba multi-OLT en paralelo.

    Cada OLT se ejecuta en un thread independiente con su propio EventEmitter.
    Si una OLT falla, las demás continúan.
    """
    global _multi_olt_running

    with _multi_olt_lock:
        if _multi_olt_running:
            raise HTTPException(
                status_code=409,
                detail="Ya hay una prueba multi-OLT en curso",
            )
        _multi_olt_running = True

    if not req.olt_ids:
        with _multi_olt_lock:
            _multi_olt_running = False
        raise HTTPException(status_code=422, detail="Debe seleccionar al menos una OLT")

    # Look up each OLT from the store
    store = get_olt_store()
    olt_devices = {}
    for olt_id in req.olt_ids:
        device = store.get_by_id(olt_id)
        if device is None:
            with _multi_olt_lock:
                _multi_olt_running = False
            raise HTTPException(
                status_code=404,
                detail=f"OLT con ID {olt_id} no encontrada",
            )
        olt_devices[olt_id] = device

    # Initialize per-OLT state
    with _multi_olt_lock:
        _multi_olt_results.clear()
        for olt_id, device in olt_devices.items():
            _multi_olt_results[olt_id] = OLTTestState(
                olt_id=olt_id,
                olt_name=device.name,
            )

    # Launch a thread per OLT
    threads: list[threading.Thread] = []
    for olt_id, device in olt_devices.items():
        emitter = EventEmitter()

        config = TestConfig(
            olt_model=device.model,
            olt_host=device.ip_address,
            snmp_community=device.snmp_community,
            mode=req.config.mode,
            snmp_port=device.snmp_port,
            shelf=device.shelf,
            slot=device.slot,
            pon_ports=req.config.pon_ports,
            onts_per_port=req.config.onts_per_port,
            serial_prefix=req.config.serial_prefix,
            line_profile=req.config.line_profile,
            service_profile=req.config.service_profile,
            mgmt_vlan=req.config.mgmt_vlan,
            hsi_vlan=req.config.hsi_vlan,
            snmp_timeout=req.config.snmp_timeout,
            snmp_retries=req.config.snmp_retries,
            concurrency_level=req.config.concurrency_level,
            cpu_monitor_enabled=req.config.cpu_monitor_enabled,
        )

        t = threading.Thread(
            target=_run_single_olt_test,
            args=(olt_id, config, emitter),
            daemon=True,
        )
        threads.append(t)
        t.start()

    # Monitor completion in a background thread
    def _wait_for_all():
        global _multi_olt_running
        for t in threads:
            t.join()
        with _multi_olt_lock:
            _multi_olt_running = False

    threading.Thread(target=_wait_for_all, daemon=True).start()

    return {
        "status": "started",
        "olt_count": len(req.olt_ids),
        "olt_ids": req.olt_ids,
    }


@multi_olt_router.get("/api/test/multi/status")
async def get_multi_olt_status() -> dict:
    """Retorna el estado individual de cada OLT en la prueba multi-OLT."""
    results: dict[str, Any] = {}
    all_done = True

    for olt_id, state in _multi_olt_results.items():
        entry: dict[str, Any] = {
            "olt_id": olt_id,
            "olt_name": state.olt_name,
            "status": state.status.value,
        }

        if state.progress:
            entry["progress"] = state.progress

        if state.error is not None:
            entry["error"] = state.error

        if state.result is not None:
            entry["summary"] = _build_result_summary(state.result)

        if state.status in (OLTTestStatus.PENDING, OLTTestStatus.RUNNING):
            all_done = False

        results[str(olt_id)] = entry

    return {
        "running": _multi_olt_running,
        "all_done": all_done,
        "olts": results,
    }


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _build_result_summary(result: TestReport | MigrationReport) -> dict[str, Any]:
    """Construye un resumen de resultados para la respuesta JSON."""
    if isinstance(result, MigrationReport):
        return {
            "mode": "migration",
            "total_onts": result.total_onts,
            "migration_window_time_s": result.migration_window_time_s,
            "total_time_s": result.total_time_s,
        }

    return {
        "mode": "provision",
        "total_onts": len(result.results),
        "success_count": result.success_count,
        "error_count": result.error_count,
        "wall_clock_time_s": result.wall_clock_time_s,
        "avg_ont_time_ms": result.avg_ont_time_ms,
    }
