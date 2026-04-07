"""Motor de aprovisionamiento Huawei MA5800 (Reqs 3.1–3.5)."""

from __future__ import annotations

import logging
import time

from olt_perf_tester.engines.base import ProvisioningEngine
from olt_perf_tester.engines.snmp_client import SNMPClient, SNMPError
from olt_perf_tester.index_calc import huawei_if_index
from olt_perf_tester.logging_setup import get_trace_logger
from olt_perf_tester.models import HuaweiProvisionIndices, OntParams, OperationResult

logger = logging.getLogger("olt_perf_tester")

# ---------------------------------------------------------------------------
# OID bases
# ---------------------------------------------------------------------------
_ONT_TABLE = "1.3.6.1.4.1.2011.6.128.1.1.2.43.1"
_SRV_FLOW_TABLE = "1.3.6.1.4.1.2011.5.14.5.2.1"
_BUNDLE_TABLE = "1.3.6.1.4.1.2011.5.14.5.6.1"

# ONT creation timeout (Req 3.5)
_ONT_CREATION_TIMEOUT = 15.0

# Auto-assigned indices (incremented per engine instance)
_INITIAL_SRV_FLOW_INDEX = 2000
_INITIAL_BUNDLE_INDEX = 1


class HuaweiEngine(ProvisioningEngine):
    """Motor Huawei MA5800 – 4 SNMP SETs por ONT."""

    def __init__(self, snmp_client: SNMPClient) -> None:
        super().__init__(snmp_client)
        self._next_srv_flow_index = _INITIAL_SRV_FLOW_INDEX
        self._next_bundle_index = _INITIAL_BUNDLE_INDEX
        self._provision_indices: dict[tuple[int, int], HuaweiProvisionIndices] = {}

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _alloc_srv_flow_index(self) -> int:
        idx = self._next_srv_flow_index
        self._next_srv_flow_index += 1
        return idx

    def _alloc_bundle_index(self) -> int:
        idx = self._next_bundle_index
        self._next_bundle_index += 1
        return idx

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
    # create_ont  (Req 3.1) – 1 SNMP SET, 8 OIDs
    # ------------------------------------------------------------------

    def create_ont(self, ont_params: OntParams) -> OperationResult:
        """Create ONT via single atomic SNMP SET on hwGponDeviceOntConfigInfoTable."""
        trace_log = get_trace_logger(ont_params.trace_id, logger)
        if_index = huawei_if_index(
            ont_params.shelf, ont_params.slot, ont_params.pon_port,
        )
        oid_prefix = f"{_ONT_TABLE}"
        suffix = f"{if_index}.{ont_params.ont_id}"

        oid_values: list[tuple[str, object, str]] = [
            # 1. authMethod = sn (1)
            (f"{oid_prefix}.2.{suffix}", 1, "integer"),
            # 2. sn (hex)
            (f"{oid_prefix}.3.{suffix}", ont_params.serial_hex, "octetstring"),
            # 3. mgntMode = omci (1)
            (f"{oid_prefix}.6.{suffix}", 1, "integer"),
            # 4. linePrfName
            (f"{oid_prefix}.7.{suffix}", ont_params.line_profile, "octetstring"),
            # 5. srvPrfName
            (f"{oid_prefix}.8.{suffix}", ont_params.service_profile, "octetstring"),
            # 6. despt (description)
            (f"{oid_prefix}.9.{suffix}", ont_params.description, "octetstring"),
            # 7. nniType = auto (4)
            (f"{oid_prefix}.17.{suffix}", 4, "integer"),
            # 8. rowStatus = createAndGo (4)
            (f"{oid_prefix}.10.{suffix}", 4, "integer"),
        ]

        trace_log.debug(
            "create_ont: ifIndex=%d, ontId=%d, OIDs=%d",
            if_index, ont_params.ont_id, len(oid_values),
        )

        start = time.perf_counter()
        # Temporarily override timeout to 15 s for ONT creation (Req 3.5)
        original_timeout = self._snmp_client._timeout
        self._snmp_client._timeout = _ONT_CREATION_TIMEOUT
        try:
            self._snmp_client.set(oid_values)
            return self._make_op_result("ont_creation", start)
        except SNMPError as exc:
            return self._make_op_result(
                "ont_creation",
                start,
                success=False,
                error_message=str(exc),
                error_code=getattr(exc, "error_code", None),
                oid_affected=f"{_ONT_TABLE}.2.{suffix}",
            )
        finally:
            self._snmp_client._timeout = original_timeout

    # ------------------------------------------------------------------
    # create_management_service_port  (Req 3.2) – 1 SNMP SET, 13 OIDs
    # ------------------------------------------------------------------

    def create_management_service_port(self, ont_params: OntParams) -> OperationResult:
        """Create management service port on hwExtSrvFlowTable."""
        trace_log = get_trace_logger(ont_params.trace_id, logger)
        idx = self._alloc_srv_flow_index()

        oid_values: list[tuple[str, object, str]] = [
            # 1. para1 – shelf
            (f"{_SRV_FLOW_TABLE}.2.{idx}", ont_params.shelf, "integer32"),
            # 2. para2 – slot
            (f"{_SRV_FLOW_TABLE}.3.{idx}", ont_params.slot, "integer32"),
            # 3. para3 – port
            (f"{_SRV_FLOW_TABLE}.4.{idx}", ont_params.pon_port, "integer32"),
            # 4. para4 – ontId
            (f"{_SRV_FLOW_TABLE}.5.{idx}", ont_params.ont_id, "integer32"),
            # 5. para5 – gemPort = 2
            (f"{_SRV_FLOW_TABLE}.6.{idx}", 2, "integer32"),
            # 6. paraType = gpon (4)
            (f"{_SRV_FLOW_TABLE}.7.{idx}", 4, "integer"),
            # 7. vlanId
            (f"{_SRV_FLOW_TABLE}.8.{idx}", ont_params.mgmt_vlan, "integer32"),
            # 8. receiveTrafficDescrIndex
            (f"{_SRV_FLOW_TABLE}.9.{idx}", ont_params.traffic_profile_index, "integer32"),
            # 9. transmitTrafficDescrIndex
            (f"{_SRV_FLOW_TABLE}.10.{idx}", ont_params.traffic_profile_index, "integer32"),
            # 10. multiServiceType = byUserVlan (1)
            (f"{_SRV_FLOW_TABLE}.11.{idx}", 1, "integer"),
            # 11. multiServiceUserPara (userVlan)
            (f"{_SRV_FLOW_TABLE}.12.{idx}", ont_params.mgmt_user_vlan, "integer32"),
            # 12. tagTransform = translate (2)
            (f"{_SRV_FLOW_TABLE}.18.{idx}", 2, "integer"),
            # 13. rowStatus = createAndGo (6)
            (f"{_SRV_FLOW_TABLE}.15.{idx}", 6, "integer"),
        ]

        trace_log.debug(
            "create_management_service_port: srvFlowIndex=%d, OIDs=%d",
            idx, len(oid_values),
        )

        start = time.perf_counter()
        try:
            self._snmp_client.set(oid_values)
            # Store mgmt index for later deprovisioning
            key = (ont_params.pon_port, ont_params.ont_id)
            existing = self._provision_indices.get(key)
            if existing is not None:
                self._provision_indices[key] = HuaweiProvisionIndices(
                    mgmt_srv_flow_index=idx,
                    hsi_bundle_index=existing.hsi_bundle_index,
                    hsi_sp1_index=existing.hsi_sp1_index,
                    hsi_sp2_index=existing.hsi_sp2_index,
                )
            else:
                self._provision_indices[key] = HuaweiProvisionIndices(
                    mgmt_srv_flow_index=idx,
                    hsi_bundle_index=0,
                    hsi_sp1_index=0,
                    hsi_sp2_index=0,
                )
            return self._make_op_result("management", start)
        except SNMPError as exc:
            return self._make_op_result(
                "management",
                start,
                success=False,
                error_message=str(exc),
                error_code=getattr(exc, "error_code", None),
                oid_affected=f"{_SRV_FLOW_TABLE}.2.{idx}",
            )

    # ------------------------------------------------------------------
    # create_hsi_service_ports  (Req 3.3) – 3 SNMP SETs
    # ------------------------------------------------------------------

    def create_hsi_service_ports(self, ont_params: OntParams) -> OperationResult:
        """Create HSI bundle + 2 service ports.

        SET 1: bundle in hwExtSrvFlowBundleTable, rowStatus=createAndGo(6)
        SET 2: service port 1 – GEM port 1, cos=0 (15 OIDs)
        SET 3: service port 2 – GEM port 4, cos=2 (15 OIDs)
        """
        trace_log = get_trace_logger(ont_params.trace_id, logger)
        bundle_idx = self._alloc_bundle_index()

        # ---- SET 1: create bundle ----
        start = time.perf_counter()
        bundle_oids: list[tuple[str, object, str]] = [
            (f"{_BUNDLE_TABLE}.3.{bundle_idx}", 6, "integer"),  # rowStatus=createAndGo
        ]

        trace_log.debug(
            "create_hsi: bundle SET, bundleIndex=%d", bundle_idx,
        )

        try:
            self._snmp_client.set(bundle_oids)
        except SNMPError as exc:
            return self._make_op_result(
                "hsi",
                start,
                success=False,
                error_message=str(exc),
                error_code=getattr(exc, "error_code", None),
                oid_affected=f"{_BUNDLE_TABLE}.3.{bundle_idx}",
            )

        # ---- SET 2: service port 1 (GEM=1, cos=0) ----
        sp1_idx = self._alloc_srv_flow_index()
        sp1_oids = self._build_hsi_port_oids(
            ont_params,
            srv_flow_index=sp1_idx,
            gem_port=1,
            cos=0,
            bundle_index=bundle_idx,
            rx_traffic=ont_params.traffic_profile_index,
            tx_traffic=ont_params.traffic_profile_index,
        )

        trace_log.debug(
            "create_hsi: port1 SET, srvFlowIndex=%d, GEM=1, cos=0", sp1_idx,
        )

        try:
            self._snmp_client.set(sp1_oids)
        except SNMPError as exc:
            return self._make_op_result(
                "hsi",
                start,
                success=False,
                error_message=str(exc),
                error_code=getattr(exc, "error_code", None),
                oid_affected=f"{_SRV_FLOW_TABLE}.2.{sp1_idx}",
            )

        # ---- SET 3: service port 2 (GEM=4, cos=2) ----
        sp2_idx = self._alloc_srv_flow_index()
        sp2_oids = self._build_hsi_port_oids(
            ont_params,
            srv_flow_index=sp2_idx,
            gem_port=4,
            cos=2,
            bundle_index=bundle_idx,
            rx_traffic=ont_params.iptv_us_traffic_index,
            tx_traffic=ont_params.iptv_ds_traffic_index,
        )

        trace_log.debug(
            "create_hsi: port2 SET, srvFlowIndex=%d, GEM=4, cos=2", sp2_idx,
        )

        try:
            self._snmp_client.set(sp2_oids)
        except SNMPError as exc:
            return self._make_op_result(
                "hsi",
                start,
                success=False,
                error_message=str(exc),
                error_code=getattr(exc, "error_code", None),
                oid_affected=f"{_SRV_FLOW_TABLE}.2.{sp2_idx}",
            )

        # Store HSI indices for later deprovisioning
        key = (ont_params.pon_port, ont_params.ont_id)
        existing = self._provision_indices.get(key)
        if existing is not None:
            self._provision_indices[key] = HuaweiProvisionIndices(
                mgmt_srv_flow_index=existing.mgmt_srv_flow_index,
                hsi_bundle_index=bundle_idx,
                hsi_sp1_index=sp1_idx,
                hsi_sp2_index=sp2_idx,
            )
        else:
            self._provision_indices[key] = HuaweiProvisionIndices(
                mgmt_srv_flow_index=0,
                hsi_bundle_index=bundle_idx,
                hsi_sp1_index=sp1_idx,
                hsi_sp2_index=sp2_idx,
            )

        return self._make_op_result("hsi", start)

    # ------------------------------------------------------------------
    # delete_hsi_service_ports  (Req 2.1) – 3 SNMP SETs, rowStatus=destroy(6)
    # ------------------------------------------------------------------

    def delete_hsi_service_ports(self, ont_params: OntParams) -> OperationResult:
        """Delete HSI service ports: sp2, sp1, then bundle (inverse order)."""
        trace_log = get_trace_logger(ont_params.trace_id, logger)
        key = (ont_params.pon_port, ont_params.ont_id)
        indices = self._provision_indices.get(key)

        if indices is None:
            start = time.perf_counter()
            return self._make_op_result(
                "delete_hsi",
                start,
                success=False,
                error_message=(
                    f"No provision indices found for pon_port={ont_params.pon_port}, "
                    f"ont_id={ont_params.ont_id}"
                ),
            )

        start = time.perf_counter()

        # SET 1: destroy service port 2
        trace_log.debug(
            "delete_hsi: destroy sp2, srvFlowIndex=%d", indices.hsi_sp2_index,
        )
        try:
            self._snmp_client.set([
                (f"{_SRV_FLOW_TABLE}.15.{indices.hsi_sp2_index}", 6, "integer"),
            ])
        except SNMPError as exc:
            return self._make_op_result(
                "delete_hsi",
                start,
                success=False,
                error_message=str(exc),
                error_code=getattr(exc, "error_code", None),
                oid_affected=f"{_SRV_FLOW_TABLE}.15.{indices.hsi_sp2_index}",
            )

        # SET 2: destroy service port 1
        trace_log.debug(
            "delete_hsi: destroy sp1, srvFlowIndex=%d", indices.hsi_sp1_index,
        )
        try:
            self._snmp_client.set([
                (f"{_SRV_FLOW_TABLE}.15.{indices.hsi_sp1_index}", 6, "integer"),
            ])
        except SNMPError as exc:
            return self._make_op_result(
                "delete_hsi",
                start,
                success=False,
                error_message=str(exc),
                error_code=getattr(exc, "error_code", None),
                oid_affected=f"{_SRV_FLOW_TABLE}.15.{indices.hsi_sp1_index}",
            )

        # SET 3: destroy bundle
        trace_log.debug(
            "delete_hsi: destroy bundle, bundleIndex=%d", indices.hsi_bundle_index,
        )
        try:
            self._snmp_client.set([
                (f"{_BUNDLE_TABLE}.3.{indices.hsi_bundle_index}", 6, "integer"),
            ])
        except SNMPError as exc:
            return self._make_op_result(
                "delete_hsi",
                start,
                success=False,
                error_message=str(exc),
                error_code=getattr(exc, "error_code", None),
                oid_affected=f"{_BUNDLE_TABLE}.3.{indices.hsi_bundle_index}",
            )

        return self._make_op_result("delete_hsi", start)

    # ------------------------------------------------------------------
    # delete_management_service_port  (Req 2.2) – 1 SNMP SET
    # ------------------------------------------------------------------

    def delete_management_service_port(self, ont_params: OntParams) -> OperationResult:
        """Delete management service port via rowStatus=destroy(6)."""
        trace_log = get_trace_logger(ont_params.trace_id, logger)
        key = (ont_params.pon_port, ont_params.ont_id)
        indices = self._provision_indices.get(key)

        if indices is None:
            start = time.perf_counter()
            return self._make_op_result(
                "delete_management",
                start,
                success=False,
                error_message=(
                    f"No provision indices found for pon_port={ont_params.pon_port}, "
                    f"ont_id={ont_params.ont_id}"
                ),
            )

        trace_log.debug(
            "delete_management: destroy srvFlowIndex=%d", indices.mgmt_srv_flow_index,
        )

        start = time.perf_counter()
        try:
            self._snmp_client.set([
                (f"{_SRV_FLOW_TABLE}.15.{indices.mgmt_srv_flow_index}", 6, "integer"),
            ])
            return self._make_op_result("delete_management", start)
        except SNMPError as exc:
            return self._make_op_result(
                "delete_management",
                start,
                success=False,
                error_message=str(exc),
                error_code=getattr(exc, "error_code", None),
                oid_affected=f"{_SRV_FLOW_TABLE}.15.{indices.mgmt_srv_flow_index}",
            )

    # ------------------------------------------------------------------
    # delete_ont  (Req 2.3) – 1 SNMP SET, rowStatus=destroy(5)
    # ------------------------------------------------------------------

    def delete_ont(self, ont_params: OntParams) -> OperationResult:
        """Delete ONT via rowStatus=destroy(5) on hwGponDeviceOntConfigInfoTable."""
        trace_log = get_trace_logger(ont_params.trace_id, logger)
        if_index = huawei_if_index(
            ont_params.shelf, ont_params.slot, ont_params.pon_port,
        )
        suffix = f"{if_index}.{ont_params.ont_id}"

        trace_log.debug(
            "delete_ont: ifIndex=%d, ontId=%d", if_index, ont_params.ont_id,
        )

        start = time.perf_counter()
        try:
            self._snmp_client.set([
                (f"{_ONT_TABLE}.10.{suffix}", 5, "integer"),
            ])
            return self._make_op_result("delete_ont", start)
        except SNMPError as exc:
            return self._make_op_result(
                "delete_ont",
                start,
                success=False,
                error_message=str(exc),
                error_code=getattr(exc, "error_code", None),
                oid_affected=f"{_ONT_TABLE}.10.{suffix}",
            )

    def _build_hsi_port_oids(
        self,
        p: OntParams,
        *,
        srv_flow_index: int,
        gem_port: int,
        cos: int,
        bundle_index: int,
        rx_traffic: int,
        tx_traffic: int,
    ) -> list[tuple[str, object, str]]:
        idx = srv_flow_index
        return [
            # 1. para1 – shelf
            (f"{_SRV_FLOW_TABLE}.2.{idx}", p.shelf, "integer32"),
            # 2. para2 – slot
            (f"{_SRV_FLOW_TABLE}.3.{idx}", p.slot, "integer32"),
            # 3. para3 – port
            (f"{_SRV_FLOW_TABLE}.4.{idx}", p.pon_port, "integer32"),
            # 4. para4 – ontId
            (f"{_SRV_FLOW_TABLE}.5.{idx}", p.ont_id, "integer32"),
            # 5. para5 – gemPort
            (f"{_SRV_FLOW_TABLE}.6.{idx}", gem_port, "integer32"),
            # 6. paraType = gpon (4)
            (f"{_SRV_FLOW_TABLE}.7.{idx}", 4, "integer"),
            # 7. vlanId
            (f"{_SRV_FLOW_TABLE}.8.{idx}", p.hsi_vlan, "integer32"),
            # 8. receiveTrafficDescrIndex
            (f"{_SRV_FLOW_TABLE}.9.{idx}", rx_traffic, "integer32"),
            # 9. transmitTrafficDescrIndex
            (f"{_SRV_FLOW_TABLE}.10.{idx}", tx_traffic, "integer32"),
            # 10. multiServiceType = byUserVlan (1)
            (f"{_SRV_FLOW_TABLE}.11.{idx}", 1, "integer"),
            # 11. multiServiceUserPara (userVlan)
            (f"{_SRV_FLOW_TABLE}.12.{idx}", p.hsi_user_vlan, "integer32"),
            # 12. bundleIndex
            (f"{_SRV_FLOW_TABLE}.27.{idx}", bundle_index, "integer32"),
            # 13. cos
            (f"{_SRV_FLOW_TABLE}.28.{idx}", cos, "integer32"),
            # 14. tagTransform = translate (2)
            (f"{_SRV_FLOW_TABLE}.18.{idx}", 2, "integer"),
            # 15. rowStatus = createAndGo (6)
            (f"{_SRV_FLOW_TABLE}.15.{idx}", 6, "integer"),
        ]
