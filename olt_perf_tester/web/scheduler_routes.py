"""Endpoints del programador de ejecuciones."""

from __future__ import annotations

import json
import logging

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from olt_perf_tester.web.routes import TestConfigRequest
from olt_perf_tester.web.scheduler import ScheduledJob, SchedulerService

logger = logging.getLogger("olt_perf_tester.web.scheduler_routes")

scheduler_router = APIRouter(prefix="/api/scheduler", tags=["Programador"])

# ---------------------------------------------------------------------------
# Module-level singleton (set during app startup)
# ---------------------------------------------------------------------------
_scheduler_service: SchedulerService | None = None


def init_scheduler_service(svc: SchedulerService) -> None:
    """Inyecta la instancia de SchedulerService (llamado desde app.py startup)."""
    global _scheduler_service
    _scheduler_service = svc


def get_scheduler_service() -> SchedulerService | None:
    """Retorna la instancia global de SchedulerService."""
    return _scheduler_service


# ---------------------------------------------------------------------------
# Request model
# ---------------------------------------------------------------------------

class ScheduledJobRequest(BaseModel):
    """Modelo de request para crear una ejecución programada."""

    name: str
    config: TestConfigRequest
    schedule_type: str  # "once" | "daily" | "weekly"
    scheduled_at: str   # ISO 8601


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@scheduler_router.get(
    "/jobs",
    summary="Listar ejecuciones programadas",
    description="Retorna todas las ejecuciones programadas con su estado actual (pending, running, completed, failed, missed).",
)
async def list_jobs() -> list[dict]:
    """Retorna todas las ejecuciones programadas con su estado."""
    svc = _scheduler_service
    if svc is None:
        raise HTTPException(status_code=503, detail="Servicio de programador no disponible")
    jobs = svc.list_jobs()
    return [_job_to_dict(j) for j in jobs]


@scheduler_router.post(
    "/jobs",
    summary="Crear ejecución programada",
    description="Crea una nueva ejecución programada. Tipos soportados: once (única vez), daily (diaria) y weekly (semanal).",
    status_code=201,
)
async def create_job(req: ScheduledJobRequest) -> dict:
    """Crea una nueva ejecución programada (once/daily/weekly)."""
    svc = _scheduler_service
    if svc is None:
        raise HTTPException(status_code=503, detail="Servicio de programador no disponible")

    if req.schedule_type not in ("once", "daily", "weekly"):
        raise HTTPException(status_code=422, detail="schedule_type debe ser 'once', 'daily' o 'weekly'")

    config_json = req.config.model_dump_json()

    job = ScheduledJob(
        id=None,
        name=req.name,
        config_json=config_json,
        schedule_type=req.schedule_type,
        scheduled_at=req.scheduled_at,
        cron_expression=None,
        status="pending",
        last_run_at=None,
        result_id=None,
        created_at="",
    )

    created = svc.add_job(job)
    return _job_to_dict(created)


@scheduler_router.delete(
    "/jobs/{job_id}",
    summary="Cancelar ejecución pendiente",
    description="Cancela una ejecución programada que esté en estado pendiente. Retorna 404 si el job no existe o no está pendiente.",
)
async def cancel_job(job_id: int) -> dict:
    """Cancela una ejecución programada pendiente."""
    svc = _scheduler_service
    if svc is None:
        raise HTTPException(status_code=503, detail="Servicio de programador no disponible")

    if not svc.cancel_job(job_id):
        raise HTTPException(
            status_code=404,
            detail=f"Job {job_id} no encontrado o no está pendiente",
        )
    return {"detail": "Job cancelado correctamente"}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _job_to_dict(job: ScheduledJob) -> dict:
    """Convierte un ScheduledJob a dict para la respuesta JSON."""
    return {
        "id": job.id,
        "name": job.name,
        "config": json.loads(job.config_json) if job.config_json else {},
        "schedule_type": job.schedule_type,
        "scheduled_at": job.scheduled_at,
        "status": job.status,
        "last_run_at": job.last_run_at,
        "result_id": job.result_id,
        "created_at": job.created_at,
    }
