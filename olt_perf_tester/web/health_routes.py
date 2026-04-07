"""Endpoint de monitoreo de salud de OLT."""

from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from olt_perf_tester.engines.snmp_client import SNMPClient
from olt_perf_tester.web.health_monitor import HealthMonitorService, classify_threshold
from olt_perf_tester.web.olt_routes import get_olt_store

logger = logging.getLogger("olt_perf_tester.web.health_routes")

health_router = APIRouter(tags=["Salud"])


class HealthMetricResponse(BaseModel):
    """Respuesta de una métrica individual de salud."""

    value: float | None
    color: str | None  # "green" | "yellow" | "red" | None
    error: str | None


class HealthResponse(BaseModel):
    """Respuesta del endpoint de salud de una OLT."""

    olt_id: int
    olt_name: str
    model: str
    timestamp: str
    cpu: HealthMetricResponse
    memory: HealthMetricResponse
    temperature: HealthMetricResponse


def _build_metric_response(
    value: float | None, metric_name: str, errors: dict[str, str]
) -> HealthMetricResponse:
    """Construye la respuesta de una métrica individual."""
    if value is not None:
        return HealthMetricResponse(
            value=value,
            color=classify_threshold(value),
            error=None,
        )
    return HealthMetricResponse(
        value=None,
        color=None,
        error=errors.get(metric_name, "No disponible"),
    )


@health_router.get(
    "/api/health/{olt_id}",
    response_model=HealthResponse,
    summary="Métricas de salud de una OLT",
    description=(
        "Obtiene métricas de salud (CPU, memoria, temperatura) de una OLT vía SNMP. "
        "Retorna los valores con clasificación de umbral por color: green (0-60%), yellow (61-80%), red (81-100%). "
        "Retorna 404 si la OLT no existe."
    ),
)
async def get_health(olt_id: int):
    """Obtiene métricas de salud (CPU, memoria, temperatura) de una OLT.

    Consulta vía SNMP los OIDs de salud correspondientes al modelo de la OLT
    y retorna los valores con clasificación de umbral por color.
    """
    store = get_olt_store()
    device = store.get_by_id(olt_id)
    if device is None:
        raise HTTPException(status_code=404, detail=f"OLT con ID {olt_id} no encontrada")

    try:
        snmp_client = SNMPClient(
            host=device.ip_address,
            port=device.snmp_port,
            community=device.snmp_community,
            timeout=5,
            retries=0,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Error creando cliente SNMP: {exc}",
        )

    svc = HealthMonitorService(snmp_client=snmp_client, olt_model=device.model)

    # SNMPClient usa asyncio internamente (pysnmp 7.x). Como estamos dentro
    # del event loop de uvicorn, ejecutamos la consulta SNMP en un thread
    # separado para evitar "Cannot run the event loop while another loop is running".
    import asyncio
    metrics = await asyncio.to_thread(svc.get_health)

    return HealthResponse(
        olt_id=device.id,  # type: ignore[arg-type]
        olt_name=device.name,
        model=device.model,
        timestamp=metrics.timestamp,
        cpu=_build_metric_response(metrics.cpu_percent, "cpu", metrics.errors),
        memory=_build_metric_response(metrics.memory_percent, "memory", metrics.errors),
        temperature=_build_metric_response(
            metrics.temperature_celsius, "temperature", metrics.errors
        ),
    )
