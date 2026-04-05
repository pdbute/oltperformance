"""Servicio de consulta de ONT por serial number vía SNMP GET (Reqs 3.2–3.6, 3.10)."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

from olt_perf_tester.engines.snmp_client import SNMPClient
from olt_perf_tester.index_calc import huawei_if_index, zte_if_index, zte_srv_port_index

logger = logging.getLogger("olt_perf_tester")

# ---------------------------------------------------------------------------
# OID bases — Huawei
# ---------------------------------------------------------------------------
_HW_ONT_TABLE = "1.3.6.1.4.1.2011.6.128.1.1.2.43.1"
_HW_SRV_FLOW_TABLE = "1.3.6.1.4.1.2011.5.14.5.2.1"

# Huawei ONT table columns
_HW_ONT_COLS: dict[str, int] = {
    "authMethod": 2,
    "sn": 3,
    "mgntMode": 6,
    "linePrfName": 7,
    "srvPrfName": 8,
    "despt": 9,
    "rowStatus": 10,
}

# Huawei service flow table columns
_HW_SRV_COLS: dict[str, int] = {
    "shelf": 2,
    "slot": 3,
    "port": 4,
    "ontId": 5,
    "gemPort": 6,
    "vlanId": 8,
    "userVlan": 12,
    "tagTransform": 18,
    "rowStatus": 15,
}

# ---------------------------------------------------------------------------
# OID bases — ZTE
# ---------------------------------------------------------------------------
_ZTE_ONT_TABLE = "1.3.6.1.4.1.3902.1082.500.10.2.3.3.1"
_ZTE_SRV_PORT_TABLE = "1.3.6.1.4.1.3902.1082.110.5.2.2.1"

# ZTE ONT table columns
_ZTE_ONT_COLS: dict[str, int] = {
    "typeName": 1,
    "desc": 3,
    "regMode": 5,
    "sn": 6,
    "rowStatus": 50,
}

# ZTE service port table columns
_ZTE_SRV_COLS: dict[str, int] = {
    "desc": 1,
    "adminStatus": 2,
    "serviceMode": 4,
    "brgIfId": 5,
    "userVid": 8,
    "cVid": 18,
    "rowStatus": 50,
}

# ---------------------------------------------------------------------------
# Batch size for serial number resolution
# ---------------------------------------------------------------------------
_SN_BATCH_SIZE = 10
_MAX_ONT_ID = 128  # 0..127


@dataclass
class OntQueryResult:
    """Resultado de la consulta de una ONT."""

    found: bool
    serial_number: str
    olt_model: str
    ont_info: dict[str, Any] = field(default_factory=dict)
    service_ports: list[dict[str, Any]] = field(default_factory=list)


def _is_usable_value(val: Any) -> bool:
    """Check if an SNMP response value is usable (not noSuchInstance/noSuchObject/endOfMibView)."""
    val_str = str(val).lower()
    return val_str not in ("nosuchinstance", "nosuchobject", "endofmibview", "")


class OntQueryService:
    """Servicio de consulta de ONT por serial number vía SNMP GET."""

    def __init__(self, snmp_client: SNMPClient) -> None:
        self._snmp_client = snmp_client

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def query_huawei(
        self, shelf: int, slot: int, pon_port: int, ont_id: int,
    ) -> OntQueryResult:
        """Query a Huawei ONT by known ont_id. Returns ONT info + service ports."""
        if_index = huawei_if_index(shelf, slot, pon_port)
        suffix = f"{if_index}.{ont_id}"

        # GET ONT table columns
        ont_oids = [
            f"{_HW_ONT_TABLE}.{col}.{suffix}" for col in _HW_ONT_COLS.values()
        ]
        resp = self._snmp_client.get(ont_oids)

        ont_info: dict[str, Any] = {}
        col_names = list(_HW_ONT_COLS.keys())
        for i, (_, val) in enumerate(resp.var_binds):
            if _is_usable_value(val):
                ont_info[col_names[i]] = _decode_value(val)

        # GET service flow table — iterate indices 1..20, filter by shelf/slot/port/ontId
        service_ports = self._query_huawei_service_ports(shelf, slot, pon_port, ont_id)

        sn_val = ont_info.get("sn", "")
        sn_display = _try_decode_hex_serial(str(sn_val)) if sn_val else ""
        return OntQueryResult(
            found=True,
            serial_number=sn_display,
            olt_model="huawei",
            ont_info=ont_info,
            service_ports=service_ports,
        )

    def query_zte(
        self, shelf: int, slot: int, pon_port: int, ont_id: int,
    ) -> OntQueryResult:
        """Query a ZTE ONT by known ont_id. Returns ONT info + service ports."""
        if_index = zte_if_index(shelf, slot, pon_port)
        suffix = f"{if_index}.{ont_id}"

        # GET ONT table columns
        ont_oids = [
            f"{_ZTE_ONT_TABLE}.{col}.{suffix}" for col in _ZTE_ONT_COLS.values()
        ]
        resp = self._snmp_client.get(ont_oids)

        ont_info: dict[str, Any] = {}
        col_names = list(_ZTE_ONT_COLS.keys())
        for i, (_, val) in enumerate(resp.var_binds):
            if _is_usable_value(val):
                ont_info[col_names[i]] = _decode_value(val)

        # GET service port table — srv_port_id in {1, 2}
        service_ports = self._query_zte_service_ports(shelf, slot, pon_port, ont_id)

        sn_val = ont_info.get("sn", "")
        sn_display = _try_decode_hex_serial(str(sn_val)) if sn_val else ""
        return OntQueryResult(
            found=True,
            serial_number=sn_display,
            olt_model="zte",
            ont_info=ont_info,
            service_ports=service_ports,
        )

    def resolve_ont_id_huawei(
        self, shelf: int, slot: int, pon_port: int, serial_number: str,
    ) -> int | None:
        """Resolve ont_id from serial number on a Huawei OLT.

        Iterates ont_id 0..127 in batches, comparing the SN column.
        Returns the ont_id if found, None otherwise.
        """
        if_index = huawei_if_index(shelf, slot, pon_port)
        sn_col = _HW_ONT_COLS["sn"]
        return self._resolve_ont_id_batch(
            if_index, f"{_HW_ONT_TABLE}.{sn_col}", serial_number,
        )

    def resolve_ont_id_zte(
        self, shelf: int, slot: int, pon_port: int, serial_number: str,
    ) -> int | None:
        """Resolve ont_id from serial number on a ZTE OLT.

        Iterates ont_id 0..127 in batches, comparing the SN column.
        Returns the ont_id if found, None otherwise.
        """
        if_index = zte_if_index(shelf, slot, pon_port)
        sn_col = _ZTE_ONT_COLS["sn"]
        return self._resolve_ont_id_batch(
            if_index, f"{_ZTE_ONT_TABLE}.{sn_col}", serial_number,
        )

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _resolve_ont_id_batch(
        self, if_index: int, sn_oid_base: str, serial_number: str,
    ) -> int | None:
        """Batch GET serial numbers for ont_id 0..127, return matching ont_id.

        Compares the returned value against both the ASCII serial and its
        SNMP hex encoding, since OLTs (and the simulator) may store the
        serial in either format.
        """
        target = serial_number.upper()
        # Also build the hex-encoded form for comparison
        try:
            from olt_perf_tester.serial_generator import SerialNumberGenerator
            target_hex = SerialNumberGenerator.to_snmp_hex(serial_number).upper()
        except (ValueError, ImportError):
            target_hex = None

        for batch_start in range(0, _MAX_ONT_ID, _SN_BATCH_SIZE):
            batch_end = min(batch_start + _SN_BATCH_SIZE, _MAX_ONT_ID)
            oids = [
                f"{sn_oid_base}.{if_index}.{ont_id}"
                for ont_id in range(batch_start, batch_end)
            ]

            resp = self._snmp_client.get(oids)

            for i, (_, val) in enumerate(resp.var_binds):
                if _is_usable_value(val):
                    returned_sn = str(_decode_value(val)).upper()
                    if returned_sn == target:
                        return batch_start + i
                    if target_hex and returned_sn == target_hex:
                        return batch_start + i

        return None

    def _query_huawei_service_ports(
        self, shelf: int, slot: int, pon_port: int, ont_id: int,
    ) -> list[dict[str, Any]]:
        """Query Huawei service flow table for matching service ports.

        Iterates indices 1..20, does a batch GET of the identifier columns
        (shelf, slot, port, ontId) to filter, then fetches full details
        for matching entries.
        """
        service_ports: list[dict[str, Any]] = []

        # For each candidate index, GET the filter columns to check ownership
        for idx in range(1, 21):
            filter_oids = [
                f"{_HW_SRV_FLOW_TABLE}.{_HW_SRV_COLS['shelf']}.{idx}",
                f"{_HW_SRV_FLOW_TABLE}.{_HW_SRV_COLS['slot']}.{idx}",
                f"{_HW_SRV_FLOW_TABLE}.{_HW_SRV_COLS['port']}.{idx}",
                f"{_HW_SRV_FLOW_TABLE}.{_HW_SRV_COLS['ontId']}.{idx}",
                f"{_HW_SRV_FLOW_TABLE}.{_HW_SRV_COLS['rowStatus']}.{idx}",
            ]

            try:
                resp = self._snmp_client.get(filter_oids)
            except Exception:
                # If we can't read this index, skip it
                continue

            binds = resp.var_binds
            # Check if the row exists and matches our ONT
            if len(binds) < 5:
                continue

            row_status_val = binds[4][1]
            if not _is_usable_value(row_status_val):
                continue

            shelf_val = _safe_int(binds[0][1])
            slot_val = _safe_int(binds[1][1])
            port_val = _safe_int(binds[2][1])
            ont_id_val = _safe_int(binds[3][1])

            if (shelf_val != shelf or slot_val != slot
                    or port_val != pon_port or ont_id_val != ont_id):
                continue

            # This service flow belongs to our ONT — fetch remaining columns
            detail_oids = [
                f"{_HW_SRV_FLOW_TABLE}.{col}.{idx}"
                for col in _HW_SRV_COLS.values()
            ]

            try:
                detail_resp = self._snmp_client.get(detail_oids)
            except Exception:
                continue

            port_info: dict[str, Any] = {"index": idx}
            col_names = list(_HW_SRV_COLS.keys())
            for i, (_, val) in enumerate(detail_resp.var_binds):
                if _is_usable_value(val):
                    port_info[col_names[i]] = _decode_value(val)

            service_ports.append(port_info)

        return service_ports

    def _query_zte_service_ports(
        self, shelf: int, slot: int, pon_port: int, ont_id: int,
    ) -> list[dict[str, Any]]:
        """Query ZTE service port table for srv_port_id in {1, 2}."""
        if_index = zte_if_index(shelf, slot, pon_port)
        service_ports: list[dict[str, Any]] = []

        for srv_port_id in (1, 2):
            srv_idx = zte_srv_port_index(ont_id, srv_port_id)
            idx_suffix = f"{if_index}.{srv_idx}"

            oids = [
                f"{_ZTE_SRV_PORT_TABLE}.{col}.{idx_suffix}"
                for col in _ZTE_SRV_COLS.values()
            ]

            try:
                resp = self._snmp_client.get(oids)
            except Exception:
                continue

            # Check if the row exists
            col_names = list(_ZTE_SRV_COLS.keys())
            port_info: dict[str, Any] = {"srv_port_id": srv_port_id}
            has_data = False

            for i, (_, val) in enumerate(resp.var_binds):
                if _is_usable_value(val):
                    port_info[col_names[i]] = _decode_value(val)
                    has_data = True

            if has_data:
                service_ports.append(port_info)

        return service_ports


# ---------------------------------------------------------------------------
# Module-level helpers
# ---------------------------------------------------------------------------

def _decode_value(val: Any) -> Any:
    """Decode an SNMP value to a Python-native type."""
    # Try to convert to int first
    try:
        return int(val)
    except (ValueError, TypeError):
        pass
    # Return as string
    return str(val)


def _try_decode_hex_serial(hex_str: str) -> str:
    """Try to decode a 16-char hex serial back to 12-char ASCII.

    GPON serial format: first 8 hex chars = vendor ID (4 ASCII chars),
    last 8 chars = numeric suffix kept as-is.
    Returns the original string if decoding fails.
    """
    s = hex_str.strip()
    if len(s) != 16:
        return hex_str
    try:
        # First 8 hex chars → 4 ASCII chars (vendor ID)
        vendor = bytes.fromhex(s[:8]).decode("ascii")
        suffix = s[8:]
        return vendor + suffix
    except (ValueError, UnicodeDecodeError):
        return hex_str


def _safe_int(val: Any) -> int | None:
    """Safely convert an SNMP value to int, returning None on failure."""
    if not _is_usable_value(val):
        return None
    try:
        return int(val)
    except (ValueError, TypeError):
        return None
