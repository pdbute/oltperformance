"""Servicio de monitoreo de salud de OLT vía SNMP."""

from __future__ import annotations

import datetime
import logging
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from olt_perf_tester.engines.snmp_client import SNMPClient

logger = logging.getLogger("olt_perf_tester")

# OIDs de salud por modelo de OLT
# Huawei MA5800: hwMusaBoard MIB (CPU rate, memory rate, temperature)
# ZTE: zxAnSystem MIB
HEALTH_OIDS: dict[str, dict[str, str]] = {
    "huawei": {
        "cpu": "1.3.6.1.4.1.2011.2.6.7.1.1.2.1.5",
        "memory": "1.3.6.1.4.1.2011.2.6.7.1.1.2.1.6",
        "temperature": "1.3.6.1.4.1.2011.2.6.7.1.1.2.1.10",
    },
    "zte": {
        "cpu": "1.3.6.1.4.1.3902.1082.500.1.2.1.1.7",
        "memory": "1.3.6.1.4.1.3902.1082.500.1.2.1.1.8",
        "temperature": "1.3.6.1.4.1.3902.1082.500.1.2.1.1.9",
    },
}


@dataclass
class HealthMetrics:
    """Métricas de salud de una OLT."""

    cpu_percent: float | None
    memory_percent: float | None
    temperature_celsius: float | None
    timestamp: str
    errors: dict[str, str] = field(default_factory=dict)


def classify_threshold(value: float) -> str:
    """Clasifica un valor porcentual en umbral de color.

    Returns:
        "green" si 0 <= valor <= 60,
        "yellow" si 61 <= valor <= 80,
        "red" si 81 <= valor <= 100.
    """
    if value <= 60:
        return "green"
    if value <= 80:
        return "yellow"
    return "red"


class HealthMonitorService:
    """Consulta métricas de salud de una OLT vía SNMP."""

    def __init__(self, snmp_client: SNMPClient, olt_model: str) -> None:
        self._snmp_client = snmp_client
        self._olt_model = olt_model.lower()

    def get_health(self) -> HealthMetrics:
        """Consulta CPU, memoria y temperatura de la OLT.

        Si una métrica individual falla, se registra como None con el
        error correspondiente en el diccionario ``errors``.
        """
        oids = HEALTH_OIDS.get(self._olt_model, {})
        timestamp = datetime.datetime.now(datetime.timezone.utc).strftime(
            "%Y-%m-%dT%H:%M:%S.%f"
        )[:-3] + "Z"

        cpu: float | None = None
        memory: float | None = None
        temperature: float | None = None
        errors: dict[str, str] = {}

        # CPU
        cpu_oid = oids.get("cpu")
        if cpu_oid:
            cpu = self._query_metric("cpu", cpu_oid, errors)

        # Memoria
        mem_oid = oids.get("memory")
        if mem_oid:
            memory = self._query_metric("memory", mem_oid, errors)

        # Temperatura
        temp_oid = oids.get("temperature")
        if temp_oid:
            temperature = self._query_metric("temperature", temp_oid, errors)

        return HealthMetrics(
            cpu_percent=cpu,
            memory_percent=memory,
            temperature_celsius=temperature,
            timestamp=timestamp,
            errors=errors,
        )

    def _query_metric(
        self, name: str, oid: str, errors: dict[str, str]
    ) -> float | None:
        """Consulta una métrica individual vía SNMP GETNEXT.

        Usa GETNEXT para obtener la primera instancia bajo el OID de tabla,
        ya que los OIDs de health son de tabla y requieren un índice de
        entidad que varía por equipo.

        Retorna el valor como float o None si falla, registrando el
        error en el diccionario proporcionado.
        """
        try:
            response = self._snmp_client.get_next([oid])
            if response.success and response.var_binds:
                resp_oid, raw_value = response.var_binds[0]
                # Verificar que el OID retornado está bajo el OID base solicitado
                if not str(resp_oid).startswith(oid):
                    errors[name] = f"OID fuera de rango: {resp_oid}"
                    logger.warning("Health metric '%s': OID fuera de rango %s", name, resp_oid)
                    return None
                str_value = str(raw_value).strip()
                if not str_value or str_value in ("", "noSuchObject", "noSuchInstance", "endOfMibView"):
                    errors[name] = f"Sin datos para OID {oid}"
                    return None
                return float(str_value)
            msg = response.error_message or "Unknown SNMP error"
            errors[name] = msg
            logger.warning("Health metric '%s' failed: %s", name, msg)
            return None
        except Exception as exc:
            errors[name] = str(exc)
            logger.warning("Health metric '%s' exception: %s", name, exc)
            return None
