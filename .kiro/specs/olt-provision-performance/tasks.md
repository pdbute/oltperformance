# Plan de Implementación: OLT Provision Performance Tester

## Visión General

Implementación incremental de la herramienta CLI Python para pruebas de rendimiento de aprovisionamiento SNMP sobre OLTs Huawei MA5800 y ZTE C600. Se sigue la estructura de paquetes definida en el diseño (`olt_perf_tester/`), construyendo desde los modelos de datos y utilidades base hasta la integración final CLI, pasando por los motores SNMP, simulador, logging, concurrencia y reportes.

## Tareas

- [x] 1. Scaffolding del proyecto y modelos de datos
  - [x] 1.1 Crear estructura del proyecto y archivos de configuración
    - Crear `olt_perf_tester/__init__.py`, `olt_perf_tester/__main__.py`
    - Crear `requirements.txt` con dependencias: pysnmp, hypothesis
    - Crear `.gitignore` para Python (*.pyc, __pycache__, .venv, *.log, *.csv)
    - Crear `CHANGELOG.md` con entrada inicial v0.1.0
    - Crear `README.md` con instrucciones de instalación, configuración y ejemplos de uso
    - _Requerimientos: 9.1, 9.2, 9.3, 9.4, 9.5_

  - [x] 1.2 Implementar modelos de datos en `olt_perf_tester/models.py`
    - Definir dataclasses: `OntParams`, `OperationResult`, `ProvisionResult`, `TestReport`, `PortSummary`, `CpuSample`, `ProgressInfo`, `ProgressEvent`
    - Implementar propiedades calculadas de `TestReport`: `avg_ont_time_ms`, `min_ont_time_ms`, `max_ont_time_ms`, `success_count`, `error_count`
    - _Requerimientos: 5.3, 5.4, 5.5, 6.1, 6.4, 13.7_

  - [x] 1.3 Implementar `olt_perf_tester/config.py` con `TestConfig`, `LoggingConfig` y `SimulatorConfig`
    - Definir `LoggingConfig` dataclass con defaults: log_level="INFO", log_file_path="olt_perf_tester.log", max_bytes=10MB, backup_count=5
    - Definir `TestConfig` dataclass con todos los parámetros obligatorios y opcionales, incluyendo concurrency_level (default 1)
    - Definir `SimulatorConfig` dataclass con host, port, community, olt_model, scenario, error_code
    - Implementar método de validación: rechazar modelo no soportado, IP inválida, concurrency_level < 1
    - _Requerimientos: 1.1, 1.2, 1.4, 1.5, 11.7, 12.3, 12.4, 13.1, 13.8_

  - [x] 1.4 Escribir test de propiedad para construcción válida de configuración
    - **Propiedad 1: Construcción válida de configuración**
    - **Valida: Requerimientos 1.1, 1.2, 12.3, 12.4, 13.1**

  - [x] 1.5 Escribir test de propiedad para rechazo de entradas inválidas
    - **Propiedad 2: Rechazo de entradas inválidas**
    - **Valida: Requerimientos 1.4, 1.5, 13.8**

- [x] 2. Generación de seriales y cálculo de índices
  - [x] 2.1 Implementar `olt_perf_tester/serial_generator.py`
    - Clase `SerialNumberGenerator` con prefijo configurable (default "TEST")
    - Método `generate(count)` que produce N seriales únicos de 12 chars: prefijo 4 chars + 8 dígitos secuenciales
    - Método estático `to_snmp_hex(serial_ascii)` que convierte serial 12-char a formato hex 16-char para SNMP
    - _Requerimientos: 2.1, 2.2, 2.3, 2.4_

  - [x] 2.2 Escribir test de propiedad para unicidad y formato de seriales
    - **Propiedad 3: Unicidad y formato de seriales generados**
    - **Valida: Requerimientos 2.1, 2.3, 2.4**

  - [x] 2.3 Escribir test de propiedad para conversión hex SNMP
    - **Propiedad 4: Conversión de serial a formato hex SNMP (round-trip parcial)**
    - **Valida: Requerimiento 2.2**

  - [x] 2.4 Implementar `olt_perf_tester/index_calc.py`
    - Función `huawei_if_index(shelf, slot, port)` con fórmula estándar, mínimos shelf=0, slot=0, port=0
    - Función `zte_if_index(shelf, slot, port)` con fórmula: 0x11 + hex(shelf).zfill(2) + hex(slot).zfill(2) + hex(port).zfill(2), mínimos shelf=1, slot=1, port=1
    - Función `zte_srv_port_index(onu_id, srv_port_id)` con fórmula: 0x18 + hex(onuId).zfill(2) + hex(srvPortId).zfill(2) + 00
    - _Requerimientos: 3.4, 4.4, 4.5_

  - [x] 2.5 Escribir test de propiedad para cálculo de ifIndex Huawei
    - **Propiedad 7: Cálculo de ifIndex para Huawei**
    - **Valida: Requerimiento 3.4**

  - [x] 2.6 Escribir test de propiedad para cálculo de índices ZTE
    - **Propiedad 8: Cálculo de índices para ZTE**
    - **Valida: Requerimientos 4.4, 4.5**

- [x] 3. Checkpoint - Verificar modelos, seriales e índices
  - Ensure all tests pass, ask the user if questions arise.

- [x] 4. Sistema de logging y eventos
  - [x] 4.1 Implementar `olt_perf_tester/logging_setup.py`
    - Función `setup_logging(config: LoggingConfig)` que configura dual output: StreamHandler (consola) + RotatingFileHandler (archivo)
    - Formato estructurado: `{ISO_8601_timestamp} | {module_name} | {log_level} | [trace_id={trace_id}] {message}`
    - Rotación automática por tamaño (default 10 MB) con backup_count configurable (default 5)
    - Función `get_trace_logger(trace_id, base_logger)` que retorna LoggerAdapter con trace_id en cada mensaje
    - Nivel mínimo configurable via LoggingConfig
    - _Requerimientos: 12.1, 12.2, 12.3, 12.4, 12.5, 12.11_

  - [x] 4.2 Escribir test de propiedad para formato estructurado de mensajes de log
    - **Propiedad 17: Formato estructurado de mensajes de log**
    - **Valida: Requerimiento 12.2**

  - [x] 4.3 Escribir test de propiedad para filtrado de mensajes por nivel de log
    - **Propiedad 18: Filtrado de mensajes por nivel de log**
    - **Valida: Requerimientos 12.1, 12.3**

  - [x] 4.4 Implementar `olt_perf_tester/events.py`
    - Clase `EventEmitter` con métodos `on(event_type, callback)` y `emit(event_type, data)`
    - Tipos de eventos: `ont_start`, `ont_complete`, `port_start`, `port_complete`, `test_progress`, `error`
    - _Requerimientos: 11.4, 9.7_

  - [x] 4.5 Escribir test de propiedad para orden de eventos de progreso
    - **Propiedad 16: Orden de eventos de progreso**
    - **Valida: Requerimiento 11.4**

- [x] 5. Cliente SNMP y motor base
  - [x] 5.1 Implementar `olt_perf_tester/engines/snmp_client.py`
    - Clase `SNMPClient` wrapper sobre pysnmp con métodos `set(oid_values)` y `get(oids)`
    - Soporte para timeout configurable, reintentos con intervalo configurable
    - Logging DEBUG de request (OIDs, valores, IP, timestamp) y response (OIDs, valores, tiempo_ms)
    - Manejo de errores: timeout, error OLT, conexión fallida
    - _Requerimientos: 3.5, 4.6, 7.1, 7.2, 7.3, 7.4, 12.6, 12.7_

  - [x] 5.2 Escribir test de propiedad para mecanismo de reintentos
    - **Propiedad 13: Mecanismo de reintentos**
    - **Valida: Requerimiento 7.4**

  - [x] 5.3 Escribir test de propiedad para completitud del logging DEBUG de operaciones SNMP
    - **Propiedad 19: Completitud del logging DEBUG de operaciones SNMP**
    - **Valida: Requerimientos 12.6, 12.7**

  - [x] 5.4 Implementar `olt_perf_tester/engines/base.py`
    - Clase abstracta `ProvisioningEngine` (ABC) con métodos: `provision_ont`, `create_ont`, `create_management_service_port`, `create_hsi_service_ports`
    - Lógica común de `provision_ont`: ejecutar create_ont → create_management → create_hsi, detener al primer error, registrar tiempos y trace_id
    - Logging INFO al inicio y fin de cada ONT, ERROR en fallos
    - _Requerimientos: 5.1, 12.8, 12.9, 12.10_

  - [x] 5.5 Escribir test de propiedad para completitud del logging INFO del ciclo de vida
    - **Propiedad 20: Completitud del logging INFO del ciclo de vida de aprovisionamiento**
    - **Valida: Requerimientos 12.8, 12.9**

  - [x] 5.6 Escribir test de propiedad para completitud del logging ERROR en fallos SNMP
    - **Propiedad 21: Completitud del logging ERROR en fallos SNMP**
    - **Valida: Requerimiento 12.10**

- [x] 6. Motores Huawei y ZTE
  - [x] 6.1 Implementar `olt_perf_tester/engines/huawei.py`
    - Clase `HuaweiEngine(ProvisioningEngine)` con los OIDs exactos de las tablas Huawei
    - `create_ont`: 1 SNMP SET atómico con 8 OIDs sobre hwGponDeviceOntConfigInfoTable, timeout 15s
    - `create_management_service_port`: 1 SNMP SET con 13 OIDs sobre hwExtSrvFlowTable
    - `create_hsi_service_ports`: 3 SNMP SETs (bundle + service port 1 GEM=1 cos=0 + service port 2 GEM=4 cos=2)
    - Usar `huawei_if_index` de index_calc para calcular ifIndex
    - _Requerimientos: 3.1, 3.2, 3.3, 3.4, 3.5_

  - [x] 6.2 Escribir test de propiedad para estructura de operaciones SNMP Huawei
    - **Propiedad 5: Estructura de operaciones SNMP para Huawei**
    - **Valida: Requerimientos 3.1, 3.2, 3.3**

  - [x] 6.3 Implementar `olt_perf_tester/engines/zte.py`
    - Clase `ZteEngine(ProvisioningEngine)` con los OIDs exactos de las tablas ZTE
    - `create_ont`: 3 SNMP SETs (ZxAnGponSrvOnuMgmtTable + line profile + service profile), timeout 5s
    - `create_management_service_port`: 2 SNMP SETs (ZxAnSrvPortConfTable + estadísticas rendimiento)
    - `create_hsi_service_ports`: 2 SNMP SETs (service port datos + estadísticas rendimiento)
    - Usar `zte_if_index` y `zte_srv_port_index` de index_calc
    - _Requerimientos: 4.1, 4.2, 4.3, 4.4, 4.5, 4.6_

  - [x] 6.4 Escribir test de propiedad para estructura de operaciones SNMP ZTE
    - **Propiedad 6: Estructura de operaciones SNMP para ZTE**
    - **Valida: Requerimientos 4.1, 4.2, 4.3**

- [x] 7. Checkpoint - Verificar motores SNMP y logging
  - Ensure all tests pass, ask the user if questions arise.

- [x] 8. Simulador OLT
  - [x] 8.1 Implementar `olt_perf_tester/simulator/server.py`
    - Clase `OLTSimulator` que implementa un agente SNMP local con pysnmp
    - Escucha en IP:puerto configurables (default 127.0.0.1:161)
    - Selección de modelo OLT a emular (Huawei/ZTE) por parámetro
    - Soporte para escenarios: success (default), timeout, error con código configurable
    - Validación de rowStatus=createAndGo en SETs recibidos
    - _Requerimientos: 10.1, 10.5, 10.6, 10.7, 10.8, 10.9, 10.10_

  - [x] 8.2 Implementar `olt_perf_tester/simulator/huawei_handler.py`
    - Clase `HuaweiOIDHandler` que reconoce OIDs de tablas Huawei: hwGponDeviceOntConfigInfoTable, hwExtSrvFlowTable, hwExtSrvFlowBundleTable
    - Respuesta exitosa con ACK incluyendo OIDs y valores enviados
    - _Requerimientos: 10.2, 10.4_

  - [x] 8.3 Implementar `olt_perf_tester/simulator/zte_handler.py`
    - Clase `ZteOIDHandler` que reconoce OIDs de tablas ZTE: ZxAnGponSrvOnuMgmtTable, ZxAnSrvPortConfTable, ZxAnSrvPortCurrStatsTable, ZxAnPonSrvOnuSepPrfConfTable
    - Respuesta exitosa con ACK incluyendo OIDs y valores enviados
    - _Requerimientos: 10.3, 10.4_

  - [x] 8.4 Escribir test de propiedad para respuesta del simulador a SETs válidos
    - **Propiedad 14: Respuesta del simulador a SETs válidos**
    - **Valida: Requerimientos 10.2, 10.3, 10.4, 10.5, 10.6**

- [x] 9. Concurrencia y recolección de resultados
  - [x] 9.1 Implementar `olt_perf_tester/concurrency.py`
    - Clase `ConcurrencyExecutor` con `ThreadPoolExecutor` y `max_workers` configurable
    - Método `execute(ont_params_list)` que ejecuta aprovisionamientos con concurrencia limitada
    - Recolección thread-safe de resultados usando `threading.Lock`
    - Asignación de trace_id único (UUID) a cada ONT
    - Cada thread maneja errores independientemente, sin cancelar los demás
    - _Requerimientos: 13.2, 13.3, 13.4, 13.5, 13.6_

  - [x] 9.2 Escribir test de propiedad para límite de concurrencia
    - **Propiedad 23: Límite de concurrencia**
    - **Valida: Requerimientos 13.3, 13.4**

  - [x] 9.3 Escribir test de propiedad para recolección thread-safe de resultados
    - **Propiedad 24: Recolección thread-safe de resultados con timing válido bajo concurrencia**
    - **Valida: Requerimientos 13.5, 13.6**

  - [x] 9.4 Escribir test de propiedad para comportamiento secuencial cuando concurrency=1
    - **Propiedad 25: Comportamiento secuencial cuando concurrency=1**
    - **Valida: Requerimiento 13.2**

  - [x] 9.5 Escribir test de propiedad para unicidad y propagación del trace ID
    - **Propiedad 22: Unicidad y propagación del trace ID**
    - **Valida: Requerimiento 12.11**

- [x] 10. Servicio de aprovisionamiento y monitoreo CPU
  - [x] 10.1 Implementar `olt_perf_tester/service.py`
    - Clase `ProvisioningService` como orquestador principal, independiente de CLI
    - Constructor recibe `TestConfig` y `EventEmitter`
    - Método `run_test()` que: genera seriales, selecciona engine (Huawei/ZTE), ejecuta aprovisionamiento secuencial o concurrente según config.concurrency_level, recolecta resultados, genera TestReport
    - Método `get_progress()` que retorna ProgressInfo
    - Emisión de eventos: port_start, ont_start, ont_complete, port_complete, test_progress
    - Verificación de conectividad SNMP al inicio (terminar si falla)
    - _Requerimientos: 5.1, 5.2, 7.3, 11.1, 11.2, 11.3, 11.4, 11.5, 11.6, 11.7, 13.2, 13.3, 13.4_

  - [x] 10.2 Escribir test de propiedad para consistencia de tiempos de ejecución
    - **Propiedad 9: Consistencia de tiempos de ejecución**
    - **Valida: Requerimientos 5.3, 5.4, 5.5**

  - [x] 10.3 Escribir test de propiedad para completitud de registros de error
    - **Propiedad 12: Completitud de registros de error**
    - **Valida: Requerimientos 6.4, 7.1, 7.2**

  - [x] 10.4 Implementar `olt_perf_tester/cpu_monitor.py`
    - Clase `CpuMonitor` que ejecuta consultas SNMP GET de CPU en hilo separado
    - OID Huawei: hwEntityCpuUsage (1.3.6.1.4.1.2011.5.25.31.1.1.1.1.5)
    - Intervalo de muestreo configurable (default 5s)
    - Registro de cada lectura con timestamp
    - _Requerimientos: 8.1, 8.2, 8.3, 8.4, 8.5_

  - [x] 10.5 Escribir test de propiedad para validez de muestras de CPU
    - **Propiedad 15: Validez de muestras de CPU**
    - **Valida: Requerimiento 8.3**

- [x] 11. Checkpoint - Verificar servicio, concurrencia y simulador
  - Ensure all tests pass, ask the user if questions arise.

- [x] 12. Reportes y exportación CSV
  - [x] 12.1 Implementar `olt_perf_tester/report.py`
    - Clase `ReportGenerator` con métodos para generar reporte consola y exportar CSV
    - Reporte consola: tiempo total, promedio/min/max por ONT, tiempo por Puerto PON, conteo errores, concurrency_level, wall_clock_time
    - Exportación CSV: una fila por ONT con campos: puerto PON, ONT ID, tiempo creación ONT, tiempo Management, tiempo HSI, tiempo total, estado (éxito/error)
    - _Requerimientos: 6.1, 6.2, 6.3, 6.4, 13.7_

  - [x] 12.2 Escribir test de propiedad para consistencia de estadísticas del reporte
    - **Propiedad 10: Consistencia de estadísticas del reporte**
    - **Valida: Requerimientos 6.1, 13.7**

  - [x] 12.3 Escribir test de propiedad para round-trip de exportación CSV
    - **Propiedad 11: Round-trip de exportación CSV**
    - **Valida: Requerimiento 6.3**

- [x] 13. CLI e integración final
  - [x] 13.1 Implementar `olt_perf_tester/cli.py`
    - Parser argparse con argumentos obligatorios: --model, --host, --community
    - Argumentos opcionales: --shelf, --slot, --ports, --onts-per-port, --serial-prefix, --line-profile, --service-profile, --mgmt-vlan, --hsi-vlan, --snmp-timeout, --snmp-retries, --concurrency, --cpu-monitor, --cpu-interval, --log-level, --log-file, --csv-output
    - Validación de parámetros y construcción de TestConfig
    - Barra de progreso/indicador de avance suscrito a eventos del servicio
    - Delegación completa a ProvisioningService
    - Mostrar reporte en consola al finalizar
    - _Requerimientos: 1.1, 1.2, 1.3, 9.1, 9.6, 9.7, 11.5, 12.3, 13.1_

  - [x] 13.2 Implementar `olt_perf_tester/__main__.py` como entry point
    - Importar y ejecutar la función principal de cli.py
    - Permitir ejecución con `python -m olt_perf_tester`
    - _Requerimiento: 9.1_

  - [x] 13.3 Crear `olt_perf_tester/engines/__init__.py` y `olt_perf_tester/simulator/__init__.py`
    - Exportar clases principales de cada subpaquete
    - Factory function para seleccionar engine según modelo OLT
    - _Requerimiento: 11.1_

- [x] 14. Checkpoint final - Verificar integración completa
  - Ensure all tests pass, ask the user if questions arise.

## Notas

- Las tareas marcadas con `*` son opcionales y pueden omitirse para un MVP más rápido
- Cada tarea referencia los requerimientos específicos para trazabilidad
- Los checkpoints aseguran validación incremental
- Los tests de propiedad usan Hypothesis con mínimo 100 iteraciones por propiedad
- Los archivos de referencia SNMP OID en `eng/` contienen los OIDs exactos necesarios para la implementación de los motores Huawei y ZTE
