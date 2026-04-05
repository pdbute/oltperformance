# Documento de Requerimientos — OLT Web Enhancements

## Introducción

Este documento define los requerimientos para un conjunto de mejoras a la interfaz web del OLT Perf Tester. Las mejoras incluyen: (1) botón Home en vistas de error y reporte, (2) CSV con detalle extendido de configuración por ONT, (3) consulta de ONT por serial number vía SNMP/TL1/SSH, (4) migración en dos pasos separados con carga de CSV intermedia, y (5) base de datos SQLite interna para persistencia de ONTs aprovisionadas.

## Glosario

- **Web_App**: La aplicación web FastAPI + Vue.js SPA que sirve como interfaz gráfica del OLT Perf Tester.
- **Frontend**: La interfaz de usuario Vue.js SPA servida como `index.html` estático.
- **Backend**: El servidor FastAPI que expone los endpoints REST y SSE.
- **CSV_Exporter**: El componente que genera archivos CSV con resultados de pruebas.
- **ONT_Query_Service**: Nuevo servicio backend que consulta la configuración de una ONT en la OLT real por serial number.
- **Migration_Orchestrator**: El componente `MigrationService` que orquesta el flujo de migración en fases.
- **ONT_Store**: Nueva capa de persistencia SQLite que almacena registros de ONTs aprovisionadas.
- **Provision_Phase**: Fase de aprovisionamiento inicial (crear ONTs en la OLT).
- **Migration_Phase**: Fase de migración (borrar + re-aprovisionar ONTs previamente aprovisionadas).
- **OLT**: Optical Line Terminal, equipo de red Huawei MA5800 o ZTE C600.
- **ONT**: Optical Network Terminal, equipo de cliente conectado a la OLT.
- **Serial_Number**: Identificador único de 12 caracteres ASCII de una ONT.

## Requerimientos

### Requerimiento 1: Botón Home en vistas de error y reporte

**User Story:** Como operador, quiero poder volver a la pantalla de configuración desde las vistas de error y de resultados, para poder iniciar una nueva prueba sin recargar la página.

#### Criterios de Aceptación

1. WHEN la vista de resultados se muestra al completar una prueba, THE Frontend SHALL mostrar un botón "Volver al Inicio" que navegue a la vista de configuración.
2. WHEN la vista de resultados muestra un error de prueba, THE Frontend SHALL mostrar un botón "Volver al Inicio" que navegue a la vista de configuración.
3. WHEN el usuario hace clic en el botón "Volver al Inicio", THE Frontend SHALL reiniciar el estado de la aplicación (limpiar resultados, errores y progreso) y mostrar la vista de configuración.
4. WHEN la vista de progreso muestra que la prueba finalizó con error, THE Frontend SHALL mostrar un botón "Volver al Inicio" que navegue a la vista de configuración.

### Requerimiento 2: CSV con detalle extendido de configuración por ONT

**User Story:** Como operador, quiero que el CSV exportado incluya el serial number y los detalles de configuración de cada ONT (perfiles, VLANs), para tener un registro completo de lo aprovisionado.

#### Criterios de Aceptación

1. WHEN el usuario exporta un CSV en modo provision, THE CSV_Exporter SHALL incluir las columnas: serial_number, line_profile, service_profile, mgmt_vlan, mgmt_user_vlan, hsi_vlan, hsi_user_vlan, además de las columnas existentes.
2. WHEN el usuario exporta un CSV en modo migration, THE CSV_Exporter SHALL incluir las columnas: line_profile, service_profile, mgmt_vlan, hsi_vlan, además de las columnas existentes.
3. THE CSV_Exporter SHALL mantener compatibilidad con las columnas existentes (pon_port, ont_id, total_ms, status para provision; pon_port, ont_id, serial_number, phase*_total_ms, phase*_status, migration_window_ms para migration).
4. WHEN los datos de configuración de una ONT no están disponibles, THE CSV_Exporter SHALL escribir cadenas vacías en las columnas de configuración correspondientes.

### Requerimiento 3: Consulta de ONT por serial number

**User Story:** Como operador, quiero consultar la configuración actual de una ONT en la OLT ingresando su serial number, para verificar el estado de aprovisionamiento sin acceder directamente a la OLT.

#### Criterios de Aceptación

1. THE Frontend SHALL mostrar una sección "Consulta de ONT" en la vista de configuración (home) con un formulario que solicite: serial number, dirección IP de la OLT, comunidad SNMP, puerto SNMP, modelo de OLT (Huawei/ZTE), shelf, slot y puerto PON.
2. WHEN el usuario envía una consulta de ONT, THE Backend SHALL exponer un endpoint `GET /api/ont/query` que acepte los parámetros de conexión y el serial number.
3. WHEN se recibe una consulta para una OLT Huawei, THE ONT_Query_Service SHALL ejecutar SNMP GET sobre la tabla `hwGponDeviceOntConfigInfoTable` (OID base 1.3.6.1.4.1.2011.6.128.1.1.2.43.1) para obtener: authMethod, serial number, línea de perfil, perfil de servicio, descripción y rowStatus de la ONT.
4. WHEN se recibe una consulta para una OLT ZTE, THE ONT_Query_Service SHALL ejecutar SNMP GET sobre la tabla `ZxAnGponSrvOnuMgmtTable` (OID base 1.3.6.1.4.1.3902.1082.500.10.2.3.3.1) para obtener: typeName, regMode, serial number, descripción y rowStatus de la ONT.
5. WHEN se recibe una consulta para una OLT Huawei, THE ONT_Query_Service SHALL ejecutar SNMP GET sobre la tabla `hwExtSrvFlowTable` (OID base 1.3.6.1.4.1.2011.5.14.5.2.1) para obtener los service ports configurados (VLANs, GEM ports, traffic profiles).
6. WHEN se recibe una consulta para una OLT ZTE, THE ONT_Query_Service SHALL ejecutar SNMP GET sobre la tabla `ZxAnSrvPortConfTable` (OID base 1.3.6.1.4.1.3902.1082.110.5.2.2.1) para obtener los service ports configurados (VLANs, service mode, bridge interface).
7. IF la ONT no se encuentra en la OLT, THEN THE ONT_Query_Service SHALL retornar un error con código HTTP 404 y un mensaje descriptivo indicando que la ONT con el serial number proporcionado no fue encontrada.
8. IF ocurre un error de conexión SNMP durante la consulta, THEN THE ONT_Query_Service SHALL retornar un error con código HTTP 502 y un mensaje descriptivo del fallo de conexión.
9. WHEN la consulta es exitosa, THE Frontend SHALL mostrar los datos de la ONT en un panel de resultados con la información de configuración obtenida (perfiles, VLANs, service ports, estado).
10. THE ONT_Query_Service SHALL soportar únicamente el protocolo SNMP como mecanismo de consulta en esta versión inicial. El soporte para TL1 y SSH se implementará en versiones futuras.

### Requerimiento 4: Migración en dos pasos separados

**User Story:** Como operador, quiero separar la migración en dos pasos independientes (aprovisionamiento y migración), para poder ejecutar el aprovisionamiento, verificar los resultados, y luego ejecutar la migración en un momento diferente.

#### Criterios de Aceptación

1. THE Frontend SHALL ofrecer tres modos de ejecución en el selector de modo: "Aprovisionamiento Simple", "Migración Completa" (flujo actual de 3 fases continuas), y "Migración en Dos Pasos".
2. WHEN el usuario selecciona "Migración en Dos Pasos", THE Frontend SHALL mostrar dos sub-opciones: "Paso 1: Aprovisionamiento" y "Paso 2: Migración (Borrar + Re-aprovisionar)".
3. WHEN el usuario ejecuta el Paso 1 de la migración en dos pasos, THE Migration_Orchestrator SHALL ejecutar únicamente la fase de aprovisionamiento (crear ONTs) y almacenar los resultados (serial numbers, pon_port, ont_id, configuración) en el ONT_Store.
4. WHEN el Paso 1 finaliza exitosamente, THE Frontend SHALL mostrar los resultados del aprovisionamiento y ofrecer la opción de exportar un CSV con los seriales de las ONTs aprovisionadas.
5. WHEN el usuario selecciona el Paso 2 de la migración, THE Frontend SHALL solicitar la carga de un archivo CSV que contenga los serial numbers de las ONTs aprovisionadas en el Paso 1.
6. WHEN el usuario carga el CSV para el Paso 2, THE Backend SHALL validar que el CSV contenga al menos las columnas: serial_number, pon_port, ont_id.
7. IF el CSV cargado para el Paso 2 contiene filas con serial numbers que no se encuentran en el ONT_Store, THEN THE Backend SHALL retornar un error HTTP 422 indicando los serial numbers no encontrados.
8. WHEN el Paso 2 se ejecuta, THE Migration_Orchestrator SHALL ejecutar secuencialmente: (a) desaprovisionamiento de las ONTs listadas en el CSV, y (b) re-aprovisionamiento de las mismas ONTs.
9. WHEN el Paso 2 finaliza, THE Frontend SHALL mostrar el reporte de migración con los tiempos de desaprovisionamiento y re-aprovisionamiento, incluyendo el Tiempo_Ventana_Migración.
10. THE Backend SHALL exponer un endpoint `POST /api/test` con `mode: "migration_step1"` para el Paso 1 y un endpoint `POST /api/migration/step2` que acepte el CSV para el Paso 2.

### Requerimiento 5: Base de datos SQLite interna (ONT Store)

**User Story:** Como operador, quiero que el sistema persista la información de las ONTs aprovisionadas en una base de datos local, para poder consultar y reutilizar esa información entre sesiones y pasos de migración.

#### Criterios de Aceptación

1. THE ONT_Store SHALL utilizar SQLite como motor de base de datos, almacenando el archivo en la ruta `data/olt_perf_tester.db`.
2. THE ONT_Store SHALL crear automáticamente la base de datos y las tablas necesarias al iniciar la aplicación si no existen.
3. THE ONT_Store SHALL almacenar por cada ONT aprovisionada: serial_number, pon_port, ont_id, shelf, slot, line_profile, service_profile, mgmt_vlan, mgmt_user_vlan, hsi_vlan, hsi_user_vlan, olt_host, olt_model, timestamp de aprovisionamiento, y estado (provisioned, deprovisioned, reprovisioned).
4. WHEN el Paso 1 de la migración en dos pasos finaliza exitosamente, THE ONT_Store SHALL insertar un registro por cada ONT aprovisionada con estado "provisioned".
5. WHEN el Paso 2 de la migración completa la fase de desaprovisionamiento, THE ONT_Store SHALL actualizar el estado de las ONTs afectadas a "deprovisioned".
6. WHEN el Paso 2 de la migración completa la fase de re-aprovisionamiento, THE ONT_Store SHALL actualizar el estado de las ONTs afectadas a "reprovisioned".
7. THE Backend SHALL exponer un endpoint `GET /api/ont/store` que retorne la lista de ONTs almacenadas, con soporte para filtrado por olt_host, olt_model y estado.
8. IF la base de datos SQLite no puede ser creada o accedida, THEN THE ONT_Store SHALL registrar el error en el log y permitir que la aplicación continúe funcionando sin persistencia (modo degradado).
9. THE ONT_Store SHALL utilizar una única conexión SQLite con modo WAL (Write-Ahead Logging) para soportar lecturas concurrentes desde el thread de la API mientras el thread de prueba escribe resultados.

