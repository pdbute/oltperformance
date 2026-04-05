"""API REST endpoints para OLT Perf Tester."""

from __future__ import annotations

import csv
import datetime
import io
import logging
import threading
import time
import uuid
from dataclasses import dataclass
from enum import Enum
from typing import Any

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, field_validator

from olt_perf_tester.config import TestConfig
from olt_perf_tester.engines.snmp_client import SNMPClient, SNMPConnectionError, SNMPTimeoutError
from olt_perf_tester.events import EventEmitter
from olt_perf_tester.models import MigrationPhaseResult, MigrationReport, OntParams, TestReport
from olt_perf_tester.report import MigrationReportGenerator, ReportGenerator
from olt_perf_tester.serial_generator import SerialNumberGenerator
from olt_perf_tester.service import MigrationService, ProvisioningService
from olt_perf_tester.store import OntRecord, OntStore
from olt_perf_tester.web.ont_query import OntQueryService

logger = logging.getLogger("olt_perf_tester.web")

router = APIRouter()


# ---------------------------------------------------------------------------
# Pydantic request model
# ---------------------------------------------------------------------------

class TestConfigRequest(BaseModel):
    """Modelo Pydantic para validación de parámetros desde la GUI."""

    olt_model: str
    olt_host: str
    snmp_community: str
    mode: str = "provision"
    snmp_port: int = 161
    shelf: int = 0
    slot: int = 0
    pon_ports: list[int] = [0]
    onts_per_port: int = 64
    serial_prefix: str = "TEST"
    line_profile: str = "DEFAULT-LINE"
    service_profile: str = "DEFAULT-SRV"
    mgmt_vlan: int = 100
    hsi_vlan: int = 200
    snmp_timeout: float = 15.0
    snmp_retries: int = 0
    concurrency_level: int = 1
    cpu_monitor_enabled: bool = False

    @field_validator("olt_model")
    @classmethod
    def validate_model(cls, v: str) -> str:
        if v not in ("huawei", "zte"):
            raise ValueError("Modelo debe ser 'huawei' o 'zte'")
        return v

    @field_validator("mode")
    @classmethod
    def validate_mode(cls, v: str) -> str:
        if v not in ("provision", "migration", "migration_step1"):
            raise ValueError("Modo debe ser 'provision', 'migration' o 'migration_step1'")
        return v


class OntQueryRequest(BaseModel):
    """Parámetros de consulta de ONT por serial number."""

    serial_number: str
    olt_host: str
    snmp_community: str
    snmp_port: int = 161
    olt_model: str
    shelf: int = 0
    slot: int = 0
    pon_port: int = 0

    @field_validator("olt_model")
    @classmethod
    def validate_olt_model(cls, v: str) -> str:
        if v not in ("huawei", "zte"):
            raise ValueError("Modelo debe ser 'huawei' o 'zte'")
        return v


# ---------------------------------------------------------------------------
# Test state singleton
# ---------------------------------------------------------------------------

class TestStatus(str, Enum):
    IDLE = "idle"
    RUNNING = "running"
    COMPLETED = "completed"


@dataclass
class TestState:
    """Singleton que controla el estado de la prueba en ejecución."""

    status: TestStatus = TestStatus.IDLE
    progress: dict[str, Any] | None = None
    result: TestReport | MigrationReport | None = None
    event_emitter: EventEmitter | None = None
    error: str | None = None
    _ont_params_by_key: dict[tuple[int, int], OntParams] = None  # type: ignore[assignment]  # noqa: RUF009
    _lock: threading.Lock = threading.Lock()  # noqa: RUF009

    def __post_init__(self) -> None:
        if self._ont_params_by_key is None:
            self._ont_params_by_key = {}

    def try_start(self) -> bool:
        """Intenta iniciar una prueba. Retorna False si ya hay una en curso."""
        with self._lock:
            if self.status == TestStatus.RUNNING:
                return False
            self.status = TestStatus.RUNNING
            self.progress = {"percent_complete": 0.0}
            self.result = None
            self.error = None
            self._ont_params_by_key = {}
            self.event_emitter = EventEmitter()
            return True

    def complete(self, result: TestReport | MigrationReport) -> None:
        with self._lock:
            self.status = TestStatus.COMPLETED
            self.result = result

    def fail(self, error_msg: str) -> None:
        with self._lock:
            self.status = TestStatus.COMPLETED
            self.error = error_msg

    def reset(self) -> None:
        with self._lock:
            self.status = TestStatus.IDLE
            self.progress = None
            self.error = None


# Module-level singleton
_state = TestState()


def get_test_state() -> TestState:
    """Retorna el singleton de estado de prueba."""
    return _state


# ---------------------------------------------------------------------------
# Background test runner
# ---------------------------------------------------------------------------

def _run_test_background(config: TestConfig, emitter: EventEmitter) -> None:
    """Ejecuta la prueba en un thread background."""
    try:
        if config.mode == "migration":
            svc = MigrationService(config, emitter)
            result = svc.run_migration()
            # Store OntParams from phase 1 service for CSV export
            if hasattr(svc, '_phase1_ont_params') and svc._phase1_ont_params:
                _state._ont_params_by_key = {
                    (p.pon_port, p.ont_id): p for p in svc._phase1_ont_params
                }
        elif config.mode == "migration_step1":
            svc = ProvisioningService(config, emitter)
            result = svc.run_test()
            # Store OntParams for CSV export
            if svc.last_ont_params:
                _state._ont_params_by_key = {
                    (p.pon_port, p.ont_id): p for p in svc.last_ont_params
                }
            # Insert provisioned ONTs into OntStore
            _insert_provisioned_to_store(result, svc.last_ont_params, config)
        else:
            svc = ProvisioningService(config, emitter)
            result = svc.run_test()
            # Store OntParams for CSV export
            if svc.last_ont_params:
                _state._ont_params_by_key = {
                    (p.pon_port, p.ont_id): p for p in svc.last_ont_params
                }
        _state.complete(result)
    except Exception as exc:
        import traceback
        tb = traceback.format_exc()
        logger.error("Error ejecutando prueba\n%s", tb)
        _state.fail(str(exc))
        # Emit error event so the GUI can display it
        emitter.emit("error_event", {"message": str(exc)})


def _insert_provisioned_to_store(
    report: TestReport,
    ont_params: list[OntParams] | None,
    config: TestConfig,
) -> None:
    """Insert successful provision results into OntStore.

    Wrapped in try/except so that store failures don't break the test.
    """
    try:
        if not ont_params:
            return

        params_by_key = {(p.pon_port, p.ont_id): p for p in ont_params}
        now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()

        records: list[OntRecord] = []
        for r in report.results:
            if not r.success:
                continue
            p = params_by_key.get((r.pon_port, r.ont_id))
            if p is None:
                continue
            records.append(
                OntRecord(
                    serial_number=p.serial_number,
                    pon_port=p.pon_port,
                    ont_id=p.ont_id,
                    shelf=p.shelf,
                    slot=p.slot,
                    line_profile=p.line_profile,
                    service_profile=p.service_profile,
                    mgmt_vlan=p.mgmt_vlan,
                    mgmt_user_vlan=p.mgmt_user_vlan,
                    hsi_vlan=p.hsi_vlan,
                    hsi_user_vlan=p.hsi_user_vlan,
                    olt_host=config.olt_host,
                    olt_model=config.olt_model,
                    provisioned_at=now_iso,
                    status="provisioned",
                )
            )

        if records:
            store = OntStore()
            store.initialize()
            store.insert_provisioned(records)
            store.close()

        logger.info(
            "Inserted %d ONT records into store (migration_step1)",
            len(records),
        )
    except Exception:
        logger.error(
            "Failed to insert ONTs into store (migration_step1), "
            "continuing without persistence",
            exc_info=True,
        )


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@router.post("/api/test")
async def start_test(req: TestConfigRequest) -> dict:
    """Inicia una prueba (provision o migration).

    Rechaza con HTTP 409 si hay una prueba en curso.
    """
    if not _state.try_start():
        raise HTTPException(
            status_code=409,
            detail="Una prueba ya está en curso",
        )

    emitter = _state.event_emitter
    assert emitter is not None

    # Subscribe progress tracking
    def _on_progress(data: Any) -> None:
        _state.progress = data

    emitter.on("test_progress", _on_progress)

    config = TestConfig(
        olt_model=req.olt_model,
        olt_host=req.olt_host,
        snmp_community=req.snmp_community,
        mode=req.mode,
        snmp_port=req.snmp_port,
        shelf=req.shelf,
        slot=req.slot,
        pon_ports=req.pon_ports,
        onts_per_port=req.onts_per_port,
        serial_prefix=req.serial_prefix,
        line_profile=req.line_profile,
        service_profile=req.service_profile,
        mgmt_vlan=req.mgmt_vlan,
        hsi_vlan=req.hsi_vlan,
        snmp_timeout=req.snmp_timeout,
        snmp_retries=req.snmp_retries,
        concurrency_level=req.concurrency_level,
        cpu_monitor_enabled=req.cpu_monitor_enabled,
    )

    thread = threading.Thread(
        target=_run_test_background,
        args=(config, emitter),
        daemon=True,
    )
    thread.start()

    return {"status": "started", "mode": req.mode}


@router.get("/api/test/status")
async def get_status() -> dict:
    """Retorna estado actual de la prueba."""
    response: dict[str, Any] = {"status": _state.status.value}
    if _state.progress is not None:
        response["progress"] = _state.progress
    if _state.error is not None:
        response["error"] = _state.error
    return response


@router.get("/api/results")
async def get_results() -> dict:
    """Retorna resultados de la última prueba completada."""
    if _state.result is None:
        raise HTTPException(
            status_code=404,
            detail="No hay resultados disponibles",
        )

    result = _state.result

    if isinstance(result, MigrationReport):
        gen = MigrationReportGenerator(result)
        return {
            "mode": "migration",
            "console_report": gen.generate_console_report(),
            "migration_window_time_s": result.migration_window_time_s,
            "total_time_s": result.total_time_s,
            "total_onts": result.total_onts,
            "concurrency_level": result.concurrency_level,
        }

    # TestReport (provision mode)
    gen = ReportGenerator(result)
    return {
        "mode": "provision",
        "console_report": gen.generate_console_report(),
        "wall_clock_time_s": result.wall_clock_time_s,
        "total_onts": len(result.results),
        "success_count": result.success_count,
        "error_count": result.error_count,
        "concurrency_level": result.concurrency_level,
    }


@router.get("/api/results/csv")
async def export_csv() -> StreamingResponse:
    """Exporta resultados a CSV como StreamingResponse."""
    if _state.result is None:
        raise HTTPException(
            status_code=404,
            detail="No hay resultados disponibles",
        )

    result = _state.result
    buf = io.StringIO()

    if isinstance(result, MigrationReport):
        _write_migration_csv(buf, result)
        filename = "migration_report.csv"
    else:
        _write_provision_csv(buf, result)
        filename = "provision_report.csv"

    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@router.get("/api/ont/query")
async def query_ont(
    serial_number: str,
    olt_host: str,
    snmp_community: str,
    olt_model: str,
    snmp_port: int = 161,
    shelf: int = 0,
    slot: int = 0,
    pon_port: int = 0,
) -> dict:
    """Consulta la configuración de una ONT por serial number vía SNMP.

    Retorna 404 si la ONT no se encuentra, 502 si hay error de conexión SNMP.
    """
    # Validate olt_model
    try:
        req = OntQueryRequest(
            serial_number=serial_number,
            olt_host=olt_host,
            snmp_community=snmp_community,
            snmp_port=snmp_port,
            olt_model=olt_model,
            shelf=shelf,
            slot=slot,
            pon_port=pon_port,
        )
    except Exception as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    # Run SNMP operations in a thread pool to avoid blocking the async event loop.
    # pysnmp's Slim uses asyncio internally, and _run_async() creates a new event
    # loop when called from a thread — this deadlocks if called from the main loop.
    import asyncio

    def _do_query() -> dict:
        client = SNMPClient(
            host=req.olt_host,
            port=req.snmp_port,
            community=req.snmp_community,
            timeout=15.0,
        )
        svc = OntQueryService(client)

        # Resolve ont_id from serial number
        if req.olt_model == "huawei":
            ont_id = svc.resolve_ont_id_huawei(
                req.shelf, req.slot, req.pon_port, req.serial_number,
            )
        else:
            ont_id = svc.resolve_ont_id_zte(
                req.shelf, req.slot, req.pon_port, req.serial_number,
            )

        if ont_id is None:
            return {"_not_found": True, "serial": req.serial_number}

        # Query full ONT info
        if req.olt_model == "huawei":
            result = svc.query_huawei(req.shelf, req.slot, req.pon_port, ont_id)
        else:
            result = svc.query_zte(req.shelf, req.slot, req.pon_port, ont_id)

        return {
            "found": result.found,
            "serial_number": result.serial_number,
            "olt_model": result.olt_model,
            "ont_info": result.ont_info,
            "service_ports": result.service_ports,
        }

    try:
        result = await asyncio.to_thread(_do_query)
    except (SNMPConnectionError, SNMPTimeoutError) as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Error de conexión SNMP: {exc}",
        ) from exc

    if result.get("_not_found"):
        raise HTTPException(
            status_code=404,
            detail=f"ONT con serial {result['serial']} no encontrada en la OLT",
        )

    return result


# ---------------------------------------------------------------------------
# Migration Step 2 endpoint
# ---------------------------------------------------------------------------

@router.post("/api/migration/step2")
async def migration_step2(
    csv_file: UploadFile = File(...),
    olt_host: str = Form(...),
    olt_model: str = Form(...),
    snmp_community: str = Form(...),
    snmp_port: int = Form(161),
    shelf: int = Form(0),
    slot: int = Form(0),
    line_profile: str = Form("DEFAULT-LINE"),
    service_profile: str = Form("DEFAULT-SRV"),
    mgmt_vlan: int = Form(100),
    mgmt_user_vlan: int = Form(101),
    hsi_vlan: int = Form(200),
    hsi_user_vlan: int = Form(201),
    snmp_timeout: float = Form(15.0),
    snmp_retries: int = Form(0),
    concurrency_level: int = Form(1),
    serial_prefix: str = Form("TEST"),
) -> dict:
    """Paso 2 de migración: desaprovisionar + re-aprovisionar ONTs desde CSV.

    Acepta un CSV multipart con columnas serial_number, pon_port, ont_id.
    Valida columnas y seriales contra el ONT Store, luego ejecuta
    desaprovisionamiento seguido de re-aprovisionamiento.
    """
    # 1. Parse CSV
    try:
        raw = await csv_file.read()
        text = raw.decode("utf-8")
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Error leyendo CSV: {exc}") from exc

    reader = csv.DictReader(io.StringIO(text))
    if reader.fieldnames is None:
        raise HTTPException(status_code=422, detail="CSV vacío o sin encabezados")

    # 2. Validate required columns
    required_cols = {"serial_number", "pon_port", "ont_id"}
    present_cols = set(reader.fieldnames)
    missing = required_cols - present_cols
    if missing:
        raise HTTPException(
            status_code=422,
            detail=f"Columnas faltantes: {', '.join(sorted(missing))}",
        )

    # 3. Read rows
    rows = list(reader)
    if not rows:
        raise HTTPException(status_code=422, detail="CSV sin filas de datos")

    serial_numbers = [r["serial_number"] for r in rows]

    # 4. Validate serials exist in ONT Store
    try:
        store = OntStore()
        store.initialize()
        found_records = store.get_by_serials(serial_numbers, olt_host)
        store.close()
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Error accediendo al ONT Store: {exc}",
        ) from exc

    found_serials = {r.serial_number for r in found_records}
    unknown = [sn for sn in serial_numbers if sn not in found_serials]
    if unknown:
        raise HTTPException(
            status_code=422,
            detail=f"Serial numbers no encontrados: {', '.join(unknown)}",
        )

    # 5. Reconstruct OntParams from store records + CSV data
    records_by_serial = {r.serial_number: r for r in found_records}
    ont_params_list: list[OntParams] = []
    for row in rows:
        sn = row["serial_number"]
        rec = records_by_serial[sn]
        serial_hex = SerialNumberGenerator.to_snmp_hex(sn)
        ont_params_list.append(
            OntParams(
                pon_port=int(row["pon_port"]),
                ont_id=int(row["ont_id"]),
                serial_number=sn,
                serial_hex=serial_hex,
                shelf=rec.shelf,
                slot=rec.slot,
                line_profile=rec.line_profile,
                service_profile=rec.service_profile,
                description=f"PERF-{sn}",
                mgmt_vlan=rec.mgmt_vlan,
                mgmt_user_vlan=rec.mgmt_user_vlan,
                hsi_vlan=rec.hsi_vlan,
                hsi_user_vlan=rec.hsi_user_vlan,
                traffic_profile_index=1,
                iptv_us_traffic_index=2,
                iptv_ds_traffic_index=3,
                trace_id=str(uuid.uuid4()),
            )
        )

    # 6. Build config for ProvisioningService
    config = TestConfig(
        olt_model=olt_model,
        olt_host=olt_host,
        snmp_community=snmp_community,
        snmp_port=snmp_port,
        shelf=shelf,
        slot=slot,
        snmp_timeout=snmp_timeout,
        snmp_retries=snmp_retries,
        concurrency_level=concurrency_level,
        serial_prefix=serial_prefix,
        line_profile=line_profile,
        service_profile=service_profile,
        mgmt_vlan=mgmt_vlan,
        mgmt_user_vlan=mgmt_user_vlan,
        hsi_vlan=hsi_vlan,
        hsi_user_vlan=hsi_user_vlan,
    )

    emitter = EventEmitter()
    svc = ProvisioningService(config, emitter)

    # 7. Deprovision
    deprov_start = time.time()
    deprov_wall_start = time.perf_counter()
    deprov_results = svc.run_deprovision(ont_params_list)
    deprov_wall_end = time.perf_counter()
    deprov_end = time.time()

    deprov_serials = [p.serial_number for p in ont_params_list]

    # 8. Update store → deprovisioned
    try:
        store = OntStore()
        store.initialize()
        store.update_status(deprov_serials, olt_host, "deprovisioned")
        store.close()
    except Exception:
        logger.error("Failed to update store status to deprovisioned", exc_info=True)

    # 9. Re-provision
    reprov_start = time.time()
    reprov_wall_start = time.perf_counter()
    reprov_results = svc.run_provision(ont_params_list)
    reprov_wall_end = time.perf_counter()
    reprov_end = time.time()

    # 10. Update store → reprovisioned
    try:
        store = OntStore()
        store.initialize()
        store.update_status(deprov_serials, olt_host, "reprovisioned")
        store.close()
    except Exception:
        logger.error("Failed to update store status to reprovisioned", exc_info=True)

    # 11. Build migration report
    deprov_phase = MigrationPhaseResult(
        phase="deprovision",
        phase_number=2,
        start_time=deprov_start,
        end_time=deprov_end,
        wall_clock_time_s=deprov_wall_end - deprov_wall_start,
        total_duration_s=sum(r.total_duration_ms for r in deprov_results) / 1000.0,
        results=deprov_results,
        success_count=sum(1 for r in deprov_results if r.success),
        error_count=sum(1 for r in deprov_results if not r.success),
    )

    reprov_phase = MigrationPhaseResult(
        phase="reprovision",
        phase_number=3,
        start_time=reprov_start,
        end_time=reprov_end,
        wall_clock_time_s=reprov_wall_end - reprov_wall_start,
        total_duration_s=sum(r.total_duration_ms for r in reprov_results) / 1000.0,
        results=reprov_results,
        success_count=sum(1 for r in reprov_results if r.success),
        error_count=sum(1 for r in reprov_results if not r.success),
    )

    migration_window = deprov_phase.wall_clock_time_s + reprov_phase.wall_clock_time_s

    return {
        "status": "completed",
        "deprovision": {
            "wall_clock_time_s": deprov_phase.wall_clock_time_s,
            "total_duration_s": deprov_phase.total_duration_s,
            "success_count": deprov_phase.success_count,
            "error_count": deprov_phase.error_count,
            "avg_ont_time_ms": deprov_phase.avg_ont_time_ms,
        },
        "reprovision": {
            "wall_clock_time_s": reprov_phase.wall_clock_time_s,
            "total_duration_s": reprov_phase.total_duration_s,
            "success_count": reprov_phase.success_count,
            "error_count": reprov_phase.error_count,
            "avg_ont_time_ms": reprov_phase.avg_ont_time_ms,
        },
        "migration_window_time_s": migration_window,
        "total_onts": len(ont_params_list),
    }


# ---------------------------------------------------------------------------
# ONT Store endpoint
# ---------------------------------------------------------------------------

@router.get("/api/ont/store")
async def list_ont_store(
    olt_host: str | None = None,
    olt_model: str | None = None,
    status: str | None = None,
) -> list[dict]:
    """Retorna la lista de ONTs almacenadas con filtrado opcional."""
    try:
        store = OntStore()
        store.initialize()
        records = store.list_records(olt_host=olt_host, olt_model=olt_model, status=status)
        store.close()
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Error accediendo al ONT Store: {exc}",
        ) from exc

    return [
        {
            "serial_number": r.serial_number,
            "pon_port": r.pon_port,
            "ont_id": r.ont_id,
            "shelf": r.shelf,
            "slot": r.slot,
            "line_profile": r.line_profile,
            "service_profile": r.service_profile,
            "mgmt_vlan": r.mgmt_vlan,
            "mgmt_user_vlan": r.mgmt_user_vlan,
            "hsi_vlan": r.hsi_vlan,
            "hsi_user_vlan": r.hsi_user_vlan,
            "olt_host": r.olt_host,
            "olt_model": r.olt_model,
            "provisioned_at": r.provisioned_at,
            "status": r.status,
        }
        for r in records
    ]


# ---------------------------------------------------------------------------
# CSV helpers
# ---------------------------------------------------------------------------

def _write_provision_csv(buf: io.StringIO, report: TestReport) -> None:
    fieldnames = [
        "pon_port", "ont_id", "total_ms", "status",
        "serial_number", "line_profile", "service_profile",
        "mgmt_vlan", "mgmt_user_vlan", "hsi_vlan", "hsi_user_vlan",
    ]
    writer = csv.DictWriter(buf, fieldnames=fieldnames)
    writer.writeheader()
    for r in report.results:
        params = _state._ont_params_by_key.get((r.pon_port, r.ont_id))
        writer.writerow({
            "pon_port": r.pon_port,
            "ont_id": r.ont_id,
            "total_ms": f"{r.total_duration_ms:.2f}",
            "status": "success" if r.success else "error",
            "serial_number": params.serial_number if params else "",
            "line_profile": params.line_profile if params else "",
            "service_profile": params.service_profile if params else "",
            "mgmt_vlan": params.mgmt_vlan if params else "",
            "mgmt_user_vlan": params.mgmt_user_vlan if params else "",
            "hsi_vlan": params.hsi_vlan if params else "",
            "hsi_user_vlan": params.hsi_user_vlan if params else "",
        })


def _write_migration_csv(buf: io.StringIO, report: MigrationReport) -> None:
    fieldnames = [
        "pon_port", "ont_id", "serial_number",
        "line_profile", "service_profile", "mgmt_vlan", "hsi_vlan",
        "phase1_total_ms", "phase1_status",
        "phase2_total_ms", "phase2_status",
        "phase3_total_ms", "phase3_status",
        "migration_window_ms",
    ]
    writer = csv.DictWriter(buf, fieldnames=fieldnames)
    writer.writeheader()

    p2_by_key = {(r.pon_port, r.ont_id): r for r in report.phase2_deprovision.results}
    p3_by_key = {(r.pon_port, r.ont_id): r for r in report.phase3_reprovision.results}

    for p1 in report.phase1_provision.results:
        key = (p1.pon_port, p1.ont_id)
        p2 = p2_by_key.get(key)
        p3 = p3_by_key.get(key)
        p2_ms = p2.total_duration_ms if p2 else 0.0
        p3_ms = p3.total_duration_ms if p3 else 0.0
        params = _state._ont_params_by_key.get(key)
        writer.writerow({
            "pon_port": p1.pon_port,
            "ont_id": p1.ont_id,
            "serial_number": p1.serial_number,
            "line_profile": params.line_profile if params else "",
            "service_profile": params.service_profile if params else "",
            "mgmt_vlan": params.mgmt_vlan if params else "",
            "hsi_vlan": params.hsi_vlan if params else "",
            "phase1_total_ms": f"{p1.total_duration_ms:.2f}",
            "phase1_status": "success" if p1.success else "error",
            "phase2_total_ms": f"{p2_ms:.2f}" if p2 else "",
            "phase2_status": ("success" if p2.success else "error") if p2 else "",
            "phase3_total_ms": f"{p3_ms:.2f}" if p3 else "",
            "phase3_status": ("success" if p3.success else "error") if p3 else "",
            "migration_window_ms": f"{p2_ms + p3_ms:.2f}",
        })
