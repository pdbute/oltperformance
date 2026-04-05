"""Orquestador principal de aprovisionamiento – independiente de CLI."""

from __future__ import annotations

import logging
import time
import uuid

from olt_perf_tester.concurrency import ConcurrencyExecutor
from olt_perf_tester.config import TestConfig
from olt_perf_tester.engines.base import ProvisioningEngine
from olt_perf_tester.engines.huawei import HuaweiEngine
from olt_perf_tester.engines.snmp_client import SNMPClient, SNMPError
from olt_perf_tester.engines.zte import ZteEngine
from olt_perf_tester.events import EventEmitter
from olt_perf_tester.logging_setup import setup_logging
from olt_perf_tester.models import (
    DeprovisionResult,
    MigrationPhaseResult,
    MigrationReport,
    OntParams,
    PortSummary,
    ProgressInfo,
    ProvisionResult,
    TestReport,
)
from olt_perf_tester.serial_generator import SerialNumberGenerator

logger = logging.getLogger("olt_perf_tester")


class ProvisioningService:
    """Orquestador principal. Independiente de CLI.

    Recibe un ``TestConfig`` y un ``EventEmitter``, genera seriales,
    selecciona el engine adecuado (Huawei/ZTE), ejecuta el
    aprovisionamiento secuencial o concurrente según
    ``config.concurrency_level``, recolecta resultados y genera un
    ``TestReport``.
    """

    def __init__(self, config: TestConfig, event_emitter: EventEmitter) -> None:
        self._config = config
        self._emitter = event_emitter

        # Progress tracking
        self._current_port: int = 0
        self._current_ont: int = 0
        self._total_ports: int = len(config.pon_ports)
        self._total_onts: int = len(config.pon_ports) * config.onts_per_port
        self._completed_onts: int = 0
        self._current_operation: str = ""

        # Engine used in the last run (for sharing across migration phases)
        self._last_engine: ProvisioningEngine | None = None

        # OntParams built during the last run_test() call
        self._last_ont_params: list[OntParams] | None = None

    @property
    def last_engine(self) -> ProvisioningEngine | None:
        """Return the engine used in the last run_test() call."""
        return self._last_engine

    @property
    def last_ont_params(self) -> list[OntParams] | None:
        """Return the OntParams built during the last run_test() call."""
        return self._last_ont_params

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def run_test(self) -> TestReport:
        """Ejecuta la prueba completa de rendimiento.

        1. Valida configuración
        2. Configura logging
        3. Crea SNMPClient y engine
        4. Verifica conectividad SNMP
        5. Genera seriales
        6. Ejecuta aprovisionamiento (secuencial o concurrente)
        7. Genera y retorna TestReport
        """
        config = self._config
        config.validate()

        # Setup logging
        setup_logging(config.logging)

        # Create SNMP client
        snmp_client = SNMPClient(
            host=config.olt_host,
            port=config.snmp_port,
            community=config.snmp_community,
            timeout=config.snmp_timeout,
            retries=config.snmp_retries,
            retry_interval=config.snmp_retry_interval,
        )

        # Select engine
        engine = self._create_engine(config.olt_model, snmp_client)
        self._last_engine = engine

        # Connectivity check (Req 7.3)
        self._check_connectivity(snmp_client)

        # Generate serial numbers
        total_onts = len(config.pon_ports) * config.onts_per_port
        generator = SerialNumberGenerator(prefix=config.serial_prefix)
        serials = generator.generate(total_onts)

        # Build OntParams list
        ont_params_list = self._build_ont_params(serials)
        self._last_ont_params = ont_params_list

        logger.info(
            "Starting provisioning test: model=%s, host=%s, ports=%s, "
            "onts_per_port=%d, total_onts=%d, concurrency=%d",
            config.olt_model,
            config.olt_host,
            config.pon_ports,
            config.onts_per_port,
            total_onts,
            config.concurrency_level,
        )

        wall_start = time.perf_counter()
        test_start = time.time()

        # Execute provisioning
        if config.concurrency_level == 1:
            results = self._run_sequential(engine, ont_params_list)
        else:
            results = self._run_concurrent(engine, ont_params_list)

        wall_end = time.perf_counter()
        test_end = time.time()

        wall_clock_s = wall_end - wall_start
        total_duration_s = sum(r.total_duration_ms for r in results) / 1000.0

        # Build port summaries
        port_summaries = self._build_port_summaries(results)

        report = TestReport(
            config=config,
            start_time=test_start,
            end_time=test_end,
            total_duration_s=total_duration_s,
            wall_clock_time_s=wall_clock_s,
            concurrency_level=config.concurrency_level,
            results=results,
            port_summaries=port_summaries,
        )

        logger.info(
            "Provisioning test complete: total_onts=%d, success=%d, errors=%d, "
            "wall_clock=%.2fs",
            len(results),
            report.success_count,
            report.error_count,
            wall_clock_s,
        )

        return report

    def get_progress(self) -> ProgressInfo:
        """Retorna el estado actual de la prueba."""
        percent = (
            (self._completed_onts / self._total_onts * 100.0)
            if self._total_onts > 0
            else 0.0
        )
        return ProgressInfo(
            current_port=self._current_port,
            current_ont=self._current_ont,
            total_ports=self._total_ports,
            total_onts=self._total_onts,
            completed_onts=self._completed_onts,
            percent_complete=percent,
            current_operation=self._current_operation,
        )

    def run_deprovision(
        self, ont_params_list: list[OntParams],
        engine: ProvisioningEngine | None = None,
    ) -> list[DeprovisionResult]:
        """Ejecuta el desaprovisionamiento de un conjunto de ONTs.

        Recibe la lista de ``OntParams`` (mismos parámetros usados en el
        aprovisionamiento previo) y ejecuta la eliminación secuencial o
        concurrente según ``config.concurrency_level``.

        Emite eventos de progreso consumibles por CLI y GUI.

        Args:
            ont_params_list: ONTs to deprovision.
            engine: Optional engine to reuse (preserves provision indices).
        """
        config = self._config

        if engine is None:
            # Create SNMP client
            snmp_client = SNMPClient(
                host=config.olt_host,
                port=config.snmp_port,
                community=config.snmp_community,
                timeout=config.snmp_timeout,
                retries=config.snmp_retries,
                retry_interval=config.snmp_retry_interval,
            )

            # Select engine
            engine = self._create_engine(config.olt_model, snmp_client)

            # Connectivity check
            self._check_connectivity(snmp_client)

        # Reset progress tracking for deprovision phase
        self._completed_onts = 0
        self._total_onts = len(ont_params_list)

        logger.info(
            "Starting deprovision: model=%s, host=%s, total_onts=%d, concurrency=%d",
            config.olt_model,
            config.olt_host,
            len(ont_params_list),
            config.concurrency_level,
        )

        # Execute deprovision
        if config.concurrency_level == 1:
            results = self._run_sequential_deprovision(engine, ont_params_list)
        else:
            results = self._run_concurrent_deprovision(engine, ont_params_list)

        logger.info(
            "Deprovision complete: total_onts=%d, success=%d, errors=%d",
            len(results),
            sum(1 for r in results if r.success),
            sum(1 for r in results if not r.success),
        )

        return results

    def run_provision(
        self, ont_params_list: list[OntParams]
    ) -> list[ProvisionResult]:
        """Ejecuta el aprovisionamiento de un conjunto de ONTs con params pre-construidos.

        Similar a ``run_test()`` pero acepta ``OntParams`` ya generados,
        permitiendo reutilizar los mismos seriales (e.g. en Fase 3 de migración).
        """
        config = self._config

        # Create SNMP client
        snmp_client = SNMPClient(
            host=config.olt_host,
            port=config.snmp_port,
            community=config.snmp_community,
            timeout=config.snmp_timeout,
            retries=config.snmp_retries,
            retry_interval=config.snmp_retry_interval,
        )

        # Select engine
        engine = self._create_engine(config.olt_model, snmp_client)

        # Connectivity check
        self._check_connectivity(snmp_client)

        # Reset progress tracking
        self._completed_onts = 0
        self._total_onts = len(ont_params_list)

        logger.info(
            "Starting provision (pre-built params): model=%s, host=%s, "
            "total_onts=%d, concurrency=%d",
            config.olt_model,
            config.olt_host,
            len(ont_params_list),
            config.concurrency_level,
        )

        # Execute provisioning
        if config.concurrency_level == 1:
            results = self._run_sequential(engine, ont_params_list)
        else:
            results = self._run_concurrent(engine, ont_params_list)

        logger.info(
            "Provision (pre-built params) complete: total_onts=%d, success=%d, errors=%d",
            len(results),
            sum(1 for r in results if r.success),
            sum(1 for r in results if not r.success),
        )

        return results

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _create_engine(olt_model: str, snmp_client: SNMPClient) -> ProvisioningEngine:
        if olt_model == "huawei":
            return HuaweiEngine(snmp_client)
        return ZteEngine(snmp_client)

    @staticmethod
    def _check_connectivity(snmp_client: SNMPClient) -> None:
        """Verify SNMP connectivity with a simple GET. Raise on failure."""
        try:
            snmp_client.get(["1.3.6.1.2.1.1.1.0"])  # sysDescr.0
        except SNMPError as exc:
            raise SNMPError(
                f"No se puede establecer conexión SNMP con la OLT: {exc}",
                error_code="connectionFailed",
            ) from exc

    def _build_ont_params(self, serials: list[str]) -> list[OntParams]:
        """Build flat list of OntParams for all ports and ONTs."""
        config = self._config
        params_list: list[OntParams] = []
        serial_idx = 0

        for port in config.pon_ports:
            for ont_id in range(config.onts_per_port):
                serial = serials[serial_idx]
                serial_hex = SerialNumberGenerator.to_snmp_hex(serial)
                trace_id = str(uuid.uuid4())

                params_list.append(
                    OntParams(
                        pon_port=port,
                        ont_id=ont_id,
                        serial_number=serial,
                        serial_hex=serial_hex,
                        shelf=config.shelf,
                        slot=config.slot,
                        line_profile=config.line_profile,
                        service_profile=config.service_profile,
                        description=f"PERF-{serial}",
                        mgmt_vlan=config.mgmt_vlan,
                        mgmt_user_vlan=config.mgmt_user_vlan,
                        hsi_vlan=config.hsi_vlan,
                        hsi_user_vlan=config.hsi_user_vlan,
                        traffic_profile_index=config.traffic_profile_index,
                        iptv_us_traffic_index=config.iptv_us_traffic_index,
                        iptv_ds_traffic_index=config.iptv_ds_traffic_index,
                        trace_id=trace_id,
                    )
                )
                serial_idx += 1

        return params_list

    # ------------------------------------------------------------------
    # Sequential execution (concurrency_level == 1)
    # ------------------------------------------------------------------

    def _run_sequential(
        self,
        engine: ProvisioningEngine,
        ont_params_list: list[OntParams],
    ) -> list[ProvisionResult]:
        """Execute provisioning sequentially, port by port, ONT by ONT."""
        config = self._config
        results: list[ProvisionResult] = []

        # Group params by port (preserving order)
        params_by_port: dict[int, list[OntParams]] = {}
        for p in ont_params_list:
            params_by_port.setdefault(p.pon_port, []).append(p)

        for port in config.pon_ports:
            port_params = params_by_port.get(port, [])
            self._current_port = port

            self._emitter.emit("port_start", {"port_id": port, "total_onts": len(port_params)})

            for params in port_params:
                self._current_ont = params.ont_id
                self._current_operation = "provision"

                self._emitter.emit(
                    "ont_start",
                    {
                        "trace_id": params.trace_id,
                        "pon_port": params.pon_port,
                        "ont_id": params.ont_id,
                        "serial_number": params.serial_number,
                    },
                )

                result = engine.provision_ont(params)
                results.append(result)

                self._completed_onts += 1

                self._emitter.emit(
                    "ont_complete",
                    {
                        "trace_id": params.trace_id,
                        "pon_port": params.pon_port,
                        "ont_id": params.ont_id,
                        "success": result.success,
                        "total_duration_ms": result.total_duration_ms,
                    },
                )

                # Emit progress
                self._emitter.emit(
                    "test_progress",
                    {
                        "completed_onts": self._completed_onts,
                        "total_onts": self._total_onts,
                        "percent_complete": self._completed_onts / self._total_onts * 100.0,
                    },
                )

            self._emitter.emit(
                "port_complete",
                {
                    "port_id": port,
                    "total_onts": len(port_params),
                    "successful_onts": sum(1 for r in results if r.pon_port == port and r.success),
                    "failed_onts": sum(1 for r in results if r.pon_port == port and not r.success),
                },
            )

        return results

    # ------------------------------------------------------------------
    # Sequential deprovision (concurrency_level == 1)
    # ------------------------------------------------------------------

    def _run_sequential_deprovision(
        self,
        engine: ProvisioningEngine,
        ont_params_list: list[OntParams],
    ) -> list[DeprovisionResult]:
        """Execute deprovision sequentially, port by port, ONT by ONT."""
        config = self._config
        results: list[DeprovisionResult] = []

        # Group params by port (preserving order)
        params_by_port: dict[int, list[OntParams]] = {}
        for p in ont_params_list:
            params_by_port.setdefault(p.pon_port, []).append(p)

        for port in config.pon_ports:
            port_params = params_by_port.get(port, [])
            self._current_port = port

            self._emitter.emit("port_start", {"port_id": port, "total_onts": len(port_params)})

            for params in port_params:
                self._current_ont = params.ont_id
                self._current_operation = "deprovision"

                self._emitter.emit(
                    "deprovision_ont_start",
                    {
                        "trace_id": params.trace_id,
                        "pon_port": params.pon_port,
                        "ont_id": params.ont_id,
                        "serial_number": params.serial_number,
                    },
                )

                result = engine.deprovision_ont(params)
                results.append(result)

                self._completed_onts += 1

                self._emitter.emit(
                    "deprovision_ont_complete",
                    {
                        "trace_id": params.trace_id,
                        "pon_port": params.pon_port,
                        "ont_id": params.ont_id,
                        "success": result.success,
                        "total_duration_ms": result.total_duration_ms,
                    },
                )

                # Emit progress
                self._emitter.emit(
                    "test_progress",
                    {
                        "completed_onts": self._completed_onts,
                        "total_onts": self._total_onts,
                        "percent_complete": self._completed_onts / self._total_onts * 100.0,
                    },
                )

            self._emitter.emit(
                "port_complete",
                {
                    "port_id": port,
                    "total_onts": len(port_params),
                    "successful_onts": sum(
                        1 for r in results if r.pon_port == port and r.success
                    ),
                    "failed_onts": sum(
                        1 for r in results if r.pon_port == port and not r.success
                    ),
                },
            )

        return results

    # ------------------------------------------------------------------
    # Concurrent execution (concurrency_level > 1)
    # ------------------------------------------------------------------

    def _run_concurrent(
        self,
        engine: ProvisioningEngine,
        ont_params_list: list[OntParams],
    ) -> list[ProvisionResult]:
        """Execute provisioning concurrently using ConcurrencyExecutor."""
        executor = ConcurrencyExecutor(
            engine=engine,
            max_workers=self._config.concurrency_level,
            event_emitter=self._emitter,
        )
        results = executor.execute(ont_params_list)
        self._completed_onts = len(results)
        return results

    # ------------------------------------------------------------------
    # Concurrent deprovision (concurrency_level > 1)
    # ------------------------------------------------------------------

    def _run_concurrent_deprovision(
        self,
        engine: ProvisioningEngine,
        ont_params_list: list[OntParams],
    ) -> list[DeprovisionResult]:
        """Execute deprovision concurrently using ConcurrencyExecutor."""
        executor = ConcurrencyExecutor(
            engine=engine,
            max_workers=self._config.concurrency_level,
            event_emitter=self._emitter,
        )
        results = executor.execute_deprovision(ont_params_list)
        self._completed_onts = len(results)
        return results

    # ------------------------------------------------------------------
    # Port summaries
    # ------------------------------------------------------------------

    @staticmethod
    def _build_port_summaries(
        results: list[ProvisionResult],
    ) -> dict[int, PortSummary]:
        """Build per-port summaries from provision results."""
        by_port: dict[int, list[ProvisionResult]] = {}
        for r in results:
            by_port.setdefault(r.pon_port, []).append(r)

        summaries: dict[int, PortSummary] = {}
        for port_id, port_results in by_port.items():
            successful = sum(1 for r in port_results if r.success)
            failed = sum(1 for r in port_results if not r.success)
            total_ms = sum(r.total_duration_ms for r in port_results)
            summaries[port_id] = PortSummary(
                port_id=port_id,
                total_onts=len(port_results),
                successful_onts=successful,
                failed_onts=failed,
                total_duration_ms=total_ms,
            )
        return summaries


class MigrationService:
    """Orquestador del flujo de migración completo (3 fases).

    Ejecuta secuencialmente:
      - Fase 1: Aprovisionamiento inicial
      - Fase 2: Desaprovisionamiento
      - Fase 3: Re-aprovisionamiento

    Usa los mismos seriales en las 3 fases. Mide tiempos independientes
    por fase y calcula el Tiempo_Ventana_Migración (Fase 2 + Fase 3).
    """

    def __init__(self, config: TestConfig, event_emitter: EventEmitter) -> None:
        self._config = config
        self._emitter = event_emitter
        self._phase1_ont_params: list[OntParams] | None = None

    def run_migration(self) -> MigrationReport:
        """Ejecuta el flujo de migración completo.

        1. Valida configuración y configura logging
        2. Genera OntParams (seriales) una sola vez
        3. Fase 1: Aprovisionamiento inicial con ``run_test()``
        4. Fase 2: Desaprovisionamiento con ``run_deprovision()``
        5. Fase 3: Re-aprovisionamiento con ``run_provision()``
        6. Calcula métricas y retorna ``MigrationReport``
        """
        config = self._config
        config.validate()
        setup_logging(config.logging)

        self._emitter.emit("migration_start", {
            "total_onts": len(config.pon_ports) * config.onts_per_port,
            "concurrency_level": config.concurrency_level,
        })

        migration_start = time.perf_counter()

        # --- Fase 1: Aprovisionamiento inicial ---
        svc_phase1 = ProvisioningService(config, self._emitter)
        phase1 = self._run_phase(
            phase="provision",
            phase_number=1,
            execute_fn=lambda: svc_phase1.run_test(),
            extract_results=lambda report: report.results,
        )

        # Store phase 1 OntParams for external access (e.g. CSV export)
        if svc_phase1.last_ont_params:
            self._phase1_ont_params = svc_phase1.last_ont_params

        # Extraer OntParams de los resultados de Fase 1 para reutilizar
        ont_params_list = self._rebuild_ont_params(phase1.results)

        # Reuse the engine from Phase 1 so provision indices are available
        phase1_engine = svc_phase1.last_engine

        # --- Fase 2: Desaprovisionamiento ---
        svc_phase2 = ProvisioningService(config, self._emitter)
        phase2 = self._run_phase(
            phase="deprovision",
            phase_number=2,
            execute_fn=lambda: svc_phase2.run_deprovision(
                ont_params_list, engine=phase1_engine
            ),
            extract_results=lambda results: results,
        )

        # --- Fase 3: Re-aprovisionamiento ---
        # Regenerar trace_ids para Fase 3
        for p in ont_params_list:
            p.trace_id = str(uuid.uuid4())

        svc_phase3 = ProvisioningService(config, self._emitter)
        phase3 = self._run_phase(
            phase="reprovision",
            phase_number=3,
            execute_fn=lambda: svc_phase3.run_provision(ont_params_list),
            extract_results=lambda results: results,
        )

        migration_end = time.perf_counter()

        migration_window = phase2.wall_clock_time_s + phase3.wall_clock_time_s
        total_time = migration_end - migration_start

        report = MigrationReport(
            config=config,
            phase1_provision=phase1,
            phase2_deprovision=phase2,
            phase3_reprovision=phase3,
            migration_window_time_s=migration_window,
            total_time_s=total_time,
            concurrency_level=config.concurrency_level,
        )

        self._emitter.emit("migration_complete", {
            "total_time_s": total_time,
            "migration_window_time_s": migration_window,
            "phase1_wall_clock_s": phase1.wall_clock_time_s,
            "phase2_wall_clock_s": phase2.wall_clock_time_s,
            "phase3_wall_clock_s": phase3.wall_clock_time_s,
        })

        logger.info(
            "Migration complete: total_time=%.2fs, migration_window=%.2fs, "
            "phase1=%.2fs, phase2=%.2fs, phase3=%.2fs",
            total_time,
            migration_window,
            phase1.wall_clock_time_s,
            phase2.wall_clock_time_s,
            phase3.wall_clock_time_s,
        )

        return report

    def _run_phase(
        self,
        phase: str,
        phase_number: int,
        execute_fn,
        extract_results,
    ) -> MigrationPhaseResult:
        """Ejecuta una fase individual del flujo de migración.

        Mide tiempos, emite eventos de inicio/fin de fase, y construye
        el ``MigrationPhaseResult``.
        """
        self._emitter.emit("migration_phase_start", {
            "phase": phase,
            "phase_number": phase_number,
        })

        start_time = time.time()
        wall_start = time.perf_counter()

        raw_result = execute_fn()
        results = extract_results(raw_result)

        wall_end = time.perf_counter()
        end_time = time.time()

        wall_clock_s = wall_end - wall_start
        total_duration_s = sum(r.total_duration_ms for r in results) / 1000.0
        success_count = sum(1 for r in results if r.success)
        error_count = sum(1 for r in results if not r.success)

        phase_result = MigrationPhaseResult(
            phase=phase,
            phase_number=phase_number,
            start_time=start_time,
            end_time=end_time,
            wall_clock_time_s=wall_clock_s,
            total_duration_s=total_duration_s,
            results=list(results),
            success_count=success_count,
            error_count=error_count,
        )

        self._emitter.emit("migration_phase_complete", {
            "phase": phase,
            "phase_number": phase_number,
            "wall_clock_time_s": wall_clock_s,
            "success_count": success_count,
            "error_count": error_count,
        })

        return phase_result

    def _rebuild_ont_params(
        self, provision_results: list[ProvisionResult]
    ) -> list[OntParams]:
        """Reconstruye OntParams a partir de los resultados de aprovisionamiento.

        Usa los seriales y puertos de Fase 1 combinados con la configuración
        actual para generar los mismos parámetros para Fases 2 y 3.
        """
        config = self._config
        params_list: list[OntParams] = []

        for result in provision_results:
            serial_hex = SerialNumberGenerator.to_snmp_hex(result.serial_number)
            params_list.append(
                OntParams(
                    pon_port=result.pon_port,
                    ont_id=result.ont_id,
                    serial_number=result.serial_number,
                    serial_hex=serial_hex,
                    shelf=config.shelf,
                    slot=config.slot,
                    line_profile=config.line_profile,
                    service_profile=config.service_profile,
                    description=f"PERF-{result.serial_number}",
                    mgmt_vlan=config.mgmt_vlan,
                    mgmt_user_vlan=config.mgmt_user_vlan,
                    hsi_vlan=config.hsi_vlan,
                    hsi_user_vlan=config.hsi_user_vlan,
                    traffic_profile_index=config.traffic_profile_index,
                    iptv_us_traffic_index=config.iptv_us_traffic_index,
                    iptv_ds_traffic_index=config.iptv_ds_traffic_index,
                    trace_id=str(uuid.uuid4()),
                )
            )

        return params_list
