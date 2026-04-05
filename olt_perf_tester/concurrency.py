"""Ejecutor de aprovisionamiento concurrente con recolección thread-safe."""

from __future__ import annotations

import logging
import time
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed

from olt_perf_tester.engines.base import ProvisioningEngine
from olt_perf_tester.events import EventEmitter
from olt_perf_tester.models import DeprovisionResult, OntParams, ProvisionResult

logger = logging.getLogger("olt_perf_tester")


class ConcurrencyExecutor:
    """Ejecutor de aprovisionamiento concurrente con recolección thread-safe.

    Usa ``ThreadPoolExecutor`` con *max_workers* para limitar la concurrencia.
    Recolecta resultados de forma thread-safe usando un ``threading.Lock``.
    Cada ONT recibe un ``trace_id`` único (UUID4) para logging.
    """

    def __init__(
        self,
        engine: ProvisioningEngine,
        max_workers: int,
        event_emitter: EventEmitter,
    ) -> None:
        self._engine = engine
        self._max_workers = max_workers
        self._event_emitter = event_emitter
        self._results_lock = threading.Lock()

    def execute(self, ont_params_list: list[OntParams]) -> list[ProvisionResult]:
        """Ejecuta el aprovisionamiento de múltiples ONTs con concurrencia limitada.

        Asigna un ``trace_id`` único a cada ONT, lanza los trabajos en un
        ``ThreadPoolExecutor`` y recolecta los resultados de forma thread-safe.

        Returns:
            Lista con exactamente ``len(ont_params_list)`` resultados, uno por
            cada ONT, sin pérdidas ni duplicados.
        """
        results: list[ProvisionResult] = []

        # Assign unique trace_id to each ONT
        for params in ont_params_list:
            if not params.trace_id:
                params.trace_id = str(uuid.uuid4())

        with ThreadPoolExecutor(max_workers=self._max_workers) as pool:
            futures = {
                pool.submit(self._provision_single, params): params
                for params in ont_params_list
            }

            for future in as_completed(futures):
                result = future.result()
                with self._results_lock:
                    results.append(result)

        return results

    def execute_deprovision(self, ont_params_list: list[OntParams]) -> list[DeprovisionResult]:
        """Ejecuta el desaprovisionamiento de múltiples ONTs con concurrencia limitada.

        Análogo a ``execute()`` pero invoca ``engine.deprovision_ont()`` en lugar
        de ``engine.provision_ont()``.

        Returns:
            Lista con exactamente ``len(ont_params_list)`` resultados, uno por
            cada ONT, sin pérdidas ni duplicados.
        """
        results: list[DeprovisionResult] = []

        # Assign unique trace_id to each ONT
        for params in ont_params_list:
            if not params.trace_id:
                params.trace_id = str(uuid.uuid4())

        with ThreadPoolExecutor(max_workers=self._max_workers) as pool:
            futures = {
                pool.submit(self._deprovision_single, params): params
                for params in ont_params_list
            }

            for future in as_completed(futures):
                result = future.result()
                with self._results_lock:
                    results.append(result)

        return results

    def _deprovision_single(self, ont_params: OntParams) -> DeprovisionResult:
        """Desaprovisiona una ONT individual. Ejecutado en un thread del pool.

        Emite eventos ``deprovision_ont_start`` y ``deprovision_ont_complete``,
        y captura cualquier excepción no controlada para evitar que un fallo
        cancele otros threads.
        """
        self._event_emitter.emit(
            "deprovision_ont_start",
            {
                "trace_id": ont_params.trace_id,
                "pon_port": ont_params.pon_port,
                "ont_id": ont_params.ont_id,
                "serial_number": ont_params.serial_number,
            },
        )

        try:
            result = self._engine.deprovision_ont(ont_params)
        except Exception as exc:  # noqa: BLE001
            logger.error(
                "[trace_id=%s] Unhandled error deprovisioning ONT %d on port %d: %s",
                ont_params.trace_id,
                ont_params.ont_id,
                ont_params.pon_port,
                exc,
            )
            result = DeprovisionResult(
                pon_port=ont_params.pon_port,
                ont_id=ont_params.ont_id,
                serial_number=ont_params.serial_number,
                trace_id=ont_params.trace_id,
                operations=[],
                total_duration_ms=0.0,
                success=False,
            )

        self._event_emitter.emit(
            "deprovision_ont_complete",
            {
                "trace_id": ont_params.trace_id,
                "pon_port": ont_params.pon_port,
                "ont_id": ont_params.ont_id,
                "success": result.success,
                "total_duration_ms": result.total_duration_ms,
            },
        )

        return result

    def _provision_single(self, ont_params: OntParams) -> ProvisionResult:
        """Aprovisiona una ONT individual. Ejecutado en un thread del pool.

        Emite eventos ``ont_start`` y ``ont_complete``, y captura cualquier
        excepción no controlada para evitar que un fallo cancele otros threads.
        """
        self._event_emitter.emit(
            "ont_start",
            {
                "trace_id": ont_params.trace_id,
                "pon_port": ont_params.pon_port,
                "ont_id": ont_params.ont_id,
                "serial_number": ont_params.serial_number,
            },
        )

        try:
            result = self._engine.provision_ont(ont_params)
        except Exception as exc:  # noqa: BLE001
            # Capture unhandled exceptions as failed ProvisionResult
            logger.error(
                "[trace_id=%s] Unhandled error provisioning ONT %d on port %d: %s",
                ont_params.trace_id,
                ont_params.ont_id,
                ont_params.pon_port,
                exc,
            )
            result = ProvisionResult(
                pon_port=ont_params.pon_port,
                ont_id=ont_params.ont_id,
                serial_number=ont_params.serial_number,
                trace_id=ont_params.trace_id,
                operations=[],
                total_duration_ms=0.0,
                success=False,
            )

        self._event_emitter.emit(
            "ont_complete",
            {
                "trace_id": ont_params.trace_id,
                "pon_port": ont_params.pon_port,
                "ont_id": ont_params.ont_id,
                "success": result.success,
                "total_duration_ms": result.total_duration_ms,
            },
        )

        return result
