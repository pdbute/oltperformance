# Plan de Implementación: Mejoras al Flujo de Migración

## Visión General

Implementación incremental de las extensiones al OLT Provision Performance Tester: desaprovisionamiento SNMP (rowStatus=destroy), flujo de migración completo (provisionar → desaprovisionar → re-provisionar), interfaz gráfica web (FastAPI + Vue.js), contenerización Docker y documentación extendida. Se construye desde los modelos de datos y extensiones de motores base hasta la integración final CLI/GUI, siguiendo el orden de dependencias del diseño.

## Tareas

- [x] 1. Modelos de datos y configuración extendida
  - [x] 1.1 Extender modelos de datos en `olt_perf_tester/models.py`
    - Agregar dataclass `DeprovisionResult` con campos: pon_port, ont_id, serial_number, trace_id, operations (list[OperationResult]), total_duration_ms, success
    - Agregar dataclass `MigrationPhaseResult` con campos: phase, phase_number, start_time, end_time, wall_clock_time_s, total_duration_s, results, success_count, error_count, y propiedades avg_ont_time_ms, min_ont_time_ms, max_ont_time_ms
    - Agregar dataclass `MigrationReport` con campos: config, phase1_provision, phase2_deprovision, phase3_reprovision, migration_window_time_s, total_time_s, concurrency_level, y propiedad total_onts
    - Agregar dataclass `HuaweiProvisionIndices` con campos: mgmt_srv_flow_index, hsi_bundle_index, hsi_sp1_index, hsi_sp2_index
    - Agregar dataclass `ZteProvisionIndices` con campos: mgmt_srv_port_index, hsi_srv_port_index
    - _Requerimientos: 4.2, 5.3, 5.4, 5.5, 6.1, 6.2_

  - [x] 1.2 Extender `olt_perf_tester/config.py` con campo `mode` en `TestConfig`
    - Agregar campo `mode: str = "provision"` a TestConfig (valores válidos: "provision", "migration")
    - Extender método `validate()` para rechazar valores de mode distintos a "provision" y "migration" con mensaje descriptivo
    - _Requerimientos: 12.1, 12.2_

  - [x] 1.3 Escribir test de propiedad para validación extendida de configuración
    - **Propiedad 15: Validación extendida de configuración**
    - **Valida: Requerimientos 8.5, 12.1**

  - [x] 1.4 Extender `olt_perf_tester/events.py` con nuevos tipos de eventos de migración
    - Agregar a EVENT_TYPES: `migration_start`, `migration_phase_start`, `migration_phase_complete`, `migration_complete`, `deprovision_ont_start`, `deprovision_ont_complete`
    - _Requerimientos: 4.5, 5.1_

- [x] 2. Motor base y desaprovisionamiento abstracto
  - [x] 2.1 Extender `olt_perf_tester/engines/base.py` con métodos abstractos de delete y método concreto `deprovision_ont`
    - Agregar métodos abstractos: `delete_hsi_service_ports(ont_params) -> OperationResult`, `delete_management_service_port(ont_params) -> OperationResult`, `delete_ont(ont_params) -> OperationResult`
    - Implementar método concreto `deprovision_ont(ont_params) -> DeprovisionResult` que ejecuta la secuencia inversa: delete_hsi → delete_management → delete_ont
    - A diferencia de `provision_ont`, `deprovision_ont` NO se detiene al primer error: intenta todas las operaciones
    - Registrar INFO al inicio/fin, ERROR en fallos, con trace_id
    - Importar `DeprovisionResult` de models
    - _Requerimientos: 10.1, 10.2, 10.5_

- [x] 3. Implementación de desaprovisionamiento Huawei
  - [x] 3.1 Implementar métodos `delete_*` en `olt_perf_tester/engines/huawei.py`
    - Agregar diccionario interno `_provision_indices: dict[tuple[int, int], HuaweiProvisionIndices]` para tracking de índices asignados durante aprovisionamiento
    - Modificar `create_management_service_port` y `create_hsi_service_ports` para almacenar los índices asignados (mgmt_srv_flow_index, hsi_bundle_index, hsi_sp1_index, hsi_sp2_index) en `_provision_indices[(pon_port, ont_id)]`
    - Implementar `delete_hsi_service_ports`: 3 SNMP SETs con rowStatus=destroy(6) sobre hwExtSrvFlowTable (.15.{sp2_idx}=6, .15.{sp1_idx}=6) y hwExtSrvFlowBundleTable (.3.{bundle_idx}=6)
    - Implementar `delete_management_service_port`: 1 SNMP SET con rowStatus=destroy(6) sobre hwExtSrvFlowTable (.15.{mgmt_idx}=6)
    - Implementar `delete_ont`: 1 SNMP SET con rowStatus=destroy(5) sobre hwGponDeviceOntConfigInfoTable (.10.{ifIndex}.{ontId}=5)
    - _Requerimientos: 2.1, 2.2, 2.3, 2.4, 2.5, 2.6_

  - [x] 3.2 Escribir test de propiedad para estructura SNMP de desaprovisionamiento Huawei
    - **Propiedad 1: Estructura SNMP de desaprovisionamiento Huawei**
    - **Valida: Requerimientos 2.1, 2.2, 2.3, 10.3**

- [x] 4. Implementación de desaprovisionamiento ZTE
  - [x] 4.1 Implementar métodos `delete_*` en `olt_perf_tester/engines/zte.py`
    - Implementar `delete_hsi_service_ports`: 2 SNMP SETs con rowStatus=destroy(6) sobre ZxAnSrvPortCurrStatsTable (.50.{ifIndex}.{hsi_srvPortIdx}=6) y ZxAnSrvPortConfTable (.50.{ifIndex}.{hsi_srvPortIdx}=6)
    - Implementar `delete_management_service_port`: 2 SNMP SETs con rowStatus=destroy(6) sobre ZxAnSrvPortCurrStatsTable (.50.{ifIndex}.{mgmt_srvPortIdx}=6) y ZxAnSrvPortConfTable (.50.{ifIndex}.{mgmt_srvPortIdx}=6)
    - Implementar `delete_ont`: 1 SNMP SET con rowStatus=destroy(6) sobre ZxAnGponSrvOnuMgmtTable (.50.{ifIndex}.{onuIndex}=6)
    - Los índices ZTE son determinísticos (calculados con zte_if_index y zte_srv_port_index), no requieren tracking adicional
    - _Requerimientos: 3.1, 3.2, 3.3, 3.4, 3.5, 3.6_

  - [x] 4.2 Escribir test de propiedad para estructura SNMP de desaprovisionamiento ZTE
    - **Propiedad 2: Estructura SNMP de desaprovisionamiento ZTE**
    - **Valida: Requerimientos 3.1, 3.2, 3.3, 10.4**


  - [x] 4.3 Escribir test de propiedad para orden inverso de operaciones de desaprovisionamiento
    - **Propiedad 3: Orden inverso de operaciones de desaprovisionamiento**
    - **Valida: Requerimientos 2.4, 3.4, 10.2**

  - [x] 4.4 Escribir test de propiedad para consistencia de tiempos de desaprovisionamiento
    - **Propiedad 4: Consistencia de tiempos de desaprovisionamiento**
    - **Valida: Requerimientos 2.5, 3.5**

- [x] 5. Checkpoint - Verificar modelos, configuración y motores de desaprovisionamiento
  - Ensure all tests pass, ask the user if questions arise.

- [x] 6. Extensión del simulador para operaciones destroy
  - [x] 6.1 Modificar `olt_perf_tester/simulator/server.py` para soportar rowStatus=destroy
    - Extender método `handle_set` para aceptar operaciones con rowStatus=destroy(6) y rowStatus=5 (Huawei ONT)
    - Agregar método estático `_has_row_status_destroy(oid_values)` que detecta valores 6 (destroy estándar) y 5 (destroy Huawei ONT)
    - Modificar la validación de rowStatus para aceptar tanto createAndGo como destroy
    - Mantener comportamiento de escenarios: success → ACK, timeout → no respuesta, error → código configurado
    - _Requerimientos: 11.1, 11.2, 11.3, 11.4_

  - [x] 6.2 Escribir test de propiedad para respuesta del simulador a operaciones destroy
    - **Propiedad 17: Respuesta del simulador a operaciones destroy**
    - **Valida: Requerimientos 11.1, 11.2**

- [x] 7. Extensión de concurrencia para desaprovisionamiento
  - [x] 7.1 Extender `olt_perf_tester/concurrency.py` con método `execute_deprovision`
    - Agregar método `execute_deprovision(ont_params_list) -> list[DeprovisionResult]` análogo a `execute()` pero invocando `engine.deprovision_ont()` en lugar de `engine.provision_ont()`
    - Agregar método privado `_deprovision_single(ont_params) -> DeprovisionResult` con emisión de eventos `deprovision_ont_start` y `deprovision_ont_complete`
    - Recolección thread-safe con `threading.Lock`, asignación de trace_id único por ONT
    - Importar `DeprovisionResult` de models
    - _Requerimientos: 4.4, 4.5_

  - [x] 7.2 Escribir test de propiedad para recolección thread-safe de desaprovisionamiento concurrente
    - **Propiedad 7: Recolección thread-safe de desaprovisionamiento concurrente**
    - **Valida: Requerimiento 4.4**

  - [x] 7.3 Escribir test de propiedad para eventos de progreso de desaprovisionamiento
    - **Propiedad 8: Eventos de progreso de desaprovisionamiento**
    - **Valida: Requerimiento 4.5**

- [x] 8. Extensión del servicio de aprovisionamiento con desaprovisionamiento
  - [x] 8.1 Extender `olt_perf_tester/service.py` con método `run_deprovision`
    - Agregar método `run_deprovision(ont_params_list: list[OntParams]) -> list[DeprovisionResult]` que ejecuta desaprovisionamiento secuencial o concurrente según config.concurrency_level
    - Implementar `_run_sequential_deprovision` análogo a `_run_sequential` pero invocando `engine.deprovision_ont()`
    - Implementar `_run_concurrent_deprovision` usando `ConcurrencyExecutor.execute_deprovision()`
    - Emitir eventos de progreso durante el desaprovisionamiento
    - _Requerimientos: 4.1, 4.2, 4.3, 4.4, 4.5_

  - [x] 8.2 Escribir test de propiedad para completitud de DeprovisionResult
    - **Propiedad 5: Completitud de DeprovisionResult**
    - **Valida: Requerimiento 4.2**

  - [x] 8.3 Escribir test de propiedad para resiliencia ante errores de desaprovisionamiento
    - **Propiedad 6: Resiliencia ante errores de desaprovisionamiento**
    - **Valida: Requerimientos 4.3, 6.5**

  - [x] 8.4 Escribir test de propiedad para completitud del logging de desaprovisionamiento
    - **Propiedad 16: Completitud del logging de desaprovisionamiento**
    - **Valida: Requerimiento 10.5**

- [x] 9. Checkpoint - Verificar simulador, concurrencia y servicio de desaprovisionamiento
  - Ensure all tests pass, ask the user if questions arise.

- [x] 10. Servicio de migración y reporte
  - [x] 10.1 Implementar `MigrationService` en `olt_perf_tester/service.py`
    - Crear clase `MigrationService` con constructor que recibe `TestConfig` y `EventEmitter`
    - Implementar método `run_migration() -> MigrationReport` que ejecuta 3 fases secuenciales:
      - Fase 1: Aprovisionamiento inicial usando `ProvisioningService.run_test()` (reutiliza lógica existente)
      - Fase 2: Desaprovisionamiento usando `ProvisioningService.run_deprovision()` con los mismos seriales de Fase 1
      - Fase 3: Re-aprovisionamiento usando `ProvisioningService.run_test()` con los mismos seriales
    - Medir tiempos independientes por fase (wall_clock_time_s, total_duration_s)
    - Calcular `migration_window_time_s = phase2.wall_clock_time_s + phase3.wall_clock_time_s`
    - Emitir eventos: `migration_start`, `migration_phase_start`, `migration_phase_complete`, `migration_complete`
    - Aplicar mismo nivel de concurrencia a las 3 fases
    - _Requerimientos: 5.1, 5.2, 5.3, 5.4, 5.6, 5.7_

  - [x] 10.2 Escribir test de propiedad para consistencia de seriales entre fases de migración
    - **Propiedad 9: Consistencia de seriales entre fases de migración**
    - **Valida: Requerimientos 2.6, 3.6, 5.2**

  - [x] 10.3 Escribir test de propiedad para secuenciación y temporización de fases
    - **Propiedad 10: Secuenciación y temporización de fases de migración**
    - **Valida: Requerimientos 5.1, 5.3, 12.3**

  - [x] 10.4 Escribir test de propiedad para cálculo del Tiempo de Ventana de Migración
    - **Propiedad 11: Cálculo del Tiempo de Ventana de Migración**
    - **Valida: Requerimiento 5.4**

  - [x] 10.5 Escribir test de propiedad para concurrencia consistente entre fases
    - **Propiedad 18: Concurrencia consistente entre fases de migración**
    - **Valida: Requerimiento 5.7**

- [x] 11. Generador de reporte de migración
  - [x] 11.1 Implementar `MigrationReportGenerator` en `olt_perf_tester/report.py`
    - Crear clase `MigrationReportGenerator` con constructor que recibe `MigrationReport`
    - Implementar `generate_console_report() -> str` que incluya: tiempos de Fase 1, Fase 2, Fase 3, Tiempo_Ventana_Migración destacado como métrica principal, nivel de concurrencia, wall_clock_time por fase, estadísticas por fase (promedio, mínimo, máximo), conteo de errores por fase
    - Implementar `export_csv(file_path: str)` con columnas: pon_port, ont_id, serial_number, phase1_total_ms, phase1_status, phase2_total_ms, phase2_status, phase3_total_ms, phase3_status, migration_window_ms
    - _Requerimientos: 5.5, 6.1, 6.2, 6.3, 6.4, 6.5_

  - [x] 11.2 Escribir test de propiedad para completitud del reporte de migración
    - **Propiedad 12: Completitud del reporte de migración y estadísticas**
    - **Valida: Requerimientos 5.5, 6.1, 6.3, 6.4**

  - [x] 11.3 Escribir test de propiedad para round-trip de exportación CSV de migración
    - **Propiedad 13: Round-trip de exportación CSV de migración**
    - **Valida: Requerimientos 6.2, 12.5**

- [x] 12. Extensión de la CLI con modo de migración
  - [x] 12.1 Modificar `olt_perf_tester/cli.py` para soportar argumento `--mode`
    - Agregar argumento `--mode` con choices=["provision", "migration"], default="provision"
    - Modificar `_build_config` para pasar el valor de mode a TestConfig
    - Cuando mode="provision": ejecutar `ProvisioningService.run_test()` (comportamiento actual sin cambios)
    - Cuando mode="migration": instanciar `MigrationService` y ejecutar `run_migration()`, mostrar progreso por fase, generar `MigrationReportGenerator` para consola y CSV
    - Suscribir handler de progreso a eventos de migración para mostrar fase actual y porcentaje
    - _Requerimientos: 12.1, 12.2, 12.3, 12.4, 12.5_

- [x] 13. Checkpoint - Verificar migración completa, reportes y CLI
  - Ensure all tests pass, ask the user if questions arise.

- [x] 14. Backend API web (FastAPI)
  - [x] 14.1 Crear `olt_perf_tester/web/__init__.py` y `olt_perf_tester/web/app.py`
    - Crear paquete `olt_perf_tester/web/`
    - Implementar aplicación FastAPI en `app.py` con título "OLT Perf Tester API"
    - Montar archivos estáticos desde `web/static/`
    - Incluir router de rutas API
    - _Requerimientos: 7.1, 8.1_

  - [x] 14.2 Implementar `olt_perf_tester/web/routes.py` con endpoints REST
    - POST `/api/test`: Recibe `TestConfigRequest` (Pydantic), valida parámetros, inicia prueba (provision o migration) en thread background. Rechaza con HTTP 409 si hay prueba en curso
    - GET `/api/test/status`: Retorna estado actual de la prueba (running/idle/completed, progreso)
    - GET `/api/results`: Retorna resultados de la última prueba completada (HTTP 404 si no hay)
    - GET `/api/results/csv`: Exporta resultados a CSV como StreamingResponse
    - Implementar modelo Pydantic `TestConfigRequest` con validadores para olt_model y mode
    - Singleton de estado de prueba para controlar ejecución concurrente
    - Delegar toda la lógica a ProvisioningService y MigrationService
    - _Requerimientos: 7.2, 7.3, 7.6, 7.7, 8.1, 8.2, 8.4, 8.5_

  - [x] 14.3 Implementar `olt_perf_tester/web/sse.py` con endpoint SSE
    - GET `/api/events`: Stream Server-Sent Events de progreso en tiempo real
    - Suscribir a EventEmitter para reenviar eventos como SSE al cliente
    - Usar `sse-starlette` para implementación SSE
    - Soportar eventos de aprovisionamiento, desaprovisionamiento y migración
    - _Requerimientos: 7.4, 8.3_

  - [x] 14.4 Escribir test de propiedad para rechazo de pruebas concurrentes en el servidor web
    - **Propiedad 14: Rechazo de pruebas concurrentes en el servidor web**
    - **Valida: Requerimiento 8.4**

- [x] 15. Frontend web (Vue.js SPA)
  - [x] 15.1 Crear `olt_perf_tester/web/static/index.html` con aplicación Vue.js SPA
    - Formulario de configuración con todos los parámetros disponibles en la CLI: modelo OLT, IP, comunidad SNMP, shelf, slot, puertos PON, ONTs por puerto, prefijo seriales, perfiles, VLANs, timeout, reintentos, concurrencia, monitoreo CPU
    - Selector de modo de ejecución: aprovisionamiento simple o migración completa
    - Panel de progreso en tiempo real conectado al endpoint SSE `/api/events`: fase actual (en modo migración), puerto PON actual, ONT actual, porcentaje de avance, errores encontrados
    - Vista de resultados al finalizar: reporte completo con tiempos por ONT, estadísticas, Tiempo_Ventana_Migración en modo migración
    - Botón de exportar CSV que invoca GET `/api/results/csv`
    - Usar CDN para Vue.js (sin build step), diseño responsive con CSS
    - _Requerimientos: 7.1, 7.2, 7.3, 7.4, 7.5, 7.6, 7.8_

- [x] 16. Checkpoint - Verificar backend API y frontend web
  - Ensure all tests pass, ask the user if questions arise.

- [x] 17. Contenerización Docker
  - [x] 17.1 Crear `Dockerfile` para imagen CLI
    - Base Python 3.11-slim, copiar código fuente, instalar dependencias de requirements.txt
    - Entrypoint: `python -m olt_perf_tester`
    - _Requerimiento: 9.1_

  - [x] 17.2 Crear `Dockerfile.web` para imagen GUI + API
    - Base Python 3.11-slim, copiar código fuente incluyendo web/, instalar dependencias (incluyendo fastapi, uvicorn, sse-starlette)
    - Exponer puerto 8080
    - Entrypoint: `uvicorn olt_perf_tester.web.app:app --host 0.0.0.0 --port 8080`
    - _Requerimiento: 9.2_

  - [x] 17.3 Crear `docker-compose.yml` con servicios CLI, GUI y Simulador
    - Servicio `simulator`: imagen CLI, comando para levantar simulador, puerto 10161:161, red olt-net
    - Servicio `gui-web`: imagen web, puerto 8080:8080, red olt-net, depends_on simulator
    - Servicio `cli`: imagen CLI, profile "cli" (ejecución ad-hoc con docker-compose run), red olt-net, depends_on simulator
    - Red `olt-net` tipo bridge para comunicación entre contenedores
    - _Requerimientos: 9.3, 9.4, 9.5, 9.6_

- [x] 18. Documentación README extendida
  - [x] 18.1 Actualizar `README.md` con documentación completa
    - Agregar sección de instrucciones de ejecución CLI con todos los argumentos (incluyendo --mode)
    - Agregar al menos 3 ejemplos de ejecución: prueba básica, prueba con concurrencia, prueba de migración completa
    - Agregar instrucciones de instalación de dependencias y entorno virtual
    - Agregar estructura del proyecto actualizada con nuevos módulos (web/, Docker files)
    - Agregar instrucciones para ejecutar tests unitarios y de propiedades (`pytest tests/`)
    - Agregar sección de ejecución con Docker y docker-compose (build, up, run CLI)
    - Agregar sección de GUI web con instrucciones de acceso (http://localhost:8080)
    - _Requerimientos: 1.1, 1.2, 1.3, 1.4, 1.5, 9.7_

- [x] 19. Checkpoint final - Verificar integración completa
  - Ensure all tests pass, ask the user if questions arise.

## Notas

- Las tareas marcadas con `*` son opcionales y pueden omitirse para un MVP más rápido
- Cada tarea referencia los requerimientos específicos para trazabilidad
- Los checkpoints aseguran validación incremental
- Los tests de propiedad usan Hypothesis con mínimo 100 iteraciones por propiedad
- Los archivos de referencia SNMP OID en `eng/` contienen los OIDs exactos necesarios para la implementación de los métodos delete_* de Huawei y ZTE
- Para Huawei, los índices de aprovisionamiento (extSrvFlowIndex, bundleIndex) son auto-incrementales y requieren tracking interno en el engine
- Para ZTE, los índices son determinísticos (calculados con zte_srv_port_index) y no requieren almacenamiento adicional
- El desaprovisionamiento NO se detiene al primer error (a diferencia del aprovisionamiento): intenta todas las operaciones para dejar la OLT lo más limpia posible
- Huawei usa rowStatus=5 (destroy) para la tabla ONT, mientras que ZTE usa rowStatus=6 (destroy) para todas las tablas
