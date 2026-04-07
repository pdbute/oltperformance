"""Test History Store — Capa de persistencia SQLite para historial de pruebas."""

from __future__ import annotations

import logging
import os
import sqlite3
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class TestHistoryRecord:
    """Registro de una ejecución de prueba en el historial."""

    id: int | None
    timestamp: str
    mode: str  # "provision" | "migration"
    olt_model: str
    olt_host: str
    total_onts: int
    success_count: int
    error_count: int
    wall_clock_time_s: float
    avg_ont_time_ms: float
    concurrency_level: int
    config_json: str  # Configuración completa serializada
    migration_window_s: float | None
    console_report: str
    created_at: str


_CREATE_TABLE_SQL = """\
CREATE TABLE IF NOT EXISTS test_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp TEXT NOT NULL,
    mode TEXT NOT NULL,
    olt_model TEXT NOT NULL,
    olt_host TEXT NOT NULL,
    total_onts INTEGER NOT NULL,
    success_count INTEGER NOT NULL,
    error_count INTEGER NOT NULL,
    wall_clock_time_s REAL NOT NULL,
    avg_ont_time_ms REAL NOT NULL,
    concurrency_level INTEGER NOT NULL DEFAULT 1,
    config_json TEXT NOT NULL,
    migration_window_s REAL,
    console_report TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
"""

_INSERT_SQL = """\
INSERT INTO test_history
    (timestamp, mode, olt_model, olt_host, total_onts, success_count,
     error_count, wall_clock_time_s, avg_ont_time_ms, concurrency_level,
     config_json, migration_window_s, console_report)
VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
"""

_SELECT_BY_ID_SQL = """\
SELECT id, timestamp, mode, olt_model, olt_host, total_onts, success_count,
       error_count, wall_clock_time_s, avg_ont_time_ms, concurrency_level,
       config_json, migration_window_s, console_report, created_at
FROM test_history WHERE id = ?
"""

_SELECT_RECENT_SQL = """\
SELECT id, timestamp, mode, olt_model, olt_host, total_onts, success_count,
       error_count, wall_clock_time_s, avg_ont_time_ms, concurrency_level,
       config_json, migration_window_s, console_report, created_at
FROM test_history ORDER BY created_at DESC LIMIT ?
"""


class TestHistoryStore:
    """Capa de persistencia SQLite para historial de pruebas."""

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

    def save(self, record: TestHistoryRecord) -> TestHistoryRecord:
        """Guarda un registro de prueba. Retorna el registro con ID asignado."""
        if self._degraded or self._conn is None:
            raise RuntimeError("Store no disponible (modo degradado)")
        cur = self._conn.execute(
            _INSERT_SQL,
            (
                record.timestamp,
                record.mode,
                record.olt_model,
                record.olt_host,
                record.total_onts,
                record.success_count,
                record.error_count,
                record.wall_clock_time_s,
                record.avg_ont_time_ms,
                record.concurrency_level,
                record.config_json,
                record.migration_window_s,
                record.console_report,
            ),
        )
        self._conn.commit()
        return self.get_by_id(cur.lastrowid)  # type: ignore[return-value]

    def get_by_id(self, record_id: int) -> TestHistoryRecord | None:
        """Retorna un registro por ID o None si no existe."""
        if self._degraded or self._conn is None:
            return None
        row = self._conn.execute(_SELECT_BY_ID_SQL, (record_id,)).fetchone()
        return self._row_to_record(row) if row else None

    def list_recent(self, limit: int = 50) -> list[TestHistoryRecord]:
        """Retorna los registros más recientes, ordenados por fecha descendente."""
        if self._degraded or self._conn is None:
            return []
        rows = self._conn.execute(_SELECT_RECENT_SQL, (limit,)).fetchall()
        return [self._row_to_record(row) for row in rows]

    def filter(
        self,
        olt_model: str | None = None,
        mode: str | None = None,
        date_from: str | None = None,
        date_to: str | None = None,
    ) -> list[TestHistoryRecord]:
        """Filtra registros por modelo OLT, modo y rango de fechas."""
        if self._degraded or self._conn is None:
            return []
        sql = (
            "SELECT id, timestamp, mode, olt_model, olt_host, total_onts,"
            " success_count, error_count, wall_clock_time_s, avg_ont_time_ms,"
            " concurrency_level, config_json, migration_window_s,"
            " console_report, created_at"
            " FROM test_history"
        )
        conditions: list[str] = []
        params: list[str] = []
        if olt_model is not None:
            conditions.append("olt_model = ?")
            params.append(olt_model)
        if mode is not None:
            conditions.append("mode = ?")
            params.append(mode)
        if date_from is not None:
            conditions.append("timestamp >= ?")
            params.append(date_from)
        if date_to is not None:
            conditions.append("timestamp <= ?")
            params.append(date_to)
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY created_at DESC"
        rows = self._conn.execute(sql, params).fetchall()
        return [self._row_to_record(row) for row in rows]

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def close(self) -> None:
        """Cierra la conexión SQLite."""
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _row_to_record(row: tuple) -> TestHistoryRecord:
        return TestHistoryRecord(
            id=row[0],
            timestamp=row[1],
            mode=row[2],
            olt_model=row[3],
            olt_host=row[4],
            total_onts=row[5],
            success_count=row[6],
            error_count=row[7],
            wall_clock_time_s=row[8],
            avg_ont_time_ms=row[9],
            concurrency_level=row[10],
            config_json=row[11],
            migration_window_s=row[12],
            console_report=row[13] or "",
            created_at=row[14],
        )
