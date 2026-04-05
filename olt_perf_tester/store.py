"""ONT Store — Capa de persistencia SQLite para ONTs aprovisionadas."""

from __future__ import annotations

import logging
import os
import sqlite3
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class OntRecord:
    """Registro de una ONT en la base de datos."""

    serial_number: str
    pon_port: int
    ont_id: int
    shelf: int
    slot: int
    line_profile: str
    service_profile: str
    mgmt_vlan: int
    mgmt_user_vlan: int
    hsi_vlan: int
    hsi_user_vlan: int
    olt_host: str
    olt_model: str
    provisioned_at: str  # ISO 8601
    status: str  # "provisioned" | "deprovisioned" | "reprovisioned"


_CREATE_TABLE_SQL = """\
CREATE TABLE IF NOT EXISTS ont_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    serial_number TEXT NOT NULL,
    pon_port INTEGER NOT NULL,
    ont_id INTEGER NOT NULL,
    shelf INTEGER NOT NULL,
    slot INTEGER NOT NULL,
    line_profile TEXT,
    service_profile TEXT,
    mgmt_vlan INTEGER,
    mgmt_user_vlan INTEGER,
    hsi_vlan INTEGER,
    hsi_user_vlan INTEGER,
    olt_host TEXT NOT NULL,
    olt_model TEXT NOT NULL,
    provisioned_at TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'provisioned',
    UNIQUE(serial_number, olt_host)
);
"""


_INSERT_SQL = """\
INSERT OR REPLACE INTO ont_records
    (serial_number, pon_port, ont_id, shelf, slot,
     line_profile, service_profile,
     mgmt_vlan, mgmt_user_vlan, hsi_vlan, hsi_user_vlan,
     olt_host, olt_model, provisioned_at, status)
VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
"""

_UPDATE_STATUS_SQL = """\
UPDATE ont_records SET status = ?
WHERE serial_number = ? AND olt_host = ?
"""

_SELECT_BY_SERIALS_SQL = """\
SELECT serial_number, pon_port, ont_id, shelf, slot,
       line_profile, service_profile,
       mgmt_vlan, mgmt_user_vlan, hsi_vlan, hsi_user_vlan,
       olt_host, olt_model, provisioned_at, status
FROM ont_records
WHERE olt_host = ? AND serial_number IN ({placeholders})
"""


class OntStore:
    """Capa de persistencia SQLite para ONTs aprovisionadas."""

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
            logger.error("No se pudo crear la BD en %s, modo degradado", self._db_path, exc_info=True)
            self._degraded = True
            self._conn = None

    # ------------------------------------------------------------------
    # Escritura
    # ------------------------------------------------------------------

    def insert_provisioned(self, records: list[OntRecord]) -> None:
        """Inserta ONTs con estado 'provisioned'."""
        if self._degraded or self._conn is None:
            return
        rows = [
            (
                r.serial_number, r.pon_port, r.ont_id, r.shelf, r.slot,
                r.line_profile, r.service_profile,
                r.mgmt_vlan, r.mgmt_user_vlan, r.hsi_vlan, r.hsi_user_vlan,
                r.olt_host, r.olt_model, r.provisioned_at, r.status,
            )
            for r in records
        ]
        self._conn.executemany(_INSERT_SQL, rows)
        self._conn.commit()

    def update_status(
        self, serial_numbers: list[str], olt_host: str, new_status: str
    ) -> None:
        """Actualiza el estado de ONTs por serial number."""
        if self._degraded or self._conn is None:
            return
        rows = [(new_status, sn, olt_host) for sn in serial_numbers]
        self._conn.executemany(_UPDATE_STATUS_SQL, rows)
        self._conn.commit()

    # ------------------------------------------------------------------
    # Lectura
    # ------------------------------------------------------------------

    def get_by_serials(
        self, serial_numbers: list[str], olt_host: str
    ) -> list[OntRecord]:
        """Retorna registros por serial number y olt_host."""
        if self._degraded or self._conn is None:
            return []
        if not serial_numbers:
            return []
        placeholders = ",".join("?" for _ in serial_numbers)
        sql = _SELECT_BY_SERIALS_SQL.format(placeholders=placeholders)
        params: list[str | int] = [olt_host, *serial_numbers]
        rows = self._conn.execute(sql, params).fetchall()
        return [self._row_to_record(row) for row in rows]

    def list_records(
        self,
        olt_host: str | None = None,
        olt_model: str | None = None,
        status: str | None = None,
    ) -> list[OntRecord]:
        """Retorna registros con filtrado opcional."""
        if self._degraded or self._conn is None:
            return []
        sql = (
            "SELECT serial_number, pon_port, ont_id, shelf, slot,"
            " line_profile, service_profile,"
            " mgmt_vlan, mgmt_user_vlan, hsi_vlan, hsi_user_vlan,"
            " olt_host, olt_model, provisioned_at, status"
            " FROM ont_records"
        )
        conditions: list[str] = []
        params: list[str] = []
        if olt_host is not None:
            conditions.append("olt_host = ?")
            params.append(olt_host)
        if olt_model is not None:
            conditions.append("olt_model = ?")
            params.append(olt_model)
        if status is not None:
            conditions.append("status = ?")
            params.append(status)
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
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
    def _row_to_record(row: tuple) -> OntRecord:
        return OntRecord(
            serial_number=row[0],
            pon_port=row[1],
            ont_id=row[2],
            shelf=row[3],
            slot=row[4],
            line_profile=row[5] or "",
            service_profile=row[6] or "",
            mgmt_vlan=row[7] or 0,
            mgmt_user_vlan=row[8] or 0,
            hsi_vlan=row[9] or 0,
            hsi_user_vlan=row[10] or 0,
            olt_host=row[11],
            olt_model=row[12],
            provisioned_at=row[13],
            status=row[14],
        )
