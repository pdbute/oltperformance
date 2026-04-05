# Documento de Diseño: OLT Provision Performance Tester

## Visión General

Esta aplicación Python mide el rendimiento de aprovisionamiento SNMP sobre OLTs Huawei MA5800 y ZTE C600. La arquitectura sigue un patrón de capa de servicio (Service Layer) donde toda la lógica de negocio es independiente de la interfaz de usuario, permitiendo que la CLI actual sea reemplazada por una GUI web o de escritorio sin modificar el núcleo.

El flujo principal es: generar seriales ficticios → aprovisionar ONTs por puerto PON (ONT + Management + HSI) con concurrencia configurable → recolectar métricas de tiempo → generar reporte CSV y por consola. Cuando el nivel de concurrencia es 1 (por defecto), la ejecución es secuencial; cuando es mayor que 1, se aprovisionan hasta N ONTs simultáneamente.

La aplicación utiliza `pysnmp` para las operaciones SNMP SET/GET y soporta un simulador local que emula las respuestas de ambos fabricantes para desarrollo sin equipos reales. Un sistema de logging exhaustivo registra todas las operaciones a consola y archivo simultáneamente, con formato estructurado, niveles configurables, rotación automática e identificadores de traza únicos por ONT.

## Arquitectura

### Diagrama de Arquitectura General

```mermaid
graph TB
    subgraph "Capa de Presentación"
        CLI["CLI (argparse)"]
        FutureGUI["Futura GUI / API Web"]
    end

    subgraph "Capa de Servicio"
        SVC["ProvisioningService"]
        CFG["TestConfig"]
        EVT["EventEmitter"]
        RPT["ReportGenerator"]
        SNG["SerialNumberGenerator"]
        CCE["ConcurrencyExecutor"]
    end

    subgraph "Capa de Logging"
        LOG["LoggingSetup"]
        LCF["LoggingConfig"]
    end

    subgraph "Capa de Motor SNMP"
        ENG["ProvisioningEngine (ABC)"]
        HW["HuaweiEngine"]
        ZTE["ZteEngine"]
        SNMP["SNMPClient (pysnmp)"]
    end

    subgraph "Simulador"
        SIM["OLTSimulator"]
        HWSIM["HuaweiOIDHandler"]
        ZTESIM["ZteOIDHandler"]
    end

    subgraph "Monitoreo (Opcional)"
        CPU["CpuMonitor"]
    end

    CLI --> SVC
    FutureGUI -.-> SVC
    SVC --> CFG
    SVC --> EVT
    SVC --> RPT
    SVC --> SNG
    SVC --> ENG
    SVC --> CCE
    SVC --> LOG
    CCE --> ENG
    ENG --> HW
    ENG --> ZTE
    HW --> SNMP
    ZTE --> SNMP
    CPU --> SNMP
    SVC --> CPU
    SNMP --> SIM
    LOG --> LCF
```

### Diagrama de Secuencia de Aprovisionamiento (Secuencial, concurrency=1)

```mermaid
sequenceDiagram
    participant CLI
    participant SVC as ProvisioningService
    participant LOG as Logger
    participant ENG as Engine (Huawei/ZTE)
    participant SNMP as SNMPClient
    participant OLT as OLT/Simulador

    CLI->>SVC: run_test(config)
    SVC->>LOG: setup_logging(config.logging)
    SVC->>SVC: generate_serial_numbers()
    
    loop Para cada Puerto PON
        loop Para cada ONT (0..N-1)
            SVC->>LOG: INFO: ONT start (trace_id, port, serial)
            SVC->>ENG: provision_ont(ont_params)
            ENG->>LOG: DEBUG: SNMP SET request (OIDs, values, IP)
            ENG->>SNMP: snmp_set(ont_creation_oids)
            SNMP->>OLT: SNMP SET
            OLT-->>SNMP: Response
            SNMP-->>ENG: Result
            ENG->>LOG: DEBUG: SNMP response (OIDs, values, time_ms)
            
            ENG->>SNMP: snmp_set(management_oids)
            SNMP->>OLT: SNMP SET
            OLT-->>SNMP: Response
            
            ENG->>SNMP: snmp_set(hsi_oids)
            SNMP->>OLT: SNMP SET
            OLT-->>SNMP: Response
            
            ENG-->>SVC: ProvisionResult
            SVC->>LOG: INFO: ONT complete (result, time_ms)
            SVC->>SVC: emit(progress_event)
        end
    end
    
    SVC-->>CLI: TestReport
```

### Diagrama de Secuencia de Aprovisionamiento Concurrente (concurrency>1)

```mermaid
sequenceDiagram
    participant CLI
    participant SVC as ProvisioningService
    participant CCE as ConcurrencyExecutor
    participant LOG as Logger
    participant ENG as Engine (Huawei/ZTE)
    participant OLT as OLT/Simulador

    CLI->>SVC: run_test(config)
    SVC->>LOG: setup_logging(config.logging)
    SVC->>SVC: generate_serial_numbers()
    SVC->>CCE: execute(ont_params_list, max_workers=N)
    
    par ONT 1 (trace_id=aaa)
        CCE->>LOG: INFO: ONT start (trace_id=aaa)
        CCE->>ENG: provision_ont(ont_params_1)
        ENG->>OLT: SNMP SETs
        OLT-->>ENG: Responses
        ENG-->>CCE: ProvisionResult
        CCE->>LOG: INFO: ONT complete (trace_id=aaa)
    and ONT 2 (trace_id=bbb)
        CCE->>LOG: INFO: ONT start (trace_id=bbb)
        CCE->>ENG: provision_ont(ont_params_2)
        ENG->>OLT: SNMP SETs
        OLT-->>ENG: Responses
        ENG-->>CCE: ProvisionResult
        CCE->>LOG: INFO: ONT complete (trace_id=bbb)
    and ONT N (trace_id=nnn)
        CCE->>LOG: INFO: ONT start (trace_id=nnn)
        CCE->>ENG: provision_ont(ont_params_N)
        ENG->>OLT: SNMP SETs
        OLT-->>ENG: Responses
        ENG-->>CCE: ProvisionResult
        CCE->>LOG: INFO: ONT complete (trace_id=nnn)
    end
    
    CCE-->>SVC: list[ProvisionResult] (thread-safe)
    SVC-->>CLI: TestReport (incluye concurrency_level, wall_clock_time)
```

## Componentes e Interfaces

### Estructura de Paquetes

```
olt_perf_tester/
├── __init__.py
├── __main__.py              # Entry point: python -m olt_perf_tester
├── cli.py                   # CLI con argparse, consumidor de la capa de servicio
├── config.py                # TestConfig dataclass
├── service.py               # ProvisioningService - orquestador principal
├── events.py                # EventEmitter y tipos de eventos
├── serial_generator.py      # Generación de números de serie ficticios
├── report.py                # ReportGenerator: consola + CSV
├── models.py                # Modelos de datos (ProvisionResult, OntParams, etc.)
├── logging_setup.py         # Configuración de logging: dual output, rotación, formato
├── concurrency.py           # ConcurrencyExecutor: ThreadPoolExecutor + recolección thread-safe
├── engines/
│   ├── __init__.py
│   ├── base.py              # ProvisioningEngine ABC
│   ├── huawei.py            # HuaweiEngine
│   ├── zte.py               # ZteEngine
│   └── snmp_client.py       # Wrapper pysnmp para SET/GET
├── index_calc.py            # Cálculo de ifIndex, srvPortIndex por vendor
├── simulator/
│   ├── __init__.py
│   ├── server.py            # OLTSimulator - agente SNMP
│   ├── huawei_handler.py    # Handler OIDs Huawei
│   └── zte_handler.py       # Handler OIDs ZTE
└── cpu_monitor.py           # Monitoreo CPU opcional (hilo separado)
```

### Interfaces Principales

#### ProvisioningEngine (ABC)

```python
from abc import ABC, abstractmethod

class ProvisioningEngine(ABC):
    """Motor de aprovisionamiento específico por fabricante."""

    @abstractmethod
    def provision_ont(self, ont_params: OntParams) -> ProvisionResult:
        """Ejecuta el flujo completo: ONT + Management + HSI."""
        ...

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
```

#### ProvisioningService

```python
class ProvisioningService:
    """Orquestador principal. Independiente de CLI."""

    def __init__(self, config: TestConfig, event_emitter: EventEmitter):
        ...

    def run_test(self) -> TestReport:
        """Ejecuta la prueba completa de rendimiento.
        Si config.concurrency_level == 1, ejecuta secuencialmente.
        Si config.concurrency_level > 1, usa ConcurrencyExecutor."""
        ...

    def get_progress(self) -> ProgressInfo:
        """Retorna el estado actual de la prueba."""
        ...
```

#### EventEmitter

```python
class EventEmitter:
    """Sistema de eventos para progreso y notificaciones."""

    def on(self, event_type: str, callback: Callable) -> None: ...
    def emit(self, event_type: str, data: Any) -> None: ...
```

Tipos de eventos:
- `ont_start`: Inicio de aprovisionamiento de una ONT
- `ont_complete`: Fin de aprovisionamiento (con resultado)
- `port_start`: Inicio de un puerto PON
- `port_complete`: Fin de un puerto PON
- `test_progress`: Progreso general (porcentaje)
- `error`: Error SNMP

#### SerialNumberGenerator

```python
class SerialNumberGenerator:
    """Genera números de serie ficticios únicos."""

    def __init__(self, prefix: str = "TEST"):
        ...

    def generate(self, count: int) -> list[str]:
        """Genera `count` seriales ASCII de 12 caracteres, únicos."""
        ...

    @staticmethod
    def to_snmp_hex(serial_ascii: str) -> bytes:
        """Convierte serial ASCII 12-char a formato hex 16-char para SNMP."""
        ...
```

#### SNMPClient

```python
class SNMPClient:
    """Wrapper sobre pysnmp para operaciones SET/GET."""

    def __init__(self, host: str, port: int, community: str,
                 timeout: float, retries: int, retry_interval: float):
        ...

    def set(self, oid_values: list[tuple[str, Any, str]]) -> SNMPResponse:
        """Ejecuta SNMP SET atómico con múltiples OID-valor."""
        ...

    def get(self, oids: list[str]) -> SNMPResponse:
        """Ejecuta SNMP GET (usado para CPU monitor)."""
        ...
```

#### LoggingSetup

```python
import logging
from logging.handlers import RotatingFileHandler

def setup_logging(config: 'LoggingConfig') -> logging.Logger:
    """Configura logging dual (consola + archivo) con rotación.
    
    - Crea un StreamHandler para consola y un RotatingFileHandler para archivo.
    - Aplica el formato estructurado: ISO 8601 timestamp | módulo | nivel | mensaje.
    - Configura rotación automática según max_bytes y backup_count.
    - Retorna el logger raíz configurado.
    """
    ...

def get_trace_logger(trace_id: str, base_logger: logging.Logger) -> logging.LoggerAdapter:
    """Retorna un LoggerAdapter que incluye el trace_id en cada mensaje."""
    ...
```

#### ConcurrencyExecutor

```python
from concurrent.futures import ThreadPoolExecutor
import threading

class ConcurrencyExecutor:
    """Ejecutor de aprovisionamiento concurrente con recolección thread-safe."""

    def __init__(self, engine: ProvisioningEngine, max_workers: int,
                 event_emitter: EventEmitter):
        self._engine = engine
        self._max_workers = max_workers
        self._event_emitter = event_emitter
        self._results_lock = threading.Lock()
        ...

    def execute(self, ont_params_list: list[OntParams]) -> list[ProvisionResult]:
        """Ejecuta el aprovisionamiento de múltiples ONTs con concurrencia limitada.
        
        Usa ThreadPoolExecutor con max_workers para limitar la concurrencia.
        Recolecta resultados de forma thread-safe usando un lock.
        Cada ONT recibe un trace_id único para logging.
        """
        ...

    def _provision_single(self, ont_params: OntParams) -> ProvisionResult:
        """Aprovisiona una ONT individual. Ejecutado en un thread del pool."""
        ...
```


### Motor SNMP por Fabricante

#### HuaweiEngine

Flujo de aprovisionamiento para Huawei MA5800:

1. **Creación ONT** (1 SNMP SET atómico, 8 OIDs):
   - Tabla: `hwGponDeviceOntConfigInfoTable` (1.3.6.1.4.1.2011.6.128.1.1.2.43)
   - Parámetros: authMethod=sn(1), sn (hex), mgntMode=omci(1), lineProfile, serviceProfile, descripción, nniType=auto(4), rowStatus=createAndGo(4)
   - Timeout: 15 segundos

2. **Service Port Management** (1 SNMP SET, 13 OIDs):
   - Tabla: `hwExtSrvFlowTable` (1.3.6.1.4.1.2011.5.14.5.2.1)
   - Parámetros: shelf, slot, port, ontId, gemPort=2, paraType=gpon(4), vlanId, trafficProfiles, multiServiceType=byUserVlan(1), userVlan, tagTransform=translate(2), rowStatus=createAndGo(6)

3. **Service Ports HSI** (3 SNMP SETs):
   - SET 1: Crear bundle en `hwExtSrvFlowBundleTable` (1.3.6.1.4.1.2011.5.14.5.6.1), rowStatus=createAndGo(6)
   - SET 2: Service port 1 (GEM port 1, cos=0) - 15 OIDs incluyendo bundleIndex
   - SET 3: Service port 2 (GEM port 4, cos=2) - 15 OIDs incluyendo bundleIndex

**Total por ONT Huawei: 4 operaciones SNMP SET**

#### ZteEngine

Flujo de aprovisionamiento para ZTE C600:

1. **Creación ONT** (3 SNMP SETs):
   - SET 1: `ZxAnGponSrvOnuMgmtTable` (1.3.6.1.4.1.3902.1082.500.10.2.3.3) - 5 OIDs: typeName, regMode=regModeSn(1), sn (hex), desc, rowStatus=createAndGo(6)
   - SET 2: Line profile en `ZxAnPonSrvOnuSepPrfConfTable` (1.3.6.1.4.1.3902.1082.500.2.2.1.5.1) - prfType=1
   - SET 3: Service profile - prfType=2
   - Timeout: 5 segundos

2. **Service Port Management** (2 SNMP SETs):
   - SET 1: `ZxAnSrvPortConfTable` (1.3.6.1.4.1.3902.1082.110.5.2.2.1) - 7 OIDs: desc="Gestion", adminStatus=up(1), serviceMode=tag(4), brgIfId, userVid, cVid, rowStatus=createAndGo(6)
   - SET 2: Habilitar estadísticas en `ZxAnSrvPortCurrStatsTable` - rowStatus=createAndGo(6)

3. **Service Ports HSI** (2 SNMP SETs):
   - SET 1: Service port datos - 7 OIDs: desc="Datos", adminStatus=up(1), serviceMode=tag(4), brgIfId=1, userVid, cVid, rowStatus=createAndGo(6)
   - SET 2: Habilitar estadísticas de rendimiento

**Total por ONT ZTE: 7 operaciones SNMP SET**

### Cálculo de Índices

#### ifIndex

| Vendor | Fórmula | Mínimos |
|--------|---------|---------|
| Huawei | Estándar shelf/slot/port (permite 0) | shelf=0, slot=0, port=0 |
| ZTE | `0x11` + `hex(shelf).zfill(2)` + `hex(slot).zfill(2)` + `hex(port).zfill(2)` | shelf=1, slot=1, port=1 |

#### srvPortIndex (solo ZTE)

Fórmula: `0x18` + `hex(onuId).zfill(2)` + `hex(srvPortId).zfill(2)` + `00`

#### Conversión Serial Number a Hex SNMP

Entrada: 12 caracteres ASCII (ej: `TEST00000001`)
Proceso: primeros 4 chars → hex ASCII, últimos 8 chars se mantienen
Salida: 16 caracteres hex (ej: `5445535430303030` → `54455354` = "TEST" en hex + `30303030` = "0000" + `30303031` = "0001")

### Simulador OLT

```mermaid
graph LR
    APP["Aplicación"] -->|SNMP SET/GET| SIM["OLTSimulator<br/>(pysnmp agent)"]
    SIM --> HH["HuaweiOIDHandler"]
    SIM --> ZH["ZteOIDHandler"]
    SIM --> SC["ScenarioConfig"]
    SC -->|success| OK["ACK con valores"]
    SC -->|timeout| TO["No responder"]
    SC -->|error| ERR["Error SNMP configurable"]
```

El simulador implementa un agente SNMP usando `pysnmp` que:
- Escucha en IP:puerto configurables (default 127.0.0.1:161)
- Reconoce los OID trees de Huawei y ZTE
- Valida que los SETs contengan `rowStatus=createAndGo`
- Responde según el escenario configurado (éxito, timeout, error)
- Soporta selección de modelo (Huawei/ZTE) por parámetro

## Modelos de Datos

### TestConfig

```python
@dataclass
class TestConfig:
    """Configuración completa de la prueba. Independiente de CLI."""
    # Obligatorios
    olt_model: str              # "huawei" | "zte"
    olt_host: str               # IP de la OLT
    snmp_community: str         # Comunidad SNMPv2c

    # Opcionales con defaults
    snmp_port: int = 161
    shelf: int = 0              # 0 para Huawei, 1 para ZTE (validado)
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
    snmp_timeout: float = 15.0  # Huawei default; ZTE usa 5.0
    snmp_retries: int = 0
    snmp_retry_interval: float = 1.0

    # Concurrencia (Req 13)
    concurrency_level: int = 1  # 1 = secuencial, >1 = paralelo (mínimo válido: 1)

    # Logging (Req 12)
    logging: 'LoggingConfig' = field(default_factory=lambda: LoggingConfig())

    # CPU Monitor
    cpu_monitor_enabled: bool = False
    cpu_sample_interval: float = 5.0

    # Reporte
    csv_output_path: str = "provision_report.csv"
```

### OntParams

```python
@dataclass
class OntParams:
    """Parámetros para aprovisionar una ONT individual."""
    pon_port: int
    ont_id: int
    serial_number: str          # 12-char ASCII
    serial_hex: bytes           # 16-char hex para SNMP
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
    trace_id: str = ""          # UUID único asignado al inicio del aprovisionamiento (Req 12.11)
```

### OperationResult

```python
@dataclass
class OperationResult:
    """Resultado de una operación SNMP individual."""
    operation: str              # "ont_creation", "management", "hsi_bundle", "hsi_port1", etc.
    success: bool
    start_time: float           # timestamp
    end_time: float             # timestamp
    duration_ms: float          # milisegundos
    error_message: str | None = None
    error_code: str | None = None
    oid_affected: str | None = None
```

### ProvisionResult

```python
@dataclass
class ProvisionResult:
    """Resultado completo del aprovisionamiento de una ONT."""
    pon_port: int
    ont_id: int
    serial_number: str
    trace_id: str               # UUID de traza para correlación de logs (Req 12.11)
    operations: list[OperationResult]
    total_duration_ms: float
    success: bool               # True solo si todas las operaciones fueron exitosas
```

### TestReport

```python
@dataclass
class TestReport:
    """Reporte final de la prueba completa."""
    config: TestConfig
    start_time: float
    end_time: float
    total_duration_s: float
    wall_clock_time_s: float    # Tiempo real transcurrido (relevante con concurrencia) (Req 13.7)
    concurrency_level: int      # Nivel de concurrencia utilizado (Req 13.7)
    results: list[ProvisionResult]
    port_summaries: dict[int, PortSummary]
    cpu_samples: list[CpuSample]  # vacío si CPU monitor deshabilitado

    @property
    def avg_ont_time_ms(self) -> float: ...

    @property
    def min_ont_time_ms(self) -> float: ...

    @property
    def max_ont_time_ms(self) -> float: ...

    @property
    def success_count(self) -> int: ...

    @property
    def error_count(self) -> int: ...
```

### PortSummary

```python
@dataclass
class PortSummary:
    """Resumen de aprovisionamiento por puerto PON."""
    port_id: int
    total_onts: int
    successful_onts: int
    failed_onts: int
    total_duration_ms: float
```

### CpuSample

```python
@dataclass
class CpuSample:
    """Muestra de CPU de la OLT."""
    timestamp: float
    cpu_usage_percent: float
```

### ProgressInfo

```python
@dataclass
class ProgressInfo:
    """Estado de progreso de la prueba."""
    current_port: int
    current_ont: int
    total_ports: int
    total_onts: int
    completed_onts: int
    percent_complete: float
    current_operation: str      # "ont_creation", "management", "hsi"
```

### Eventos de Progreso

```python
@dataclass
class ProgressEvent:
    """Evento emitido durante la ejecución."""
    event_type: str             # "ont_start", "ont_complete", "port_start", etc.
    timestamp: float
    data: dict                  # Contenido variable según tipo
```

### SimulatorConfig

```python
@dataclass
class SimulatorConfig:
    """Configuración del simulador OLT."""
    host: str = "127.0.0.1"
    port: int = 161
    community: str = "public"
    olt_model: str = "huawei"   # "huawei" | "zte"
    scenario: str = "success"   # "success" | "timeout" | "error"
    error_code: str = "genErr"  # Código de error SNMP si scenario="error"
```

### LoggingConfig

```python
@dataclass
class LoggingConfig:
    """Configuración del sistema de logging (Req 12)."""
    log_level: str = "INFO"             # "DEBUG" | "INFO" | "WARNING" | "ERROR"
    log_file_path: str = "olt_perf_tester.log"  # Ruta del archivo de log
    max_bytes: int = 10 * 1024 * 1024   # Tamaño máximo antes de rotación (10 MB)
    backup_count: int = 5               # Número de archivos históricos a conservar
```

### Formato de Mensajes de Log

Cada mensaje de log sigue la estructura:

```
{ISO_8601_timestamp} | {module_name} | {log_level} | [trace_id={trace_id}] {message}
```

Ejemplo:
```
2024-01-15T10:30:45.123Z | engines.huawei | DEBUG | [trace_id=a1b2c3d4] SNMP SET request: OIDs=[1.3.6.1.4.1.2011...], IP=192.168.1.100
2024-01-15T10:30:45.250Z | engines.huawei | DEBUG | [trace_id=a1b2c3d4] SNMP response: time=127ms, OIDs=[...]
2024-01-15T10:30:45.251Z | service        | INFO  | [trace_id=a1b2c3d4] ONT provisioning complete: port=0, ont_id=1, result=success, time=1250ms
```


## Propiedades de Correctitud

*Una propiedad es una característica o comportamiento que debe mantenerse verdadero en todas las ejecuciones válidas de un sistema — esencialmente, una declaración formal sobre lo que el sistema debe hacer. Las propiedades sirven como puente entre especificaciones legibles por humanos y garantías de correctitud verificables por máquina.*

### Propiedad 1: Construcción válida de configuración

*Para cualquier* combinación de parámetros obligatorios válidos (modelo ∈ {"huawei", "zte"}, IP válida, comunidad no vacía) y cualquier subconjunto de parámetros opcionales (incluyendo concurrency_level ≥ 1 y LoggingConfig con nivel válido), la construcción de `TestConfig` debe producir un objeto con los valores proporcionados para los parámetros explícitos y los valores por defecto correctos para los omitidos (concurrency_level=1, log_level="INFO", log_file_path="olt_perf_tester.log", max_bytes=10MB, backup_count=5).

**Valida: Requerimientos 1.1, 1.2, 12.3, 12.4, 13.1**

### Propiedad 2: Rechazo de entradas inválidas

*Para cualquier* cadena que no sea "huawei" ni "zte" como modelo de OLT, o cualquier cadena que no sea una dirección IPv4 válida, o cualquier entero menor que 1 como concurrency_level, la validación de configuración debe rechazar la entrada con un mensaje de error descriptivo.

**Valida: Requerimientos 1.4, 1.5, 13.8**

### Propiedad 3: Unicidad y formato de seriales generados

*Para cualquier* prefijo de 4 caracteres ASCII y cualquier cantidad N ≥ 1, la generación de N números de serie debe producir exactamente N cadenas únicas de 12 caracteres, donde cada una comienza con el prefijo seguido de 8 dígitos numéricos secuenciales.

**Valida: Requerimientos 2.1, 2.3, 2.4**

### Propiedad 4: Conversión de serial a formato hex SNMP (round-trip parcial)

*Para cualquier* número de serie válido de 12 caracteres ASCII, la conversión a formato hexadecimal SNMP debe producir exactamente 16 caracteres hex, donde los primeros 8 caracteres hex son la codificación hexadecimal de los primeros 4 caracteres ASCII del serial, y los últimos 8 caracteres hex corresponden a los últimos 8 caracteres del serial original.

**Valida: Requerimiento 2.2**

### Propiedad 5: Estructura de operaciones SNMP para Huawei

*Para cualquier* conjunto válido de `OntParams`, el motor Huawei debe generar exactamente 4 operaciones SNMP SET para el aprovisionamiento completo: 1 SET con 8 OIDs para creación de ONT (tabla hwGponDeviceOntConfigInfoTable), 1 SET con 13 OIDs para Management (tabla hwExtSrvFlowTable), 1 SET para bundle HSI (hwExtSrvFlowBundleTable), y 2 SETs con 15 OIDs cada uno para los service ports HSI con GEM ports 1 y 4 respectivamente.

**Valida: Requerimientos 3.1, 3.2, 3.3**

### Propiedad 6: Estructura de operaciones SNMP para ZTE

*Para cualquier* conjunto válido de `OntParams`, el motor ZTE debe generar exactamente 7 operaciones SNMP SET para el aprovisionamiento completo: 3 SETs para creación de ONT (mgmt table + line profile + service profile), 2 SETs para Management (service port + performance stats), y 2 SETs para HSI (service port + performance stats).

**Valida: Requerimientos 4.1, 4.2, 4.3**

### Propiedad 7: Cálculo de ifIndex para Huawei

*Para cualquier* combinación válida de shelf ≥ 0, slot ≥ 0 y port ≥ 0, el cálculo de ifIndex para Huawei debe producir un valor consistente con la fórmula estándar de shelf/slot/port, y el resultado debe ser un entero positivo de 32 bits.

**Valida: Requerimiento 3.4**

### Propiedad 8: Cálculo de índices para ZTE

*Para cualquier* combinación válida de shelf ≥ 1, slot ≥ 1 y port ≥ 1, el cálculo de ifIndex para ZTE debe ser igual a `int("0x11" + hex(shelf)[2:].zfill(2) + hex(slot)[2:].zfill(2) + hex(port)[2:].zfill(2), 16)`. Además, *para cualquier* onuId ≥ 1 y srvPortId ≥ 1, el srvPortIndex debe ser igual a `int("0x18" + hex(onuId)[2:].zfill(2) + hex(srvPortId)[2:].zfill(2) + "00", 16)`.

**Valida: Requerimientos 4.4, 4.5**

### Propiedad 9: Consistencia de tiempos de ejecución

*Para cualquier* `ProvisionResult`, el `total_duration_ms` debe ser mayor o igual a la suma de los `duration_ms` de todas sus `OperationResult`, y cada `OperationResult` debe tener `start_time < end_time` y `duration_ms ≈ (end_time - start_time) * 1000`. Además, *para cualquier* `PortSummary`, su `total_duration_ms` debe ser mayor o igual a la suma de los `total_duration_ms` de todas las ONTs de ese puerto.

**Valida: Requerimientos 5.3, 5.4, 5.5**

### Propiedad 10: Consistencia de estadísticas del reporte

*Para cualquier* `TestReport` con N resultados, `avg_ont_time_ms` debe ser igual a la media aritmética de los `total_duration_ms` de todos los `ProvisionResult`, `min_ont_time_ms` debe ser el mínimo, `max_ont_time_ms` debe ser el máximo, `success_count + error_count` debe ser igual a N, `concurrency_level` debe ser ≥ 1, y `wall_clock_time_s` debe ser ≤ `total_duration_s` (ya que con concurrencia el tiempo real puede ser menor que la suma de tiempos individuales).

**Valida: Requerimientos 6.1, 13.7**

### Propiedad 11: Round-trip de exportación CSV

*Para cualquier* `TestReport` con N resultados, exportar a CSV y luego parsear el CSV debe producir exactamente N filas de datos, y cada fila debe contener los campos: puerto PON, ONT ID, tiempo de creación ONT, tiempo de Management, tiempo de HSI, tiempo total y estado, con valores que coincidan con los datos originales del reporte.

**Valida: Requerimiento 6.3**

### Propiedad 12: Completitud de registros de error

*Para cualquier* `OperationResult` donde `success == False`, los campos `error_message` y `oid_affected` no deben ser None. Si el error es de tipo timeout, `error_message` debe contener referencia al timeout. Si el error es de la OLT, `error_code` tampoco debe ser None. Además, *para cualquier* `TestReport`, `error_count` debe ser igual al número de `ProvisionResult` donde `success == False`.

**Valida: Requerimientos 6.4, 7.1, 7.2**

### Propiedad 13: Mecanismo de reintentos

*Para cualquier* configuración con N reintentos y una operación SNMP que falla consistentemente, el sistema debe ejecutar exactamente N + 1 intentos (1 original + N reintentos) antes de registrar el error final.

**Valida: Requerimiento 7.4**

### Propiedad 14: Respuesta del simulador a SETs válidos

*Para cualquier* operación SNMP SET válida que contenga `rowStatus=createAndGo` y OIDs pertenecientes a las tablas reconocidas (Huawei o ZTE), cuando el escenario del simulador es "success", la respuesta debe ser un acknowledgment exitoso. Cuando el escenario es "error", la respuesta debe contener el código de error SNMP configurado.

**Valida: Requerimientos 10.2, 10.3, 10.4, 10.5, 10.6**

### Propiedad 15: Validez de muestras de CPU

*Para cualquier* `CpuSample` recolectada durante una prueba con monitoreo habilitado, `cpu_usage_percent` debe estar en el rango [0, 100] y `timestamp` debe ser un valor válido dentro del intervalo [start_time, end_time] de la prueba.

**Valida: Requerimiento 8.3**

### Propiedad 16: Orden de eventos de progreso

*Para cualquier* ejecución de prueba, los eventos emitidos deben seguir el orden: `port_start` antes de cualquier `ont_start` de ese puerto, `ont_complete` antes del siguiente `ont_start` del mismo puerto, y `port_complete` después de todos los `ont_complete` de ese puerto. El número total de eventos `ont_complete` debe ser igual al número total de ONTs aprovisionadas.

**Valida: Requerimiento 11.4**

### Propiedad 17: Formato estructurado de mensajes de log

*Para cualquier* mensaje de log generado con cualquier módulo, nivel y texto, el formato de salida debe contener exactamente cuatro componentes en orden: timestamp ISO 8601 válido, nombre del módulo, nivel de log (DEBUG|INFO|WARNING|ERROR) y mensaje descriptivo, separados por el delimitador configurado.

**Valida: Requerimiento 12.2**

### Propiedad 18: Filtrado de mensajes por nivel de log

*Para cualquier* nivel mínimo configurado L ∈ {DEBUG, INFO, WARNING, ERROR} y cualquier mensaje emitido a nivel M, el mensaje debe aparecer en la salida si y solo si la severidad de M es mayor o igual a la severidad de L (donde DEBUG < INFO < WARNING < ERROR). Esto aplica tanto a la salida de consola como al archivo de log.

**Valida: Requerimientos 12.1, 12.3**

### Propiedad 19: Completitud del logging DEBUG de operaciones SNMP

*Para cualquier* operación SNMP SET ejecutada (request + response), los mensajes de log a nivel DEBUG deben contener: en el mensaje de request, la lista completa de OIDs, los valores enviados, la dirección IP de destino y el timestamp; en el mensaje de response, los OIDs recibidos, los valores de respuesta y el tiempo de respuesta en milisegundos.

**Valida: Requerimientos 12.6, 12.7**

### Propiedad 20: Completitud del logging INFO del ciclo de vida de aprovisionamiento

*Para cualquier* ONT aprovisionada, el sistema debe emitir al menos un mensaje INFO al inicio (conteniendo ONT ID, Puerto PON, número de serie y operación) y al menos un mensaje INFO al completar (conteniendo resultado éxito/error, tiempo total en milisegundos y Puerto PON).

**Valida: Requerimientos 12.8, 12.9**

### Propiedad 21: Completitud del logging ERROR en fallos SNMP

*Para cualquier* operación SNMP SET que falle, el mensaje de log a nivel ERROR debe contener todos los campos de contexto: OID afectado, código de error SNMP, identificador de la ONT, Puerto PON, shelf, slot y mensaje descriptivo del error.

**Valida: Requerimiento 12.10**

### Propiedad 22: Unicidad y propagación del trace ID

*Para cualquier* conjunto de N ONTs aprovisionadas en una ejecución, cada ONT debe recibir un trace_id único (N trace_ids distintos). Además, *para cualquier* ONT individual, todos los mensajes de log emitidos durante su aprovisionamiento (DEBUG de SNMP, INFO de inicio/fin, ERROR si aplica) deben incluir el mismo trace_id asignado a esa ONT.

**Valida: Requerimiento 12.11**

### Propiedad 23: Límite de concurrencia

*Para cualquier* nivel de concurrencia N > 1 y cualquier conjunto de ONTs a aprovisionar (dentro de un puerto o a través de múltiples puertos), en ningún momento deben existir más de N aprovisionamientos ejecutándose simultáneamente. Formalmente: para cualquier instante t, el número de ONTs cuyo intervalo [start_time, end_time] contiene a t debe ser ≤ N.

**Valida: Requerimientos 13.3, 13.4**

### Propiedad 24: Recolección thread-safe de resultados con timing válido bajo concurrencia

*Para cualquier* ejecución con nivel de concurrencia N ≥ 1 y M ONTs a aprovisionar, la lista de resultados debe contener exactamente M elementos, cada uno con `start_time < end_time` y `duration_ms > 0`, sin resultados duplicados ni faltantes. Ningún campo de `ProvisionResult` debe estar corrupto (serial_number, pon_port y ont_id deben coincidir con los parámetros de entrada correspondientes).

**Valida: Requerimientos 13.5, 13.6**

### Propiedad 25: Comportamiento secuencial cuando concurrency=1

*Para cualquier* ejecución con concurrency_level=1 y múltiples ONTs en un mismo Puerto PON, los intervalos de tiempo de aprovisionamiento de ONTs consecutivas no deben solaparse: para cada par de ONTs consecutivas (i, i+1), `end_time(i) ≤ start_time(i+1)`.

**Valida: Requerimiento 13.2**

## Manejo de Errores

### Errores SNMP

| Tipo de Error | Acción | Campos Registrados |
|---------------|--------|--------------------|
| Timeout | Registrar error (ERROR level con trace_id), continuar con siguiente ONT | OID afectado, timeout configurado, timestamp, trace_id, ont_id, pon_port, shelf, slot |
| Error OLT (genErr, noAccess, etc.) | Registrar error (ERROR level con trace_id), continuar | Código error SNMP, mensaje, OID afectado, trace_id, ont_id, pon_port, shelf, slot |
| Conexión fallida (inicio) | Mostrar error, terminar ejecución | IP, puerto, mensaje de error |

### Estrategia de Reintentos

- Configurable: `snmp_retries` (default 0) y `snmp_retry_interval` (default 1.0s)
- Cada operación SNMP SET individual se reintenta de forma independiente
- Si todos los reintentos fallan, se registra el último error y se continúa con la siguiente ONT
- Los reintentos NO se aplican al test de conectividad inicial

### Errores de Validación

- Modelo OLT inválido → error inmediato con modelos válidos
- IP inválida → error inmediato con formato esperado
- Shelf/slot/port fuera de rango para el vendor → error con rangos válidos
- Prefijo de serial no es 4 caracteres → error con formato esperado
- Concurrency_level < 1 → error inmediato indicando que el valor mínimo es 1

### Manejo de Errores en Ejecución Concurrente

- Cada thread maneja sus propios errores de forma independiente
- Un fallo en un thread NO cancela los demás threads en ejecución
- Los resultados de error se recolectan de forma thread-safe mediante lock
- Si un thread lanza una excepción no controlada, se captura y se registra como ProvisionResult con success=False
- El trace_id permite correlacionar errores con la ONT específica en logs concurrentes

### Propagación de Errores

```
Operación SNMP falla
  → Logger.error(trace_id, OID, error_code, ont_id, pon_port, shelf, slot)
    → OperationResult(success=False, error_message=..., error_code=...)
      → ProvisionResult(success=False, trace_id=...) para esa ONT
        → Recolección thread-safe en ConcurrencyExecutor (si concurrente)
          → TestReport incluye el error en estadísticas
            → CSV incluye fila con estado "error"
```

El aprovisionamiento de una ONT se detiene al primer error de sus operaciones (no se intenta Management si ONT creation falló), pero la prueba continúa con la siguiente ONT (tanto en modo secuencial como concurrente).

## Estrategia de Testing

### Testing Unitario

Tests unitarios para casos específicos y edge cases:

- **Validación de configuración**: IP inválida, modelo no soportado, puertos PON vacíos, shelf/slot fuera de rango por vendor
- **Timeout Huawei**: Verificar que el timeout de creación ONT es 15s (Req 3.5)
- **Timeout ZTE**: Verificar que el timeout de creación ONT es 5s (Req 4.6)
- **Conexión fallida**: Verificar que la app termina si no puede conectar al inicio (Req 7.3)
- **OID CPU Huawei**: Verificar que se consulta hwEntityCpuUsage (1.3.6.1.4.1.2011.5.25.31.1.1.1.1.5) (Req 8.2)
- **Intervalo CPU configurable**: Verificar que el intervalo de muestreo se respeta (Req 8.5)
- **Escenario timeout simulador**: Verificar que el simulador no responde cuando scenario="timeout" (Req 10.7)
- **Escenario error simulador**: Verificar que el simulador responde con error configurado (Req 10.8)
- **Ruta de log configurable**: Verificar que el archivo de log se crea en la ruta configurada (Req 12.4)
- **Rotación de log**: Verificar que el archivo rota al alcanzar el umbral configurado y conserva N backups (Req 12.5)
- **Concurrency_level < 1**: Verificar que se rechaza con error descriptivo (Req 13.8)
- **Concurrency_level default**: Verificar que el valor por defecto es 1 (Req 13.1)

### Testing Basado en Propiedades

Librería: **Hypothesis** (Python)

Cada propiedad del documento de diseño se implementa como un test basado en propiedades con mínimo 100 iteraciones. Cada test se etiqueta con un comentario referenciando la propiedad del diseño.

Formato de etiqueta: `# Feature: olt-provision-performance, Property {N}: {título}`

Propiedades a implementar:

1. **Propiedad 1**: Generación de TestConfig con combinaciones aleatorias de parámetros válidos (incluyendo concurrency_level y LoggingConfig)
2. **Propiedad 2**: Rechazo de modelos, IPs y concurrency_level inválidos generados aleatoriamente
3. **Propiedad 3**: Generación de seriales con prefijos y cantidades aleatorias
4. **Propiedad 4**: Conversión hex de seriales aleatorios de 12 caracteres
5. **Propiedad 5**: Verificación de estructura SNMP Huawei con OntParams aleatorios
6. **Propiedad 6**: Verificación de estructura SNMP ZTE con OntParams aleatorios
7. **Propiedad 7**: Cálculo ifIndex Huawei con shelf/slot/port aleatorios (≥0)
8. **Propiedad 8**: Cálculo índices ZTE con shelf/slot/port aleatorios (≥1)
9. **Propiedad 9**: Consistencia de tiempos con ProvisionResult aleatorios
10. **Propiedad 10**: Estadísticas de TestReport con resultados aleatorios (incluyendo concurrency_level y wall_clock_time)
11. **Propiedad 11**: Round-trip CSV con TestReport aleatorios
12. **Propiedad 12**: Completitud de campos en OperationResult de error aleatorios
13. **Propiedad 13**: Conteo de reintentos con configuración aleatoria
14. **Propiedad 14**: Respuesta del simulador a SETs aleatorios válidos
15. **Propiedad 15**: Validez de CpuSample aleatorias
16. **Propiedad 16**: Orden de eventos con secuencias de aprovisionamiento aleatorias
17. **Propiedad 17**: Formato estructurado de mensajes de log con módulos, niveles y textos aleatorios
18. **Propiedad 18**: Filtrado de mensajes por nivel de log con niveles y mensajes aleatorios
19. **Propiedad 19**: Completitud del logging DEBUG de operaciones SNMP con OIDs y valores aleatorios
20. **Propiedad 20**: Completitud del logging INFO del ciclo de vida con OntParams aleatorios
21. **Propiedad 21**: Completitud del logging ERROR en fallos SNMP con errores aleatorios
22. **Propiedad 22**: Unicidad y propagación del trace ID con conjuntos aleatorios de ONTs
23. **Propiedad 23**: Límite de concurrencia con niveles y cantidades de ONTs aleatorios
24. **Propiedad 24**: Recolección thread-safe de resultados con concurrencia y ONTs aleatorios
25. **Propiedad 25**: Comportamiento secuencial cuando concurrency=1 con ONTs aleatorias

### Configuración de Hypothesis

```python
from hypothesis import settings

@settings(max_examples=100)
def test_property_N(...):
    ...
```

### Estrategias de Generación (Hypothesis)

```python
from hypothesis import strategies as st

# Seriales válidos
serial_prefix = st.text(alphabet=st.characters(whitelist_categories=('Lu',)), min_size=4, max_size=4)
serial_number = st.builds(lambda p, n: p + str(n).zfill(8), serial_prefix, st.integers(min_value=0, max_value=99999999))

# Parámetros de red
valid_ip = st.from_regex(r'\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}', fullmatch=True).filter(lambda ip: all(0 <= int(p) <= 255 for p in ip.split('.')))
invalid_ip = st.text(min_size=1, max_size=50).filter(lambda s: not is_valid_ip(s))

# Índices ZTE
zte_shelf = st.integers(min_value=1, max_value=255)
zte_slot = st.integers(min_value=1, max_value=255)
zte_port = st.integers(min_value=1, max_value=255)

# Índices Huawei
hw_shelf = st.integers(min_value=0, max_value=255)
hw_slot = st.integers(min_value=0, max_value=255)
hw_port = st.integers(min_value=0, max_value=255)

# Concurrencia (Req 13)
valid_concurrency = st.integers(min_value=1, max_value=32)
invalid_concurrency = st.integers(max_value=0)

# Logging (Req 12)
log_levels = st.sampled_from(["DEBUG", "INFO", "WARNING", "ERROR"])
log_messages = st.text(min_size=1, max_size=200, alphabet=st.characters(whitelist_categories=('L', 'N', 'P', 'Z')))
module_names = st.sampled_from(["engines.huawei", "engines.zte", "service", "snmp_client", "cli", "report"])
trace_ids = st.uuids().map(str)

# LoggingConfig
logging_config = st.builds(
    LoggingConfig,
    log_level=log_levels,
    log_file_path=st.just("test.log"),
    max_bytes=st.integers(min_value=1024, max_value=100*1024*1024),
    backup_count=st.integers(min_value=1, max_value=20)
)
```
