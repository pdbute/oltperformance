# Documento de Requerimientos

## Introducción

Aplicación Python de línea de comandos para ejecutar pruebas de rendimiento de aprovisionamiento SNMP sobre OLTs Huawei MA5800 y ZTE C600. En el contexto de un proyecto de migración de clientes, la aplicación mide el tiempo de respuesta al aprovisionar clientes en puertos PON, simulando la carga completa de 64 ONTs por puerto con números de serie ficticios autogenerados. El aprovisionamiento de cada cliente incluye la creación de la ONT, el service port de gestión (Management) y los service ports de datos (HSI), utilizando operaciones SNMP SET según los OIDs específicos de cada fabricante.

## Glosario

- **Aplicación**: La herramienta CLI de Python para pruebas de rendimiento de aprovisionamiento.
- **OLT**: Optical Line Terminal. Equipo de red que termina la fibra óptica en la central. Modelos soportados: Huawei MA5800 y ZTE C600.
- **ONT**: Optical Network Terminal. Equipo del lado del cliente en una red PON.
- **Puerto_PON**: Puerto de red GPON en la OLT donde se conectan las ONTs. Soporta hasta 64 ONTs (configurable).
- **Aprovisionamiento_Cliente**: Secuencia completa de operaciones SNMP SET para registrar una ONT y configurar sus service ports (Management y HSI) en la OLT.
- **Número_Serie_Ficticio**: Serial number de 12 caracteres ASCII generado automáticamente para simular ONTs durante las pruebas. Se convierte a formato hexadecimal de 16 caracteres para SNMP (primeros 4 caracteres ASCII a hex, últimos 8 se mantienen).
- **Service_Port_Management**: Puerto de servicio VLAN de gestión configurado por SNMP para cada ONT aprovisionada.
- **Service_Port_HSI**: Puertos de servicio de datos (High Speed Internet) configurados por SNMP, incluyendo bundle y service ports con diferentes GEM ports y CoS.
- **Comunidad_SNMP**: Cadena de comunidad SNMPv2c utilizada para autenticación en las operaciones SET contra la OLT.
- **ifIndex**: Índice de interfaz del puerto PON calculado a partir de shelf, slot y port. La fórmula difiere entre Huawei y ZTE.
- **Reporte_Resultados**: Salida generada por la Aplicación con los tiempos de ejecución y estadísticas de las pruebas de rendimiento.
- **Monitor_CPU**: Funcionalidad opcional que consulta el uso de CPU de la OLT durante el aprovisionamiento mediante SNMP GET.
- **Simulador_OLT**: Agente SNMP local que emula las respuestas de una OLT real (Huawei MA5800 o ZTE C600) para permitir desarrollo y pruebas sin conectividad a equipos reales.
- **Capa_Servicio**: Módulo Python que encapsula la lógica de negocio de la Aplicación (aprovisionamiento, generación de seriales, reportes) de forma independiente a la interfaz de usuario (CLI, API web, GUI).
- **Escenario_Simulación**: Configuración del Simulador_OLT que define el comportamiento de las respuestas SNMP: éxito, timeout o error con código específico.
- **Sistema_Logging**: Módulo de registro de eventos de la Aplicación que escribe mensajes estructurados a consola y archivo, con niveles configurables (DEBUG, INFO, WARNING, ERROR) y rotación automática de archivos.
- **Nivel_Concurrencia**: Número máximo de operaciones SNMP de aprovisionamiento que la Aplicación ejecuta en paralelo. Valor por defecto: 1 (secuencial).

## Requerimientos

### Requerimiento 1: Parámetros de Entrada

**Historia de Usuario:** Como ingeniero de red, quiero configurar los parámetros de la prueba de rendimiento, para poder ejecutar pruebas contra diferentes OLTs y puertos.

#### Criterios de Aceptación

1. THE Aplicación SHALL aceptar como parámetros de entrada obligatorios: modelo de OLT (Huawei MA5800 o ZTE C600), dirección IP de la OLT, y Comunidad_SNMP.
2. THE Aplicación SHALL aceptar como parámetros opcionales: shelf, slot, rango de puertos PON a provisionar, cantidad de ONTs por Puerto_PON (por defecto 64), nombre de line profile, nombre de service profile, VLANs de gestión y HSI, e índices de traffic profile.
3. WHEN el usuario no especifica un rango de puertos PON, THE Aplicación SHALL solicitar al menos un Puerto_PON para ejecutar la prueba.
4. IF el usuario proporciona un modelo de OLT no soportado, THEN THE Aplicación SHALL mostrar un mensaje de error indicando los modelos válidos (Huawei MA5800, ZTE C600) y terminar la ejecución.
5. IF el usuario proporciona una dirección IP con formato inválido, THEN THE Aplicación SHALL mostrar un mensaje de error descriptivo y terminar la ejecución.

### Requerimiento 2: Generación de Números de Serie Ficticios

**Historia de Usuario:** Como ingeniero de red, quiero que la aplicación genere automáticamente números de serie ficticios para las ONTs, para no necesitar seriales reales durante las pruebas de rendimiento.

#### Criterios de Aceptación

1. THE Aplicación SHALL generar Número_Serie_Ficticio únicos de 12 caracteres ASCII para cada ONT a aprovisionar.
2. THE Aplicación SHALL convertir cada Número_Serie_Ficticio al formato hexadecimal de 16 caracteres requerido por SNMP, convirtiendo los primeros 4 caracteres ASCII a su representación hexadecimal y manteniendo los últimos 8 caracteres.
3. THE Aplicación SHALL garantizar que no se repitan números de serie dentro de una misma ejecución de prueba.
4. WHEN se genera un Número_Serie_Ficticio, THE Aplicación SHALL utilizar un prefijo configurable de 4 caracteres (por defecto "TEST") seguido de 8 caracteres numéricos secuenciales.

### Requerimiento 3: Aprovisionamiento de ONT en Huawei MA5800

**Historia de Usuario:** Como ingeniero de red, quiero aprovisionar ONTs en una OLT Huawei MA5800 mediante SNMP, para medir el rendimiento del proceso de alta de clientes.

#### Criterios de Aceptación

1. WHEN se aprovisiona un cliente en Huawei MA5800, THE Aplicación SHALL ejecutar la creación de ONT mediante un único SNMP SET atómico con 8 OIDs sobre la tabla hwGponDeviceOntConfigInfoTable (1.3.6.1.4.1.2011.6.128.1.1.2.43), incluyendo authMethod=sn, serial number en formato hex, mgntMode=omci, lineProfile, serviceProfile, descripción, nniType y rowStatus=createAndGo.
2. WHEN se aprovisiona un cliente en Huawei MA5800, THE Aplicación SHALL ejecutar la creación del Service_Port_Management mediante un SNMP SET con 13 OIDs sobre la tabla hwExtSrvFlowTable (1.3.6.1.4.1.2011.5.14.5.2.1), incluyendo shelf, slot, port, ontId, gemPort=2, paraType=gpon(4), vlanId, traffic profiles, multiServiceType=byUserVlan(1), userVlan, tagTransform=translate(2) y rowStatus=createAndGo(6).
3. WHEN se aprovisiona un cliente en Huawei MA5800, THE Aplicación SHALL ejecutar la creación del Service_Port_HSI mediante: primero un SNMP SET para crear el service bundle (hwExtSrvFlowBundleTable, rowStatus=createAndGo), luego un SNMP SET con 15 OIDs para el service port 1 (GEM port 1, cos=0) y otro SNMP SET con 15 OIDs para el service port 2 (GEM port 4, cos=2), ambos referenciando el bundleIndex creado.
4. THE Aplicación SHALL calcular el ifIndex para Huawei utilizando la fórmula estándar de shelf/slot/port, permitiendo valores mínimos de 0 para shelf, slot y port.
5. THE Aplicación SHALL utilizar un timeout de 15 segundos para la operación SNMP SET de creación de ONT en Huawei MA5800.

### Requerimiento 4: Aprovisionamiento de ONT en ZTE C600

**Historia de Usuario:** Como ingeniero de red, quiero aprovisionar ONTs en una OLT ZTE C600 mediante SNMP, para medir el rendimiento del proceso de alta de clientes.

#### Criterios de Aceptación

1. WHEN se aprovisiona un cliente en ZTE C600, THE Aplicación SHALL ejecutar la creación de ONT en tres fases: primero un SNMP SET con 5 OIDs sobre ZxAnGponSrvOnuMgmtTable (1.3.6.1.4.1.3902.1082.500.10.2.3.3) incluyendo typeName, regMode=regModeSn(1), serial number hex, descripción y rowStatus=createAndGo(6); luego un SNMP SET para asignar el line profile sobre ZxAnPonSrvOnuSepPrfConfTable con prfType=1; y finalmente un SNMP SET para asignar el service profile con prfType=2.
2. WHEN se aprovisiona un cliente en ZTE C600, THE Aplicación SHALL ejecutar la creación del Service_Port_Management mediante un SNMP SET con 7 OIDs sobre ZxAnSrvPortConfTable (1.3.6.1.4.1.3902.1082.110.5.2.2.1), incluyendo desc="Gestion", adminStatus=up(1), serviceMode=tag(4), brgIfId, userVid, cVid y rowStatus=createAndGo(6), seguido de un SNMP SET para habilitar estadísticas de rendimiento sobre ZxAnSrvPortCurrStatsTable.
3. WHEN se aprovisiona un cliente en ZTE C600, THE Aplicación SHALL ejecutar la creación del Service_Port_HSI mediante un SNMP SET con 7 OIDs (desc="Datos", adminStatus=up, serviceMode=tag(4), brgIfId=1, userVid, cVid, rowStatus=createAndGo), seguido de un SNMP SET para habilitar estadísticas de rendimiento.
4. THE Aplicación SHALL calcular el ifIndex para ZTE utilizando la fórmula: 0x11 + hex(shelfId).zfill(2) + hex(slotId).zfill(2) + hex(portId).zfill(2), con valores mínimos de 1 para shelf, slot y port.
5. THE Aplicación SHALL calcular el srvPortIndex para ZTE utilizando la fórmula: 0x18 + hex(onuId).zfill(2) + hex(srvPortId).zfill(2) + 00.
6. THE Aplicación SHALL utilizar un timeout de 5 segundos para la operación SNMP SET de creación de ONT en ZTE C600.

### Requerimiento 5: Ejecución Secuencial por Puerto PON

**Historia de Usuario:** Como ingeniero de red, quiero aprovisionar todos los clientes de un Puerto_PON secuencialmente y luego pasar al siguiente puerto, para simular el proceso real de migración.

#### Criterios de Aceptación

1. THE Aplicación SHALL aprovisionar las ONTs de forma secuencial dentro de cada Puerto_PON, completando el Aprovisionamiento_Cliente completo (ONT + Management + HSI) de una ONT antes de iniciar la siguiente.
2. WHEN se completa el aprovisionamiento de todas las ONTs en un Puerto_PON, THE Aplicación SHALL continuar con el siguiente Puerto_PON del rango configurado.
3. THE Aplicación SHALL registrar el timestamp de inicio y fin de cada operación SNMP SET individual.
4. THE Aplicación SHALL registrar el tiempo total de aprovisionamiento por cada ONT individual (suma de todas sus operaciones SNMP).
5. THE Aplicación SHALL registrar el tiempo total de aprovisionamiento por cada Puerto_PON (suma de todas las ONTs del puerto).

### Requerimiento 6: Reporte de Resultados

**Historia de Usuario:** Como ingeniero de red, quiero ver un reporte detallado de los tiempos de aprovisionamiento, para evaluar el rendimiento de la OLT durante la migración.

#### Criterios de Aceptación

1. WHEN finaliza la ejecución de la prueba, THE Aplicación SHALL generar un Reporte_Resultados que incluya: tiempo total de la prueba, tiempo promedio por ONT, tiempo mínimo y máximo por ONT, y tiempo total por cada Puerto_PON.
2. THE Aplicación SHALL mostrar el Reporte_Resultados en la salida estándar (consola) al finalizar la prueba.
3. WHEN finaliza la ejecución de la prueba, THE Aplicación SHALL exportar el Reporte_Resultados a un archivo CSV con una fila por cada ONT aprovisionada, incluyendo: puerto PON, ONT ID, tiempo de creación de ONT, tiempo de Management, tiempo de HSI, tiempo total, y estado (éxito/error).
4. IF ocurre un error SNMP durante el aprovisionamiento de una ONT, THEN THE Aplicación SHALL registrar el error en el Reporte_Resultados con el mensaje de error SNMP, continuar con la siguiente ONT, e incluir el conteo de errores en el resumen final.

### Requerimiento 7: Manejo de Errores SNMP

**Historia de Usuario:** Como ingeniero de red, quiero que la aplicación maneje los errores SNMP de forma robusta, para que una falla individual no detenga toda la prueba.

#### Criterios de Aceptación

1. IF una operación SNMP SET falla por timeout, THEN THE Aplicación SHALL registrar el error con el OID afectado, el timeout configurado y el timestamp, y continuar con la siguiente ONT.
2. IF una operación SNMP SET retorna un error de la OLT (por ejemplo, recurso no disponible), THEN THE Aplicación SHALL registrar el código de error SNMP, el mensaje descriptivo y el OID afectado.
3. IF la Aplicación no puede establecer conexión SNMP con la OLT al inicio de la prueba, THEN THE Aplicación SHALL mostrar un mensaje de error indicando que la OLT no es alcanzable y terminar la ejecución.
4. THE Aplicación SHALL implementar un mecanismo de retry configurable (por defecto 0 reintentos) para operaciones SNMP SET fallidas, con un intervalo configurable entre reintentos.

### Requerimiento 8: Monitoreo de CPU de la OLT (Opcional)

**Historia de Usuario:** Como ingeniero de red, quiero monitorear el uso de CPU de la OLT durante el aprovisionamiento, para correlacionar la carga de trabajo con el rendimiento.

#### Criterios de Aceptación

1. WHERE el usuario habilita el monitoreo de CPU, THE Aplicación SHALL consultar periódicamente el uso de CPU de la OLT mediante SNMP GET durante la ejecución de la prueba.
2. WHERE el monitoreo de CPU está habilitado para Huawei MA5800, THE Aplicación SHALL consultar el OID hwEntityCpuUsage (1.3.6.1.4.1.2011.5.25.31.1.1.1.1.5) que retorna el porcentaje de uso de CPU.
3. WHERE el monitoreo de CPU está habilitado, THE Aplicación SHALL registrar cada lectura de CPU con su timestamp e incluir los datos en el Reporte_Resultados.
4. WHERE el monitoreo de CPU está habilitado, THE Aplicación SHALL ejecutar las consultas de CPU en un hilo separado para no afectar la medición de tiempos de aprovisionamiento.
5. WHERE el monitoreo de CPU está habilitado, THE Aplicación SHALL permitir configurar el intervalo de muestreo de CPU (por defecto cada 5 segundos).

### Requerimiento 9: Facilidad de Ejecución y Estructura del Proyecto

**Historia de Usuario:** Como ingeniero de red, quiero que la aplicación sea fácil de instalar y ejecutar, para poder usarla rápidamente en diferentes entornos de prueba.

#### Criterios de Aceptación

1. THE Aplicación SHALL ser ejecutable desde línea de comandos con un único comando (por ejemplo: `python -m olt_perf_tester` o `python main.py`).
2. THE Aplicación SHALL incluir un archivo README.md con instrucciones de instalación, configuración y ejemplos de uso.
3. THE Aplicación SHALL incluir un archivo requirements.txt con todas las dependencias Python necesarias (incluyendo pysnmp para operaciones SNMP).
4. THE Aplicación SHALL incluir un archivo .gitignore apropiado para proyectos Python.
5. THE Aplicación SHALL incluir un archivo CHANGELOG.md para registrar cambios entre versiones.
6. THE Aplicación SHALL utilizar logging con niveles configurables (DEBUG, INFO, WARNING, ERROR) para facilitar el diagnóstico de problemas.
7. THE Aplicación SHALL mostrar una barra de progreso o indicador de avance durante la ejecución de la prueba, mostrando el puerto PON actual, la ONT actual y el porcentaje de avance.

### Requerimiento 10: Simulador de OLT para Desarrollo Local

**Historia de Usuario:** Como ingeniero de red, quiero disponer de un simulador SNMP que emule las OLTs Huawei MA5800 y ZTE C600, para poder desarrollar y probar la aplicación localmente sin necesidad de conectividad a equipos reales en el datacenter.

#### Criterios de Aceptación

1. THE Simulador_OLT SHALL implementar un agente SNMP local que escuche en una dirección IP y puerto configurables (por defecto 127.0.0.1:161).
2. THE Simulador_OLT SHALL responder a operaciones SNMP SET de creación de ONT utilizando las estructuras de OIDs de Huawei MA5800 (tabla hwGponDeviceOntConfigInfoTable, OID base 1.3.6.1.4.1.2011.6.128.1.1.2.43) y ZTE C600 (tabla ZxAnGponSrvOnuMgmtTable, OID base 1.3.6.1.4.1.3902.1082.500.10.2.3.3).
3. THE Simulador_OLT SHALL responder a operaciones SNMP SET de creación de Service_Port_Management utilizando las estructuras de OIDs de Huawei (tabla hwExtSrvFlowTable, OID base 1.3.6.1.4.1.2011.5.14.5.2.1) y ZTE (tabla ZxAnSrvPortConfTable, OID base 1.3.6.1.4.1.3902.1082.110.5.2.2.1).
4. THE Simulador_OLT SHALL responder a operaciones SNMP SET de creación de Service_Port_HSI, incluyendo la creación de service bundles en Huawei (tabla hwExtSrvFlowBundleTable) y los service ports con sus respectivos GEM ports y CoS para ambos fabricantes.
5. THE Simulador_OLT SHALL ser configurable para simular diferentes Escenario_Simulación: respuesta exitosa (por defecto), timeout SNMP y error SNMP con código de error configurable.
6. WHEN el Simulador_OLT recibe una operación SNMP SET con rowStatus=createAndGo(6), THE Simulador_OLT SHALL responder con un acknowledgment exitoso que incluya los OIDs enviados y sus valores, emulando el comportamiento de una OLT real.
7. WHEN el Escenario_Simulación está configurado como timeout, THE Simulador_OLT SHALL no responder a la operación SNMP SET, provocando que la Aplicación detecte un timeout.
8. WHEN el Escenario_Simulación está configurado como error, THE Simulador_OLT SHALL responder con un error SNMP que incluya el código de error configurado (por ejemplo, genErr, noAccess, resourceUnavailable).
9. THE Simulador_OLT SHALL soportar la selección del modelo de OLT a emular (Huawei MA5800 o ZTE C600) mediante un parámetro de configuración.
10. THE Aplicación SHALL permitir ejecutar el flujo completo de aprovisionamiento (ONT + Management + HSI) contra el Simulador_OLT de forma transparente, sin requerir cambios en la lógica de aprovisionamiento.

### Requerimiento 11: Arquitectura Backend para Futura GUI

**Historia de Usuario:** Como ingeniero de red, quiero que la lógica de negocio de la aplicación esté separada de la interfaz CLI, para poder agregar una interfaz gráfica (web o escritorio) en el futuro sin refactorizar el código central.

#### Criterios de Aceptación

1. THE Aplicación SHALL separar la lógica de negocio en una Capa_Servicio independiente que no dependa de la interfaz CLI ni de la salida por consola.
2. THE Capa_Servicio SHALL exponer funciones para: configurar parámetros de prueba, ejecutar el aprovisionamiento, consultar el progreso de ejecución y obtener los resultados de la prueba.
3. THE Capa_Servicio SHALL retornar los resultados de cada operación como estructuras de datos programáticas (objetos o diccionarios Python), sin formateo orientado a consola.
4. THE Capa_Servicio SHALL emitir eventos de progreso (puerto PON actual, ONT actual, porcentaje de avance, errores) consumibles tanto por la CLI como por una futura interfaz gráfica.
5. THE Aplicación SHALL implementar la CLI como un consumidor de la Capa_Servicio, delegando toda la lógica de aprovisionamiento, generación de seriales y reportes a dicha capa.
6. THE Capa_Servicio SHALL ser importable como módulo Python independiente, permitiendo su uso desde una API web (por ejemplo FastAPI o Flask) o una GUI de escritorio sin modificar el código de la capa.
7. THE Capa_Servicio SHALL gestionar la configuración de la prueba (parámetros de OLT, puertos, VLANs, perfiles) mediante un objeto de configuración estructurado, sin depender de argumentos de línea de comandos.


### Requerimiento 12: Logging Exhaustivo

**Historia de Usuario:** Como ingeniero de red, quiero que la aplicación registre de forma exhaustiva todas las operaciones y eventos, para poder diagnosticar problemas, auditar el comportamiento y rastrear cada aprovisionamiento individual.

#### Criterios de Aceptación

1. THE Sistema_Logging SHALL escribir mensajes a dos destinos simultáneamente: salida estándar (consola) y archivo de log.
2. THE Sistema_Logging SHALL formatear cada mensaje de log con la estructura: timestamp ISO 8601, nombre del módulo, nivel de log y mensaje descriptivo.
3. THE Sistema_Logging SHALL soportar los niveles DEBUG, INFO, WARNING y ERROR, y permitir configurar el nivel mínimo activo mediante un parámetro CLI y en el objeto TestConfig.
4. THE Sistema_Logging SHALL permitir configurar la ruta del archivo de log mediante un parámetro CLI y en el objeto TestConfig (por defecto "olt_perf_tester.log").
5. THE Sistema_Logging SHALL implementar rotación automática del archivo de log cuando el tamaño alcance un umbral configurable (por defecto 10 MB), conservando un número configurable de archivos históricos (por defecto 5).
6. WHEN se ejecuta una operación SNMP SET, THE Sistema_Logging SHALL registrar a nivel DEBUG la solicitud completa incluyendo: lista de OIDs, valores enviados, dirección IP de destino y timestamp de envío.
7. WHEN se recibe una respuesta SNMP, THE Sistema_Logging SHALL registrar a nivel DEBUG la respuesta completa incluyendo: OIDs recibidos, valores de respuesta y tiempo de respuesta en milisegundos.
8. WHEN se inicia el aprovisionamiento de una ONT, THE Sistema_Logging SHALL registrar a nivel INFO el identificador de la ONT, el Puerto_PON, el número de serie y la operación a ejecutar.
9. WHEN se completa el aprovisionamiento de una ONT, THE Sistema_Logging SHALL registrar a nivel INFO el resultado (éxito o error), el tiempo total en milisegundos y el Puerto_PON.
10. IF una operación SNMP SET falla, THEN THE Sistema_Logging SHALL registrar a nivel ERROR el contexto completo del fallo incluyendo: OID afectado, código de error SNMP, identificador de la ONT, Puerto_PON, shelf, slot y mensaje descriptivo del error.
11. THE Sistema_Logging SHALL asignar un identificador de traza único a cada ONT al inicio de su aprovisionamiento, e incluir dicho identificador en todos los mensajes de log relacionados con esa ONT, permitiendo filtrar y rastrear el ciclo completo de aprovisionamiento de cada ONT individual.

### Requerimiento 13: Concurrencia de Operaciones SNMP

**Historia de Usuario:** Como ingeniero de red, quiero poder ejecutar operaciones de aprovisionamiento SNMP en paralelo con un nivel de concurrencia configurable, para realizar pruebas de estrés sobre la OLT simulando carga concurrente de aprovisionamiento.

#### Criterios de Aceptación

1. THE Aplicación SHALL aceptar un parámetro de Nivel_Concurrencia como argumento CLI y en el objeto TestConfig, con valor por defecto 1 (ejecución secuencial).
2. WHEN el Nivel_Concurrencia es 1, THE Aplicación SHALL ejecutar el aprovisionamiento de forma secuencial, manteniendo el comportamiento definido en el Requerimiento 5.
3. WHEN el Nivel_Concurrencia es mayor que 1, THE Aplicación SHALL ejecutar hasta N aprovisionamientos de ONT simultáneamente dentro de un mismo Puerto_PON, donde N es el Nivel_Concurrencia configurado.
4. WHEN el Nivel_Concurrencia es mayor que 1, THE Aplicación SHALL ejecutar hasta N aprovisionamientos de ONT simultáneamente a través de múltiples puertos PON del rango configurado.
5. THE Aplicación SHALL recolectar los resultados de aprovisionamiento de forma thread-safe, garantizando que no se pierdan resultados ni se corrompan datos cuando múltiples operaciones finalizan simultáneamente.
6. THE Aplicación SHALL registrar el timestamp de inicio y fin de cada operación SNMP SET individual de forma independiente por ONT, garantizando que las mediciones de tiempo por ONT sean precisas incluso cuando múltiples ONTs se aprovisionan en paralelo.
7. WHEN el Nivel_Concurrencia es mayor que 1, THE Aplicación SHALL incluir en el Reporte_Resultados el Nivel_Concurrencia utilizado y el tiempo total de ejecución (wall-clock time), además de los tiempos individuales por ONT.
8. IF el Nivel_Concurrencia configurado es menor que 1, THEN THE Aplicación SHALL mostrar un mensaje de error indicando que el valor mínimo es 1 y terminar la ejecución.
