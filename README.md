# OLT Provision Performance Tester

CLI and web GUI tool for SNMP provisioning performance testing on Huawei MA5800 and ZTE C600 OLTs.

Measures per-ONT provisioning times across PON ports, generating detailed reports with per-operation timings (ONT creation, Management Service Port, HSI Service Ports). Supports full migration workflow (provision → deprovision → reprovision) with Migration Window Time calculation, and a two-step migration mode with CSV-based intermediate persistence.

## Features

- Huawei MA5800 and ZTE C600 support via SNMP
- Simple provisioning and full migration modes
- Two-step migration with CSV export/import between steps
- ONT query by serial number via SNMP GET
- SQLite-based ONT Store for persistence across sessions
- Concurrent provisioning with configurable parallelism
- Real-time progress via Server-Sent Events (SSE)
- Extended CSV export with configuration details per ONT
- Local OLT simulator for development and testing
- CPU monitoring (optional)
- Property-based testing with Hypothesis

## Installation

### Prerequisites

- Python 3.11+
- pip

### Virtual environment and dependencies

```bash
python -m venv .venv
source .venv/bin/activate   # Linux/macOS
# .venv\Scripts\activate    # Windows

pip install -r requirements.txt
```

Key dependencies: `pysnmp`, `hypothesis`, `fastapi`, `uvicorn`, `sse-starlette`, `pydantic`, `python-multipart`.

## CLI Usage

```bash
python -m olt_perf_tester --model <huawei|zte> --host <IP> --community <community> [options]
```

### Required arguments

| Argument      | Description                |
|---------------|----------------------------|
| `--model`     | OLT model: `huawei` or `zte` |
| `--host`      | OLT IP address             |
| `--community` | SNMPv2c community string   |

### Optional arguments

| Argument              | Default              | Description                                    |
|-----------------------|----------------------|------------------------------------------------|
| `--mode`              | `provision`          | Execution mode: `provision` or `migration`     |
| `--shelf`             | `0`                  | Shelf ID                                       |
| `--slot`              | `0`                  | Slot ID                                        |
| `--ports`             | `0`                  | PON port(s), comma-separated                   |
| `--onts-per-port`     | `64`                 | ONTs per PON port                              |
| `--serial-prefix`     | `TEST`               | 4-char serial prefix                           |
| `--line-profile`      | `DEFAULT-LINE`       | Line profile name                              |
| `--service-profile`   | `DEFAULT-SRV`        | Service profile name                           |
| `--mgmt-vlan`         | `100`                | Management VLAN                                |
| `--hsi-vlan`          | `200`                | HSI VLAN                                       |
| `--snmp-timeout`      | `15.0`               | SNMP timeout in seconds                        |
| `--snmp-retries`      | `0`                  | SNMP retries                                   |
| `--concurrency`       | `1`                  | Concurrency level (1 = sequential)             |
| `--cpu-monitor`       | disabled             | Enable OLT CPU monitoring                      |
| `--cpu-interval`      | `5.0`                | CPU sampling interval (seconds)                |
| `--log-level`         | `INFO`               | Log level: DEBUG, INFO, WARNING, ERROR         |
| `--log-file`          | `olt_perf_tester.log`| Log file path                                  |
| `--csv-output`        | (none)               | CSV output file path                           |

## Examples

### Basic Huawei test (1 port, 64 ONTs)

```bash
python -m olt_perf_tester \
  --model huawei \
  --host 10.0.0.1 \
  --community private
```

### Concurrent ZTE test (4 ports, 32 ONTs each)

```bash
python -m olt_perf_tester \
  --model zte \
  --host 10.0.0.2 \
  --community private \
  --shelf 1 --slot 1 \
  --ports 1,2,3,4 \
  --onts-per-port 32 \
  --concurrency 4 \
  --csv-output results.csv
```

### Full migration (provision → deprovision → reprovision)

```bash
python -m olt_perf_tester \
  --model huawei \
  --host 10.0.0.1 \
  --community private \
  --mode migration \
  --ports 0,1 \
  --onts-per-port 16 \
  --concurrency 2 \
  --csv-output migration_report.csv
```

### Test against the local simulator

```bash
python -m olt_perf_tester \
  --model huawei \
  --host 127.0.0.1 \
  --community public \
  --log-level DEBUG
```

## Running Tests

```bash
# All tests
pytest tests/

# Property-based tests only
pytest tests/test_property_*.py

# Specific test file with verbose output
pytest tests/test_cli.py -v
```

## Docker

### Build images

```bash
docker-compose build
```

### Start web GUI and simulator

```bash
docker-compose up
```

This starts two services:

- **gui-web**: Web server with GUI on port `8080`
- **simulator**: OLT simulator on port `10161` (supports both SET and GET operations)

### Run CLI as ad-hoc command

```bash
docker-compose run --rm cli \
  --model huawei \
  --host simulator \
  --community public \
  --mode migration \
  --onts-per-port 8
```

Inside the Docker network, the simulator is accessible via hostname `simulator`.

### Stop services

```bash
docker-compose down
```

## Web GUI

The web interface allows configuring and running tests from the browser.

### Access

After starting services with `docker-compose up`, open:

```
http://localhost:8080
```

### Features

- Full test configuration form with all CLI parameters
- Execution modes: Simple Provisioning, Full Migration, Two-Step Migration
- Real-time progress panel with SSE (phase tracking, per-ONT events, error count)
- Results view with timing statistics and console report
- CSV export with extended configuration details (serial, profiles, VLANs)
- ONT Query: look up a provisioned ONT by serial number via SNMP GET
- Two-Step Migration: provision in Step 1, export CSV, then deprovision + reprovision in Step 2
- Home button to reset state and return to configuration from any view
- Traffic profile configuration (Traffic Profile Index, IPTV US/DS Traffic indices)

### ONT Query

The ONT Query panel lets you look up a specific ONT on the OLT by serial number. It performs SNMP GET operations to retrieve the ONT's configuration (profiles, VLANs, service ports). Works against both real OLTs and the simulator (after provisioning ONTs).

### Two-Step Migration

1. **Step 1 (Provisioning)**: Provisions ONTs and stores results in the SQLite ONT Store. Download the CSV with serial numbers.
2. **Step 2 (Migration)**: Upload the CSV from Step 1. The system validates serials against the ONT Store, then executes deprovision + reprovision sequentially.

## Autenticación

La interfaz web requiere autenticación mediante JWT (JSON Web Token). Al acceder a la aplicación se presenta una pantalla de login donde debés ingresar usuario y contraseña.

### Crear el primer usuario

La aplicación no crea un usuario por defecto. Antes de poder loguearte, necesitás crear el primer usuario manualmente desde la terminal.

#### Opción 1: Comando directo con Python

Con el entorno virtual activado:

```bash
python3 -c "
from olt_perf_tester.web.auth import AuthService
svc = AuthService(db_path='data/olt_perf_tester.db', secret_key='olt-perf-tester-default-secret-key')
svc.create_user('admin', 'tu_contraseña_segura')
svc.close()
print('Usuario creado exitosamente')
"
```

Reemplazá `admin` y `tu_contraseña_segura` por el usuario y contraseña que quieras.

#### Opción 2: Desde Docker

Si estás usando Docker, ejecutá:

```bash
docker-compose exec gui-web python3 -c "
from olt_perf_tester.web.auth import AuthService
svc = AuthService(db_path='data/olt_perf_tester.db', secret_key='olt-perf-tester-default-secret-key')
svc.create_user('admin', 'tu_contraseña_segura')
svc.close()
print('Usuario creado exitosamente')
"
```

#### Opción 3: Desactivar autenticación temporalmente

Si preferís usar la app sin login (por ejemplo en desarrollo), arrancá el servidor con la variable de entorno `AUTH_DISABLED`:

```bash
AUTH_DISABLED=1 python3 -m uvicorn olt_perf_tester.web.app:app --host 0.0.0.0 --port 8080
```

O en Docker, agregá la variable en `docker-compose.yml`:

```yaml
environment:
  - AUTH_DISABLED=1
```

### Iniciar sesión

1. Abrí la aplicación en el navegador (`http://localhost:8080`)
2. Se muestra la pantalla de login
3. Ingresá el usuario y contraseña que creaste
4. Hacé clic en "Iniciar Sesión"

El token JWT se guarda automáticamente en `localStorage` del navegador y tiene una validez de 8 horas. Cuando expire, la app te redirige al login automáticamente.

### Cerrar sesión

Hacé clic en el botón de logout en la sidebar. Esto invalida el token activo en el servidor.

### Crear usuarios adicionales

Una vez logueado, podés crear más usuarios desde la API:

```bash
curl -X POST http://localhost:8080/api/auth/users \
  -H "Authorization: Bearer <tu_token_jwt>" \
  -H "Content-Type: application/json" \
  -d '{"username": "nuevo_usuario", "password": "contraseña_segura"}'
```

O repetir el procedimiento de creación por terminal descrito arriba.

### Configurar el secret key del JWT

Por defecto se usa una clave genérica. En producción, configurá una clave segura con la variable de entorno:

```bash
JWT_SECRET_KEY=mi_clave_secreta_muy_larga python3 -m uvicorn olt_perf_tester.web.app:app
```

Usá la misma clave al crear usuarios y al arrancar el servidor.

### Resumen de endpoints de autenticación

| Método | Endpoint | Descripción | Protegido |
|--------|----------|-------------|-----------|
| `POST` | `/api/auth/login` | Login, retorna token JWT | No |
| `POST` | `/api/auth/logout` | Invalida el token activo | Sí |
| `POST` | `/api/auth/users` | Crea un nuevo usuario | Sí |

## Project Structure

```
olt_perf_tester/
├── __init__.py
├── __main__.py              # Entry point
├── cli.py                   # CLI argument parser
├── config.py                # Configuration dataclasses
├── service.py               # Provisioning and migration orchestrator
├── models.py                # Data models (ProvisionResult, MigrationReport, etc.)
├── store.py                 # SQLite ONT Store for persistence
├── serial_generator.py      # Serial number generation
├── index_calc.py            # ifIndex calculation (Huawei/ZTE)
├── report.py                # Report generation (console + CSV)
├── events.py                # Event emitter
├── logging_setup.py         # Logging configuration
├── concurrency.py           # Concurrent execution
├── cpu_monitor.py           # OLT CPU monitoring
├── engines/
│   ├── base.py              # Abstract provisioning engine
│   ├── huawei.py            # Huawei MA5800 engine
│   ├── zte.py               # ZTE C600 engine
│   └── snmp_client.py       # pysnmp wrapper
├── simulator/
│   ├── __main__.py          # Network SNMP agent (UDP)
│   ├── server.py            # In-memory OLT simulator
│   ├── huawei_handler.py    # Huawei OID handler (SET + GET)
│   └── zte_handler.py       # ZTE OID handler (SET + GET)
└── web/
    ├── __init__.py
    ├── app.py               # FastAPI application
    ├── routes.py             # REST API endpoints
    ├── sse.py                # Server-Sent Events
    ├── ont_query.py          # ONT query service (SNMP GET)
    └── static/
        └── index.html        # Vue.js SPA frontend

Dockerfile                   # CLI Docker image
Dockerfile.web               # Web GUI Docker image
docker-compose.yml           # Service orchestration
requirements.txt             # Python dependencies
tests/                       # Unit and property-based tests
```

## License

Internal use only.
