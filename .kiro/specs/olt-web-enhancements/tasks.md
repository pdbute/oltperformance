# Plan de Implementación: OLT Web Enhancements

## Visión General

Implementación incremental de 5 mejoras a la interfaz web del OLT Perf Tester: botón Home, CSV extendido, consulta de ONT por serial, migración en dos pasos, y ONT Store SQLite. Cada tarea construye sobre las anteriores, priorizando la capa de persistencia (ONT Store) como base para las funcionalidades dependientes.

## Tareas

- [x] 1. Implementar ONT Store (SQLite)
  - [x] 1.1 Crear módulo `olt_perf_tester/store.py` con la clase `OntStore` y el dataclass `OntRecord`
    - Definir `OntRecord` con campos: serial_number, pon_port, ont_id, shelf, slot, line_profile, service_profile, mgmt_vlan, mgmt_user_vlan, hsi_vlan, hsi_user_vlan, olt_host, olt_model, provisioned_at, status
    - Implementar `__init__` con ruta configurable (`data/olt_perf_tester.db`), conexión SQLite con WAL mode
    - Implementar `initialize()` que crea la tabla `ont_records` con constraint UNIQUE(serial_number, olt_host)
    - Implementar modo degradado: si la BD no puede crearse, `_degraded = True`, operaciones de escritura son no-op, lecturas retornan listas vacías
    - _Requerimientos: 5.1, 5.2, 5.8, 5.9_

  - [x] 1.2 Implementar operaciones CRUD del OntStore
    - `insert_provisioned(records)`: inserta ONTs con estado "provisioned"
    - `update_status(serial_numbers, olt_host, new_status)`: actualiza estado por serial number
    - `get_by_serials(serial_numbers, olt_host)`: retorna registros por serial number
    - `list_records(olt_host, olt_model, status)`: retorna registros con filtrado opcional
    - `close()`: cierra la conexión SQLite
    - _Requerimientos: 5.3, 5.4, 5.5, 5.6, 5.7_

  - [x] 1.3 Test de propiedad: Round-trip de OntStore
    - **Propiedad 10: Round-trip de OntStore**
    - **Valida: Requerimiento 5.3**

  - [x] 1.4 Test de propiedad: OntStore crea tablas automáticamente
    - **Propiedad 11: OntStore crea tablas automáticamente**
    - **Valida: Requerimiento 5.2**

  - [x] 1.5 Test de propiedad: Transiciones de estado en OntStore
    - **Propiedad 12: Transiciones de estado en OntStore**
    - **Valida: Requerimientos 5.5, 5.6**

  - [x] 1.6 Test de propiedad: Filtrado del OntStore
    - **Propiedad 13: Filtrado del OntStore**
    - **Valida: Requerimiento 5.7**

- [x] 2. Checkpoint — Verificar ONT Store
  - Asegurar que todos los tests pasan, preguntar al usuario si surgen dudas.

- [x] 3. Implementar CSV con detalle extendido
  - [x] 3.1 Extender `TestState` en `routes.py` para almacenar `_ont_params_by_key`
    - Agregar campo `_ont_params_by_key: dict[tuple[int, int], OntParams]` a `TestState`
    - Poblar el diccionario en `_run_test_background` después de construir los `OntParams`
    - _Requerimientos: 2.1, 2.2_

  - [x] 3.2 Extender `_write_provision_csv` con columnas de configuración
    - Agregar columnas: serial_number, line_profile, service_profile, mgmt_vlan, mgmt_user_vlan, hsi_vlan, hsi_user_vlan
    - Mantener columnas existentes: pon_port, ont_id, total_ms, status
    - Si OntParams no disponible para una ONT, escribir cadenas vacías en columnas de configuración
    - _Requerimientos: 2.1, 2.3, 2.4_

  - [x] 3.3 Extender `_write_migration_csv` con columnas de configuración
    - Agregar columnas: line_profile, service_profile, mgmt_vlan, hsi_vlan
    - Mantener columnas existentes intactas
    - Si OntParams no disponible, escribir cadenas vacías
    - _Requerimientos: 2.2, 2.3, 2.4_

  - [x] 3.4 Test de propiedad: CSV de provision contiene todas las columnas requeridas
    - **Propiedad 2: CSV de provision contiene todas las columnas requeridas**
    - **Valida: Requerimientos 2.1, 2.3**

  - [x] 3.5 Test de propiedad: CSV de migración contiene todas las columnas requeridas
    - **Propiedad 3: CSV de migración contiene todas las columnas requeridas**
    - **Valida: Requerimientos 2.2, 2.3**

- [x] 4. Checkpoint — Verificar CSV extendido
  - Asegurar que todos los tests pasan, preguntar al usuario si surgen dudas.

- [x] 5. Implementar consulta de ONT por serial number
  - [x] 5.1 Crear módulo `olt_perf_tester/web/ont_query.py` con `OntQueryService`
    - Definir `OntQueryResult` dataclass con campos: found, serial_number, olt_model, ont_info, service_ports
    - Implementar `query_huawei(shelf, slot, pon_port, ont_id)` con SNMP GET sobre `hwGponDeviceOntConfigInfoTable` y `hwExtSrvFlowTable`
    - Implementar `query_zte(shelf, slot, pon_port, ont_id)` con SNMP GET sobre `ZxAnGponSrvOnuMgmtTable` y `ZxAnSrvPortConfTable`
    - Implementar resolución de ont_id a partir de serial number: iterar ont_id 0..127, batch GETs, comparar serial
    - _Requerimientos: 3.2, 3.3, 3.4, 3.5, 3.6, 3.10_

  - [x] 5.2 Agregar endpoint `GET /api/ont/query` en `routes.py`
    - Definir `OntQueryRequest` Pydantic model con: serial_number, olt_host, snmp_community, snmp_port, olt_model, shelf, slot, pon_port
    - Crear SNMPClient con los parámetros de conexión
    - Invocar `OntQueryService` según el modelo de OLT
    - Retornar 404 si ONT no encontrada, 502 si error de conexión SNMP
    - _Requerimientos: 3.2, 3.7, 3.8_

  - [x] 5.3 Agregar panel "Consulta de ONT" en el frontend (`index.html`)
    - Agregar sección en la vista de configuración con formulario: serial number, IP OLT, comunidad SNMP, puerto SNMP, modelo OLT, shelf, slot, puerto PON
    - Implementar llamada a `GET /api/ont/query` con los parámetros del formulario
    - Mostrar resultados en panel con información de configuración (perfiles, VLANs, service ports, estado)
    - Manejar errores 404 ("ONT no encontrada") y 502 ("Error de conexión SNMP")
    - _Requerimientos: 3.1, 3.9_

  - [x] 5.4 Test de propiedad: Consulta Huawei genera OIDs correctos
    - **Propiedad 4: Consulta Huawei genera OIDs correctos**
    - **Valida: Requerimientos 3.3, 3.5**

  - [x] 5.5 Test de propiedad: Consulta ZTE genera OIDs correctos
    - **Propiedad 5: Consulta ZTE genera OIDs correctos**
    - **Valida: Requerimientos 3.4, 3.6**

  - [x] 5.6 Test de propiedad: ONT no encontrada retorna 404
    - **Propiedad 6: ONT no encontrada retorna 404**
    - **Valida: Requerimiento 3.7**

  - [x] 5.7 Test de propiedad: Error de conexión SNMP retorna 502
    - **Propiedad 7: Error de conexión SNMP retorna 502**
    - **Valida: Requerimiento 3.8**

- [x] 6. Checkpoint — Verificar consulta de ONT
  - Asegurar que todos los tests pasan, preguntar al usuario si surgen dudas.

- [x] 7. Implementar migración en dos pasos
  - [x] 7.1 Extender `TestConfig` y `TestConfigRequest` para soportar nuevos modos
    - Agregar `"migration_step1"` como modo válido en `TestConfig.validate()` y `TestConfigRequest.validate_mode()`
    - _Requerimientos: 4.1, 4.10_

  - [x] 7.2 Implementar lógica de Paso 1 en `_run_test_background`
    - Cuando `mode === "migration_step1"`: ejecutar solo aprovisionamiento (como provision)
    - Al completar, insertar resultados en ONT Store con estado "provisioned"
    - Almacenar `_ont_params_by_key` en `TestState` para CSV descargable
    - _Requerimientos: 4.3, 4.4, 5.4_

  - [x] 7.3 Implementar endpoint `POST /api/migration/step2` y `GET /api/ont/store`
    - `POST /api/migration/step2`: acepta CSV multipart, valida columnas (serial_number, pon_port, ont_id), valida seriales en ONT Store
    - Retornar 422 si columnas faltantes o seriales no encontrados
    - Ejecutar desaprovisionamiento + re-aprovisionamiento secuencialmente
    - Actualizar estados en ONT Store: "deprovisioned" → "reprovisioned"
    - `GET /api/ont/store`: retorna lista de ONTs con filtrado por olt_host, olt_model, status
    - _Requerimientos: 4.5, 4.6, 4.7, 4.8, 4.9, 4.10, 5.5, 5.6, 5.7_

  - [x] 7.4 Extender frontend para migración en dos pasos
    - Agregar opción "Migración en Dos Pasos" al selector de modo
    - Mostrar sub-opciones: "Paso 1: Aprovisionamiento" y "Paso 2: Migración"
    - Paso 1: botón que envía `POST /api/test {mode: "migration_step1"}`
    - Paso 2: formulario de carga CSV + botón que envía `POST /api/migration/step2`
    - Mostrar reporte de migración con tiempos de desaprovisionamiento y re-aprovisionamiento
    - _Requerimientos: 4.1, 4.2, 4.4, 4.5, 4.9_

  - [x] 7.5 Test de propiedad: Validación de CSV rechaza columnas faltantes
    - **Propiedad 8: Validación de CSV rechaza columnas faltantes**
    - **Valida: Requerimiento 4.6**

  - [x] 7.6 Test de propiedad: CSV con seriales desconocidos retorna 422
    - **Propiedad 9: CSV con seriales desconocidos retorna 422**
    - **Valida: Requerimiento 4.7**

- [x] 8. Checkpoint — Verificar migración en dos pasos
  - Asegurar que todos los tests pasan, preguntar al usuario si surgen dudas.

- [x] 9. Implementar botón Home en vistas de error y reporte
  - [x] 9.1 Agregar función `goHome()` y botón "Volver al Inicio" en el frontend
    - Implementar `goHome()` que: cierra SSE, reinicia estado completo (results, resultError, errorMsg, eventLog, progreso), cambia view a 'config'
    - Agregar botón en vista de resultados (junto a "Nueva Prueba")
    - Agregar botón en vista de resultados con error (como acción principal)
    - Agregar botón en vista de progreso cuando la prueba finalizó con error
    - _Requerimientos: 1.1, 1.2, 1.3, 1.4_

  - [x] 9.2 Test de propiedad: goHome reinicia el estado completo
    - **Propiedad 1: goHome reinicia el estado completo**
    - **Valida: Requerimiento 1.3**

- [x] 10. Checkpoint final — Verificar integración completa
  - Asegurar que todos los tests pasan, preguntar al usuario si surgen dudas.

## Notas

- Las tareas marcadas con `*` son opcionales y pueden omitirse para un MVP más rápido.
- Cada tarea referencia requerimientos específicos para trazabilidad.
- Los checkpoints aseguran validación incremental.
- Los tests de propiedades validan propiedades universales de correctitud con Hypothesis.
- Los tests unitarios validan ejemplos específicos y edge cases.
