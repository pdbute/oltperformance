# Documento de Diseño — OLT Web Enhancements

## Visión General

Este documento describe el diseño técnico para cinco mejoras a la interfaz web del OLT Perf Tester:

1. **Botón Home** en vistas de error y reporte para volver a la configuración sin recargar la página.
2. **CSV con detalle extendido** que incluye serial number, perfiles y VLANs por ONT.
3. **Consulta de ONT por serial number** vía SNMP GET contra OLTs Huawei MA5800 y ZTE C600.
4. **Migración en dos pasos separados** con carga de CSV intermedia entre aprovisionamiento y migración.
5. **ONT Store (SQLite)** para persistir ONTs aprovisionadas entre sesiones y pasos de migración.

Las mejoras se integran en la arquitectura existente: backend FastAPI (`olt_perf_tester/web/`), frontend Vue.js SPA (`index.html`), motores SNMP (`engines/`), y servicio de migración (`service.py`).

## Arquitectura

### Diagrama de Componentes

```mermaid
graph TB
    subgraph Frontend["Frontend (Vue.js SPA)"]
        ConfigView["Vista Configuración"]
        ProgressView["Vista Progreso"]
        ResultsView["Vista Resultados"]
        OntQueryPanel["Panel Consulta ONT"]
        MigStep2Upload["Upload CSV Paso 2"]
        HomeButton["Botón Volver al Inicio"]
    end

    subgraph Backend["Backend (FastAPI)"]
        Routes["routes.py"]
        OntQueryRoute["GET /api/ont/query"]
        MigStep2Route["POST /api/migration/step2"]
        OntStoreRoute["GET /api/ont/store"]
        CSVExporter["CSV Exporter (extendido)"]
    end

    subgraph Services["Servicios"]
        OntQueryService["ONT Query Service"]
        MigrationOrch["Migration Orchestrator"]
        ProvService["Provisioning Service"]
    end

    subgraph Persistence["Persistencia"]
        OntStore["ONT Store (SQLite)"]
        DB[(data/olt_perf_tester.db)]
    end

    subgraph SNMP["SNMP Layer"]
        SNMPClient["SNMP Client"]
        HuaweiEngine["Huawei Engine"]
        ZteEngine["ZTE Engine"]
    end

    ConfigView --> Routes
    OntQueryPanel --> OntQueryRoute
    MigStep2Upload --> MigStep2Route
    ResultsView --> CSVExporter
    HomeButton --> ConfigView

    OntQueryRoute --> OntQueryService
    MigStep2Route --> MigrationOrch
    Routes --> ProvService
    Routes --> MigrationOrch

    OntQueryService --> SNMPClient
    MigrationOrch --> ProvService
    MigrationOrch --> OntStore
    ProvService --> HuaweiEngine
    ProvService --> ZteEngine

    OntStore --> DB
    OntStoreRoute --> OntStore
```

### Flujo de Migración en Dos Pasos

```mermaid
sequenceDiagram
    participant U as Usuario
    participant FE as Frontend
    participant BE as Backend
    participant Store as ONT Store
    participant OLT as OLT (SNMP)

    Note over U,OLT: Paso 1: Aprovisionamiento
    U->>FE: Selecciona "Migración en Dos Pasos" → Paso 1
    FE->>BE: POST /api/test {mode: "migration_step1"}
    BE->>OLT: Aprovisionar ONTs (SNMP SET)
    OLT-->>BE: Resultados
    BE->>Store: INSERT ONTs con estado "provisioned"
    BE-->>FE: Resultados + CSV descargable

    Note over U,OLT: Paso 2: Migración
    U->>FE: Selecciona Paso 2, carga CSV
    FE->>BE: POST /api/migration/step2 (CSV multipart)
    BE->>Store: Validar serial_numbers existen
    BE->>OLT: Desaprovisionar ONTs (SNMP SET)
    BE->>Store: UPDATE estado → "deprovisioned"
    BE->>OLT: Re-aprovisionar ONTs (SNMP SET)
    BE->>Store: UPDATE estado → "reprovisioned"
    BE-->>FE: Reporte de migración
```


## Componentes e Interfaces

### 1. Botón Home (Frontend)

Cambio exclusivamente en `olt_perf_tester/web/static/index.html`. Se agrega un botón "Volver al Inicio" en tres ubicaciones:

- **Vista de resultados** (`view === 'results'`): junto al botón "Nueva Prueba" existente.
- **Vista de resultados con error** (`resultError`): como acción principal.
- **Vista de progreso cuando la prueba finalizó con error** (`!running && errorCount > 0`): junto al botón existente "Volver a Configuración".

El botón invoca la función `goHome()` que:
1. Cierra la conexión SSE si está activa.
2. Reinicia el estado completo: `results`, `resultError`, `errorMsg`, `eventLog`, progreso.
3. Cambia `view` a `'config'`.

La función `newTest()` existente ya hace algo similar pero no limpia todos los estados. `goHome()` será más exhaustiva.

### 2. CSV Exporter Extendido

Modificación en `olt_perf_tester/web/routes.py` (funciones `_write_provision_csv` y `_write_migration_csv`).

#### Provision CSV — Columnas nuevas

| Columna existente | Columna nueva |
|---|---|
| pon_port | serial_number |
| ont_id | line_profile |
| total_ms | service_profile |
| status | mgmt_vlan |
| | mgmt_user_vlan |
| | hsi_vlan |
| | hsi_user_vlan |

Para obtener los datos de configuración, se necesita acceso a los `OntParams` originales. Se almacenarán en `TestState` como `_ont_params_by_key: dict[tuple[int, int], OntParams]` indexado por `(pon_port, ont_id)`.

#### Migration CSV — Columnas nuevas

Se agregan: `line_profile`, `service_profile`, `mgmt_vlan`, `hsi_vlan` a las columnas existentes.

#### Manejo de datos no disponibles

Si los `OntParams` no están disponibles para una ONT (caso degradado), las columnas de configuración se escriben como cadenas vacías `""`.

### 3. ONT Query Service

Nuevo módulo: `olt_perf_tester/web/ont_query.py`

#### Endpoint

```
GET /api/ont/query?serial_number=HWTC12345678&olt_host=10.0.0.1&snmp_community=public&snmp_port=161&olt_model=huawei&shelf=0&slot=0&pon_port=0
```

#### Interfaz del servicio

```python
@dataclass
class OntQueryResult:
    """Resultado de la consulta de una ONT."""
    found: bool
    serial_number: str
    olt_model: str
    # Datos de la tabla ONT
    ont_info: dict[str, Any]  # authMethod, linePrf, srvPrf, desc, rowStatus, etc.
    # Service ports configurados
    service_ports: list[dict[str, Any]]  # VLANs, GEM ports, etc.

class OntQueryService:
    """Servicio de consulta de ONT por serial number vía SNMP GET."""

    def __init__(self, snmp_client: SNMPClient) -> None: ...

    def query_huawei(self, shelf: int, slot: int, pon_port: int,
                     ont_id: int) -> OntQueryResult: ...

    def query_zte(self, shelf: int, slot: int, pon_port: int,
                  ont_id: int) -> OntQueryResult: ...
```

#### OIDs para consulta Huawei

Tabla `hwGponDeviceOntConfigInfoTable` (base: `1.3.6.1.4.1.2011.6.128.1.1.2.43.1`):

| Campo | OID Columna | Descripción |
|---|---|---|
| authMethod | .2 | Método de autenticación (1=sn) |
| sn | .3 | Serial number en hex |
| mgntMode | .6 | Modo de gestión (1=omci) |
| linePrfName | .7 | Nombre del perfil de línea |
| srvPrfName | .8 | Nombre del perfil de servicio |
| despt | .9 | Descripción |
| rowStatus | .10 | Estado de la fila (4=createAndGo, 1=active) |

Sufijo del OID: `{ifIndex}.{ontId}` donde `ifIndex = huawei_if_index(shelf, slot, pon_port)`.

Tabla `hwExtSrvFlowTable` (base: `1.3.6.1.4.1.2011.5.14.5.2.1`):

Para obtener service ports, se necesita conocer los `extSrvFlowIndex` asignados. Como estos son auto-asignados por la OLT, la consulta requiere iterar sobre un rango de índices conocidos o usar SNMP GETNEXT/WALK. En esta versión inicial, el servicio intentará leer un rango limitado de índices (1..20) filtrando por shelf/slot/port/ontId en las columnas .2/.3/.4/.5.

| Campo | OID Columna | Descripción |
|---|---|---|
| para1 (shelf) | .2 | Shelf |
| para2 (slot) | .3 | Slot |
| para3 (port) | .4 | Puerto PON |
| para4 (ontId) | .5 | ONT ID |
| para5 (gemPort) | .6 | GEM Port |
| vlanId | .8 | VLAN ID |
| multiServiceUserPara | .12 | User VLAN |
| tagTransform | .18 | Transformación de tag |
| rowStatus | .15 | Estado |

#### OIDs para consulta ZTE

Tabla `ZxAnGponSrvOnuMgmtTable` (base: `1.3.6.1.4.1.3902.1082.500.10.2.3.3.1`):

| Campo | OID Columna | Descripción |
|---|---|---|
| typeName | .1 | Tipo de ONU |
| desc | .3 | Descripción |
| regMode | .5 | Modo de registro (1=regModeSn) |
| sn | .6 | Serial number en hex |
| rowStatus | .50 | Estado de la fila |

Sufijo del OID: `{ifIndex}.{onuIndex}` donde `ifIndex = zte_if_index(shelf, slot, pon_port)`.

Tabla `ZxAnSrvPortConfTable` (base: `1.3.6.1.4.1.3902.1082.110.5.2.2.1`):

Para service ports ZTE, los índices son determinísticos: `zte_srv_port_index(ont_id, srv_port_id)` con `srv_port_id` en {1, 2} (HSI y Management).

| Campo | OID Columna | Descripción |
|---|---|---|
| desc | .1 | Descripción del service port |
| adminStatus | .2 | Estado administrativo |
| serviceMode | .4 | Modo de servicio |
| brgIfId | .5 | Bridge interface ID |
| userVid | .8 | User VLAN |
| cVid | .18 | Customer VLAN |
| rowStatus | .50 | Estado |

#### Resolución de ONT ID a partir de Serial Number

El serial number no es un índice directo de las tablas SNMP. Para encontrar el `ont_id` correspondiente a un serial number dado, el servicio necesita:

1. Iterar sobre los `ont_id` posibles (0..127) en el puerto PON especificado.
2. Para cada `ont_id`, hacer SNMP GET del campo `sn` (columna .3 en Huawei, .6 en ZTE).
3. Comparar el valor retornado con el serial number buscado.
4. Si se encuentra coincidencia, usar ese `ont_id` para consultar el resto de la configuración.

Optimización: se puede hacer un batch de GETs (hasta 10 OIDs por request) para reducir el número de roundtrips SNMP.

### 4. Migración en Dos Pasos

#### Cambios en el Frontend

El selector de modo se extiende con una tercera opción:

```javascript
config.mode: "provision" | "migration" | "migration_two_step"
```

Cuando `mode === "migration_two_step"`, se muestran dos sub-opciones:
- **Paso 1**: Botón "Iniciar Aprovisionamiento" → `POST /api/test {mode: "migration_step1"}`
- **Paso 2**: Formulario de carga CSV + Botón "Iniciar Migración" → `POST /api/migration/step2`

#### Cambios en el Backend

**Nuevo modo en `TestConfigRequest`**: Se agrega `"migration_step1"` como modo válido.

**Nuevo endpoint `POST /api/migration/step2`**:
- Acepta `multipart/form-data` con el archivo CSV.
- Valida que el CSV contenga las columnas requeridas: `serial_number`, `pon_port`, `ont_id`.
- Valida que todos los serial numbers existan en el ONT Store.
- Ejecuta desaprovisionamiento + re-aprovisionamiento secuencialmente.
- Retorna el reporte de migración.

**Cambios en `_run_test_background`**: Cuando `mode === "migration_step1"`:
1. Ejecuta solo la fase de aprovisionamiento (como `provision`).
2. Al completar, inserta los resultados en el ONT Store.
3. Retorna un `TestReport` normal.

### 5. ONT Store (SQLite)

Nuevo módulo: `olt_perf_tester/store.py`

#### Esquema de la tabla

```sql
CREATE TABLE IF NOT EXISTS ont_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    serial_number TEXT NOT NULL,
    pon_port INTEGER NOT NULL,
    ont_id INTEGER NOT NULL,
    shelf INTEGER NOT NULL,
    slot INTEGER NOT NULL,
    line_profile TEXT,
    service_profile TEXT,
    mgmt_vlan INTEGER,
    mgmt_user_vlan INTEGER,
    hsi_vlan INTEGER,
    hsi_user_vlan INTEGER,
    olt_host TEXT NOT NULL,
    olt_model TEXT NOT NULL,
    provisioned_at TEXT NOT NULL,  -- ISO 8601 timestamp
    status TEXT NOT NULL DEFAULT 'provisioned',  -- provisioned | deprovisioned | reprovisioned
    UNIQUE(serial_number, olt_host)
);
```

#### Interfaz del módulo

```python
class OntStore:
    """Capa de persistencia SQLite para ONTs aprovisionadas."""

    def __init__(self, db_path: str = "data/olt_perf_tester.db") -> None:
        """Inicializa la conexión SQLite con WAL mode."""
        ...

    def initialize(self) -> None:
        """Crea la base de datos y tablas si no existen."""
        ...

    def insert_provisioned(self, records: list[OntRecord]) -> None:
        """Inserta ONTs con estado 'provisioned'."""
        ...

    def update_status(self, serial_numbers: list[str], olt_host: str,
                      new_status: str) -> None:
        """Actualiza el estado de ONTs por serial number."""
        ...

    def get_by_serials(self, serial_numbers: list[str],
                       olt_host: str) -> list[OntRecord]: ...

    def list_records(self, olt_host: str | None = None,
                     olt_model: str | None = None,
                     status: str | None = None) -> list[OntRecord]: ...

    def close(self) -> None: ...
```

#### Modelo de datos

```python
@dataclass
class OntRecord:
    serial_number: str
    pon_port: int
    ont_id: int
    shelf: int
    slot: int
    line_profile: str
    service_profile: str
    mgmt_vlan: int
    mgmt_user_vlan: int
    hsi_vlan: int
    hsi_user_vlan: int
    olt_host: str
    olt_model: str
    provisioned_at: str  # ISO 8601
    status: str  # "provisioned" | "deprovisioned" | "reprovisioned"
```

#### Modo WAL y concurrencia

SQLite se configura con `PRAGMA journal_mode=WAL` para permitir lecturas concurrentes desde el thread de la API mientras el thread de prueba escribe. La conexión se crea una sola vez al iniciar la aplicación y se reutiliza.

#### Modo degradado

Si la base de datos no puede crearse (permisos, disco lleno), se registra un error en el log y `OntStore` opera en modo no-op: todas las operaciones de escritura se ignoran silenciosamente, y las lecturas retornan listas vacías.


## Modelos de Datos

### Modelos existentes que se extienden

**`TestState`** (en `routes.py`): Se agrega el campo `_ont_params_by_key` para almacenar los parámetros de configuración de cada ONT, necesarios para el CSV extendido.

**`TestConfigRequest`** (en `routes.py`): Se extiende el validador de `mode` para aceptar `"migration_step1"`.

**`TestConfig`** (en `config.py`): Se extiende el validador de `mode` para aceptar `"migration_step1"`.

### Modelos nuevos

**`OntRecord`** (en `store.py`): Registro de ONT en la base de datos SQLite. Ver sección ONT Store.

**`OntQueryResult`** (en `ont_query.py`): Resultado de la consulta SNMP de una ONT. Ver sección ONT Query Service.

**`OntQueryRequest`** (Pydantic, en `routes.py`): Parámetros de la consulta de ONT.

```python
class OntQueryRequest(BaseModel):
    serial_number: str
    olt_host: str
    snmp_community: str
    snmp_port: int = 161
    olt_model: str  # "huawei" | "zte"
    shelf: int = 0
    slot: int = 0
    pon_port: int = 0
```

### Flujo de datos del CSV extendido

```mermaid
flowchart LR
    A[ProvisioningService.run_test] -->|ProvisionResult + OntParams| B[TestState]
    B -->|_ont_params_by_key| C[_write_provision_csv]
    C -->|CSV con columnas extendidas| D[StreamingResponse]
```

El `ProvisionResult` existente ya contiene `pon_port`, `ont_id`, `serial_number`. Los datos de configuración (perfiles, VLANs) se obtienen del diccionario `_ont_params_by_key` almacenado en `TestState`.

### Flujo de datos de la migración en dos pasos

```mermaid
flowchart TD
    A[Paso 1: POST /api/test mode=migration_step1] --> B[ProvisioningService.run_test]
    B --> C[TestReport]
    C --> D[OntStore.insert_provisioned]
    D --> E[CSV descargable con seriales]

    F[Paso 2: POST /api/migration/step2 + CSV] --> G[Parsear CSV]
    G --> H[OntStore.get_by_serials - validar]
    H --> I[Reconstruir OntParams]
    I --> J[ProvisioningService.run_deprovision]
    J --> K[OntStore.update_status → deprovisioned]
    K --> L[ProvisioningService.run_provision]
    L --> M[OntStore.update_status → reprovisioned]
    M --> N[MigrationReport parcial - Fase 2+3]
```


## Propiedades de Correctitud

*Una propiedad es una característica o comportamiento que debe mantenerse verdadero en todas las ejecuciones válidas de un sistema — esencialmente, una declaración formal sobre lo que el sistema debe hacer. Las propiedades sirven como puente entre especificaciones legibles por humanos y garantías de correctitud verificables por máquina.*

### Propiedad 1: goHome reinicia el estado completo

*Para cualquier* estado de la aplicación Vue.js (con resultados, errores, progreso, eventos SSE activos), al invocar `goHome()`, el estado debe quedar limpio: `view === 'config'`, `results === null`, `resultError === ''`, `errorMsg === ''`, `eventLog` vacío, `progressPercent === 0`, y la conexión SSE cerrada.

**Valida: Requerimiento 1.3**

### Propiedad 2: CSV de provision contiene todas las columnas requeridas

*Para cualquier* `TestReport` con resultados de provision y un diccionario de `OntParams` asociado, el CSV generado por `_write_provision_csv` debe contener exactamente las columnas: `pon_port`, `ont_id`, `total_ms`, `status`, `serial_number`, `line_profile`, `service_profile`, `mgmt_vlan`, `mgmt_user_vlan`, `hsi_vlan`, `hsi_user_vlan`. Las columnas existentes (`pon_port`, `ont_id`, `total_ms`, `status`) deben mantener los mismos valores que antes de la extensión.

**Valida: Requerimientos 2.1, 2.3**

### Propiedad 3: CSV de migración contiene todas las columnas requeridas

*Para cualquier* `MigrationReport` con resultados de las 3 fases y un diccionario de `OntParams` asociado, el CSV generado por `_write_migration_csv` debe contener las columnas existentes más: `line_profile`, `service_profile`, `mgmt_vlan`, `hsi_vlan`. Las columnas existentes deben mantener los mismos valores.

**Valida: Requerimientos 2.2, 2.3**

### Propiedad 4: Consulta Huawei genera OIDs correctos

*Para cualquier* combinación válida de (shelf, slot, pon_port, ont_id), los OIDs generados por `OntQueryService.query_huawei` deben tener como prefijo `1.3.6.1.4.1.2011.6.128.1.1.2.43.1` para la tabla ONT y `1.3.6.1.4.1.2011.5.14.5.2.1` para la tabla de service ports, con el sufijo `{huawei_if_index(shelf, slot, pon_port)}.{ont_id}` correcto.

**Valida: Requerimientos 3.3, 3.5**

### Propiedad 5: Consulta ZTE genera OIDs correctos

*Para cualquier* combinación válida de (shelf, slot, pon_port, ont_id), los OIDs generados por `OntQueryService.query_zte` deben tener como prefijo `1.3.6.1.4.1.3902.1082.500.10.2.3.3.1` para la tabla ONT y `1.3.6.1.4.1.3902.1082.110.5.2.2.1` para la tabla de service ports, con los sufijos de índice ZTE correctos.

**Valida: Requerimientos 3.4, 3.6**

### Propiedad 6: ONT no encontrada retorna 404

*Para cualquier* consulta de ONT donde el SNMP GET no encuentra el serial number en ningún ont_id del puerto PON especificado, el servicio debe retornar un error con código HTTP 404 y un mensaje que incluya el serial number buscado.

**Valida: Requerimiento 3.7**

### Propiedad 7: Error de conexión SNMP retorna 502

*Para cualquier* consulta de ONT donde el SNMPClient lanza `SNMPConnectionError` o `SNMPTimeoutError`, el servicio debe retornar un error con código HTTP 502 y un mensaje descriptivo del fallo.

**Valida: Requerimiento 3.8**

### Propiedad 8: Validación de CSV rechaza columnas faltantes

*Para cualquier* archivo CSV que no contenga al menos las tres columnas `serial_number`, `pon_port`, `ont_id`, el endpoint `POST /api/migration/step2` debe retornar HTTP 422 con un mensaje indicando las columnas faltantes.

**Valida: Requerimiento 4.6**

### Propiedad 9: CSV con seriales desconocidos retorna 422

*Para cualquier* archivo CSV válido (con las columnas requeridas) que contenga al menos un `serial_number` que no existe en el ONT Store para el `olt_host` dado, el endpoint `POST /api/migration/step2` debe retornar HTTP 422 indicando los serial numbers no encontrados.

**Valida: Requerimiento 4.7**

### Propiedad 10: Round-trip de OntStore

*Para cualquier* lista de `OntRecord` válidos, al insertarlos en el OntStore con `insert_provisioned` y luego leerlos con `get_by_serials`, los registros retornados deben contener exactamente los mismos valores en todos los campos: serial_number, pon_port, ont_id, shelf, slot, line_profile, service_profile, mgmt_vlan, mgmt_user_vlan, hsi_vlan, hsi_user_vlan, olt_host, olt_model, y status="provisioned".

**Valida: Requerimiento 5.3**

### Propiedad 11: OntStore crea tablas automáticamente

*Para cualquier* ruta de archivo de base de datos que no existe previamente, al instanciar `OntStore` y llamar `initialize()`, la base de datos debe crearse con la tabla `ont_records` y todas sus columnas.

**Valida: Requerimiento 5.2**

### Propiedad 12: Transiciones de estado en OntStore

*Para cualquier* conjunto de ONTs insertadas con estado "provisioned", al llamar `update_status` con "deprovisioned" y luego con "reprovisioned", el estado final de cada ONT debe ser "reprovisioned". Además, cada transición intermedia debe reflejarse correctamente al consultar.

**Valida: Requerimientos 5.5, 5.6**

### Propiedad 13: Filtrado del OntStore

*Para cualquier* conjunto de ONTs almacenadas con diferentes combinaciones de `olt_host`, `olt_model` y `status`, al consultar con `list_records` aplicando un filtro, los resultados deben contener únicamente registros que coincidan con todos los filtros especificados, y deben contener todos los registros que coincidan.

**Valida: Requerimiento 5.7**


## Manejo de Errores

### Frontend

| Escenario | Comportamiento |
|---|---|
| Error al iniciar prueba | Mostrar `errorMsg` en la vista de configuración |
| Error durante prueba (SSE `error_event`) | Incrementar `errorCount`, agregar al log de eventos |
| Error al obtener resultados | Mostrar `resultError` en la vista de resultados |
| Error en consulta de ONT (404) | Mostrar mensaje "ONT no encontrada" en el panel de resultados |
| Error en consulta de ONT (502) | Mostrar mensaje "Error de conexión SNMP" en el panel de resultados |
| Error en carga de CSV (422) | Mostrar mensaje con detalle de columnas faltantes o seriales no encontrados |
| Conexión SSE perdida | Polling de fallback via `GET /api/test/status` |

### Backend

| Escenario | Código HTTP | Respuesta |
|---|---|---|
| Prueba ya en curso | 409 | `{"detail": "Una prueba ya está en curso"}` |
| ONT no encontrada en consulta | 404 | `{"detail": "ONT con serial X no encontrada en la OLT"}` |
| Error de conexión SNMP en consulta | 502 | `{"detail": "Error de conexión SNMP: <mensaje>"}` |
| CSV sin columnas requeridas | 422 | `{"detail": "Columnas faltantes: serial_number, ..."}` |
| CSV con seriales no encontrados en store | 422 | `{"detail": "Serial numbers no encontrados: X, Y, Z"}` |
| No hay resultados disponibles | 404 | `{"detail": "No hay resultados disponibles"}` |
| Base de datos SQLite inaccesible | Log ERROR + modo degradado (operaciones no-op) |
| Modelo de OLT inválido | 422 | Validación Pydantic |
| Modo de ejecución inválido | 422 | Validación Pydantic |

### ONT Store — Modo Degradado

Cuando la base de datos no puede crearse o accederse:

1. Se registra un `logger.error(...)` con el detalle del fallo.
2. `OntStore` entra en modo degradado (`self._degraded = True`).
3. Todas las operaciones de escritura (`insert_provisioned`, `update_status`) se convierten en no-ops silenciosos.
4. Todas las operaciones de lectura (`get_by_serials`, `list_records`) retornan listas vacías.
5. La aplicación continúa funcionando normalmente para pruebas de provision y migration completa.
6. El Paso 2 de migración en dos pasos no funcionará correctamente en modo degradado (no podrá validar seriales).

## Estrategia de Testing

### Enfoque Dual: Tests Unitarios + Tests de Propiedades

Se utilizan ambos tipos de tests de forma complementaria:

- **Tests unitarios** (pytest): Verifican ejemplos específicos, edge cases y condiciones de error.
- **Tests de propiedades** (Hypothesis): Verifican propiedades universales sobre todos los inputs válidos.

### Librería de Property-Based Testing

Se utiliza **Hypothesis** (ya presente en `requirements.txt` y usado extensivamente en el proyecto).

Configuración: mínimo 100 iteraciones por test de propiedad (`@settings(max_examples=100)`).

Cada test de propiedad debe incluir un comentario referenciando la propiedad del diseño:
```python
# Feature: olt-web-enhancements, Property 10: Round-trip de OntStore
```

### Tests Unitarios

| Componente | Archivo | Cobertura |
|---|---|---|
| Botón Home | `tests/test_web_home_button.py` | Verificar que `goHome()` limpia el estado (ejemplo con estado mock) |
| CSV Exporter | `tests/test_csv_extended.py` | Verificar columnas en provision CSV, migration CSV, caso sin OntParams |
| ONT Query Service | `tests/test_ont_query.py` | Consulta Huawei exitosa, consulta ZTE exitosa, ONT no encontrada (404), error SNMP (502) |
| Migración Paso 2 | `tests/test_migration_step2.py` | CSV válido, CSV sin columnas, CSV con seriales desconocidos |
| ONT Store | `tests/test_ont_store.py` | CRUD básico, modo degradado, filtrado, transiciones de estado |

### Tests de Propiedades

| Propiedad | Archivo | Estrategia de generación |
|---|---|---|
| P2: CSV provision columnas | `tests/test_property_csv_extended.py` | Generar `TestReport` con `ProvisionResult` aleatorios + `OntParams` aleatorios |
| P3: CSV migration columnas | `tests/test_property_csv_extended.py` | Generar `MigrationReport` con resultados aleatorios + `OntParams` aleatorios |
| P4: Huawei OIDs correctos | `tests/test_property_ont_query.py` | Generar (shelf, slot, pon_port, ont_id) aleatorios en rangos válidos |
| P5: ZTE OIDs correctos | `tests/test_property_ont_query.py` | Generar (shelf, slot, pon_port, ont_id) aleatorios en rangos válidos |
| P6: ONT no encontrada → 404 | `tests/test_property_ont_query.py` | Generar serial numbers aleatorios, mock SNMP que retorna vacío |
| P7: Error SNMP → 502 | `tests/test_property_ont_query.py` | Generar parámetros aleatorios, mock SNMP que lanza excepciones |
| P8: CSV columnas faltantes → 422 | `tests/test_property_migration_step2.py` | Generar CSVs con subconjuntos aleatorios de columnas |
| P9: Seriales desconocidos → 422 | `tests/test_property_migration_step2.py` | Generar CSVs con seriales aleatorios no presentes en store |
| P10: OntStore round-trip | `tests/test_property_ont_store.py` | Generar `OntRecord` con campos aleatorios, insertar y leer |
| P11: OntStore auto-create | `tests/test_property_ont_store.py` | Generar rutas de archivo temporales aleatorias |
| P12: Transiciones de estado | `tests/test_property_ont_store.py` | Generar secuencias de transiciones de estado |
| P13: Filtrado OntStore | `tests/test_property_ont_store.py` | Generar conjuntos de registros con combinaciones aleatorias de filtros |

### Cada propiedad de correctitud DEBE ser implementada por UN SOLO test de propiedad

Cada test de propiedad debe:
1. Referenciar la propiedad del diseño en un comentario.
2. Usar `@given(...)` de Hypothesis con estrategias apropiadas.
3. Ejecutar mínimo 100 ejemplos (`@settings(max_examples=100)`).
4. Ser independiente de otros tests.

### Estrategia de Mocking

- **SNMP Client**: Se mockea para tests de ONT Query Service (no se requiere OLT real).
- **SQLite**: Se usa base de datos temporal en `/tmp` o `:memory:` para tests del OntStore.
- **Frontend**: Los tests de UI se limitan a verificar la lógica de estado Vue.js, no rendering real.
