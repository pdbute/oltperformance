# Plan de Implementación: Web Pro Enhancements

## Visión General

Implementación incremental de 14 requerimientos que transforman el OLT Perf Tester en una plataforma profesional. El orden prioriza: esquema de datos → autenticación → rediseño UI → servicios backend → funcionalidades frontend independientes.

## Tareas

- [x] 1. Esquema de base de datos y capas de persistencia
  - [x] 1.1 Crear OLTDeviceStore (`olt_perf_tester/web/olt_store.py`)
    - Implementar dataclass `OLTDevice` con todos los campos (id, name, ip_address, snmp_community, snmp_port, model, shelf, slot, cli_username, cli_password, cli_protocol, cli_port, created_at, updated_at)
    - Implementar clase `OLTDeviceStore` con métodos: `initialize()`, `create()`, `get_by_id()`, `get_by_name()`, `list_all()`, `update()`, `delete()`, `validate_ip()`
    - Crear tabla `olt_devices` con constraint UNIQUE en `name` y CHECK en `model`
    - Implementar validación de IPv4 y hostname en `validate_ip()`
    - _Requerimientos: 3.1, 3.2, 3.7, 3.8, 3.9_

  - [x] 1.2 Tests de propiedades para OLTDeviceStore
    - **Propiedad 3: Round-trip del OLT Device Store**
    - **Propiedad 4: Validación de dirección IP/hostname**
    - **Propiedad 5: Unicidad de nombre de OLT**
    - **Valida: Requerimientos 3.1, 3.2, 3.7, 3.8**

  - [x] 1.3 Crear TestHistoryStore (`olt_perf_tester/web/history_store.py`)
    - Implementar dataclass `TestHistoryRecord` con campos: id, timestamp, mode, olt_model, olt_host, total_onts, success_count, error_count, wall_clock_time_s, avg_ont_time_ms, concurrency_level, config_json, migration_window_s, console_report, created_at
    - Implementar clase `TestHistoryStore` con métodos: `initialize()`, `save()`, `get_by_id()`, `list_recent()`, `filter()`
    - Crear tabla `test_history` en SQLite
    - _Requerimientos: 7.1, 7.4, 7.5_

  - [x] 1.4 Tests de propiedades para TestHistoryStore
    - **Propiedad 12: Datos de gráficos históricos**
    - **Propiedad 13: Filtrado de historial**
    - **Valida: Requerimientos 7.1, 7.2, 7.3, 7.5**

  - [x] 1.5 Crear AlarmStore (`olt_perf_tester/web/alarm_service.py`)
    - Implementar dataclass `Alarm` con campos: id, severity, message, detail, source, read, created_at
    - Implementar clase `AlarmService` con métodos: `create_alarm()`, `list_alarms()`, `mark_read()`, `get_unread_count()`
    - Crear tabla `alarms` en SQLite con CHECK en severity
    - _Requerimientos: 10.1, 10.4, 10.5_

  - [x] 1.6 Tests de propiedades para AlarmService
    - **Propiedad 17: Generación de alarmas por fallo**
    - **Propiedad 18: Umbral de alarma por tasa de errores**
    - **Propiedad 19: Round-trip de alarmas y marcado como leída**
    - **Valida: Requerimientos 10.1, 10.2, 10.4, 10.5**

  - [x] 1.7 Crear UserStore y tablas de auth (`olt_perf_tester/web/auth.py`)
    - Implementar dataclass `User` con campos: id, username, password_hash, created_at
    - Implementar clase `AuthService` con métodos: `create_user()`, `authenticate()`, `verify_token()`, `invalidate_token()`
    - Crear tablas `users` y `revoked_tokens` en SQLite
    - Usar `bcrypt` para hashing y `PyJWT` para tokens con expiración de 8 horas (28800s)
    - _Requerimientos: 11.1, 11.2, 11.3, 11.4, 11.6_

  - [x] 1.8 Tests de propiedades para AuthService
    - **Propiedad 21: Creación de JWT con expiración correcta**
    - **Propiedad 22: Uniformidad de errores de autenticación**
    - **Propiedad 23: Hashing seguro de contraseñas**
    - **Valida: Requerimientos 11.2, 11.3, 11.4**

  - [x] 1.9 Crear ScheduledJobStore (`olt_perf_tester/web/scheduler.py`)
    - Implementar dataclass `ScheduledJob` con campos: id, name, config_json, schedule_type, scheduled_at, cron_expression, status, last_run_at, result_id, created_at
    - Implementar persistencia SQLite con tabla `scheduled_jobs`
    - _Requerimientos: 6.1, 6.3_

  - [x] 1.10 Test de propiedad para ScheduledJobStore
    - **Propiedad 11: Round-trip de ejecuciones programadas**
    - **Valida: Requerimiento 6.1**

- [x] 2. Checkpoint — Verificar persistencia
  - Ejecutar todos los tests, asegurar que las 6 tablas SQLite se crean correctamente. Preguntar al usuario si hay dudas.

- [x] 3. Dependencias y autenticación
  - [x] 3.1 Actualizar `requirements.txt` con nuevas dependencias
    - Agregar: `asyncssh>=2.14.0`, `apscheduler>=3.10.0`, `PyJWT>=2.8.0`, `bcrypt>=4.1.0`
    - _Requerimientos: 1.1, 6.1, 11.1_

  - [x] 3.2 Implementar middleware JWT en FastAPI (`olt_perf_tester/web/app.py`)
    - Crear dependencia FastAPI que verifique el header `Authorization: Bearer <token>`
    - Excluir rutas públicas: `/api/auth/login`, `/docs`, `/openapi.json`, `/api/events`, archivos estáticos
    - Retornar HTTP 401 para tokens inválidos, expirados o ausentes
    - _Requerimientos: 11.1, 11.5_

  - [x] 3.3 Test de propiedad para rechazo de acceso no autenticado
    - **Propiedad 20: Rechazo de acceso no autenticado**
    - **Valida: Requerimiento 11.1**

  - [x] 3.4 Implementar endpoints de auth
    - `POST /api/auth/login` — Login con username/password, retorna JWT
    - `POST /api/auth/logout` — Invalida token activo
    - `POST /api/auth/users` — Crea usuario (protegido)
    - _Requerimientos: 11.1, 11.2, 11.3, 11.6_

- [x] 4. Checkpoint — Verificar autenticación
  - Ejecutar todos los tests de auth y middleware. Asegurar que login/logout/protección funcionan. Preguntar al usuario si hay dudas.

- [x] 5. Rediseño de la interfaz web (sidebar + vistas)
  - [x] 5.1 Reestructurar `index.html` con sidebar navigation y Vue Router hash-based
    - Implementar sidebar con secciones: Configuración, Consulta ONT, Migración, Resultados, Gestión OLTs, Verificación CLI, Dashboard, Programador, Salud OLT, Alarmas, Import CSV
    - Cada sección como componente Vue independiente renderizado condicionalmente
    - Navegación sin recarga de página (<200ms)
    - Secciones colapsables dentro de cada vista
    - Badge de alarmas no leídas en sidebar
    - Spinner/indicador de operación activa en sidebar
    - _Requerimientos: 2.1, 2.2, 2.3, 2.4, 2.5, 2.6, 2.7, 10.3_

  - [x] 5.2 Implementar pantalla de login
    - Formulario de login con username/password
    - Guardar token JWT en localStorage
    - Redirigir a login cuando token expira o no existe
    - _Requerimientos: 11.1, 11.5_

  - [x] 5.3 Implementar modo oscuro
    - CSS custom properties para paleta oscura
    - Toggle en sidebar que persiste en localStorage
    - Transición <100ms al alternar
    - Restaurar preferencia al cargar página
    - _Requerimientos: 13.1, 13.2, 13.3, 13.4_

- [x] 6. Endpoints CRUD de gestión de OLTs
  - [x] 6.1 Implementar router de OLTs en `olt_perf_tester/web/olt_routes.py`
    - `GET /api/olts` — Lista todas las OLTs
    - `POST /api/olts` — Crea una OLT (validar IP y unicidad de nombre)
    - `GET /api/olts/{id}` — Obtiene OLT por ID
    - `PUT /api/olts/{id}` — Actualiza OLT
    - `DELETE /api/olts/{id}` — Elimina OLT (con confirmación implícita del frontend)
    - Registrar router en `app.py`
    - _Requerimientos: 3.1, 3.2, 3.5, 3.6, 3.7, 3.8_

  - [x] 6.2 Implementar vista de Gestión de OLTs en frontend
    - Tabla con lista de OLTs guardadas
    - Formulario de crear/editar OLT
    - Botón eliminar con confirmación
    - Dropdown de selección de OLT en vistas de Configuración, Consulta ONT, Migración y Verificación CLI
    - Auto-rellenar campos al seleccionar OLT
    - _Requerimientos: 3.3, 3.4, 3.5, 3.6_

- [x] 7. Checkpoint — Verificar UI base y gestión OLTs
  - Ejecutar todos los tests. Verificar que sidebar, login, dark mode y CRUD de OLTs funcionan. Preguntar al usuario si hay dudas.

- [x] 8. Log de operaciones SNMP en tiempo real
  - [x] 8.1 Extender `EventEmitter` y `SNMPClient` para emitir eventos `snmp_operation`
    - Agregar tipo de evento `snmp_operation` a `EVENT_TYPES` en `events.py`
    - Modificar `SNMPClient._execute_single()` para emitir evento después de cada operación SET/GET
    - Evento contiene: timestamp, operation, oid, value, success, error_code, error_message, duration_ms
    - Pasar `EventEmitter` opcional al constructor de `SNMPClient`
    - _Requerimientos: 4.1, 4.2, 4.3, 4.4, 4.5_

  - [x] 8.2 Test de propiedad para eventos SNMP
    - **Propiedad 6: Completitud de eventos SNMP**
    - **Valida: Requerimientos 4.2, 4.3, 4.4**

  - [x] 8.3 Implementar Panel_Log en frontend
    - Componente de log con scroll automático, máximo 2000 entradas
    - Entradas con color rojo para errores SNMP
    - Botón pausar/reanudar scroll automático
    - Botón copiar log al portapapeles
    - Escuchar eventos SSE tipo `snmp_operation`
    - _Requerimientos: 4.1, 4.4, 4.6, 4.7, 4.8_

- [x] 9. Verificación CLI
  - [x] 9.1 Implementar CLIVerificationService (`olt_perf_tester/web/cli_verify.py`)
    - Implementar dataclasses `CLIConnectionParams` y `CLIResult`
    - Implementar `execute_command()` con soporte Telnet (`telnetlib`) y SSH (`asyncssh`)
    - Soportar comandos Huawei: `display ont info`, `display service-port all`, `display ont optical-info`, `display ont version`, `display ont wan-info`
    - Soportar comandos ZTE: `show gpon onu detail-info`, `show service-port`, `show gpon onu state`, `show gpon onu optical-info`
    - Manejo de errores: timeout, auth fallida, conexión rechazada, error de equipo
    - _Requerimientos: 1.1, 1.2, 1.3, 1.5, 1.6_

  - [x] 9.2 Tests de propiedades para CLIVerificationService
    - **Propiedad 1: Selección de protocolo CLI**
    - **Propiedad 2: Clasificación y propagación de errores CLI**
    - **Valida: Requerimientos 1.1, 1.5, 1.6**

  - [x] 9.3 Implementar endpoints CLI y vista frontend
    - `POST /api/cli/execute` — Ejecuta comando CLI en OLT
    - `GET /api/cli/commands/{olt_model}` — Lista comandos soportados
    - Vista frontend con formulario: protocolo, IP, puerto, usuario, contraseña, comando
    - Pre-rellenar campos al seleccionar OLT guardada
    - Panel de salida con formato monoespaciado
    - _Requerimientos: 1.4, 1.7, 1.8_

- [x] 10. Checkpoint — Verificar SNMP log y CLI
  - Ejecutar todos los tests. Verificar que el log SNMP y la verificación CLI funcionan. Preguntar al usuario si hay dudas.

- [x] 11. Importación CSV batch
  - [x] 11.1 Implementar CSVImportService (`olt_perf_tester/web/csv_import.py`)
    - Implementar dataclasses `CSVValidationResult` y `CSVImportResult`
    - Método `validate()`: verificar columnas requeridas (serial_number, pon_port, ont_id, shelf, slot), detectar duplicados, validar ont_id 0-127, campos vacíos
    - Método `execute()`: generar OntParams con defaults de config activa para columnas opcionales ausentes
    - Vista previa: primeras 10 filas + total_rows
    - _Requerimientos: 5.1, 5.2, 5.3, 5.4, 5.5, 5.6_

  - [x] 11.2 Tests de propiedades para CSVImportService
    - **Propiedad 7: Validación de columnas CSV**
    - **Propiedad 8: Vista previa CSV**
    - **Propiedad 9: Validación de filas CSV**
    - **Propiedad 10: Valores por defecto CSV**
    - **Valida: Requerimientos 5.1, 5.2, 5.4, 5.6**

  - [x] 11.3 Implementar endpoints y vista frontend de CSV import
    - `POST /api/csv/validate` — Valida CSV sin ejecutar
    - `POST /api/csv/import` — Valida y ejecuta aprovisionamiento batch
    - Vista frontend: upload de archivo, vista previa, botón confirmar, progreso
    - _Requerimientos: 5.2, 5.3_

- [x] 12. Monitoreo de salud OLT
  - [x] 12.1 Implementar HealthMonitorService (`olt_perf_tester/web/health_monitor.py`)
    - Implementar dataclass `HealthMetrics` con campos: cpu_percent, memory_percent, temperature_celsius, timestamp, errors
    - Diccionario `HEALTH_OIDS` con OIDs por modelo (Huawei y ZTE)
    - Método `get_health()` que consulta SNMP y retorna métricas; si falla una métrica, poner `None` y registrar error
    - Función de clasificación de umbrales: green (0-60), yellow (61-80), red (81-100)
    - _Requerimientos: 8.1, 8.2, 8.3, 8.4_

  - [x] 12.2 Tests de propiedades para HealthMonitorService
    - **Propiedad 14: Clasificación de umbrales de salud**
    - **Propiedad 15: Manejo de fallos SNMP de salud**
    - **Valida: Requerimientos 8.3, 8.4**

  - [x] 12.3 Implementar endpoint y vista frontend de salud
    - `GET /api/health/{olt_id}` — Métricas de salud de una OLT
    - Vista frontend con gauges/barras de progreso coloreadas por umbral
    - Polling cada 10 segundos cuando monitoreo continuo está habilitado
    - _Requerimientos: 8.3, 8.5_

- [x] 13. Checkpoint — Verificar CSV import y salud OLT
  - Ejecutar todos los tests. Verificar importación CSV y monitoreo de salud. Preguntar al usuario si hay dudas.

- [x] 14. Ejecuciones programadas
  - [x] 14.1 Implementar SchedulerService completo (`olt_perf_tester/web/scheduler.py`)
    - Integrar APScheduler (AsyncIOScheduler) para ejecución de jobs
    - Métodos: `start()`, `stop()`, `add_job()`, `cancel_job()`, `list_jobs()`, `check_missed_jobs()`
    - Al ejecutar un job: guardar resultado en TestHistoryStore, actualizar status del job
    - Al reiniciar: marcar jobs perdidos como "missed" y generar alarma informativa
    - _Requerimientos: 6.1, 6.2, 6.3, 6.4, 6.5, 6.6_

  - [x] 14.2 Implementar endpoints y vista frontend del programador
    - `GET /api/scheduler/jobs` — Lista ejecuciones programadas
    - `POST /api/scheduler/jobs` — Crea ejecución programada (once/daily/weekly)
    - `DELETE /api/scheduler/jobs/{id}` — Cancela ejecución pendiente
    - Vista frontend: formulario de programación, lista de jobs con estado
    - _Requerimientos: 6.1, 6.3, 6.5_

- [x] 15. Dashboard histórico
  - [x] 15.1 Integrar guardado automático de resultados en TestHistoryStore
    - Modificar `_run_test_background()` en `routes.py` para guardar resultado en `test_history` al completar
    - Guardar config_json, métricas y console_report
    - _Requerimientos: 7.1_

  - [x] 15.2 Implementar endpoints de historial
    - `GET /api/history` — Lista resultados con filtros (olt_model, mode, date_from, date_to)
    - `GET /api/history/{id}` — Detalle de una ejecución
    - `GET /api/history/chart-data` — Datos formateados para Chart.js (últimas 50 ejecuciones)
    - _Requerimientos: 7.2, 7.3, 7.4, 7.5_

  - [x] 15.3 Implementar vista frontend del dashboard
    - Cargar Chart.js desde CDN
    - Gráfico de líneas: tiempo promedio por ONT en últimas 50 ejecuciones
    - Gráfico de barras: tasas de éxito/error por ejecución
    - Click en ejecución para ver reporte detallado
    - Filtros por modelo OLT, modo y rango de fechas
    - _Requerimientos: 7.2, 7.3, 7.4, 7.5, 7.6_

- [x] 16. Testing multi-OLT en paralelo
  - [x] 16.1 Implementar lógica multi-OLT en backend
    - Modelo `MultiOLTTestRequest` con lista de olt_ids y config base
    - Ejecutar pruebas en threads independientes por OLT, cada uno con su propio EventEmitter
    - Recopilar resultados individuales; si una OLT falla, continuar con las demás
    - `POST /api/test/multi` — Inicia prueba multi-OLT
    - `GET /api/test/multi/status` — Estado individual por OLT
    - SSE con prefijo olt_id para separar progreso
    - _Requerimientos: 9.1, 9.2, 9.3, 9.4, 9.5_

  - [x] 16.2 Test de propiedad para aislamiento multi-OLT
    - **Propiedad 16: Aislamiento de fallos multi-OLT**
    - **Valida: Requerimientos 9.2, 9.4, 9.5**

  - [x] 16.3 Implementar vista frontend multi-OLT
    - Selección múltiple de OLTs desde Gestor_OLT
    - Paneles de progreso separados por OLT
    - Reporte comparativo con métricas lado a lado
    - _Requerimientos: 9.1, 9.3, 9.4_

- [x] 17. Checkpoint — Verificar scheduler, dashboard y multi-OLT
  - Ejecutar todos los tests. Verificar ejecuciones programadas, dashboard histórico y multi-OLT. Preguntar al usuario si hay dudas.

- [x] 18. Sistema de alarmas (integración)
  - [x] 18.1 Integrar generación de alarmas en flujos existentes
    - En `_run_test_background()`: crear alarma severity="error" cuando una operación falla
    - Crear alarma severity="warning" cuando `error_count / total_onts > 0.10`
    - En SchedulerService: crear alarma cuando un job falla o se pierde
    - _Requerimientos: 10.1, 10.2_

  - [x] 18.2 Implementar endpoints y vista frontend de alarmas
    - `GET /api/alarms` — Lista alarmas (filtro `?unread=true`)
    - `PUT /api/alarms/{id}/read` — Marca alarma como leída
    - `GET /api/alarms/count` — Número de alarmas no leídas
    - Panel de alarmas en frontend con badge en sidebar
    - _Requerimientos: 10.3, 10.4, 10.5_

- [x] 19. Exportación PDF
  - [x] 19.1 Implementar exportación PDF en frontend
    - Cargar jsPDF desde CDN
    - Función `exportPDF(results)`: encabezado con fecha y config, métricas resumen, tabla de resultados por ONT
    - Para migración: incluir métricas de 3 fases y Migration Window Time
    - Botón "Exportar PDF" en vista de Resultados
    - _Requerimientos: 14.1, 14.2, 14.3, 14.4_

- [x] 20. Documentación API (OpenAPI/Swagger)
  - [x] 20.1 Configurar documentación OpenAPI en FastAPI
    - Agregar descripciones en español a todos los endpoints, parámetros y modelos de respuesta
    - Agrupar endpoints por tags: Pruebas, Consulta ONT, Migración, Gestión OLT, Salud, Alarmas, Auth, Programador
    - Verificar que `/docs` presenta Swagger UI funcional
    - _Requerimientos: 12.1, 12.2, 12.3, 12.4_

  - [x] 20.2 Test de propiedad para descripciones de endpoints
    - **Propiedad 24: Descripciones de endpoints en español**
    - **Valida: Requerimiento 12.2**

- [x] 21. Checkpoint final — Verificar todas las funcionalidades
  - Ejecutar todos los tests (unitarios y de propiedades). Verificar que los 14 requerimientos están cubiertos. Preguntar al usuario si hay dudas.

## Notas

- Las tareas marcadas con `*` son opcionales y pueden omitirse para un MVP más rápido
- Cada tarea referencia requerimientos específicos para trazabilidad
- Los checkpoints aseguran validación incremental
- Los tests de propiedades validan propiedades universales de correctitud
- Los tests unitarios validan ejemplos específicos y edge cases
