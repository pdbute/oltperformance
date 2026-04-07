"""OLT Device Store — Capa de persistencia SQLite para dispositivos OLT."""

from __future__ import annotations

import logging
import os
import re
import sqlite3
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class OLTDevice:
    """Registro de un dispositivo OLT."""

    id: int | None
    name: str
    ip_address: str
    snmp_community: str
    snmp_port: int
    model: str  # "huawei" | "zte"
    shelf: int
    slot: int
    cli_username: str | None
    cli_password: str | None
    cli_protocol: str | None  # "telnet" | "ssh" | None
    cli_port: int | None
    created_at: str
    updated_at: str


_CREATE_TABLE_SQL = """\
CREATE TABLE IF NOT EXISTS olt_devices (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    ip_address TEXT NOT NULL,
    snmp_community TEXT NOT NULL DEFAULT 'public',
    snmp_port INTEGER NOT NULL DEFAULT 161,
    model TEXT NOT NULL CHECK(model IN ('huawei', 'zte')),
    shelf INTEGER NOT NULL DEFAULT 0,
    slot INTEGER NOT NULL DEFAULT 0,
    cli_username TEXT,
    cli_password TEXT,
    cli_protocol TEXT CHECK(cli_protocol IN ('telnet', 'ssh', NULL)),
    cli_port INTEGER,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);
"""

_INSERT_SQL = """\
INSERT INTO olt_devices
    (name, ip_address, snmp_community, snmp_port, model, shelf, slot,
     cli_username, cli_password, cli_protocol, cli_port)
VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
"""

_SELECT_BY_ID_SQL = """\
SELECT id, name, ip_address, snmp_community, snmp_port, model, shelf, slot,
       cli_username, cli_password, cli_protocol, cli_port, created_at, updated_at
FROM olt_devices WHERE id = ?
"""

_SELECT_BY_NAME_SQL = """\
SELECT id, name, ip_address, snmp_community, snmp_port, model, shelf, slot,
       cli_username, cli_password, cli_protocol, cli_port, created_at, updated_at
FROM olt_devices WHERE name = ?
"""

_SELECT_ALL_SQL = """\
SELECT id, name, ip_address, snmp_community, snmp_port, model, shelf, slot,
       cli_username, cli_password, cli_protocol, cli_port, created_at, updated_at
FROM olt_devices ORDER BY name
"""

_UPDATE_SQL = """\
UPDATE olt_devices
SET name = ?, ip_address = ?, snmp_community = ?, snmp_port = ?, model = ?,
    shelf = ?, slot = ?, cli_username = ?, cli_password = ?, cli_protocol = ?,
    cli_port = ?, updated_at = datetime('now')
WHERE id = ?
"""

_DELETE_SQL = "DELETE FROM olt_devices WHERE id = ?"

# IPv4: 4 octetos 0-255
_IPV4_RE = re.compile(
    r"^(?:(?:25[0-5]|2[0-4]\d|[01]?\d\d?)\.){3}(?:25[0-5]|2[0-4]\d|[01]?\d\d?)$"
)

# Hostname: comienza con letra, contiene alfanuméricos y guiones
_HOSTNAME_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9-]*$")


class OLTDeviceStore:
    """Capa de persistencia SQLite para dispositivos OLT."""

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

    def create(self, device: OLTDevice) -> OLTDevice:
        """Crea un nuevo dispositivo OLT. Lanza sqlite3.IntegrityError si el nombre ya existe."""
        if self._degraded or self._conn is None:
            raise RuntimeError("Store no disponible (modo degradado)")
        cur = self._conn.execute(
            _INSERT_SQL,
            (
                device.name,
                device.ip_address,
                device.snmp_community,
                device.snmp_port,
                device.model,
                device.shelf,
                device.slot,
                device.cli_username,
                device.cli_password,
                device.cli_protocol,
                device.cli_port,
            ),
        )
        self._conn.commit()
        return self.get_by_id(cur.lastrowid)  # type: ignore[arg-type]

    def get_by_id(self, device_id: int) -> OLTDevice | None:
        """Retorna un dispositivo por ID o None si no existe."""
        if self._degraded or self._conn is None:
            return None
        row = self._conn.execute(_SELECT_BY_ID_SQL, (device_id,)).fetchone()
        return self._row_to_device(row) if row else None

    def get_by_name(self, name: str) -> OLTDevice | None:
        """Retorna un dispositivo por nombre o None si no existe."""
        if self._degraded or self._conn is None:
            return None
        row = self._conn.execute(_SELECT_BY_NAME_SQL, (name,)).fetchone()
        return self._row_to_device(row) if row else None

    def list_all(self) -> list[OLTDevice]:
        """Retorna todos los dispositivos OLT ordenados por nombre."""
        if self._degraded or self._conn is None:
            return []
        rows = self._conn.execute(_SELECT_ALL_SQL).fetchall()
        return [self._row_to_device(row) for row in rows]

    def update(self, device: OLTDevice) -> OLTDevice:
        """Actualiza un dispositivo existente. Lanza ValueError si no existe."""
        if self._degraded or self._conn is None:
            raise RuntimeError("Store no disponible (modo degradado)")
        if device.id is None:
            raise ValueError("El dispositivo debe tener un ID para actualizar")
        existing = self.get_by_id(device.id)
        if existing is None:
            raise ValueError(f"Dispositivo con ID {device.id} no encontrado")
        self._conn.execute(
            _UPDATE_SQL,
            (
                device.name,
                device.ip_address,
                device.snmp_community,
                device.snmp_port,
                device.model,
                device.shelf,
                device.slot,
                device.cli_username,
                device.cli_password,
                device.cli_protocol,
                device.cli_port,
                device.id,
            ),
        )
        self._conn.commit()
        return self.get_by_id(device.id)  # type: ignore[return-value]

    def delete(self, device_id: int) -> bool:
        """Elimina un dispositivo por ID. Retorna True si se eliminó."""
        if self._degraded or self._conn is None:
            return False
        cur = self._conn.execute(_DELETE_SQL, (device_id,))
        self._conn.commit()
        return cur.rowcount > 0

    def validate_ip(self, ip: str) -> bool:
        """Valida que el string sea una IPv4 válida o un hostname válido."""
        if not ip:
            return False
        if _IPV4_RE.match(ip):
            return True
        if _HOSTNAME_RE.match(ip):
            return True
        return False

    def close(self) -> None:
        """Cierra la conexión SQLite."""
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    @staticmethod
    def _row_to_device(row: tuple) -> OLTDevice:
        return OLTDevice(
            id=row[0],
            name=row[1],
            ip_address=row[2],
            snmp_community=row[3],
            snmp_port=row[4],
            model=row[5],
            shelf=row[6],
            slot=row[7],
            cli_username=row[8],
            cli_password=row[9],
            cli_protocol=row[10],
            cli_port=row[11],
            created_at=row[12],
            updated_at=row[13],
        )
