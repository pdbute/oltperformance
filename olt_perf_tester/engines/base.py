"""Motor de aprovisionamiento base (ABC) con lógica común de provision_ont."""

from __future__ import annotations

import logging
import time
from abc import ABC, abstractmethod

from olt_perf_tester.engines.snmp_client import SNMPClient, SNMPError
from olt_perf_tester.logging_setup import get_trace_logger
from olt_perf_tester.models import DeprovisionResult, OntParams, OperationResult, ProvisionResult


logger = logging.getLogger("olt_perf_tester")


class ProvisioningEngine(ABC):
    """Motor de aprovisionamiento específico por fabricante.

    Implementa la lógica común de ``provision_ont`` (secuencia
    create_ont → create_management → create_hsi, detención al primer
    error, registro de tiempos y trace_id).  Las subclases solo
    necesitan implementar los tres métodos abstractos.
    """

    def __init__(self, snmp_client: SNMPClient) -> None:
        self._snmp_client = snmp_client

    # ------------------------------------------------------------------
    # Métodos abstractos – implementados por HuaweiEngine / ZteEngine
    # ------------------------------------------------------------------

    @abstractmethod
    def create_ont(self, ont_params: OntParams) -> OperationResult:
        """Crea la ONT en la OLT via SNMP SET."""
        ...

    @abstractmethod
    def create_management_service_port(self, ont_params: OntParams) -> OperationResult:
        """Crea el service port de gestión."""
        ...

    @abstractmethod
    def create_hsi_service_ports(self, ont_params: OntParams) -> OperationResult:
        """Crea los service ports HSI (datos)."""
        ...

    @abstractmethod
    def delete_hsi_service_ports(self, ont_params: OntParams) -> OperationResult:
        """Elimina los service ports HSI via SNMP SET rowStatus=destroy(6)."""
        ...

    @abstractmethod
    def delete_management_service_port(self, ont_params: OntParams) -> OperationResult:
        """Elimina el service port de gestión via SNMP SET rowStatus=destroy(6)."""
        ...

    @abstractmethod
    def delete_ont(self, ont_params: OntParams) -> OperationResult:
        """Elimina la ONT de la OLT via SNMP SET rowStatus=destroy(6)."""
        ...

    # ------------------------------------------------------------------
    # Lógica común
    # ------------------------------------------------------------------

    def provision_ont(self, ont_params: OntParams) -> ProvisionResult:
        """Ejecuta el flujo completo: ONT + Management + HSI.

        - Registra INFO al inicio y fin de cada ONT.
        - Detiene la secuencia al primer error.
        - Registra ERROR con contexto completo en fallos.
        - Retorna un ``ProvisionResult`` con todas las ``OperationResult``.
        """
        trace_log = get_trace_logger(ont_params.trace_id, logger)

        # INFO al inicio (Req 12.8)
        trace_log.info(
            "ONT provisioning start: ont_id=%d, pon_port=%d, serial=%s, operation=provision",
            ont_params.ont_id,
            ont_params.pon_port,
            ont_params.serial_number,
        )

        provision_start = time.perf_counter()
        operations: list[OperationResult] = []
        all_success = True

        # Secuencia ordenada de operaciones
        steps: list[tuple[str, callable]] = [
            ("ont_creation", self.create_ont),
            ("management", self.create_management_service_port),
            ("hsi", self.create_hsi_service_ports),
        ]

        for step_name, step_fn in steps:
            result = step_fn(ont_params)
            operations.append(result)

            if not result.success:
                all_success = False
                # ERROR con contexto completo (Req 12.10)
                trace_log.error(
                    "ONT provisioning failed at %s: oid=%s, error_code=%s, "
                    "ont_id=%d, pon_port=%d, shelf=%d, slot=%d, error=%s",
                    step_name,
                    result.oid_affected,
                    result.error_code,
                    ont_params.ont_id,
                    ont_params.pon_port,
                    ont_params.shelf,
                    ont_params.slot,
                    result.error_message,
                )
                # Detener al primer error
                break

        provision_end = time.perf_counter()
        total_ms = (provision_end - provision_start) * 1000

        status = "success" if all_success else "error"

        # INFO al completar (Req 12.9)
        trace_log.info(
            "ONT provisioning complete: result=%s, total_time_ms=%.2f, pon_port=%d",
            status,
            total_ms,
            ont_params.pon_port,
        )

        return ProvisionResult(
            pon_port=ont_params.pon_port,
            ont_id=ont_params.ont_id,
            serial_number=ont_params.serial_number,
            trace_id=ont_params.trace_id,
            operations=operations,
            total_duration_ms=total_ms,
            success=all_success,
        )

    def deprovision_ont(self, ont_params: OntParams) -> DeprovisionResult:
        """Ejecuta el flujo inverso: delete_hsi → delete_management → delete_ont.

        Análogo a provision_ont pero en orden inverso.
        Registra INFO al inicio/fin, ERROR en fallos.
        NO se detiene al primer error (intenta todas las operaciones).
        """
        trace_log = get_trace_logger(ont_params.trace_id, logger)

        trace_log.info(
            "ONT deprovision start: ont_id=%d, pon_port=%d, serial=%s, operation=deprovision",
            ont_params.ont_id,
            ont_params.pon_port,
            ont_params.serial_number,
        )

        deprovision_start = time.perf_counter()
        operations: list[OperationResult] = []
        all_success = True

        # Secuencia inversa de operaciones
        steps: list[tuple[str, callable]] = [
            ("delete_hsi", self.delete_hsi_service_ports),
            ("delete_management", self.delete_management_service_port),
            ("delete_ont", self.delete_ont),
        ]

        for step_name, step_fn in steps:
            result = step_fn(ont_params)
            operations.append(result)

            if not result.success:
                all_success = False
                trace_log.error(
                    "ONT deprovision failed at %s: oid=%s, error_code=%s, "
                    "ont_id=%d, pon_port=%d, shelf=%d, slot=%d, error=%s",
                    step_name,
                    result.oid_affected,
                    result.error_code,
                    ont_params.ont_id,
                    ont_params.pon_port,
                    ont_params.shelf,
                    ont_params.slot,
                    result.error_message,
                )
                # NO break – continuar con las siguientes operaciones

        deprovision_end = time.perf_counter()
        total_ms = (deprovision_end - deprovision_start) * 1000

        status = "success" if all_success else "error"

        trace_log.info(
            "ONT deprovision complete: result=%s, total_time_ms=%.2f, pon_port=%d",
            status,
            total_ms,
            ont_params.pon_port,
        )

        return DeprovisionResult(
            pon_port=ont_params.pon_port,
            ont_id=ont_params.ont_id,
            serial_number=ont_params.serial_number,
            trace_id=ont_params.trace_id,
            operations=operations,
            total_duration_ms=total_ms,
            success=all_success,
        )
