"""Endpoints de importación CSV para aprovisionamiento batch de ONTs."""

from __future__ import annotations

import logging
from dataclasses import asdict

from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from olt_perf_tester.config import TestConfig
from olt_perf_tester.events import EventEmitter
from olt_perf_tester.web.csv_import import CSVImportService

logger = logging.getLogger("olt_perf_tester.web.csv")

csv_router = APIRouter(prefix="/api/csv", tags=["CSV Import"])


@csv_router.post("/validate", summary="Validar CSV sin ejecutar")
async def validate_csv(
    file: UploadFile = File(..., description="Archivo CSV con datos de ONTs"),
) -> dict:
    """Valida un archivo CSV de ONTs sin ejecutar aprovisionamiento.

    Retorna vista previa (primeras 10 filas), total de filas,
    columnas encontradas y errores de validación si los hay.
    """
    try:
        raw = await file.read()
        csv_content = raw.decode("utf-8")
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Error leyendo CSV: {exc}") from exc

    svc = CSVImportService()
    result = svc.validate(csv_content)

    return asdict(result)


@csv_router.post("/import", summary="Importar CSV y ejecutar aprovisionamiento batch")
async def import_csv(
    file: UploadFile = File(..., description="Archivo CSV con datos de ONTs"),
    olt_host: str = Form(...),
    olt_model: str = Form("huawei"),
    snmp_community: str = Form("public"),
    snmp_port: int = Form(161),
    shelf: int = Form(0),
    slot: int = Form(0),
    line_profile: str = Form("DEFAULT-LINE"),
    service_profile: str = Form("DEFAULT-SRV"),
    mgmt_vlan: int = Form(100),
    hsi_vlan: int = Form(200),
    snmp_timeout: float = Form(15.0),
    snmp_retries: int = Form(0),
    concurrency_level: int = Form(1),
    serial_prefix: str = Form("TEST"),
) -> dict:
    """Valida y ejecuta el aprovisionamiento batch desde un archivo CSV.

    Primero valida el CSV. Si hay errores, retorna HTTP 422 con los detalles.
    Si es válido, ejecuta el aprovisionamiento usando la configuración proporcionada.
    """
    try:
        raw = await file.read()
        csv_content = raw.decode("utf-8")
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Error leyendo CSV: {exc}") from exc

    svc = CSVImportService()

    # Validate first
    validation = svc.validate(csv_content)
    if not validation.valid:
        raise HTTPException(
            status_code=422,
            detail={
                "message": "CSV contiene errores de validación",
                "errors": validation.errors,
            },
        )

    # Build TestConfig from form fields
    config = TestConfig(
        olt_model=olt_model,
        olt_host=olt_host,
        snmp_community=snmp_community,
        snmp_port=snmp_port,
        shelf=shelf,
        slot=slot,
        pon_ports=[0],
        onts_per_port=1,
        serial_prefix=serial_prefix,
        line_profile=line_profile,
        service_profile=service_profile,
        mgmt_vlan=mgmt_vlan,
        hsi_vlan=hsi_vlan,
        snmp_timeout=snmp_timeout,
        snmp_retries=snmp_retries,
        concurrency_level=concurrency_level,
    )

    emitter = EventEmitter()

    try:
        result = svc.execute(csv_content, config, emitter)
    except Exception as exc:
        logger.error("Error ejecutando importación CSV: %s", exc)
        raise HTTPException(
            status_code=500,
            detail=f"Error ejecutando aprovisionamiento: {exc}",
        ) from exc

    return {
        "total": result.total,
        "success_count": result.success_count,
        "error_count": result.error_count,
        "results": [asdict(r) for r in result.results],
    }
