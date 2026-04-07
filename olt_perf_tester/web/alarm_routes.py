"""Endpoints para gestión de alarmas del sistema."""

from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from olt_perf_tester.web.alarm_service import AlarmService

logger = logging.getLogger("olt_perf_tester.web.alarm_routes")

alarm_router = APIRouter(tags=["Alarmas"])

# ---------------------------------------------------------------------------
# AlarmService singleton — inicializado en startup de app.py
# ---------------------------------------------------------------------------
_alarm_service: AlarmService | None = None


def init_alarm_service(service: AlarmService | None) -> None:
    """Inyecta el AlarmService singleton."""
    global _alarm_service
    _alarm_service = service


def get_alarm_service() -> AlarmService:
    """Retorna el service o lanza 503 si no está disponible."""
    if _alarm_service is None:
        raise HTTPException(status_code=503, detail="AlarmService no disponible")
    return _alarm_service


# ---------------------------------------------------------------------------
# Pydantic models
# ---------------------------------------------------------------------------

class AlarmResponse(BaseModel):
    """Modelo de respuesta para una alarma."""
    id: int
    severity: str
    message: str
    detail: str | None
    source: str
    read: bool
    created_at: str


class AlarmCountResponse(BaseModel):
    """Modelo de respuesta para el conteo de alarmas no leídas."""
    count: int


class AlarmReadResponse(BaseModel):
    """Modelo de respuesta al marcar una alarma como leída."""
    success: bool


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@alarm_router.get(
    "/api/alarms",
    response_model=list[AlarmResponse],
    summary="Lista alarmas",
    description="Retorna todas las alarmas del sistema, opcionalmente filtradas por estado de lectura.",
)
async def list_alarms(unread: bool = False):
    """Lista alarmas del sistema.

    Parámetro opcional `unread=true` para filtrar solo las no leídas.
    """
    svc = get_alarm_service()
    alarms = svc.list_alarms(unread_only=unread)
    return [
        AlarmResponse(
            id=a.id,  # type: ignore[arg-type]
            severity=a.severity,
            message=a.message,
            detail=a.detail,
            source=a.source,
            read=a.read,
            created_at=a.created_at,
        )
        for a in alarms
    ]


@alarm_router.put(
    "/api/alarms/{alarm_id}/read",
    response_model=AlarmReadResponse,
    summary="Marca alarma como leída",
    description="Marca una alarma específica como leída. Retorna success=false si ya estaba leída o no existe.",
)
async def mark_alarm_read(alarm_id: int):
    """Marca una alarma como leída por su ID."""
    svc = get_alarm_service()
    updated = svc.mark_read(alarm_id)
    if not updated:
        raise HTTPException(
            status_code=404,
            detail=f"Alarma con ID {alarm_id} no encontrada o ya leída",
        )
    return AlarmReadResponse(success=True)


@alarm_router.get(
    "/api/alarms/count",
    response_model=AlarmCountResponse,
    summary="Conteo de alarmas no leídas",
    description="Retorna el número de alarmas que aún no han sido leídas.",
)
async def get_alarm_count():
    """Retorna el número de alarmas no leídas."""
    svc = get_alarm_service()
    count = svc.get_unread_count()
    return AlarmCountResponse(count=count)
