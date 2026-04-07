# Documento de Diseño — Web Pro Enhancements

## Visión General

Este documento describe el diseño técnico para la evolución profesional de la interfaz web del OLT Perf Tester. El alcance cubre 14 requerimientos que transforman la herramienta de un SPA básico a una plataforma profesional completa con verificación CLI, gestión persistente de OLTs, monitoreo de salud, ejecuciones programadas, dashboard histórico, autenticación, y más.

### Decisiones Arquitectónicas Clave

1. **Frontend SPA monolítico**: Se mantiene el enfoque de `index.html` único con Vue.js 3 desde CDN (sin build tools). Las librerías adicionales (Chart.js, jsPDF) se cargan desde CDN. Esto preserva la simplicidad de despliegue Docker existente.

2. **Telnet/SSH**: Se usa `asyncssh` para SSH y `telnetlib` (stdlib) para Telnet. Aunque `telnetlib` está deprecado desde Python 3.11, sigue funcional y evita dependencias adicionales para un protocolo simple.

3. **Scheduler**: Se usa `APScheduler` (AsyncIOScheduler) por su soporte nativo de persistencia SQLite y recurrencia (cron, interval, date).

4. **JWT Auth**: Se usa `PyJWT` + `bcrypt` para autenticación. `PyJWT` es más ligero que `python-jose` y suficiente para HS256.

5. **Base de datos**: Se extiende la BD SQLite existente (`data/olt_perf_tester.db`) con nuevas tablas para OLTs, resultados históricos, ejecuciones programadas, alarmas y usuarios.

## Arquitectura

### Diagrama de Arquitectura General

```mermaid
graph TB
    subgraph Frontend["Frontend (index.html SPA)"]
        VueApp["Vue.js 3 App"]
        Router["Vue Router (hash-based)"]
        Sidebar["Sidebar Navigation"]
        DarkMode["Dark Mode Manager"]
        ChartJS["Chart.js (CDN)"]
        JsPDF["jsPDF (CDN)"]
    end

    subgraph Backend["Backend (FastAPI)"]
        API["FastAPI App"]
        AuthMW["JWT Auth Middleware"]
        
        subgraph Routers["API Routers"]
            TestRouter["Test Router"]
            OLTRouter["OLT Management Router"]
            CLIRouter["CLI Verification Router"]
            HealthRouter["Health Monitor Router"]
            SchedulerRouter["Scheduler Router"]
            HistoryRouter["History Router"]
            AlarmRouter["Alarm Router"]
            AuthRouter["Auth Router"]
        end
        
        subgraph Services["Servicios"]
            ProvSvc["ProvisioningService"]
            MigSvc["MigrationService"]
            CLISvc["CLIVerificationService"]
            HealthSvc["HealthMonitorService"]
            SchedSvc["SchedulerService"]
            AlarmSvc["AlarmService"]
            CSVImport["CSVImportService"]
        end
        
        subgraph Persistence["Persistencia SQLite"]
            OLTStore["OLTDeviceStore"]
            HistStore["TestHistoryStore"]
            AlarmStore["AlarmStore"]
            UserStore["UserStore"]
            SchedStore["ScheduledJobStore"]
            OntStore["OntStore (existente)"]
        end
        
        SSE["SSE Event Stream"]
        EventEmitter["EventEmitter"]
    end

    subgraph External["Dispositivos Externos"]
        OLT_HW["Huawei MA5800"]
        OLT_ZTE["ZTE C600"]
    end

    VueApp --> API
    VueApp --> SSE
    API --> AuthMW
    AuthMW --> Routers
    Routers --> Services
    Services --> Persistence
    Services --> EventEmitter
    EventEmitter --> SSE
    CLISvc -->|Telnet/SSH| External
    ProvSvc -->|SNMP| External
    HealthSvc -->|SNMP| External
```

### Diagrama de Navegación UI

```mermaid
graph LR
    subgraph Sidebar["Sidebar Navigation"]
        Nav1["⚙️ Configuración"]
        Nav2["🔍 Consulta ONT"]
        Nav3["🔄 Migración"]
        Nav4["📋 Resultados"]
        Nav5["🖥️ Gestión OLTs"]
        Nav6["✅ Verificación CLI"]
        Nav7["📊 Dashboard"]
        Nav8["⏰ Programador"]
        Nav9["💚 Salud OLT"]
        Nav10["🔔 Alarmas"]
        Nav11["📥 Import CSV"]
    end
    
    Nav1 --> ConfigView["Config + Test Execution"]
    Nav2 --> QueryView["ONT Query"]
    Nav3 --> MigView["Migration Workflow"]
    Nav4 --> ResultsView["Results + PDF Export"]
    Nav5 --> OLTView["CRUD OLT Devices"]
    Nav6 --> CLIView["CLI Verification"]
    Nav7 --> DashView["Historical Dashboard"]
    Nav8 --> SchedView["Scheduled Runs"]
    Nav9 --> HealthView["OLT Health Gauges"]
    Nav10 --> AlarmView["Alarm Panel"]
    Nav11 --> CSVView["CSV Batch Import"]
```

### Flujo de Autenticación

```mermaid
sequenceDiagram
    participant U as Usuario
    participant F as Frontend
    participant A as Auth Router
    participant DB as SQLite

    U->>F: Accede a la app
    F->>F: Verifica token en localStorage
    alt Sin token válido
        F->>U: Muestra login
        U->>F: Ingresa credenciales
        F->>A: POST /api/auth/login
        A->>DB: Busca usuario por username
        A->>A: Verifica bcrypt hash
        alt Credenciales válidas
            A->>F: {token: JWT, expires_in: 28800}
            F->>F: Guarda token en localStorage
            F->>U: Redirige a app
        else Credenciales inválidas
            A->>F: 401 "Credenciales inválidas"
        end
    else Token válido
        F->>U: Muestra app
    end
```

## Componentes e Interfaces

### 1. CLI Verification Service (`olt_perf_tester/web/cli_verify.py`)

```python
@dataclass
class CLIConnectionParams:
    protocol: str          # "telnet" | "ssh"
    host: str
    port: int              # default: 23 (telnet) o 22 (ssh)
    username: str
    password: str
    olt_model: str         # "huawei" | "zte"

@dataclass
class CLIResult:
    success: bool
    output: str            # Salida completa del comando
    error_message: str | None
    execution_time_ms: float

class CLIVerificationService:
    async def execute_command(
        self, params: CLIConnectionParams, command: str
    ) -> CLIResult: ...
    
    async def _connect_telnet(self, params: CLIConnectionParams) -> object: ...
    async def _connect_ssh(self, params: CLIConnectionParams) -> object: ...
```

**Endpoints API:**
- `POST /api/cli/execute` — Ejecuta un comando CLI en la OLT
- `GET /api/cli/commands/{olt_model}` — Lista comandos soportados por modelo

### 2. OLT Device Store (`olt_perf_tester/web/olt_store.py`)

```python
@dataclass
class OLTDevice:
    id: int | None
    name: str              # Nombre descriptivo (único)
    ip_address: str        # IPv4 o hostname
    snmp_community: str
    snmp_port: int
    model: str             # "huawei" | "zte"
    shelf: int
    slot: int
    cli_username: str | None
    cli_password: str | None
    cli_protocol: str | None   # "telnet" | "ssh" | None
    cli_port: int | None
    created_at: str
    updated_at: str

class OLTDeviceStore:
    def __init__(self, db_path: str = "data/olt_perf_tester.db") -> None: ...
    def initialize(self) -> None: ...
    def create(self, device: OLTDevice) -> OLTDevice: ...
    def get_by_id(self, device_id: int) -> OLTDevice | None: ...
    def get_by_name(self, name: str) -> OLTDevice | None: ...
    def list_all(self) -> list[OLTDevice]: ...
    def update(self, device: OLTDevice) -> OLTDevice: ...
    def delete(self, device_id: int) -> bool: ...
    def validate_ip(self, ip: str) -> bool: ...
```

**Endpoints API:**
- `GET /api/olts` — Lista todas las OLTs
- `POST /api/olts` — Crea una OLT
- `PUT /api/olts/{id}` — Actualiza una OLT
- `DELETE /api/olts/{id}` — Elimina una OLT
- `GET /api/olts/{id}` — Obtiene una OLT por ID

### 3. SNMP Operation Log (extensión de `olt_perf_tester/events.py`)

Se agrega un nuevo tipo de evento `snmp_operation` al `EventEmitter` existente. El `SNMPClient` emitirá eventos después de cada operación SET/GET.

```python
# Nuevo evento emitido por SNMPClient
{
    "event": "snmp_operation",
    "data": {
        "timestamp": "2024-01-15T10:30:45.123Z",
        "operation": "SET",          # "SET" | "GET"
        "oid": "1.3.6.1.4.1.2011...",
        "value": "TEST00000001",     # valor enviado (SET) o recibido (GET)
        "success": true,
        "error_code": null,
        "error_message": null,
        "duration_ms": 12.5
    }
}
```

### 4. CSV Import Service (`olt_perf_tester/web/csv_import.py`)

```python
@dataclass
class CSVValidationResult:
    valid: bool
    total_rows: int
    errors: list[dict]        # [{row: int, field: str, message: str}]
    preview: list[dict]       # Primeras 10 filas
    columns_found: list[str]
    optional_columns_present: list[str]

@dataclass
class CSVImportResult:
    total: int
    success_count: int
    error_count: int
    results: list[ProvisionResult]

class CSVImportService:
    def validate(self, csv_content: str) -> CSVValidationResult: ...
    def execute(
        self, csv_content: str, config: TestConfig, emitter: EventEmitter
    ) -> CSVImportResult: ...
```

**Endpoints API:**
- `POST /api/csv/validate` — Valida un CSV sin ejecutar
- `POST /api/csv/import` — Valida y ejecuta el aprovisionamiento batch

### 5. Scheduler Service (`olt_perf_tester/web/scheduler.py`)

```python
@dataclass
class ScheduledJob:
    id: int | None
    name: str
    config: dict              # TestConfigRequest serializado
    schedule_type: str        # "once" | "daily" | "weekly"
    scheduled_at: str         # ISO 8601 datetime
    cron_expression: str | None
    status: str               # "pending" | "running" | "completed" | "failed" | "missed"
    last_run_at: str | None
    result_id: int | None     # FK a test_history
    created_at: str

class SchedulerService:
    def __init__(self, db_path: str) -> None: ...
    def start(self) -> None: ...
    def stop(self) -> None: ...
    def add_job(self, job: ScheduledJob) -> ScheduledJob: ...
    def cancel_job(self, job_id: int) -> bool: ...
    def list_jobs(self) -> list[ScheduledJob]: ...
    def check_missed_jobs(self) -> None: ...
```

**Endpoints API:**
- `GET /api/scheduler/jobs` — Lista ejecuciones programadas
- `POST /api/scheduler/jobs` — Crea una ejecución programada
- `DELETE /api/scheduler/jobs/{id}` — Cancela una ejecución pendiente

### 6. Test History Store (`olt_perf_tester/web/history_store.py`)

```python
@dataclass
class TestHistoryRecord:
    id: int | None
    timestamp: str
    mode: str                 # "provision" | "migration"
    olt_model: str
    olt_host: str
    total_onts: int
    success_count: int
    error_count: int
    wall_clock_time_s: float
    avg_ont_time_ms: float
    concurrency_level: int
    config_json: str          # Configuración completa serializada
    migration_window_s: float | None
    created_at: str

class TestHistoryStore:
    def __init__(self, db_path: str = "data/olt_perf_tester.db") -> None: ...
    def initialize(self) -> None: ...
    def save(self, record: TestHistoryRecord) -> TestHistoryRecord: ...
    def get_by_id(self, record_id: int) -> TestHistoryRecord | None: ...
    def list_recent(self, limit: int = 50) -> list[TestHistoryRecord]: ...
    def filter(
        self, olt_model: str | None, mode: str | None,
        date_from: str | None, date_to: str | None
    ) -> list[TestHistoryRecord]: ...
```

**Endpoints API:**
- `GET /api/history` — Lista resultados históricos (con filtros)
- `GET /api/history/{id}` — Detalle de una ejecución
- `GET /api/history/chart-data` — Datos formateados para Chart.js

### 7. Health Monitor Service (`olt_perf_tester/web/health_monitor.py`)

```python
@dataclass
class HealthMetrics:
    cpu_percent: float | None
    memory_percent: float | None
    temperature_celsius: float | None
    timestamp: str
    errors: dict[str, str]    # {metric_name: error_message}

# OIDs por modelo
HEALTH_OIDS = {
    "huawei": {
        "cpu": "1.3.6.1.4.1.2011.6.3.4.1.2",
        "memory": "1.3.6.1.4.1.2011.6.3.4.1.3",
        "temperature": "1.3.6.1.4.1.2011.6.3.4.1.4",
    },
    "zte": {
        "cpu": "1.3.6.1.4.1.3902.1082.500.1.2.1.1.7",
        "memory": "1.3.6.1.4.1.3902.1082.500.1.2.1.1.8",
        "temperature": "1.3.6.1.4.1.3902.1082.500.1.2.1.1.9",
    },
}

class HealthMonitorService:
    def __init__(self, snmp_client: SNMPClient, olt_model: str) -> None: ...
    def get_health(self) -> HealthMetrics: ...
```

**Endpoints API:**
- `GET /api/health/{olt_id}` — Métricas de salud de una OLT

### 8. Alarm Service (`olt_perf_tester/web/alarm_service.py`)

```python
@dataclass
class Alarm:
    id: int | None
    severity: str             # "error" | "warning" | "info"
    message: str
    detail: str | None
    source: str               # "provision" | "migration" | "health" | "scheduler"
    read: bool
    created_at: str

class AlarmService:
    def __init__(self, db_path: str) -> None: ...
    def create_alarm(self, alarm: Alarm) -> Alarm: ...
    def list_alarms(self, unread_only: bool = False) -> list[Alarm]: ...
    def mark_read(self, alarm_id: int) -> bool: ...
    def get_unread_count(self) -> int: ...
```

**Endpoints API:**
- `GET /api/alarms` — Lista alarmas (filtro `?unread=true`)
- `PUT /api/alarms/{id}/read` — Marca alarma como leída
- `GET /api/alarms/count` — Número de alarmas no leídas

### 9. Auth Service (`olt_perf_tester/web/auth.py`)

```python
@dataclass
class User:
    id: int | None
    username: str
    password_hash: str
    created_at: str

class AuthService:
    def __init__(self, db_path: str, secret_key: str) -> None: ...
    def create_user(self, username: str, password: str) -> User: ...
    def authenticate(self, username: str, password: str) -> str | None: ...
    def verify_token(self, token: str) -> dict | None: ...
    def invalidate_token(self, token: str) -> None: ...
```

**Endpoints API:**
- `POST /api/auth/login` — Login, retorna JWT
- `POST /api/auth/logout` — Invalida token
- `POST /api/auth/users` — Crea usuario (admin)

### 10. Multi-OLT Parallel Testing (extensión de `routes.py`)

```python
class MultiOLTTestRequest(BaseModel):
    olt_ids: list[int]        # IDs de OLTs del Gestor_OLT
    config: TestConfigRequest # Configuración base (se sobreescribe IP/modelo por OLT)

# Ejecuta en threads independientes por OLT
# Cada thread tiene su propio EventEmitter
# SSE envía eventos con prefijo olt_id para separar progreso
```

**Endpoints API:**
- `POST /api/test/multi` — Inicia prueba multi-OLT
- `GET /api/test/multi/status` — Estado de cada OLT

### 11. PDF Export (lado cliente)

Se implementa en el frontend usando jsPDF desde CDN. No requiere endpoint backend.

```javascript
function exportPDF(results) {
    const doc = new jsPDF();
    // Encabezado con fecha y configuración
    // Métricas resumen
    // Tabla detallada de resultados
    // Para migración: métricas de 3 fases + Migration Window
    doc.save('olt_test_report.pdf');
}
```

### 12. Dark Mode (lado cliente)

Se implementa con CSS custom properties y toggle en localStorage.

```javascript
// Toggle dark mode
function toggleDarkMode() {
    const isDark = document.documentElement.classList.toggle('dark');
    localStorage.setItem('darkMode', isDark);
}
// Restaurar al cargar
const saved = localStorage.getItem('darkMode');
if (saved === 'true') document.documentElement.classList.add('dark');
```


## Modelos de Datos

### Esquema SQLite — Nuevas Tablas

```sql
-- Tabla de dispositivos OLT (Req 3)
CREATE TABLE IF NOT EXISTS olt_devices (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    ip_address TEXT NOT NULL,
    snmp_community TEXT NOT NULL DEFAULT 'public',
    snmp_port INTEGER NOT NULL DEFAULT 161,
    model TEXT NOT NULL CHECK(model IN ('huawei', 'zte')),
    shelf INTEGER NOT NULL DEFAULT 0,
    slot INTEGER NOT NULL DEFAULT 0,
    cli_username TEXT,
    cli_password TEXT,
    cli_protocol TEXT CHECK(cli_protocol IN ('telnet', 'ssh', NULL)),
    cli_port INTEGER,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Tabla de historial de pruebas (Req 7)
CREATE TABLE IF NOT EXISTS test_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp TEXT NOT NULL,
    mode TEXT NOT NULL,
    olt_model TEXT NOT NULL,
    olt_host TEXT NOT NULL,
    total_onts INTEGER NOT NULL,
    success_count INTEGER NOT NULL,
    error_count INTEGER NOT NULL,
    wall_clock_time_s REAL NOT NULL,
    avg_ont_time_ms REAL NOT NULL,
    concurrency_level INTEGER NOT NULL DEFAULT 1,
    config_json TEXT NOT NULL,
    migration_window_s REAL,
    console_report TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Tabla de ejecuciones programadas (Req 6)
CREATE TABLE IF NOT EXISTS scheduled_jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    config_json TEXT NOT NULL,
    schedule_type TEXT NOT NULL CHECK(schedule_type IN ('once', 'daily', 'weekly')),
    scheduled_at TEXT NOT NULL,
    cron_expression TEXT,
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK(status IN ('pending', 'running', 'completed', 'failed', 'missed')),
    last_run_at TEXT,
    result_id INTEGER REFERENCES test_history(id),
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Tabla de alarmas (Req 10)
CREATE TABLE IF NOT EXISTS alarms (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    severity TEXT NOT NULL CHECK(severity IN ('error', 'warning', 'info')),
    message TEXT NOT NULL,
    detail TEXT,
    source TEXT NOT NULL,
    read INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Tabla de usuarios (Req 11)
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Tabla de tokens invalidados (Req 11)
CREATE TABLE IF NOT EXISTS revoked_tokens (
    token_jti TEXT PRIMARY KEY,
    revoked_at TEXT NOT NULL DEFAULT (datetime('now'))
);
```

### Diagrama Entidad-Relación

```mermaid
erDiagram
    olt_devices {
        int id PK
        text name UK
        text ip_address
        text snmp_community
        int snmp_port
        text model
        int shelf
        int slot
        text cli_username
        text cli_password
        text cli_protocol
        int cli_port
    }

    test_history {
        int id PK
        text timestamp
        text mode
        text olt_model
        text olt_host
        int total_onts
        int success_count
        int error_count
        real wall_clock_time_s
        real avg_ont_time_ms
        int concurrency_level
        text config_json
        real migration_window_s
    }

    scheduled_jobs {
        int id PK
        text name
        text config_json
        text schedule_type
        text scheduled_at
        text status
        int result_id FK
    }

    alarms {
        int id PK
        text severity
        text message
        text source
        int read
    }

    users {
        int id PK
        text username UK
        text password_hash
    }

    ont_records {
        int id PK
        text serial_number
        int pon_port
        int ont_id
        text olt_host
        text status
    }

    scheduled_jobs ||--o| test_history : "result_id"
```

### Modelos Pydantic (Request/Response)

```python
# OLT Device
class OLTDeviceRequest(BaseModel):
    name: str
    ip_address: str
    snmp_community: str = "public"
    snmp_port: int = 161
    model: str  # "huawei" | "zte"
    shelf: int = 0
    slot: int = 0
    cli_username: str | None = None
    cli_password: str | None = None
    cli_protocol: str | None = None
    cli_port: int | None = None

# CLI Verification
class CLIExecuteRequest(BaseModel):
    olt_id: int | None = None  # Si se usa OLT guardada
    protocol: str              # "telnet" | "ssh"
    host: str
    port: int = 23
    username: str
    password: str
    command: str
    olt_model: str

# CSV Import
class CSVImportRequest(BaseModel):
    olt_id: int                # OLT destino
    # El archivo CSV se envía como multipart

# Scheduled Job
class ScheduledJobRequest(BaseModel):
    name: str
    config: TestConfigRequest
    schedule_type: str         # "once" | "daily" | "weekly"
    scheduled_at: str          # ISO 8601

# Auth
class LoginRequest(BaseModel):
    username: str
    password: str

class LoginResponse(BaseModel):
    token: str
    expires_in: int            # segundos (28800 = 8h)

# Multi-OLT
class MultiOLTRequest(BaseModel):
    olt_ids: list[int]
    config: TestConfigRequest
```

### Dependencias Nuevas (requirements.txt)

```
asyncssh>=2.14.0
apscheduler>=3.10.0
PyJWT>=2.8.0
bcrypt>=4.1.0
```


## Propiedades de Correctitud

*Una propiedad es una característica o comportamiento que debe mantenerse verdadero en todas las ejecuciones válidas de un sistema — esencialmente, una declaración formal sobre lo que el sistema debe hacer. Las propiedades sirven como puente entre especificaciones legibles por humanos y garantías de correctitud verificables por máquina.*

### Propiedad 1: Selección de protocolo CLI

*Para cualquier* conjunto de parámetros de conexión CLI con protocolo "telnet" o "ssh", el CLIVerificationService debe intentar la conexión usando exactamente el protocolo especificado (Telnet en puerto por defecto 23, SSH en puerto por defecto 22) y no el otro.

**Valida: Requerimiento 1.1**

### Propiedad 2: Clasificación y propagación de errores CLI

*Para cualquier* fallo de conexión CLI (timeout, autenticación fallida, conexión rechazada, error de equipo), el CLIResult debe contener `success=False`, un `error_message` no vacío que incluya el tipo de fallo específico, y cuando el error proviene del equipo, el mensaje original del equipo debe estar presente en `error_message`.

**Valida: Requerimientos 1.5, 1.6**

### Propiedad 3: Round-trip del OLT Device Store

*Para cualquier* OLTDevice válido con campos arbitrarios (nombre, IP, comunidad SNMP, puerto, modelo, shelf, slot, credenciales CLI opcionales), al crear el dispositivo en el store y luego recuperarlo por ID, todos los campos deben ser idénticos al original.

**Valida: Requerimientos 3.1, 3.2**

### Propiedad 4: Validación de dirección IP/hostname

*Para cualquier* string, la función `validate_ip` del Gestor_OLT debe retornar `True` si y solo si el string es una dirección IPv4 válida (4 octetos 0-255) o un hostname válido (comienza con letra, contiene solo alfanuméricos y guiones).

**Valida: Requerimiento 3.7**

### Propiedad 5: Unicidad de nombre de OLT

*Para cualquier* par de OLTDevices con el mismo nombre descriptivo, el segundo intento de creación debe fallar con un error de unicidad, y la base de datos debe contener exactamente un registro con ese nombre.

**Valida: Requerimiento 3.8**

### Propiedad 6: Completitud de eventos SNMP

*Para cualquier* operación SNMP (SET o GET) ejecutada por el SNMPClient, el evento `snmp_operation` emitido debe contener: timestamp (ISO 8601), tipo de operación ("SET"/"GET"), OID afectado, valor (enviado o recibido), y resultado (success boolean). Adicionalmente, si `success=False`, el evento debe incluir `error_code` y `error_message` no nulos.

**Valida: Requerimientos 4.2, 4.3, 4.4**

### Propiedad 7: Validación de columnas CSV

*Para cualquier* contenido CSV, si le faltan una o más de las columnas requeridas (serial_number, pon_port, ont_id, shelf, slot), la validación debe retornar `valid=False` con la lista de columnas faltantes. Si todas las columnas requeridas están presentes, la validación estructural debe pasar.

**Valida: Requerimiento 5.1**

### Propiedad 8: Vista previa CSV

*Para cualquier* CSV válido con N filas de datos (N ≥ 1), la vista previa debe contener exactamente `min(10, N)` filas y el campo `total_rows` debe ser igual a N.

**Valida: Requerimiento 5.2**

### Propiedad 9: Validación de filas CSV

*Para cualquier* CSV con filas que contengan datos inválidos (serial_number duplicado dentro del CSV, ont_id fuera del rango 0-127, campos requeridos vacíos), la validación debe retornar `valid=False` con errores específicos por fila indicando el campo y el tipo de error, y el archivo no debe ser procesado.

**Valida: Requerimiento 5.4**

### Propiedad 10: Valores por defecto CSV

*Para cualquier* CSV válido que no contenga columnas opcionales (line_profile, service_profile, mgmt_vlan, hsi_vlan, description), los OntParams generados deben usar los valores por defecto de la configuración activa para cada campo opcional ausente.

**Valida: Requerimiento 5.6**

### Propiedad 11: Round-trip de ejecuciones programadas

*Para cualquier* ScheduledJob válido con nombre, configuración, tipo de recurrencia y fecha de inicio, al crearlo en el store y recuperarlo, todos los campos deben ser idénticos al original y el estado debe ser "pending".

**Valida: Requerimiento 6.1**

### Propiedad 12: Datos de gráficos históricos

*Para cualquier* conjunto de N registros de TestHistory (1 ≤ N ≤ 50), el endpoint de chart-data debe retornar exactamente N puntos de datos, cada uno conteniendo: timestamp, avg_ont_time_ms, success_count, y error_count, ordenados cronológicamente.

**Valida: Requerimientos 7.1, 7.2, 7.3**

### Propiedad 13: Filtrado de historial

*Para cualquier* conjunto de registros de TestHistory y combinación de filtros (olt_model, mode, date_from, date_to), todos los registros retornados deben satisfacer todos los filtros aplicados simultáneamente, y ningún registro que satisfaga los filtros debe ser omitido.

**Valida: Requerimiento 7.5**

### Propiedad 14: Clasificación de umbrales de salud

*Para cualquier* valor de porcentaje (0-100), la función de clasificación de umbral debe retornar: "green" si 0 ≤ valor ≤ 60, "yellow" si 61 ≤ valor ≤ 80, "red" si 81 ≤ valor ≤ 100.

**Valida: Requerimiento 8.3**

### Propiedad 15: Manejo de fallos SNMP de salud

*Para cualquier* métrica de salud (CPU, memoria, temperatura) donde la consulta SNMP falla, el HealthMetrics resultante debe tener `None` para esa métrica y una entrada en el diccionario `errors` con el nombre de la métrica como clave y el mensaje de error como valor.

**Valida: Requerimiento 8.4**

### Propiedad 16: Aislamiento de fallos multi-OLT

*Para cualquier* conjunto de N OLTs (N ≥ 2) donde una o más OLTs fallan durante la prueba, el resultado final debe contener exactamente N entradas (una por OLT), las OLTs exitosas deben tener resultados completos, y las OLTs fallidas deben tener el error reportado sin afectar los resultados de las demás.

**Valida: Requerimientos 9.2, 9.4, 9.5**

### Propiedad 17: Generación de alarmas por fallo

*Para cualquier* operación de aprovisionamiento o migración que falle (success=False), el AlarmService debe crear una alarma con severity="error", un message que contenga el detalle del error, y source correspondiente al tipo de operación.

**Valida: Requerimiento 10.1**

### Propiedad 18: Umbral de alarma por tasa de errores

*Para cualquier* resultado de ejecución donde `error_count / total_onts > 0.10`, el AlarmService debe generar una alarma con severity="warning". Si `error_count / total_onts ≤ 0.10`, no se debe generar alarma de umbral.

**Valida: Requerimiento 10.2**

### Propiedad 19: Round-trip de alarmas y marcado como leída

*Para cualquier* alarma creada en el store, al recuperarla debe tener `read=False`. Después de marcarla como leída, `read` debe ser `True`, y el conteo de no leídas debe decrementarse en exactamente 1.

**Valida: Requerimientos 10.4, 10.5**

### Propiedad 20: Rechazo de acceso no autenticado

*Para cualquier* endpoint protegido de la API, una solicitud sin token JWT o con un token inválido debe retornar HTTP 401.

**Valida: Requerimiento 11.1**

### Propiedad 21: Creación de JWT con expiración correcta

*Para cualquier* par de credenciales válidas (username, password), el endpoint de login debe retornar un token JWT cuyo claim `exp` sea exactamente 8 horas (28800 segundos) después del momento de emisión.

**Valida: Requerimiento 11.2**

### Propiedad 22: Uniformidad de errores de autenticación

*Para cualquier* combinación de credenciales inválidas (usuario inexistente, contraseña incorrecta, ambos incorrectos), el endpoint de login debe retornar el mismo mensaje de error "Credenciales inválidas" y el mismo código HTTP 401, sin revelar cuál campo es incorrecto.

**Valida: Requerimiento 11.3**

### Propiedad 23: Hashing seguro de contraseñas

*Para cualquier* usuario creado con una contraseña en texto plano, el campo `password_hash` almacenado debe ser un hash bcrypt válido (prefijo `$2b$`), la contraseña original no debe aparecer en el hash, y `bcrypt.checkpw(password, password_hash)` debe retornar `True`.

**Valida: Requerimiento 11.4**

### Propiedad 24: Descripciones de endpoints en español

*Para cualquier* endpoint registrado en la aplicación FastAPI, el esquema OpenAPI debe contener una descripción no vacía para ese endpoint.

**Valida: Requerimiento 12.2**

## Manejo de Errores

### Estrategia General

| Capa | Tipo de Error | Manejo |
|------|--------------|--------|
| CLI Verification | Timeout conexión | Retorna CLIResult con error_message descriptivo, timeout configurable (30s default) |
| CLI Verification | Auth fallida | Retorna CLIResult con tipo "authentication_failed" |
| CLI Verification | Conexión rechazada | Retorna CLIResult con tipo "connection_refused" |
| OLT Store | DB no disponible | Modo degradado: log warning, operaciones CRUD retornan error 503 |
| OLT Store | Nombre duplicado | HTTP 409 Conflict con mensaje descriptivo |
| OLT Store | IP inválida | HTTP 422 con detalle de validación |
| CSV Import | Columnas faltantes | HTTP 422 con lista de columnas faltantes |
| CSV Import | Datos inválidos | HTTP 422 con errores por fila (no procesa) |
| SNMP Operations | Timeout | Evento snmp_operation con success=false, alarma si es recurrente |
| SNMP Operations | Error OLT | Evento snmp_operation con error_code del equipo |
| Scheduler | Job falla | Status="failed", alarma generada, resultado parcial guardado |
| Scheduler | Job perdido | Status="missed" al reiniciar, alarma informativa |
| Health Monitor | SNMP falla | Métrica individual = None, indicador "no disponible" |
| Multi-OLT | OLT individual falla | Continúa con las demás, error reportado en resultado de esa OLT |
| Auth | Token expirado | HTTP 401, frontend redirige a login |
| Auth | Token inválido | HTTP 401, no revela razón específica |
| PDF Export | Error generación | Catch en frontend, muestra toast de error |

### Códigos HTTP

- `200` — Operación exitosa
- `201` — Recurso creado (OLT, usuario, job)
- `401` — No autenticado / token inválido
- `404` — Recurso no encontrado
- `409` — Conflicto (nombre duplicado, prueba en curso)
- `422` — Validación fallida (CSV, parámetros)
- `500` — Error interno del servidor
- `502` — Error de conexión con OLT (SNMP/CLI)
- `503` — Servicio no disponible (DB degradada)

## Estrategia de Testing

### Enfoque Dual

Se utiliza un enfoque complementario de tests unitarios y tests basados en propiedades:

- **Tests unitarios**: Verifican ejemplos específicos, edge cases y condiciones de error concretas.
- **Tests de propiedades**: Verifican propiedades universales que deben cumplirse para todas las entradas válidas.

### Librería de Property-Based Testing

Se usa **Hypothesis** (ya presente en el proyecto) para los tests de propiedades. Cada test de propiedad debe:
- Ejecutar un mínimo de **100 iteraciones**
- Incluir un comentario de referencia al diseño con formato: `# Feature: web-pro-enhancements, Property {N}: {título}`
- Implementar exactamente **una propiedad por test**

### Tests Unitarios

Los tests unitarios cubren:
- Ejemplos específicos de comandos CLI soportados por modelo (Reqs 1.2, 1.3)
- Eventos SSE con tipo `snmp_operation` (Req 4.5)
- Columnas opcionales CSV aceptadas (Req 5.5)
- Resultados de ejecuciones programadas almacenados (Req 6.4)
- Cancelación de jobs pendientes (Req 6.5)
- Detalle de ejecución histórica (Req 7.4)
- OIDs de salud por modelo (Reqs 8.1, 8.2)
- Token JWT expirado rechazado (Req 11.5)
- Logout invalida token (Req 11.6)
- Endpoint /docs accesible (Req 12.1)
- Agrupación de endpoints por categoría (Req 12.3)

### Tests de Propiedades (Hypothesis)

Cada propiedad del diseño se implementa como un test Hypothesis individual:

| Propiedad | Generadores Hypothesis |
|-----------|----------------------|
| P1: Selección protocolo CLI | `st.sampled_from(["telnet", "ssh"])`, `st.text()` para host |
| P2: Errores CLI | `st.sampled_from(["timeout", "auth_failed", "refused"])` |
| P3: OLT Store round-trip | `st.text(min_size=1)` para nombre, `st.ip_addresses()` para IP |
| P4: Validación IP | `st.text()` para strings arbitrarios |
| P5: Unicidad nombre | `st.text(min_size=1)` para nombre compartido |
| P6: Eventos SNMP | `st.sampled_from(["SET", "GET"])`, `st.text()` para OID |
| P7: Columnas CSV | `st.lists(st.sampled_from(required_cols))` para subconjuntos |
| P8: Preview CSV | `st.integers(min_value=1, max_value=1000)` para N filas |
| P9: Validación filas CSV | Generadores de filas con datos inválidos |
| P10: Defaults CSV | `st.fixed_dictionaries()` para config, CSV sin opcionales |
| P11: Scheduled job round-trip | Generadores de ScheduledJob |
| P12: Chart data | `st.lists(st.builds(TestHistoryRecord))` |
| P13: Filtrado historial | Generadores de filtros + registros |
| P14: Umbrales salud | `st.floats(min_value=0, max_value=100)` |
| P15: Fallos SNMP salud | `st.sampled_from(["cpu", "memory", "temperature"])` |
| P16: Aislamiento multi-OLT | `st.lists(st.booleans())` para éxito/fallo por OLT |
| P17: Alarmas por fallo | Generadores de OperationResult con success=False |
| P18: Umbral alarma | `st.integers()` para error_count y total |
| P19: Alarmas round-trip | Generadores de Alarm |
| P20: Rechazo no autenticado | `st.text()` para tokens inválidos |
| P21: JWT expiración | `st.text(min_size=1)` para username/password |
| P22: Error uniforme auth | `st.sampled_from()` para tipos de credenciales inválidas |
| P23: Hashing bcrypt | `st.text(min_size=1, max_size=72)` para passwords |
| P24: Descripciones API | Introspección del esquema OpenAPI |

### Estructura de Archivos de Test

```
tests/
├── test_cli_verify.py              # Unit tests CLI
├── test_property_cli_verify.py     # Property tests CLI (P1, P2)
├── test_olt_device_store.py        # Unit tests OLT store
├── test_property_olt_store.py      # Property tests OLT store (P3, P4, P5)
├── test_property_snmp_events.py    # Property tests SNMP events (P6)
├── test_csv_import.py              # Unit tests CSV
├── test_property_csv_import.py     # Property tests CSV (P7, P8, P9, P10)
├── test_scheduler.py               # Unit tests scheduler
├── test_property_scheduler.py      # Property tests scheduler (P11)
├── test_history_store.py           # Unit tests history
├── test_property_history.py        # Property tests history (P12, P13)
├── test_health_monitor.py          # Unit tests health
├── test_property_health.py         # Property tests health (P14, P15)
├── test_multi_olt.py               # Unit tests multi-OLT
├── test_property_multi_olt.py      # Property tests multi-OLT (P16)
├── test_alarm_service.py           # Unit tests alarmas
├── test_property_alarms.py         # Property tests alarmas (P17, P18, P19)
├── test_auth.py                    # Unit tests auth
├── test_property_auth.py           # Property tests auth (P20, P21, P22, P23)
├── test_property_api_docs.py       # Property tests API docs (P24)
```

