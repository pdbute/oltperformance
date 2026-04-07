"""Endpoints de historial de pruebas — Dashboard Histórico."""

from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException

from olt_perf_tester.web.history_store import TestHistoryRecord, TestHistoryStore
from olt_perf_tester.web.routes import get_history_store

logger = logging.getLogger("olt_perf_tester.web.history_routes")

history_router = APIRouter(prefix="/api/history", tags=["Dashboard Histórico"])


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _require_store() -> TestHistoryStore:
    """Retorna el store o lanza 503 si no está disponible."""
    store = get_history_store()
    if store is None:
        raise HTTPException(status_code=503, detail="TestHistoryStore no disponible")
    return store


def _record_to_dict(rec: TestHistoryRecord) -> dict:
    """Convierte un TestHistoryRecord a dict para respuesta JSON."""
    return {
        "id": rec.id,
        "timestamp": rec.timestamp,
        "mode": rec.mode,
        "olt_model": rec.olt_model,
        "olt_host": rec.olt_host,
        "total_onts": rec.total_onts,
        "success_count": rec.success_count,
        "error_count": rec.error_count,
        "wall_clock_time_s": rec.wall_clock_time_s,
        "avg_ont_time_ms": rec.avg_ont_time_ms,
        "concurrency_level": rec.concurrency_level,
        "config_json": rec.config_json,
        "migration_window_s": rec.migration_window_s,
        "console_report": rec.console_report,
        "created_at": rec.created_at,
    }


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@history_router.get(
    "",
    summary="Listar resultados históricos",
    description="Retorna resultados históricos de pruebas con filtros opcionales por modelo OLT, modo de ejecución y rango de fechas.",
)
async def list_history(
    olt_model: str | None = None,
    mode: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
) -> list[dict]:
    """Retorna resultados históricos filtrados por modelo OLT, modo y rango de fechas."""
    store = _require_store()
    records = store.filter(
        olt_model=olt_model,
        mode=mode,
        date_from=date_from,
        date_to=date_to,
    )
    return [_record_to_dict(r) for r in records]


@history_router.get(
    "/chart-data",
    summary="Datos para gráficos Chart.js",
    description=(
        "Retorna las últimas 50 ejecuciones formateadas para Chart.js. "
        "Incluye labels (timestamps) y datasets para avg_ont_time_ms, success_count y error_count, ordenados cronológicamente."
    ),
)
async def chart_data() -> dict:
    """Retorna las últimas 50 ejecuciones formateadas para Chart.js.

    Incluye labels (timestamps) y datasets para avg_ont_time_ms,
    success_count y error_count, ordenados cronológicamente.
    """
    store = _require_store()
    records = store.list_recent(limit=50)
    # Ordenar cronológicamente por timestamp (list_recent retorna por created_at DESC)
    records.sort(key=lambda r: r.timestamp)
    return {
        "labels": [r.timestamp for r in records],
        "datasets": {
            "avg_ont_time_ms": [r.avg_ont_time_ms for r in records],
            "success_count": [r.success_count for r in records],
            "error_count": [r.error_count for r in records],
        },
    }


@history_router.get(
    "/{record_id}",
    summary="Detalle de ejecución histórica",
    description="Retorna el detalle completo de una ejecución histórica por su ID, incluyendo configuración, métricas y reporte de consola.",
)
async def get_history_detail(record_id: int) -> dict:
    """Retorna el detalle completo de una ejecución histórica por ID."""
    store = _require_store()
    record = store.get_by_id(record_id)
    if record is None:
        raise HTTPException(
            status_code=404,
            detail=f"Registro histórico con ID {record_id} no encontrado",
        )
    return _record_to_dict(record)
