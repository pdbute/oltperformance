"""Modelos de datos para OLT Provision Performance Tester."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class OntParams:
    """Parámetros para aprovisionar una ONT individual."""

    pon_port: int
    ont_id: int
    serial_number: str  # 12-char ASCII
    serial_hex: bytes  # 16-char hex para SNMP
    shelf: int
    slot: int
    line_profile: str
    service_profile: str
    description: str
    mgmt_vlan: int
    mgmt_user_vlan: int
    hsi_vlan: int
    hsi_user_vlan: int
    traffic_profile_index: int
    iptv_us_traffic_index: int
    iptv_ds_traffic_index: int
    trace_id: str = ""


@dataclass
class OperationResult:
    """Resultado de una operación SNMP individual."""

    operation: str  # "ont_creation", "management", "hsi_bundle", "hsi_port1", etc.
    success: bool
    start_time: float  # timestamp
    end_time: float  # timestamp
    duration_ms: float  # milisegundos
    error_message: str | None = None
    error_code: str | None = None
    oid_affected: str | None = None


@dataclass
class ProvisionResult:
    """Resultado completo del aprovisionamiento de una ONT."""

    pon_port: int
    ont_id: int
    serial_number: str
    trace_id: str  # UUID de traza para correlación de logs
    operations: list[OperationResult] = field(default_factory=list)
    total_duration_ms: float = 0.0
    success: bool = False  # True solo si todas las operaciones fueron exitosas


@dataclass
class PortSummary:
    """Resumen de aprovisionamiento por puerto PON."""

    port_id: int
    total_onts: int
    successful_onts: int
    failed_onts: int
    total_duration_ms: float


@dataclass
class CpuSample:
    """Muestra de CPU de la OLT."""

    timestamp: float
    cpu_usage_percent: float


@dataclass
class TestReport:
    """Reporte final de la prueba completa."""

    config: Any  # Any to avoid circular import with TestConfig
    start_time: float
    end_time: float
    total_duration_s: float
    wall_clock_time_s: float  # Tiempo real transcurrido (relevante con concurrencia)
    concurrency_level: int  # Nivel de concurrencia utilizado
    results: list[ProvisionResult] = field(default_factory=list)
    port_summaries: dict[int, PortSummary] = field(default_factory=dict)
    cpu_samples: list[CpuSample] = field(default_factory=list)

    @property
    def avg_ont_time_ms(self) -> float:
        """Tiempo promedio de aprovisionamiento por ONT en milisegundos."""
        if not self.results:
            return 0.0
        return sum(r.total_duration_ms for r in self.results) / len(self.results)

    @property
    def min_ont_time_ms(self) -> float:
        """Tiempo mínimo de aprovisionamiento por ONT en milisegundos."""
        if not self.results:
            return 0.0
        return min(r.total_duration_ms for r in self.results)

    @property
    def max_ont_time_ms(self) -> float:
        """Tiempo máximo de aprovisionamiento por ONT en milisegundos."""
        if not self.results:
            return 0.0
        return max(r.total_duration_ms for r in self.results)

    @property
    def success_count(self) -> int:
        """Número de ONTs aprovisionadas exitosamente."""
        return sum(1 for r in self.results if r.success)

    @property
    def error_count(self) -> int:
        """Número de ONTs con error de aprovisionamiento."""
        return sum(1 for r in self.results if not r.success)


@dataclass
class ProgressInfo:
    """Estado de progreso de la prueba."""

    current_port: int
    current_ont: int
    total_ports: int
    total_onts: int
    completed_onts: int
    percent_complete: float
    current_operation: str  # "ont_creation", "management", "hsi"


@dataclass
class ProgressEvent:
    """Evento emitido durante la ejecución."""

    event_type: str  # "ont_start", "ont_complete", "port_start", etc.
    timestamp: float
    data: dict = field(default_factory=dict)


@dataclass
class DeprovisionResult:
    """Resultado completo del desaprovisionamiento de una ONT."""

    pon_port: int
    ont_id: int
    serial_number: str
    trace_id: str
    operations: list[OperationResult] = field(default_factory=list)
    total_duration_ms: float = 0.0
    success: bool = False  # True solo si todas las operaciones de delete fueron exitosas


@dataclass
class MigrationPhaseResult:
    """Resultado de una fase individual del flujo de migración."""

    phase: str  # "provision", "deprovision", "reprovision"
    phase_number: int  # 1, 2, 3
    start_time: float
    end_time: float
    wall_clock_time_s: float
    total_duration_s: float  # Suma de tiempos individuales
    results: list  # list[ProvisionResult | DeprovisionResult]
    success_count: int
    error_count: int

    @property
    def avg_ont_time_ms(self) -> float:
        """Tiempo promedio por ONT en milisegundos."""
        if not self.results:
            return 0.0
        return sum(r.total_duration_ms for r in self.results) / len(self.results)

    @property
    def min_ont_time_ms(self) -> float:
        """Tiempo mínimo por ONT en milisegundos."""
        if not self.results:
            return 0.0
        return min(r.total_duration_ms for r in self.results)

    @property
    def max_ont_time_ms(self) -> float:
        """Tiempo máximo por ONT en milisegundos."""
        if not self.results:
            return 0.0
        return max(r.total_duration_ms for r in self.results)


@dataclass
class MigrationReport:
    """Reporte completo del flujo de migración (3 fases)."""

    config: Any  # TestConfig (Any to avoid circular import)
    phase1_provision: MigrationPhaseResult
    phase2_deprovision: MigrationPhaseResult
    phase3_reprovision: MigrationPhaseResult
    migration_window_time_s: float  # phase2.wall_clock_time_s + phase3.wall_clock_time_s
    total_time_s: float  # Tiempo total de las 3 fases
    concurrency_level: int

    @property
    def total_onts(self) -> int:
        """Número total de ONTs en la prueba."""
        return len(self.phase1_provision.results)


@dataclass
class HuaweiProvisionIndices:
    """Índices asignados durante el aprovisionamiento Huawei."""

    mgmt_srv_flow_index: int
    hsi_bundle_index: int
    hsi_sp1_index: int
    hsi_sp2_index: int


@dataclass
class ZteProvisionIndices:
    """Índices asignados durante el aprovisionamiento ZTE."""

    mgmt_srv_port_index: int  # zte_srv_port_index(ont_id, 2)
    hsi_srv_port_index: int  # zte_srv_port_index(ont_id, 1)
