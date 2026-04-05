"""Engines subpackage – motores de aprovisionamiento SNMP por fabricante."""

from olt_perf_tester.engines.base import ProvisioningEngine
from olt_perf_tester.engines.huawei import HuaweiEngine
from olt_perf_tester.engines.snmp_client import SNMPClient
from olt_perf_tester.engines.zte import ZteEngine

__all__ = [
    "HuaweiEngine",
    "ProvisioningEngine",
    "SNMPClient",
    "ZteEngine",
    "create_engine",
]


def create_engine(olt_model: str, snmp_client: SNMPClient) -> ProvisioningEngine:
    """Factory function para seleccionar engine según modelo OLT.

    Args:
        olt_model: "huawei" o "zte".
        snmp_client: Cliente SNMP configurado.

    Returns:
        Instancia de HuaweiEngine o ZteEngine.

    Raises:
        ValueError: Si el modelo no es soportado.
    """
    if olt_model == "huawei":
        return HuaweiEngine(snmp_client)
    if olt_model == "zte":
        return ZteEngine(snmp_client)
    raise ValueError(
        f"Modelo de OLT no soportado: '{olt_model}'. Modelos válidos: huawei, zte"
    )
