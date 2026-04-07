"""Alarm Service — Capa de persistencia SQLite para alarmas."""

from __future__ import annotations

import logging
import os
import sqlite3
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class Alarm:
    """Registro de una alarma del sistema."""

    id: int | None
    severity: str  # "error" | "warning" | "info"
    message: str
    detail: str | None
    source: str  # "provision" | "migration" | "health" | "scheduler"
    read: bool
    created_at: str


_CREATE_TABLE_SQL = """\
CREATE TABLE IF NOT EXISTS alarms (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    severity TEXT NOT NULL CHECK(severity IN ('error', 'warning', 'info')),
    message TEXT NOT NULL,
    detail TEXT,
    source TEXT NOT NULL,
    read INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
"""

_INSERT_SQL = """\
INSERT INTO alarms (severity, message, detail, source)
VALUES (?, ?, ?, ?)
"""

_SELECT_BY_ID_SQL = """\
SELECT id, severity, message, detail, source, read, created_at
FROM alarms WHERE id = ?
"""

_SELECT_ALL_SQL = """\
SELECT id, severity, message, detail, source, read, created_at
FROM alarms ORDER BY created_at DESC
"""

_SELECT_UNREAD_SQL = """\
SELECT id, severity, message, detail, source, read, created_at
FROM alarms WHERE read = 0 ORDER BY created_at DESC
"""

_MARK_READ_SQL = "UPDATE alarms SET read = 1 WHERE id = ? AND read = 0"

_UNREAD_COUNT_SQL = "SELECT COUNT(*) FROM alarms WHERE read = 0"


class AlarmService:
    """Capa de persistencia SQLite para alarmas."""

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

    def create_alarm(self, alarm: Alarm) -> Alarm:
        """Crea una nueva alarma. Retorna la alarma con ID asignado."""
        if self._degraded or self._conn is None:
            raise RuntimeError("Store no disponible (modo degradado)")
        cur = self._conn.execute(
            _INSERT_SQL,
            (alarm.severity, alarm.message, alarm.detail, alarm.source),
        )
        self._conn.commit()
        return self._get_by_id(cur.lastrowid)  # type: ignore[arg-type]

    def list_alarms(self, unread_only: bool = False) -> list[Alarm]:
        """Retorna alarmas ordenadas por fecha descendente."""
        if self._degraded or self._conn is None:
            return []
        sql = _SELECT_UNREAD_SQL if unread_only else _SELECT_ALL_SQL
        rows = self._conn.execute(sql).fetchall()
        return [self._row_to_alarm(row) for row in rows]

    def mark_read(self, alarm_id: int) -> bool:
        """Marca una alarma como leída. Retorna True si se actualizó."""
        if self._degraded or self._conn is None:
            return False
        cur = self._conn.execute(_MARK_READ_SQL, (alarm_id,))
        self._conn.commit()
        return cur.rowcount > 0

    def get_unread_count(self) -> int:
        """Retorna el número de alarmas no leídas."""
        if self._degraded or self._conn is None:
            return 0
        row = self._conn.execute(_UNREAD_COUNT_SQL).fetchone()
        return row[0] if row else 0

    def close(self) -> None:
        """Cierra la conexión SQLite."""
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _get_by_id(self, alarm_id: int) -> Alarm:
        """Retorna una alarma por ID. Uso interno."""
        assert self._conn is not None
        row = self._conn.execute(_SELECT_BY_ID_SQL, (alarm_id,)).fetchone()
        assert row is not None
        return self._row_to_alarm(row)

    @staticmethod
    def _row_to_alarm(row: tuple) -> Alarm:
        return Alarm(
            id=row[0],
            severity=row[1],
            message=row[2],
            detail=row[3],
            source=row[4],
            read=bool(row[5]),
            created_at=row[6],
        )
