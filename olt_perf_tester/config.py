"""Configuración para OLT Provision Performance Tester."""

from __future__ import annotations

import ipaddress
from dataclasses import dataclass, field


@dataclass
class LoggingConfig:
    """Configuración del sistema de logging."""

    log_level: str = "INFO"
    log_file_path: str = "olt_perf_tester.log"
    max_bytes: int = 10 * 1024 * 1024
    backup_count: int = 5


@dataclass
class TestConfig:
    """Configuración completa de la prueba. Independiente de CLI."""

    # Obligatorios
    olt_model: str
    olt_host: str
    snmp_community: str

    # Opcionales con defaults
    snmp_port: int = 161
    shelf: int = 0
    slot: int = 0
    pon_ports: list[int] = field(default_factory=lambda: [0])
    onts_per_port: int = 64
    serial_prefix: str = "TEST"

    # Perfiles
    line_profile: str = "DEFAULT-LINE"
    service_profile: str = "DEFAULT-SRV"

    # VLANs
    mgmt_vlan: int = 100
    mgmt_user_vlan: int = 101
    hsi_vlan: int = 200
    hsi_user_vlan: int = 201

    # Traffic profiles (Huawei)
    traffic_profile_index: int = 1
    iptv_us_traffic_index: int = 2
    iptv_ds_traffic_index: int = 3

    # SNMP
    snmp_timeout: float = 15.0
    snmp_retries: int = 0
    snmp_retry_interval: float = 1.0

    # Concurrencia
    concurrency_level: int = 1

    # Logging
    logging: LoggingConfig = field(default_factory=LoggingConfig)

    # CPU Monitor
    cpu_monitor_enabled: bool = False
    cpu_sample_interval: float = 5.0

    # Modo de ejecución
    mode: str = "provision"

    # Reporte
    csv_output_path: str = "provision_report.csv"

    def validate(self) -> None:
        """Valida la configuración. Lanza ValueError si es inválida."""
        if self.olt_model not in ("huawei", "zte"):
            raise ValueError(
                f"Modelo de OLT no soportado: '{self.olt_model}'. "
                f"Modelos válidos: huawei, zte"
            )

        try:
            ipaddress.IPv4Address(self.olt_host)
        except (ipaddress.AddressValueError, ValueError):
            # Also accept valid hostnames (e.g. Docker service names)
            # Must start with a letter, be at least 2 chars, and contain
            # only alphanumeric chars and hyphens.
            import re
            hostname_re = re.compile(
                r'^[a-zA-Z][a-zA-Z0-9\-]+(\.[a-zA-Z0-9][a-zA-Z0-9\-]*)*$'
            )
            if not hostname_re.match(self.olt_host):
                raise ValueError(
                    f"Dirección inválida: '{self.olt_host}'. "
                    f"Se requiere una dirección IPv4 válida o un hostname"
                )

        if self.concurrency_level < 1:
            raise ValueError(
                f"Nivel de concurrencia inválido: {self.concurrency_level}. "
                f"El valor mínimo es 1"
            )

        if self.mode not in ("provision", "migration", "migration_step1"):
            raise ValueError(
                f"mode must be 'provision', 'migration' or 'migration_step1', got: '{self.mode}'"
            )


@dataclass
class SimulatorConfig:
    """Configuración del simulador OLT."""

    host: str = "127.0.0.1"
    port: int = 161
    community: str = "public"
    olt_model: str = "huawei"
    scenario: str = "success"
    error_code: str = "genErr"
