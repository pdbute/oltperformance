"""Motor de aprovisionamiento ZTE C600 (Reqs 4.1–4.6)."""

from __future__ import annotations

import logging
import time

from olt_perf_tester.engines.base import ProvisioningEngine
from olt_perf_tester.engines.snmp_client import SNMPClient, SNMPError
from olt_perf_tester.index_calc import zte_if_index, zte_srv_port_index
from olt_perf_tester.logging_setup import get_trace_logger
from olt_perf_tester.models import OntParams, OperationResult

logger = logging.getLogger("olt_perf_tester")

# ---------------------------------------------------------------------------
# OID bases
# ---------------------------------------------------------------------------
_ONT_MGMT_TABLE = "1.3.6.1.4.1.3902.1082.500.10.2.3.3.1"
_PROFILE_TABLE = "1.3.6.1.4.1.3902.1082.500.2.2.1.5.1"
_SRV_PORT_TABLE = "1.3.6.1.4.1.3902.1082.110.5.2.2.1"
_PERF_STATS_TABLE = "1.3.6.1.4.1.3902.1082.110.21.2.2.1"

# ONT creation timeout (Req 4.6)
_ONT_CREATION_TIMEOUT = 5.0

# Management service port ID (srvPortId=2 per ZTE management reference)
_MGMT_SRV_PORT_ID = 2
# HSI service port ID (srvPortId=1 per ZTE HSI reference)
_HSI_SRV_PORT_ID = 1


class ZteEngine(ProvisioningEngine):
    """Motor ZTE C600 – 7 SNMP SETs por ONT."""

    def __init__(self, snmp_client: SNMPClient) -> None:
        super().__init__(snmp_client)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _make_op_result(
        operation: str,
        start: float,
        *,
        success: bool = True,
        error_message: str | None = None,
        error_code: str | None = None,
        oid_affected: str | None = None,
    ) -> OperationResult:
        end = time.perf_counter()
        return OperationResult(
            operation=operation,
            success=success,
            start_time=start,
            end_time=end,
            duration_ms=(end - start) * 1000,
            error_message=error_message,
            error_code=error_code,
            oid_affected=oid_affected,
        )

    # ------------------------------------------------------------------
    # create_ont  (Req 4.1) – 3 SNMP SETs, timeout 5s
    # ------------------------------------------------------------------

    def create_ont(self, ont_params: OntParams) -> OperationResult:
        """Create ONT via 3 SNMP SETs: mgmt table + line profile + service profile."""
        trace_log = get_trace_logger(ont_params.trace_id, logger)
        if_index = zte_if_index(
            ont_params.shelf, ont_params.slot, ont_params.pon_port,
        )
        suffix = f"{if_index}.{ont_params.ont_id}"

        # ---- SET 1: ZxAnGponSrvOnuMgmtTable (5 OIDs) ----
        mgmt_oids: list[tuple[str, object, str]] = [
            # 1. typeName
            (f"{_ONT_MGMT_TABLE}.1.{suffix}", ont_params.description, "octetstring"),
            # 2. regMode = regModeSn (1)
            (f"{_ONT_MGMT_TABLE}.5.{suffix}", 1, "integer"),
            # 3. sn (hex)
            (f"{_ONT_MGMT_TABLE}.6.{suffix}", ont_params.serial_hex, "octetstring"),
            # 4. desc
            (f"{_ONT_MGMT_TABLE}.3.{suffix}", ont_params.description, "octetstring"),
            # 5. rowStatus = createAndGo (6)
            (f"{_ONT_MGMT_TABLE}.50.{suffix}", 6, "integer"),
        ]

        trace_log.debug(
            "create_ont: ifIndex=%d, ontId=%d, phase=mgmt_table, OIDs=%d",
            if_index, ont_params.ont_id, len(mgmt_oids),
        )

        start = time.perf_counter()
        # Temporarily override timeout to 5s for ONT creation (Req 4.6)
        original_timeout = self._snmp_client._timeout
        self._snmp_client._timeout = _ONT_CREATION_TIMEOUT
        try:
            self._snmp_client.set(mgmt_oids)
        except SNMPError as exc:
            return self._make_op_result(
                "ont_creation",
                start,
                success=False,
                error_message=str(exc),
                error_code=getattr(exc, "error_code", None),
                oid_affected=f"{_ONT_MGMT_TABLE}.1.{suffix}",
            )
        finally:
            self._snmp_client._timeout = original_timeout

        # ---- SET 2: Line profile (prfType=1) ----
        line_suffix = f"{if_index}.{ont_params.ont_id}.1"
        line_oids: list[tuple[str, object, str]] = [
            # prfName
            (f"{_PROFILE_TABLE}.1.{line_suffix}", ont_params.line_profile, "octetstring"),
            # rowStatus = createAndGo (6)
            (f"{_PROFILE_TABLE}.50.{line_suffix}", 6, "integer"),
        ]

        trace_log.debug(
            "create_ont: ifIndex=%d, ontId=%d, phase=line_profile, OIDs=%d",
            if_index, ont_params.ont_id, len(line_oids),
        )

        try:
            self._snmp_client.set(line_oids)
        except SNMPError as exc:
            return self._make_op_result(
                "ont_creation",
                start,
                success=False,
                error_message=str(exc),
                error_code=getattr(exc, "error_code", None),
                oid_affected=f"{_PROFILE_TABLE}.1.{line_suffix}",
            )

        # ---- SET 3: Service profile (prfType=2) ----
        srv_suffix = f"{if_index}.{ont_params.ont_id}.2"
        srv_oids: list[tuple[str, object, str]] = [
            # prfName
            (f"{_PROFILE_TABLE}.1.{srv_suffix}", ont_params.service_profile, "octetstring"),
            # rowStatus = createAndGo (6)
            (f"{_PROFILE_TABLE}.50.{srv_suffix}", 6, "integer"),
        ]

        trace_log.debug(
            "create_ont: ifIndex=%d, ontId=%d, phase=service_profile, OIDs=%d",
            if_index, ont_params.ont_id, len(srv_oids),
        )

        try:
            self._snmp_client.set(srv_oids)
        except SNMPError as exc:
            return self._make_op_result(
                "ont_creation",
                start,
                success=False,
                error_message=str(exc),
                error_code=getattr(exc, "error_code", None),
                oid_affected=f"{_PROFILE_TABLE}.1.{srv_suffix}",
            )

        return self._make_op_result("ont_creation", start)

    # ------------------------------------------------------------------
    # create_management_service_port  (Req 4.2) – 2 SNMP SETs
    # ------------------------------------------------------------------

    def create_management_service_port(self, ont_params: OntParams) -> OperationResult:
        """Create management service port: service port + performance stats."""
        trace_log = get_trace_logger(ont_params.trace_id, logger)
        if_index = zte_if_index(
            ont_params.shelf, ont_params.slot, ont_params.pon_port,
        )
        srv_port_idx = zte_srv_port_index(ont_params.ont_id, _MGMT_SRV_PORT_ID)
        idx_suffix = f"{if_index}.{srv_port_idx}"

        # ---- SET 1: ZxAnSrvPortConfTable (7 OIDs) ----
        port_oids: list[tuple[str, object, str]] = [
            # 1. desc = "Gestion"
            (f"{_SRV_PORT_TABLE}.1.{idx_suffix}", "Gestion", "octetstring"),
            # 2. adminStatus = up (1)
            (f"{_SRV_PORT_TABLE}.2.{idx_suffix}", 1, "integer"),
            # 3. serviceMode = tag (4)
            (f"{_SRV_PORT_TABLE}.4.{idx_suffix}", 4, "integer"),
            # 4. brgIfId
            (f"{_SRV_PORT_TABLE}.5.{idx_suffix}", _MGMT_SRV_PORT_ID, "integer32"),
            # 5. userVid
            (f"{_SRV_PORT_TABLE}.8.{idx_suffix}", ont_params.mgmt_user_vlan, "integer32"),
            # 6. cVid
            (f"{_SRV_PORT_TABLE}.18.{idx_suffix}", ont_params.mgmt_vlan, "integer32"),
            # 7. rowStatus = createAndGo (6)
            (f"{_SRV_PORT_TABLE}.50.{idx_suffix}", 6, "integer"),
        ]

        trace_log.debug(
            "create_management: ifIndex=%d, srvPortIndex=%d, phase=service_port, OIDs=%d",
            if_index, srv_port_idx, len(port_oids),
        )

        start = time.perf_counter()
        try:
            self._snmp_client.set(port_oids)
        except SNMPError as exc:
            return self._make_op_result(
                "management",
                start,
                success=False,
                error_message=str(exc),
                error_code=getattr(exc, "error_code", None),
                oid_affected=f"{_SRV_PORT_TABLE}.1.{idx_suffix}",
            )

        # ---- SET 2: Enable performance stats (1 OID) ----
        perf_oids: list[tuple[str, object, str]] = [
            # rowStatus = createAndGo (6)
            (f"{_PERF_STATS_TABLE}.50.{idx_suffix}", 6, "integer"),
        ]

        trace_log.debug(
            "create_management: ifIndex=%d, srvPortIndex=%d, phase=perf_stats, OIDs=%d",
            if_index, srv_port_idx, len(perf_oids),
        )

        try:
            self._snmp_client.set(perf_oids)
        except SNMPError as exc:
            return self._make_op_result(
                "management",
                start,
                success=False,
                error_message=str(exc),
                error_code=getattr(exc, "error_code", None),
                oid_affected=f"{_PERF_STATS_TABLE}.50.{idx_suffix}",
            )

        return self._make_op_result("management", start)

    # ------------------------------------------------------------------
    # create_hsi_service_ports  (Req 4.3) – 2 SNMP SETs
    # ------------------------------------------------------------------

    def create_hsi_service_ports(self, ont_params: OntParams) -> OperationResult:
        """Create HSI service port + performance stats."""
        trace_log = get_trace_logger(ont_params.trace_id, logger)
        if_index = zte_if_index(
            ont_params.shelf, ont_params.slot, ont_params.pon_port,
        )
        srv_port_idx = zte_srv_port_index(ont_params.ont_id, _HSI_SRV_PORT_ID)
        idx_suffix = f"{if_index}.{srv_port_idx}"

        # ---- SET 1: Service port datos (7 OIDs) ----
        port_oids: list[tuple[str, object, str]] = [
            # 1. desc = "Datos"
            (f"{_SRV_PORT_TABLE}.1.{idx_suffix}", "Datos", "octetstring"),
            # 2. adminStatus = up (1)
            (f"{_SRV_PORT_TABLE}.2.{idx_suffix}", 1, "integer"),
            # 3. serviceMode = tag (4)
            (f"{_SRV_PORT_TABLE}.4.{idx_suffix}", 4, "integer"),
            # 4. brgIfId = 1
            (f"{_SRV_PORT_TABLE}.5.{idx_suffix}", 1, "integer32"),
            # 5. userVid
            (f"{_SRV_PORT_TABLE}.8.{idx_suffix}", ont_params.hsi_user_vlan, "integer32"),
            # 6. cVid
            (f"{_SRV_PORT_TABLE}.18.{idx_suffix}", ont_params.hsi_vlan, "integer32"),
            # 7. rowStatus = createAndGo (6)
            (f"{_SRV_PORT_TABLE}.50.{idx_suffix}", 6, "integer"),
        ]

        trace_log.debug(
            "create_hsi: ifIndex=%d, srvPortIndex=%d, phase=service_port, OIDs=%d",
            if_index, srv_port_idx, len(port_oids),
        )

        start = time.perf_counter()
        try:
            self._snmp_client.set(port_oids)
        except SNMPError as exc:
            return self._make_op_result(
                "hsi",
                start,
                success=False,
                error_message=str(exc),
                error_code=getattr(exc, "error_code", None),
                oid_affected=f"{_SRV_PORT_TABLE}.1.{idx_suffix}",
            )

        # ---- SET 2: Enable performance stats (1 OID) ----
        perf_oids: list[tuple[str, object, str]] = [
            # rowStatus = createAndGo (6)
            (f"{_PERF_STATS_TABLE}.50.{idx_suffix}", 6, "integer"),
        ]

        trace_log.debug(
            "create_hsi: ifIndex=%d, srvPortIndex=%d, phase=perf_stats, OIDs=%d",
            if_index, srv_port_idx, len(perf_oids),
        )

        try:
            self._snmp_client.set(perf_oids)
        except SNMPError as exc:
            return self._make_op_result(
                "hsi",
                start,
                success=False,
                error_message=str(exc),
                error_code=getattr(exc, "error_code", None),
                oid_affected=f"{_PERF_STATS_TABLE}.50.{idx_suffix}",
            )

        return self._make_op_result("hsi", start)

    # ------------------------------------------------------------------
    # delete_hsi_service_ports  (Req 3.1) – 2 SNMP SETs, rowStatus=destroy(6)
    # ------------------------------------------------------------------

    def delete_hsi_service_ports(self, ont_params: OntParams) -> OperationResult:
        """Delete HSI service ports: destroy stats then destroy service port."""
        trace_log = get_trace_logger(ont_params.trace_id, logger)
        if_index = zte_if_index(
            ont_params.shelf, ont_params.slot, ont_params.pon_port,
        )
        hsi_idx = zte_srv_port_index(ont_params.ont_id, _HSI_SRV_PORT_ID)
        idx_suffix = f"{if_index}.{hsi_idx}"

        start = time.perf_counter()

        # SET 1: destroy stats on ZxAnSrvPortCurrStatsTable
        trace_log.debug(
            "delete_hsi: destroy stats, ifIndex=%d, srvPortIndex=%d",
            if_index, hsi_idx,
        )
        try:
            self._snmp_client.set([
                (f"{_PERF_STATS_TABLE}.50.{idx_suffix}", 6, "integer"),
            ])
        except SNMPError as exc:
            return self._make_op_result(
                "delete_hsi",
                start,
                success=False,
                error_message=str(exc),
                error_code=getattr(exc, "error_code", None),
                oid_affected=f"{_PERF_STATS_TABLE}.50.{idx_suffix}",
            )

        # SET 2: destroy service port on ZxAnSrvPortConfTable
        trace_log.debug(
            "delete_hsi: destroy service port, ifIndex=%d, srvPortIndex=%d",
            if_index, hsi_idx,
        )
        try:
            self._snmp_client.set([
                (f"{_SRV_PORT_TABLE}.50.{idx_suffix}", 6, "integer"),
            ])
        except SNMPError as exc:
            return self._make_op_result(
                "delete_hsi",
                start,
                success=False,
                error_message=str(exc),
                error_code=getattr(exc, "error_code", None),
                oid_affected=f"{_SRV_PORT_TABLE}.50.{idx_suffix}",
            )

        return self._make_op_result("delete_hsi", start)

    # ------------------------------------------------------------------
    # delete_management_service_port  (Req 3.2) – 2 SNMP SETs, rowStatus=destroy(6)
    # ------------------------------------------------------------------

    def delete_management_service_port(self, ont_params: OntParams) -> OperationResult:
        """Delete management service port: destroy stats then destroy service port."""
        trace_log = get_trace_logger(ont_params.trace_id, logger)
        if_index = zte_if_index(
            ont_params.shelf, ont_params.slot, ont_params.pon_port,
        )
        mgmt_idx = zte_srv_port_index(ont_params.ont_id, _MGMT_SRV_PORT_ID)
        idx_suffix = f"{if_index}.{mgmt_idx}"

        start = time.perf_counter()

        # SET 1: destroy stats on ZxAnSrvPortCurrStatsTable
        trace_log.debug(
            "delete_management: destroy stats, ifIndex=%d, srvPortIndex=%d",
            if_index, mgmt_idx,
        )
        try:
            self._snmp_client.set([
                (f"{_PERF_STATS_TABLE}.50.{idx_suffix}", 6, "integer"),
            ])
        except SNMPError as exc:
            return self._make_op_result(
                "delete_management",
                start,
                success=False,
                error_message=str(exc),
                error_code=getattr(exc, "error_code", None),
                oid_affected=f"{_PERF_STATS_TABLE}.50.{idx_suffix}",
            )

        # SET 2: destroy service port on ZxAnSrvPortConfTable
        trace_log.debug(
            "delete_management: destroy service port, ifIndex=%d, srvPortIndex=%d",
            if_index, mgmt_idx,
        )
        try:
            self._snmp_client.set([
                (f"{_SRV_PORT_TABLE}.50.{idx_suffix}", 6, "integer"),
            ])
        except SNMPError as exc:
            return self._make_op_result(
                "delete_management",
                start,
                success=False,
                error_message=str(exc),
                error_code=getattr(exc, "error_code", None),
                oid_affected=f"{_SRV_PORT_TABLE}.50.{idx_suffix}",
            )

        return self._make_op_result("delete_management", start)

    # ------------------------------------------------------------------
    # delete_ont  (Req 3.3) – 1 SNMP SET, rowStatus=destroy(6)
    # ------------------------------------------------------------------

    def delete_ont(self, ont_params: OntParams) -> OperationResult:
        """Delete ONT via rowStatus=destroy(6) on ZxAnGponSrvOnuMgmtTable."""
        trace_log = get_trace_logger(ont_params.trace_id, logger)
        if_index = zte_if_index(
            ont_params.shelf, ont_params.slot, ont_params.pon_port,
        )
        suffix = f"{if_index}.{ont_params.ont_id}"

        trace_log.debug(
            "delete_ont: ifIndex=%d, ontId=%d", if_index, ont_params.ont_id,
        )

        start = time.perf_counter()
        try:
            self._snmp_client.set([
                (f"{_ONT_MGMT_TABLE}.50.{suffix}", 6, "integer"),
            ])
            return self._make_op_result("delete_ont", start)
        except SNMPError as exc:
            return self._make_op_result(
                "delete_ont",
                start,
                success=False,
                error_message=str(exc),
                error_code=getattr(exc, "error_code", None),
                oid_affected=f"{_ONT_MGMT_TABLE}.50.{suffix}",
            )
