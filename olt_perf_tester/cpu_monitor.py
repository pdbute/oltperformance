"""Monitoreo de CPU de la OLT mediante SNMP GET en hilo separado."""

from __future__ import annotations

import logging
import threading
import time

from olt_perf_tester.engines.snmp_client import SNMPClient, SNMPError
from olt_perf_tester.models import CpuSample

logger = logging.getLogger("olt_perf_tester")

# Huawei hwEntityCpuUsage OID
_HW_CPU_OID = "1.3.6.1.4.1.2011.5.25.31.1.1.1.1.5"


class CpuMonitor:
    """Consulta periódica de CPU de la OLT en un hilo daemon separado.

    Usa SNMP GET sobre el OID hwEntityCpuUsage para Huawei MA5800.
    Las muestras se almacenan de forma thread-safe y pueden consultarse
    en cualquier momento con ``get_samples()``.
    """

    def __init__(
        self,
        snmp_client: SNMPClient,
        interval: float = 5.0,
    ) -> None:
        self._snmp_client = snmp_client
        self._interval = interval
        self._samples: list[CpuSample] = []
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def start(self) -> None:
        """Inicia el hilo daemon de monitoreo de CPU."""
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run,
            name="cpu-monitor",
            daemon=True,
        )
        self._thread.start()
        logger.info("CPU monitor started (interval=%.1fs)", self._interval)

    def stop(self) -> None:
        """Señala al hilo que se detenga y espera a que termine."""
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join()
            self._thread = None
        logger.info("CPU monitor stopped (%d samples collected)", len(self._samples))

    def get_samples(self) -> list[CpuSample]:
        """Retorna una copia de las muestras recolectadas (thread-safe)."""
        with self._lock:
            return list(self._samples)

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _run(self) -> None:
        """Loop principal del hilo de monitoreo."""
        while not self._stop_event.is_set():
            self._poll_cpu()
            # Usa wait() en lugar de sleep() para responder rápido a stop()
            self._stop_event.wait(timeout=self._interval)

    def _poll_cpu(self) -> None:
        """Ejecuta una consulta SNMP GET de CPU y registra la muestra."""
        try:
            response = self._snmp_client.get([_HW_CPU_OID])
            if response.success and response.var_binds:
                _, raw_value = response.var_binds[0]
                cpu_percent = float(raw_value)
                sample = CpuSample(
                    timestamp=time.time(),
                    cpu_usage_percent=cpu_percent,
                )
                with self._lock:
                    self._samples.append(sample)
                logger.debug(
                    "CPU sample: %.1f%% at %.3f",
                    cpu_percent,
                    sample.timestamp,
                )
        except SNMPError as exc:
            logger.warning("CPU monitor SNMP error: %s", exc)
        except Exception as exc:  # noqa: BLE001
            logger.warning("CPU monitor unexpected error: %s", exc)
