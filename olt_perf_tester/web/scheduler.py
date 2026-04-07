"""Scheduled Job Store & Scheduler Service — Persistencia y ejecución de jobs programados."""

from __future__ import annotations

import json
import logging
import os
import sqlite3
import threading
from dataclasses import dataclass
from datetime import datetime, timezone

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.date import DateTrigger

logger = logging.getLogger(__name__)


@dataclass
class ScheduledJob:
    """Registro de una ejecución programada."""

    id: int | None
    name: str
    config_json: str  # TestConfigRequest serializado
    schedule_type: str  # "once" | "daily" | "weekly"
    scheduled_at: str  # ISO 8601 datetime
    cron_expression: str | None
    status: str  # "pending" | "running" | "completed" | "failed" | "missed"
    last_run_at: str | None
    result_id: int | None  # FK a test_history
    created_at: str


_CREATE_TABLE_SQL = """\
CREATE TABLE IF NOT EXISTS scheduled_jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    config_json TEXT NOT NULL,
    schedule_type TEXT NOT NULL CHECK(schedule_type IN ('once', 'daily', 'weekly')),
    scheduled_at TEXT NOT NULL,
    cron_expression TEXT,
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK(status IN ('pending', 'running', 'completed', 'failed', 'missed')),
    last_run_at TEXT,
    result_id INTEGER REFERENCES test_history(id),
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
"""

_INSERT_SQL = """\
INSERT INTO scheduled_jobs
    (name, config_json, schedule_type, scheduled_at, cron_expression)
VALUES (?, ?, ?, ?, ?)
"""

_SELECT_BY_ID_SQL = """\
SELECT id, name, config_json, schedule_type, scheduled_at, cron_expression,
       status, last_run_at, result_id, created_at
FROM scheduled_jobs WHERE id = ?
"""

_SELECT_ALL_SQL = """\
SELECT id, name, config_json, schedule_type, scheduled_at, cron_expression,
       status, last_run_at, result_id, created_at
FROM scheduled_jobs ORDER BY created_at DESC
"""

_UPDATE_STATUS_SQL = """\
UPDATE scheduled_jobs
SET status = ?, last_run_at = COALESCE(?, last_run_at),
    result_id = COALESCE(?, result_id)
WHERE id = ?
"""

_DELETE_SQL = "DELETE FROM scheduled_jobs WHERE id = ?"


class ScheduledJobStore:
    """Capa de persistencia SQLite para ejecuciones programadas."""

    def __init__(self, db_path: str = "data/olt_perf_tester.db") -> None:
        self._db_path = db_path
        self._conn: sqlite3.Connection | None = None
        self._degraded = False

    def initialize(self) -> None:
        """Crea la base de datos y tablas si no existen."""
        try:
            db_dir = os.path.dirname(self._db_path)
            if db_dir:
                os.makedirs(db_dir, exist_ok=True)
            self._conn = sqlite3.connect(self._db_path, check_same_thread=False)
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute(_CREATE_TABLE_SQL)
            self._conn.commit()
        except Exception:
            logger.error(
                "No se pudo crear la BD en %s, modo degradado",
                self._db_path,
                exc_info=True,
            )
            self._degraded = True
            self._conn = None

    def create(self, job: ScheduledJob) -> ScheduledJob:
        """Crea un nuevo job programado. Retorna el job con ID asignado."""
        if self._degraded or self._conn is None:
            raise RuntimeError("Store no disponible (modo degradado)")
        cur = self._conn.execute(
            _INSERT_SQL,
            (
                job.name,
                job.config_json,
                job.schedule_type,
                job.scheduled_at,
                job.cron_expression,
            ),
        )
        self._conn.commit()
        return self.get_by_id(cur.lastrowid)  # type: ignore[return-value]

    def get_by_id(self, job_id: int) -> ScheduledJob | None:
        """Retorna un job por ID o None si no existe."""
        if self._degraded or self._conn is None:
            return None
        row = self._conn.execute(_SELECT_BY_ID_SQL, (job_id,)).fetchone()
        return self._row_to_job(row) if row else None

    def list_all(self) -> list[ScheduledJob]:
        """Retorna todos los jobs ordenados por fecha de creación descendente."""
        if self._degraded or self._conn is None:
            return []
        rows = self._conn.execute(_SELECT_ALL_SQL).fetchall()
        return [self._row_to_job(row) for row in rows]

    def update_status(
        self,
        job_id: int,
        status: str,
        last_run_at: str | None = None,
        result_id: int | None = None,
    ) -> ScheduledJob | None:
        """Actualiza el estado de un job. Retorna el job actualizado o None."""
        if self._degraded or self._conn is None:
            return None
        self._conn.execute(
            _UPDATE_STATUS_SQL,
            (status, last_run_at, result_id, job_id),
        )
        self._conn.commit()
        return self.get_by_id(job_id)

    def delete(self, job_id: int) -> bool:
        """Elimina un job por ID. Retorna True si se eliminó."""
        if self._degraded or self._conn is None:
            return False
        cur = self._conn.execute(_DELETE_SQL, (job_id,))
        self._conn.commit()
        return cur.rowcount > 0

    def close(self) -> None:
        """Cierra la conexión SQLite."""
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    @staticmethod
    def _row_to_job(row: tuple) -> ScheduledJob:
        return ScheduledJob(
            id=row[0],
            name=row[1],
            config_json=row[2],
            schedule_type=row[3],
            scheduled_at=row[4],
            cron_expression=row[5],
            status=row[6],
            last_run_at=row[7],
            result_id=row[8],
            created_at=row[9],
        )


# ---------------------------------------------------------------------------
# SchedulerService — Orquestación de jobs con APScheduler
# ---------------------------------------------------------------------------


class SchedulerService:
    """Servicio de ejecuciones programadas con APScheduler (AsyncIOScheduler).

    Integra la persistencia de ``ScheduledJobStore`` con la ejecución real
    de pruebas, guardando resultados en ``TestHistoryStore`` y generando
    alarmas vía ``AlarmService``.
    """

    def __init__(
        self,
        db_path: str = "data/olt_perf_tester.db",
        *,
        history_store: object | None = None,
        alarm_service: object | None = None,
        run_test_fn: object | None = None,
    ) -> None:
        self._store = ScheduledJobStore(db_path=db_path)
        self._scheduler = BackgroundScheduler()
        self._history_store = history_store  # TestHistoryStore
        self._alarm_service = alarm_service  # AlarmService
        self._run_test_fn = run_test_fn  # callable(config_dict) -> TestHistoryRecord
        self._lock = threading.Lock()

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def start(self) -> None:
        """Inicializa el store, detecta jobs perdidos e inicia el scheduler."""
        self._store.initialize()
        self.check_missed_jobs()
        # Re-schedule pending jobs
        for job in self._store.list_all():
            if job.status == "pending":
                self._schedule_apscheduler_job(job)
        if not self._scheduler.running:
            self._scheduler.start()

    def stop(self) -> None:
        """Detiene el scheduler y cierra el store."""
        if self._scheduler.running:
            self._scheduler.shutdown(wait=False)
        self._store.close()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def add_job(self, job: ScheduledJob) -> ScheduledJob:
        """Persiste un nuevo job y lo programa en APScheduler."""
        created = self._store.create(job)
        self._schedule_apscheduler_job(created)
        return created

    def cancel_job(self, job_id: int) -> bool:
        """Cancela un job pendiente. Retorna True si se eliminó."""
        job = self._store.get_by_id(job_id)
        if job is None:
            return False
        if job.status != "pending":
            return False
        # Remove from APScheduler if present
        ap_job_id = f"scheduled_job_{job_id}"
        try:
            self._scheduler.remove_job(ap_job_id)
        except Exception:
            pass  # Job may not be in APScheduler yet
        return self._store.delete(job_id)

    def list_jobs(self) -> list[ScheduledJob]:
        """Retorna todos los jobs."""
        return self._store.list_all()

    def check_missed_jobs(self) -> None:
        """Marca como 'missed' los jobs pendientes cuya hora ya pasó."""
        now = datetime.now(timezone.utc)
        for job in self._store.list_all():
            if job.status != "pending":
                continue
            try:
                scheduled_dt = datetime.fromisoformat(job.scheduled_at)
                # Make aware if naive
                if scheduled_dt.tzinfo is None:
                    scheduled_dt = scheduled_dt.replace(tzinfo=timezone.utc)
                if scheduled_dt < now:
                    self._store.update_status(job.id, "missed")  # type: ignore[arg-type]
                    self._create_missed_alarm(job)
            except (ValueError, TypeError):
                # Can't parse date — mark as missed to be safe
                self._store.update_status(job.id, "missed")  # type: ignore[arg-type]
                self._create_missed_alarm(job)

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _schedule_apscheduler_job(self, job: ScheduledJob) -> None:
        """Registra un job en APScheduler con el trigger adecuado."""
        ap_job_id = f"scheduled_job_{job.id}"
        trigger = self._build_trigger(job)
        if trigger is None:
            return
        self._scheduler.add_job(
            self._execute_job,
            trigger=trigger,
            id=ap_job_id,
            args=[job.id],
            replace_existing=True,
        )

    def _build_trigger(self, job: ScheduledJob):  # noqa: ANN202
        """Construye el trigger de APScheduler según schedule_type."""
        try:
            run_date = datetime.fromisoformat(job.scheduled_at)
        except (ValueError, TypeError):
            return None

        if job.schedule_type == "once":
            return DateTrigger(run_date=run_date)
        elif job.schedule_type == "daily":
            if job.cron_expression:
                return CronTrigger.from_crontab(job.cron_expression)
            return CronTrigger(hour=run_date.hour, minute=run_date.minute)
        elif job.schedule_type == "weekly":
            if job.cron_expression:
                return CronTrigger.from_crontab(job.cron_expression)
            return CronTrigger(
                day_of_week=run_date.weekday(),
                hour=run_date.hour,
                minute=run_date.minute,
            )
        return None

    def _execute_job(self, job_id: int) -> None:
        """Callback ejecutado por APScheduler cuando llega la hora del job."""
        with self._lock:
            job = self._store.get_by_id(job_id)
            if job is None or job.status not in ("pending",):
                return

            now_iso = datetime.now(timezone.utc).isoformat()
            self._store.update_status(job_id, "running", last_run_at=now_iso)

        try:
            config_dict = json.loads(job.config_json)
            result_record = None

            if self._run_test_fn is not None:
                result_record = self._run_test_fn(config_dict)

            result_id = result_record.id if result_record and hasattr(result_record, "id") else None
            finished_iso = datetime.now(timezone.utc).isoformat()
            self._store.update_status(
                job_id, "completed", last_run_at=finished_iso, result_id=result_id
            )
        except Exception as exc:
            logger.error("Job %d falló: %s", job_id, exc, exc_info=True)
            failed_iso = datetime.now(timezone.utc).isoformat()
            self._store.update_status(job_id, "failed", last_run_at=failed_iso)
            self._create_failed_alarm(job_id, str(exc))

    def _create_missed_alarm(self, job: ScheduledJob) -> None:
        """Genera una alarma informativa para un job perdido."""
        if self._alarm_service is None:
            return
        try:
            from olt_perf_tester.web.alarm_service import Alarm

            self._alarm_service.create_alarm(
                Alarm(
                    id=None,
                    severity="info",
                    message=f"Ejecución programada perdida: {job.name}",
                    detail=f"Programada para {job.scheduled_at}, marcada como missed al reiniciar",
                    source="scheduler",
                    read=False,
                    created_at="",
                )
            )
        except Exception:
            logger.warning("No se pudo crear alarma para job perdido %s", job.name)

    def _create_failed_alarm(self, job_id: int, error: str) -> None:
        """Genera una alarma de error para un job fallido."""
        if self._alarm_service is None:
            return
        try:
            from olt_perf_tester.web.alarm_service import Alarm

            self._alarm_service.create_alarm(
                Alarm(
                    id=None,
                    severity="error",
                    message=f"Ejecución programada fallida (job_id={job_id})",
                    detail=error,
                    source="scheduler",
                    read=False,
                    created_at="",
                )
            )
        except Exception:
            logger.warning("No se pudo crear alarma para job fallido %d", job_id)
