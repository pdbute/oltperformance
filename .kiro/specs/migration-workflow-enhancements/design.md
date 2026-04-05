# Documento de Diseño: Mejoras al Flujo de Migración

## Visión General

Esta extensión agrega al OLT Provision Performance Tester las capacidades de desaprovisionamiento SNMP, flujo de migración completo (provisionar → desaprovisionar → re-provisionar), interfaz gráfica web (GUI), contenerización Docker y documentación extendida del README.

El desaprovisionamiento es la operación inversa al aprovisionamiento: elimina la configuración de ONTs y sus service ports de la OLT mediante operaciones SNMP SET con `rowStatus=destroy(6)`. El orden de eliminación es inverso al de creación: primero HSI, luego Management, y finalmente la ONT.

El flujo de migración ejecuta tres fases secuenciales midiendo tiempos independientes. La métrica principal es el **Tiempo_Ventana_Migración** (Fase 2 + Fase 3), que representa el tiempo real de interrupción de servicio durante una migración en producción.

La GUI web es un servicio independiente compuesto por un backend FastAPI que expone la Capa_Servicio existente mediante API REST + SSE, y un frontend SPA (Vue.js) que consume dicha API. Docker Compose orquesta los servicios (GUI, CLI, Simulador) en una red compartida.

## Arquitectura

### Diagrama de Arquitectura General (Extendida)

```mermaid
graph TB
    subgraph "Capa de Presentación"
        CLI["CLI (argparse)<br/>--mode provision|migration"]
        GUI["GUI Web (Vue.js SPA)"]
    end

    subgraph "Capa API Web"
        API["FastAPI Backend<br/>(Servidor_Web)"]
        SSE["SSE Endpoint<br/>/api/events"]
    end

    subgraph "Capa de Servicio"
        SVC["ProvisioningService"]
        MSVC["MigrationService"]
        CFG["TestConfig"]
        EVT["EventEmitter"]
        RPT["ReportGenerator"]
        MRPT["MigrationReportGenerator"]
        SNG["SerialNumberGenerator"]
        CCE["ConcurrencyExecutor"]
    end

    subgraph "Capa de Motor SNMP"
        ENG["ProvisioningEngine (ABC)<br/>+ deprovision_ont()"]
        HW["HuaweiEngine<br/>+ delete_*()"]
        ZTE["ZteEngine<br/>+ delete_*()"]
        SNMP["SNMPClient"]
    end

    subgraph "Simulador"
        SIM["OLTSimulator<br/>+ destroy support"]
        HWSIM["HuaweiOIDHandler"]
        ZTESIM["ZteOIDHandler"]
    end

    subgraph "Docker"
        DC["docker-compose.yml"]
        DCLI["Contenedor CLI"]
        DGUI["Contenedor GUI+API"]
        DSIM["Contenedor Simulador"]
    end

    CLI --> SVC
    CLI --> MSVC
    GUI --> API
    API --> SVC
    API --> MSVC
    API --> SSE
    SSE --> EVT
    MSVC --> SVC
    MSVC --> CCE
    SVC --> CFG
    SVC --> EVT
    SVC --> RPT
    SVC --> SNG
    SVC --> ENG
    SVC --> CCE
    MSVC --> MRPT
    CCE --> ENG
    ENG --> HW
    ENG --> ZTE
    HW --> SNMP
    ZTE --> SNMP
    SNMP --> SIM

    DC --> DCLI
    DC --> DGUI
    DC --> DSIM
```

### Diagrama de Secuencia: Flujo de Migración Completo

```mermaid
sequenceDiagram
    participant CLI/GUI
    participant MSVC as MigrationService
    participant SVC as ProvisioningService
    participant ENG as Engine
    participant OLT as OLT/Simulador

    CLI/GUI->>MSVC: run_migration(config)
    
    Note over MSVC: Fase 1: Aprovisionamiento
    MSVC->>SVC: run_provision(config, serials)
    loop Para cada ONT
        SVC->>ENG: provision_ont(params)
        ENG->>OLT: SNMP SET (create)
        OLT-->>ENG: ACK
        ENG-->>SVC: ProvisionResult
    end
    SVC-->>MSVC: list[ProvisionResult]
    
    Note over MSVC: Fase 2: Desaprovisionamiento
    MSVC->>SVC: run_deprovision(config, serials)
    loop Para cada ONT
        SVC->>ENG: deprovision_ont(params)
        ENG->>OLT: SNMP SET (destroy HSI)
        ENG->>OLT: SNMP SET (destroy Mgmt)
        ENG->>OLT: SNMP SET (destroy ONT)
        OLT-->>ENG: ACKs
        ENG-->>SVC: DeprovisionResult
    end
    SVC-->>MSVC: list[DeprovisionResult]
    
    Note over MSVC: Fase 3: Re-aprovisionamiento
    MSVC->>SVC: run_provision(config, serials)
    loop Para cada ONT
        SVC->>ENG: provision_ont(params)
        ENG->>OLT: SNMP SET (create)
        OLT-->>ENG: ACK
        ENG-->>SVC: ProvisionResult
    end
    SVC-->>MSVC: list[ProvisionResult]
    
    MSVC-->>CLI/GUI: MigrationReport
```

### Diagrama de Secuencia: Desaprovisionamiento Huawei (por ONT)

```mermaid
sequenceDiagram
    participant ENG as HuaweiEngine
    participant SNMP as SNMPClient
    participant OLT as OLT

    Note over ENG: Orden inverso al aprovisionamiento
    
    ENG->>SNMP: SET rowStatus=destroy(6) en hwExtSrvFlowTable (HSI port 2)
    SNMP->>OLT: SNMP SET
    OLT-->>SNMP: ACK
    
    ENG->>SNMP: SET rowStatus=destroy(6) en hwExtSrvFlowTable (HSI port 1)
    SNMP->>OLT: SNMP SET
    OLT-->>SNMP: ACK
    
    ENG->>SNMP: SET rowStatus=destroy(6) en hwExtSrvFlowBundleTable (bundle)
    SNMP->>OLT: SNMP SET
    OLT-->>SNMP: ACK
    
    ENG->>SNMP: SET rowStatus=destroy(6) en hwExtSrvFlowTable (Management)
    SNMP->>OLT: SNMP SET
    OLT-->>SNMP: ACK
    
    ENG->>SNMP: SET rowStatus=destroy(6) en hwGponDeviceOntConfigInfoTable (ONT)
    SNMP->>OLT: SNMP SET
    OLT-->>SNMP: ACK
```

### Diagrama de Secuencia: Desaprovisionamiento ZTE (por ONT)

```mermaid
sequenceDiagram
    participant ENG as ZteEngine
    participant SNMP as SNMPClient
    participant OLT as OLT

    Note over ENG: Orden inverso al aprovisionamiento
    
    ENG->>SNMP: SET rowStatus=destroy(6) en ZxAnSrvPortCurrStatsTable (HSI stats)
    SNMP->>OLT: SNMP SET
    OLT-->>SNMP: ACK
    
    ENG->>SNMP: SET rowStatus=destroy(6) en ZxAnSrvPortConfTable (HSI port)
    SNMP->>OLT: SNMP SET
    OLT-->>SNMP: ACK
    
    ENG->>SNMP: SET rowStatus=destroy(6) en ZxAnSrvPortCurrStatsTable (Mgmt stats)
    SNMP->>OLT: SNMP SET
    OLT-->>SNMP: ACK
    
    ENG->>SNMP: SET rowStatus=destroy(6) en ZxAnSrvPortConfTable (Mgmt port)
    SNMP->>OLT: SNMP SET
    OLT-->>SNMP: ACK
    
    ENG->>SNMP: SET rowStatus=destroy(6) en ZxAnGponSrvOnuMgmtTable (ONT)
    SNMP->>OLT: SNMP SET
    OLT-->>SNMP: ACK
```


### Arquitectura GUI Web

```mermaid
graph LR
    subgraph "Frontend (Vue.js SPA)"
        FORM["Formulario de<br/>Configuración"]
        PROG["Panel de<br/>Progreso (SSE)"]
        RESULTS["Vista de<br/>Resultados"]
        EXPORT["Exportar CSV"]
    end

    subgraph "Backend (FastAPI)"
        ROUTES["API REST Routes"]
        SSEMW["SSE Middleware"]
        VALID["Validación de<br/>Parámetros"]
        STATE["Estado de Prueba<br/>(singleton)"]
    end

    subgraph "Capa de Servicio (existente)"
        SVC2["ProvisioningService"]
        MSVC2["MigrationService"]
        EVT2["EventEmitter"]
    end

    FORM -->|POST /api/test| ROUTES
    PROG -->|GET /api/events| SSEMW
    RESULTS -->|GET /api/results| ROUTES
    EXPORT -->|GET /api/results/csv| ROUTES
    ROUTES --> VALID
    ROUTES --> STATE
    STATE --> SVC2
    STATE --> MSVC2
    SSEMW --> EVT2
```

### Arquitectura Docker

```mermaid
graph TB
    subgraph "docker-compose.yml"
        subgraph "Red interna: olt-net"
            GUI_C["gui-web<br/>FastAPI + Vue<br/>Puerto 8080:8080"]
            SIM_C["simulator<br/>OLT Simulator<br/>Puerto 10161:161"]
            CLI_C["cli<br/>(run ad-hoc)<br/>docker-compose run"]
        end
    end

    BROWSER["Navegador"] -->|http://localhost:8080| GUI_C
    GUI_C -->|SNMP| SIM_C
    CLI_C -->|SNMP| SIM_C
```

## Componentes e Interfaces

### Estructura de Paquetes (Nuevos/Modificados)

```
olt_perf_tester/
├── engines/
│   ├── base.py              # MODIFICADO: + delete_ont, delete_management, delete_hsi, deprovision_ont
│   ├── huawei.py            # MODIFICADO: + implementación delete_* con rowStatus=destroy(6)
│   └── zte.py               # MODIFICADO: + implementación delete_* con rowStatus=destroy(6)
├── models.py                # MODIFICADO: + DeprovisionResult, MigrationReport, MigrationPhaseResult
├── service.py               # MODIFICADO: + run_deprovision(), run_migration()
├── report.py                # MODIFICADO: + MigrationReportGenerator
├── concurrency.py           # MODIFICADO: + execute_deprovision()
├── cli.py                   # MODIFICADO: + --mode argument
├── simulator/
│   ├── server.py            # MODIFICADO: + soporte rowStatus=destroy(6)
│   ├── huawei_handler.py    # MODIFICADO: + handle_destroy()
│   └── zte_handler.py       # MODIFICADO: + handle_destroy()
├── web/                     # NUEVO: paquete GUI web
│   ├── __init__.py
│   ├── app.py               # FastAPI application
│   ├── routes.py            # API REST endpoints
│   ├── sse.py               # Server-Sent Events
│   └── static/              # Frontend Vue.js compilado
│       └── index.html
├── Dockerfile               # NUEVO: imagen CLI
├── Dockerfile.web           # NUEVO: imagen GUI+API
└── docker-compose.yml       # NUEVO: orquestación
```

### Interfaces Nuevas/Modificadas

#### ProvisioningEngine (ABC) – Extensión

```python
class ProvisioningEngine(ABC):
    # ... métodos existentes ...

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

    def deprovision_ont(self, ont_params: OntParams) -> DeprovisionResult:
        """Ejecuta el flujo inverso: delete_hsi → delete_management → delete_ont.
        
        Análogo a provision_ont pero en orden inverso.
        Registra INFO al inicio/fin, DEBUG por operación, ERROR en fallos.
        NO se detiene al primer error (intenta todas las operaciones).
        """
        ...
```

#### HuaweiEngine – Desaprovisionamiento

Flujo de desaprovisionamiento para Huawei MA5800 (orden inverso):

1. **Delete HSI Service Ports** (3 SNMP SETs con rowStatus=destroy(6)):
   - SET 1: Eliminar service port 2 en `hwExtSrvFlowTable` (.15.{sp2_idx} = 6 → destroy)
   - SET 2: Eliminar service port 1 en `hwExtSrvFlowTable` (.15.{sp1_idx} = 6 → destroy)
   - SET 3: Eliminar bundle en `hwExtSrvFlowBundleTable` (.3.{bundle_idx} = 6 → destroy)

   OID de destroy para service port: `1.3.6.1.4.1.2011.5.14.5.2.1.15.{extSrvFlowIndex}` = 6
   OID de destroy para bundle: `1.3.6.1.4.1.2011.5.14.5.6.1.3.{bundleIndex}` = 6

2. **Delete Management Service Port** (1 SNMP SET):
   - SET: Eliminar service port en `hwExtSrvFlowTable` (.15.{mgmt_idx} = 6 → destroy)

3. **Delete ONT** (1 SNMP SET):
   - SET: Eliminar ONT en `hwGponDeviceOntConfigInfoTable` (.10.{ifIndex}.{ontId} = 5 → destroy)
   - Nota: Huawei usa rowStatus=5 (destroy) en la tabla ONT, no 6

   OID: `1.3.6.1.4.1.2011.6.128.1.1.2.43.1.10.{ifIndex}.{ontId}` = 5

**Total por ONT Huawei: 5 operaciones SNMP SET de destroy**

#### ZteEngine – Desaprovisionamiento

Flujo de desaprovisionamiento para ZTE C600 (orden inverso):

1. **Delete HSI Service Ports** (2 SNMP SETs):
   - SET 1: Eliminar stats en `ZxAnSrvPortCurrStatsTable` (.50.{ifIndex}.{hsi_srvPortIdx} = 6 → destroy)
   - SET 2: Eliminar service port en `ZxAnSrvPortConfTable` (.50.{ifIndex}.{hsi_srvPortIdx} = 6 → destroy)

2. **Delete Management Service Port** (2 SNMP SETs):
   - SET 1: Eliminar stats en `ZxAnSrvPortCurrStatsTable` (.50.{ifIndex}.{mgmt_srvPortIdx} = 6 → destroy)
   - SET 2: Eliminar service port en `ZxAnSrvPortConfTable` (.50.{ifIndex}.{mgmt_srvPortIdx} = 6 → destroy)

3. **Delete ONT** (1 SNMP SET):
   - SET: Eliminar ONT en `ZxAnGponSrvOnuMgmtTable` (.50.{ifIndex}.{onuIndex} = 6 → destroy)

   OID: `1.3.6.1.4.1.3902.1082.500.10.2.3.3.1.50.{ifIndex}.{onuIndex}` = 6

**Total por ONT ZTE: 5 operaciones SNMP SET de destroy**

#### MigrationService

```python
class MigrationService:
    """Orquestador del flujo de migración completo (3 fases)."""

    def __init__(self, config: TestConfig, event_emitter: EventEmitter) -> None:
        ...

    def run_migration(self) -> MigrationReport:
        """Ejecuta Fase 1 (provision) → Fase 2 (deprovision) → Fase 3 (re-provision).
        
        Usa los mismos seriales en las 3 fases.
        Mide tiempos independientes por fase.
        Calcula Tiempo_Ventana_Migración = Fase 2 + Fase 3.
        Soporta concurrencia configurable (misma para las 3 fases).
        """
        ...
```

#### ProvisioningService – Extensión

```python
class ProvisioningService:
    # ... métodos existentes ...

    def run_deprovision(self, ont_params_list: list[OntParams]) -> list[DeprovisionResult]:
        """Ejecuta el desaprovisionamiento de un conjunto de ONTs.
        
        Soporta ejecución secuencial (concurrency=1) o concurrente.
        Emite eventos de progreso consumibles por CLI y GUI.
        """
        ...
```

#### FastAPI Backend (Servidor_Web)

```python
# web/routes.py
from fastapi import FastAPI, HTTPException
from sse_starlette.sse import EventSourceResponse

app = FastAPI(title="OLT Perf Tester API")

@app.post("/api/test")
async def start_test(config: TestConfigRequest) -> dict:
    """Inicia una prueba (provision o migration). Rechaza si hay una en curso."""
    ...

@app.get("/api/test/status")
async def get_status() -> dict:
    """Retorna el estado actual de la prueba en ejecución."""
    ...

@app.get("/api/results")
async def get_results() -> dict:
    """Retorna los resultados de la última prueba completada."""
    ...

@app.get("/api/results/csv")
async def export_csv() -> StreamingResponse:
    """Exporta los resultados a CSV."""
    ...

@app.get("/api/events")
async def event_stream() -> EventSourceResponse:
    """Stream SSE de eventos de progreso en tiempo real."""
    ...
```

#### ConcurrencyExecutor – Extensión

```python
class ConcurrencyExecutor:
    # ... métodos existentes ...

    def execute_deprovision(self, ont_params_list: list[OntParams]) -> list[DeprovisionResult]:
        """Ejecuta desaprovisionamiento concurrente. Análogo a execute()."""
        ...
```


## Modelos de Datos

### DeprovisionResult (Nuevo)

```python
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
```

Las `OperationResult` individuales usan los nombres de operación: `"delete_hsi"`, `"delete_management"`, `"delete_ont"`.

### MigrationPhaseResult (Nuevo)

```python
@dataclass
class MigrationPhaseResult:
    """Resultado de una fase individual del flujo de migración."""
    phase: str                  # "provision", "deprovision", "reprovision"
    phase_number: int           # 1, 2, 3
    start_time: float
    end_time: float
    wall_clock_time_s: float
    total_duration_s: float     # Suma de tiempos individuales
    results: list[ProvisionResult | DeprovisionResult]
    success_count: int
    error_count: int

    @property
    def avg_ont_time_ms(self) -> float: ...
    @property
    def min_ont_time_ms(self) -> float: ...
    @property
    def max_ont_time_ms(self) -> float: ...
```

### MigrationReport (Nuevo)

```python
@dataclass
class MigrationReport:
    """Reporte completo del flujo de migración (3 fases)."""
    config: TestConfig
    phase1_provision: MigrationPhaseResult
    phase2_deprovision: MigrationPhaseResult
    phase3_reprovision: MigrationPhaseResult
    migration_window_time_s: float  # phase2.wall_clock_time_s + phase3.wall_clock_time_s
    total_time_s: float             # Tiempo total de las 3 fases
    concurrency_level: int

    @property
    def total_onts(self) -> int:
        return len(self.phase1_provision.results)
```

### TestConfig – Extensión

```python
@dataclass
class TestConfig:
    # ... campos existentes ...
    
    # Modo de ejecución (Nuevo)
    mode: str = "provision"  # "provision" | "migration"
```

### TestConfigRequest (Nuevo – API Web)

```python
from pydantic import BaseModel, validator

class TestConfigRequest(BaseModel):
    """Modelo Pydantic para validación de parámetros desde la GUI."""
    olt_model: str
    olt_host: str
    snmp_community: str
    mode: str = "provision"
    snmp_port: int = 161
    shelf: int = 0
    slot: int = 0
    pon_ports: list[int] = [0]
    onts_per_port: int = 64
    serial_prefix: str = "TEST"
    line_profile: str = "DEFAULT-LINE"
    service_profile: str = "DEFAULT-SRV"
    mgmt_vlan: int = 100
    hsi_vlan: int = 200
    snmp_timeout: float = 15.0
    snmp_retries: int = 0
    concurrency_level: int = 1
    cpu_monitor_enabled: bool = False

    @validator("olt_model")
    def validate_model(cls, v):
        if v not in ("huawei", "zte"):
            raise ValueError("Modelo debe ser 'huawei' o 'zte'")
        return v

    @validator("mode")
    def validate_mode(cls, v):
        if v not in ("provision", "migration"):
            raise ValueError("Modo debe ser 'provision' o 'migration'")
        return v
```

### Eventos de Progreso – Extensión

Nuevos tipos de eventos para el flujo de migración:

```python
# Eventos adicionales
MIGRATION_EVENT_TYPES = frozenset({
    "migration_start",          # Inicio del flujo de migración
    "migration_phase_start",    # Inicio de una fase (1, 2 o 3)
    "migration_phase_complete", # Fin de una fase
    "migration_complete",       # Fin del flujo completo
    "deprovision_ont_start",    # Inicio de desaprovisionamiento de una ONT
    "deprovision_ont_complete", # Fin de desaprovisionamiento de una ONT
})
```

### Formato CSV de Reporte de Migración

Columnas del CSV extendido:

| Columna | Descripción |
|---------|-------------|
| pon_port | Puerto PON |
| ont_id | ID de la ONT |
| serial_number | Número de serie |
| phase1_total_ms | Tiempo total Fase 1 (aprovisionamiento) |
| phase1_status | Estado Fase 1 (success/error) |
| phase2_total_ms | Tiempo total Fase 2 (desaprovisionamiento) |
| phase2_status | Estado Fase 2 (success/error) |
| phase3_total_ms | Tiempo total Fase 3 (re-aprovisionamiento) |
| phase3_status | Estado Fase 3 (success/error) |
| migration_window_ms | phase2_total_ms + phase3_total_ms |

### Docker Compose

```yaml
# docker-compose.yml
version: "3.8"

services:
  simulator:
    build:
      context: .
      dockerfile: Dockerfile
    command: ["python", "-m", "olt_perf_tester.simulator"]
    ports:
      - "10161:161"
    networks:
      - olt-net

  gui-web:
    build:
      context: .
      dockerfile: Dockerfile.web
    ports:
      - "8080:8080"
    networks:
      - olt-net
    depends_on:
      - simulator

  cli:
    build:
      context: .
      dockerfile: Dockerfile
    profiles:
      - cli
    networks:
      - olt-net
    depends_on:
      - simulator

networks:
  olt-net:
    driver: bridge
```

### Tracking de Índices para Desaprovisionamiento

Un aspecto clave del desaprovisionamiento es que los motores necesitan conocer los índices (`extSrvFlowIndex`, `bundleIndex`, `srvPortIndex`) asignados durante el aprovisionamiento para poder eliminar los objetos correctos.

**Estrategia de tracking**: Los motores Huawei y ZTE mantienen un mapeo interno `(pon_port, ont_id) → indices_asignados` durante el aprovisionamiento. Este mapeo se consulta durante el desaprovisionamiento para construir los OIDs de destroy correctos.

```python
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
    hsi_srv_port_index: int   # zte_srv_port_index(ont_id, 1)
```

Para Huawei, los `extSrvFlowIndex` son auto-incrementales y se almacenan en el engine. Para ZTE, los `srvPortIndex` son determinísticos (calculados a partir de `ont_id` y `srvPortId`), por lo que no requieren almacenamiento adicional.


## Propiedades de Correctitud

*Una propiedad es una característica o comportamiento que debe mantenerse verdadero en todas las ejecuciones válidas de un sistema — esencialmente, una declaración formal sobre lo que el sistema debe hacer. Las propiedades sirven como puente entre especificaciones legibles por humanos y garantías de correctitud verificables por máquina.*

### Propiedad 1: Estructura SNMP de desaprovisionamiento Huawei

*Para cualquier* conjunto válido de `OntParams` y sus índices de aprovisionamiento asociados, el motor Huawei debe generar exactamente 5 operaciones SNMP SET de destroy para el desaprovisionamiento completo: 2 SETs con `rowStatus=destroy(6)` sobre `hwExtSrvFlowTable` (OID .15) para los service ports HSI (sp2 primero, sp1 después), 1 SET con `rowStatus=destroy(6)` sobre `hwExtSrvFlowBundleTable` (OID .3) para el bundle, 1 SET con `rowStatus=destroy(6)` sobre `hwExtSrvFlowTable` para el service port Management, y 1 SET con `rowStatus=destroy(5)` sobre `hwGponDeviceOntConfigInfoTable` (OID .10) para la ONT.

**Valida: Requerimientos 2.1, 2.2, 2.3, 10.3**

### Propiedad 2: Estructura SNMP de desaprovisionamiento ZTE

*Para cualquier* conjunto válido de `OntParams`, el motor ZTE debe generar exactamente 5 operaciones SNMP SET de destroy para el desaprovisionamiento completo: 1 SET con `rowStatus=destroy(6)` sobre `ZxAnSrvPortCurrStatsTable` (OID .50) para stats HSI, 1 SET con `rowStatus=destroy(6)` sobre `ZxAnSrvPortConfTable` (OID .50) para el service port HSI, 1 SET con `rowStatus=destroy(6)` sobre `ZxAnSrvPortCurrStatsTable` para stats Management, 1 SET con `rowStatus=destroy(6)` sobre `ZxAnSrvPortConfTable` para el service port Management, y 1 SET con `rowStatus=destroy(6)` sobre `ZxAnGponSrvOnuMgmtTable` (OID .50) para la ONT.

**Valida: Requerimientos 3.1, 3.2, 3.3, 10.4**

### Propiedad 3: Orden inverso de operaciones de desaprovisionamiento

*Para cualquier* `DeprovisionResult` generado por cualquier motor (Huawei o ZTE), la lista de operaciones debe seguir el orden inverso al aprovisionamiento: las operaciones `delete_hsi` deben aparecer antes que `delete_management`, y `delete_management` antes que `delete_ont`.

**Valida: Requerimientos 2.4, 3.4, 10.2**

### Propiedad 4: Consistencia de tiempos de desaprovisionamiento

*Para cualquier* `DeprovisionResult`, el `total_duration_ms` debe ser mayor o igual a la suma de los `duration_ms` de todas sus `OperationResult`, y cada `OperationResult` debe tener `start_time < end_time` y `duration_ms ≈ (end_time - start_time) * 1000`.

**Valida: Requerimientos 2.5, 3.5**

### Propiedad 5: Completitud de DeprovisionResult

*Para cualquier* conjunto de N ONTs desaprovisionadas, el resultado debe contener exactamente N `DeprovisionResult`, cada uno con: `pon_port`, `ont_id`, `serial_number` coincidentes con los parámetros de entrada, `trace_id` no vacío, al menos una `OperationResult`, y `success` consistente con el estado de sus operaciones individuales.

**Valida: Requerimiento 4.2**

### Propiedad 6: Resiliencia ante errores de desaprovisionamiento

*Para cualquier* ejecución de desaprovisionamiento donde una o más operaciones SNMP DELETE fallan, el sistema debe producir un `DeprovisionResult` para cada ONT (no detenerse al primer error global), y cada `OperationResult` fallida debe tener `error_message` no nulo y `oid_affected` no nulo.

**Valida: Requerimientos 4.3, 6.5**

### Propiedad 7: Recolección thread-safe de desaprovisionamiento concurrente

*Para cualquier* nivel de concurrencia N ≥ 1 y M ONTs a desaprovisionar, la lista de resultados debe contener exactamente M elementos sin duplicados ni faltantes, y cada `DeprovisionResult` debe tener campos consistentes con sus parámetros de entrada (`serial_number`, `pon_port`, `ont_id`).

**Valida: Requerimiento 4.4**

### Propiedad 8: Eventos de progreso de desaprovisionamiento

*Para cualquier* ejecución de desaprovisionamiento de N ONTs, el sistema debe emitir exactamente N eventos `deprovision_ont_start` y N eventos `deprovision_ont_complete`, y cada evento `deprovision_ont_complete` debe ocurrir después de su correspondiente `deprovision_ont_start`.

**Valida: Requerimiento 4.5**

### Propiedad 9: Consistencia de seriales entre fases de migración

*Para cualquier* ejecución del flujo de migración, los números de serie utilizados en la Fase 2 (desaprovisionamiento) y la Fase 3 (re-aprovisionamiento) deben ser idénticos a los generados en la Fase 1 (aprovisionamiento). Formalmente: `set(phase1_serials) == set(phase2_serials) == set(phase3_serials)`.

**Valida: Requerimientos 2.6, 3.6, 5.2**

### Propiedad 10: Secuenciación y temporización de fases de migración

*Para cualquier* `MigrationReport`, las tres fases deben ser secuenciales: `phase1.end_time ≤ phase2.start_time` y `phase2.end_time ≤ phase3.start_time`. Cada fase debe tener `wall_clock_time_s > 0` y `phase_number` igual a 1, 2 y 3 respectivamente.

**Valida: Requerimientos 5.1, 5.3, 12.3**

### Propiedad 11: Cálculo del Tiempo de Ventana de Migración

*Para cualquier* `MigrationReport`, el campo `migration_window_time_s` debe ser igual a `phase2_deprovision.wall_clock_time_s + phase3_reprovision.wall_clock_time_s`, con una tolerancia de ±0.001 segundos.

**Valida: Requerimiento 5.4**

### Propiedad 12: Completitud del reporte de migración y estadísticas

*Para cualquier* `MigrationReport` con N ONTs, el reporte en consola debe contener: los tiempos de las 3 fases, el `Tiempo_Ventana_Migración`, el nivel de concurrencia, y las estadísticas por fase (promedio, mínimo, máximo). Además, para cada fase, `avg_ont_time_ms` debe ser la media aritmética de los `total_duration_ms`, `min_ont_time_ms` el mínimo, y `max_ont_time_ms` el máximo.

**Valida: Requerimientos 5.5, 6.1, 6.3, 6.4**

### Propiedad 13: Round-trip de exportación CSV de migración

*Para cualquier* `MigrationReport` con N ONTs, exportar a CSV y luego parsear el CSV debe producir exactamente N filas de datos, y cada fila debe contener las columnas: `pon_port`, `ont_id`, `serial_number`, `phase1_total_ms`, `phase1_status`, `phase2_total_ms`, `phase2_status`, `phase3_total_ms`, `phase3_status`, `migration_window_ms`, con valores que coincidan con los datos originales del reporte.

**Valida: Requerimientos 6.2, 12.5**

### Propiedad 14: Rechazo de pruebas concurrentes en el servidor web

*Para cualquier* estado del servidor donde una prueba está en ejecución, una solicitud de inicio de nueva prueba debe ser rechazada con un código de error HTTP 409 (Conflict) y un mensaje descriptivo.

**Valida: Requerimiento 8.4**

### Propiedad 15: Validación extendida de configuración

*Para cualquier* valor de `mode` que no sea "provision" ni "migration", la validación de configuración debe rechazar la entrada con un mensaje de error descriptivo. Además, todas las validaciones existentes (modelo OLT, IP, concurrency_level) deben seguir aplicándose.

**Valida: Requerimientos 8.5, 12.1**

### Propiedad 16: Completitud del logging de desaprovisionamiento

*Para cualquier* ONT desaprovisionada, el sistema debe emitir al menos un mensaje INFO al inicio (conteniendo ONT ID, Puerto PON, número de serie y operación "deprovision") y al menos un mensaje INFO al completar (conteniendo resultado éxito/error, tiempo total en milisegundos y Puerto PON). Cada operación SNMP DELETE individual debe generar un mensaje DEBUG.

**Valida: Requerimiento 10.5**

### Propiedad 17: Respuesta del simulador a operaciones destroy

*Para cualquier* operación SNMP SET válida que contenga `rowStatus=destroy(6)` (o `rowStatus=5` para ONT Huawei) y OIDs pertenecientes a las tablas reconocidas (Huawei o ZTE), cuando el escenario del simulador es "success", la respuesta debe ser un acknowledgment exitoso. Cuando el escenario es "error", la respuesta debe contener el código de error SNMP configurado. Cuando el escenario es "timeout", la respuesta debe indicar timeout.

**Valida: Requerimientos 11.1, 11.2**

### Propiedad 18: Concurrencia consistente entre fases de migración

*Para cualquier* ejecución del flujo de migración con nivel de concurrencia N, las tres fases deben ejecutarse con el mismo nivel de concurrencia N. El campo `concurrency_level` del `MigrationReport` debe ser igual a N.

**Valida: Requerimiento 5.7**


## Manejo de Errores

### Errores de Desaprovisionamiento SNMP

| Tipo de Error | Acción | Campos Registrados |
|---------------|--------|--------------------|
| Timeout en DELETE | Registrar error (ERROR level con trace_id), continuar con siguiente operación de la misma ONT | OID afectado, timeout, timestamp, trace_id, ont_id, pon_port |
| Error OLT en DELETE | Registrar error, continuar con siguiente operación | Código error SNMP, mensaje, OID afectado, trace_id |
| Objeto no encontrado | Registrar warning (objeto ya eliminado), marcar operación como exitosa | OID afectado, trace_id |

### Diferencia con Aprovisionamiento

A diferencia del aprovisionamiento (que se detiene al primer error), el desaprovisionamiento **intenta todas las operaciones** incluso si alguna falla. Esto es porque:
- Si falla la eliminación de HSI, aún se debe intentar eliminar Management y ONT
- Un objeto puede ya estar eliminado (idempotencia parcial)
- Es preferible dejar la OLT lo más limpia posible

### Errores del Flujo de Migración

| Fase | Error | Acción |
|------|-------|--------|
| Fase 1 (Provision) | ONT falla | Registrar error, continuar con siguiente ONT. La ONT fallida se excluye de Fase 2 y 3 |
| Fase 2 (Deprovision) | DELETE falla | Registrar error, continuar. Intentar re-provisionar en Fase 3 de todas formas |
| Fase 3 (Re-provision) | ONT falla | Registrar error, continuar con siguiente ONT |

### Errores del Servidor Web

| Error | Código HTTP | Mensaje |
|-------|-------------|---------|
| Prueba ya en ejecución | 409 Conflict | "Una prueba ya está en curso" |
| Parámetros inválidos | 422 Unprocessable Entity | Detalle de validación Pydantic |
| Error interno | 500 Internal Server Error | Mensaje genérico + log detallado |
| Sin resultados disponibles | 404 Not Found | "No hay resultados disponibles" |

### Propagación de Errores en Migración

```
Operación SNMP DELETE falla
  → Logger.error(trace_id, OID, error_code, ont_id, pon_port)
    → OperationResult(success=False, error_message=..., operation="delete_*")
      → DeprovisionResult(success=False) para esa ONT
        → MigrationPhaseResult incluye el error en estadísticas
          → MigrationReport incluye errores por fase
            → CSV incluye fila con estado "error" en la fase correspondiente
```

## Estrategia de Testing

### Testing Unitario

Tests unitarios para casos específicos y edge cases:

- **Desaprovisionamiento Huawei**: Verificar que los OIDs de destroy apuntan a las tablas correctas (hwExtSrvFlowTable, hwExtSrvFlowBundleTable, hwGponDeviceOntConfigInfoTable)
- **Desaprovisionamiento ZTE**: Verificar que los OIDs de destroy apuntan a las tablas correctas (ZxAnSrvPortConfTable, ZxAnSrvPortCurrStatsTable, ZxAnGponSrvOnuMgmtTable)
- **rowStatus Huawei ONT**: Verificar que usa valor 5 (destroy) para la tabla ONT, no 6
- **rowStatus ZTE**: Verificar que usa valor 6 (destroy) para todas las tablas
- **Deprovision continúa tras error**: Verificar que si delete_hsi falla, aún se intenta delete_management y delete_ont
- **Migración con ONT fallida en Fase 1**: Verificar que la ONT fallida se excluye de Fases 2 y 3
- **CLI --mode provision**: Verificar comportamiento idéntico al actual (backward compatibility)
- **CLI --mode migration**: Verificar que ejecuta las 3 fases
- **CLI --mode inválido**: Verificar rechazo con error descriptivo
- **API rechaza prueba concurrente**: Verificar HTTP 409 cuando hay prueba en curso
- **API validación de parámetros**: Verificar HTTP 422 para parámetros inválidos
- **Simulador acepta destroy**: Verificar que el simulador responde OK a rowStatus=destroy(6)
- **Simulador timeout en destroy**: Verificar que el simulador no responde cuando scenario="timeout"
- **Simulador error en destroy**: Verificar que el simulador responde con error configurado
- **CSV migración tiene columnas correctas**: Verificar que el CSV exportado tiene las 10 columnas esperadas
- **Reporte consola migración contiene Tiempo_Ventana_Migración**: Verificar que el string del reporte incluye la métrica principal

### Testing Basado en Propiedades

Librería: **Hypothesis** (Python)

Cada propiedad del documento de diseño se implementa como un test basado en propiedades con mínimo 100 iteraciones. Cada test se etiqueta con un comentario referenciando la propiedad del diseño.

Formato de etiqueta: `# Feature: migration-workflow-enhancements, Property {N}: {título}`

Propiedades a implementar:

1. **Propiedad 1**: Estructura SNMP de desaprovisionamiento Huawei con OntParams aleatorios
2. **Propiedad 2**: Estructura SNMP de desaprovisionamiento ZTE con OntParams aleatorios
3. **Propiedad 3**: Orden inverso de operaciones con DeprovisionResult aleatorios
4. **Propiedad 4**: Consistencia de tiempos con DeprovisionResult aleatorios
5. **Propiedad 5**: Completitud de DeprovisionResult con conjuntos aleatorios de ONTs
6. **Propiedad 6**: Resiliencia ante errores con inyección de fallos aleatorios
7. **Propiedad 7**: Recolección thread-safe con concurrencia y ONTs aleatorios
8. **Propiedad 8**: Eventos de progreso con secuencias de desaprovisionamiento aleatorias
9. **Propiedad 9**: Consistencia de seriales con conjuntos aleatorios de ONTs en migración
10. **Propiedad 10**: Secuenciación de fases con MigrationReport aleatorios
11. **Propiedad 11**: Cálculo de Tiempo_Ventana_Migración con tiempos aleatorios
12. **Propiedad 12**: Completitud del reporte con MigrationReport aleatorios
13. **Propiedad 13**: Round-trip CSV con MigrationReport aleatorios
14. **Propiedad 14**: Rechazo de pruebas concurrentes con estados aleatorios del servidor
15. **Propiedad 15**: Validación extendida con combinaciones aleatorias de parámetros
16. **Propiedad 16**: Completitud del logging con OntParams aleatorios
17. **Propiedad 17**: Respuesta del simulador a destroy con OIDs y escenarios aleatorios
18. **Propiedad 18**: Concurrencia consistente con niveles aleatorios

### Configuración de Hypothesis

```python
from hypothesis import settings

@settings(max_examples=100)
def test_property_N(...):
    ...
```

### Estrategias de Generación (Hypothesis) – Nuevas

```python
from hypothesis import strategies as st

# DeprovisionResult aleatorio
deprovision_result = st.builds(
    DeprovisionResult,
    pon_port=st.integers(min_value=0, max_value=15),
    ont_id=st.integers(min_value=0, max_value=63),
    serial_number=st.from_regex(r'[A-Z]{4}\d{8}', fullmatch=True),
    trace_id=st.uuids().map(str),
    operations=st.lists(operation_result_strategy, min_size=1, max_size=5),
    total_duration_ms=st.floats(min_value=0.1, max_value=10000.0),
    success=st.booleans(),
)

# MigrationPhaseResult aleatorio
migration_phase = st.builds(
    MigrationPhaseResult,
    phase=st.sampled_from(["provision", "deprovision", "reprovision"]),
    phase_number=st.sampled_from([1, 2, 3]),
    start_time=st.floats(min_value=1000000.0, max_value=2000000.0),
    end_time=st.floats(min_value=2000000.0, max_value=3000000.0),
    wall_clock_time_s=st.floats(min_value=0.1, max_value=600.0),
    total_duration_s=st.floats(min_value=0.1, max_value=600.0),
    results=st.lists(deprovision_result, min_size=1, max_size=10),
    success_count=st.integers(min_value=0, max_value=10),
    error_count=st.integers(min_value=0, max_value=10),
)

# Modo de ejecución
valid_mode = st.sampled_from(["provision", "migration"])
invalid_mode = st.text(min_size=1, max_size=20).filter(
    lambda s: s not in ("provision", "migration")
)

# Índices de aprovisionamiento Huawei
huawei_indices = st.builds(
    HuaweiProvisionIndices,
    mgmt_srv_flow_index=st.integers(min_value=1, max_value=10000),
    hsi_bundle_index=st.integers(min_value=1, max_value=10000),
    hsi_sp1_index=st.integers(min_value=1, max_value=10000),
    hsi_sp2_index=st.integers(min_value=1, max_value=10000),
)
```
