# Documento de Requerimientos: Mejoras al Flujo de Migración

## Introducción

Extensión del OLT Provision Performance Tester para soportar el flujo completo de pruebas de migración. Incluye: (1) documentación detallada de ejecución CLI en el README, (2) interfaz gráfica web (GUI) independiente para parametrizar y ejecutar pruebas, (3) contenerización con Docker/docker-compose, (4) proceso de desaprovisionamiento (DELETE SNMP) para limpiar configuraciones previas, y (5) flujo de prueba de migración completo (provisionar → desaprovisionar → re-provisionar) con reporte enfocado en el tiempo combinado de borrado + re-aprovisionamiento, que es el tiempo real de la ventana de migración.

## Glosario

- **Aplicación**: La herramienta OLT Provision Performance Tester existente, incluyendo CLI, capa de servicio y motores SNMP.
- **GUI_Web**: Interfaz gráfica web independiente que permite parametrizar, ejecutar y visualizar resultados de pruebas de rendimiento. Servicio separado de la CLI.
- **Servidor_Web**: Proceso backend (por ejemplo FastAPI) que expone la Capa_Servicio mediante una API REST, consumida por la GUI_Web.
- **Desaprovisionamiento**: Proceso inverso al aprovisionamiento que elimina la configuración de una ONT y sus service ports de la OLT mediante operaciones SNMP SET con rowStatus=destroy(6).
- **Flujo_Migración**: Secuencia completa de prueba que ejecuta tres fases: aprovisionamiento inicial, desaprovisionamiento y re-aprovisionamiento, midiendo tiempos en cada fase.
- **Tiempo_Ventana_Migración**: Tiempo combinado de las fases de desaprovisionamiento y re-aprovisionamiento (fases 2+3 del Flujo_Migración). Representa el tiempo real que tomará la migración en producción.
- **Contenedor_Docker**: Imagen Docker que empaqueta la Aplicación y sus dependencias para despliegue portable.
- **Docker_Compose**: Archivo de orquestación que define los servicios (CLI, GUI_Web, Simulador_OLT) como contenedores interconectados.
- **Resultado_Desaprovisionamiento**: Estructura de datos análoga a ProvisionResult que registra los tiempos y resultados de las operaciones DELETE SNMP por ONT.
- **Reporte_Migración**: Reporte extendido que incluye tiempos de las tres fases del Flujo_Migración y destaca el Tiempo_Ventana_Migración como métrica principal.
- **rowStatus_destroy**: Valor SNMP rowStatus=destroy(6) utilizado para eliminar filas de tablas MIB en la OLT, borrando la configuración de ONTs y service ports.
- **Capa_Servicio**: Módulo Python existente (ProvisioningService) que encapsula la lógica de negocio de forma independiente a la interfaz de usuario.
- **OLT**: Optical Line Terminal. Equipo de red (Huawei MA5800 o ZTE C600).
- **ONT**: Optical Network Terminal. Equipo del lado del cliente.
- **Service_Port_Management**: Puerto de servicio VLAN de gestión configurado por SNMP.
- **Service_Port_HSI**: Puertos de servicio de datos (High Speed Internet) configurados por SNMP.

## Requerimientos

### Requerimiento 1: Documentación de Ejecución CLI en README

**Historia de Usuario:** Como ingeniero de red, quiero tener instrucciones claras y completas en el README sobre cómo ejecutar la herramienta desde consola, para poder utilizarla rápidamente sin necesidad de leer el código fuente.

#### Criterios de Aceptación

1. THE Aplicación SHALL incluir en el archivo README.md una sección de instrucciones de ejecución CLI que documente todos los argumentos obligatorios y opcionales con sus valores por defecto.
2. THE Aplicación SHALL incluir en el README.md al menos tres ejemplos de ejecución completos que cubran: prueba básica con un solo puerto, prueba con múltiples puertos y concurrencia, y prueba contra el simulador local.
3. THE Aplicación SHALL incluir en el README.md instrucciones de instalación de dependencias mediante pip y creación de entorno virtual.
4. THE Aplicación SHALL incluir en el README.md la estructura del proyecto con una descripción breve de cada módulo.
5. THE Aplicación SHALL incluir en el README.md instrucciones para ejecutar las pruebas unitarias y de propiedades del proyecto.

### Requerimiento 2: Desaprovisionamiento de ONT en Huawei MA5800

**Historia de Usuario:** Como ingeniero de red, quiero poder eliminar la configuración de ONTs previamente aprovisionadas en una OLT Huawei MA5800 mediante SNMP, para limpiar la OLT antes de re-aprovisionar con nuevos seriales durante la migración.

#### Criterios de Aceptación

1. WHEN se desaprovisiona un cliente en Huawei MA5800, THE Aplicación SHALL ejecutar la eliminación de los Service_Port_HSI mediante operaciones SNMP SET con rowStatus=destroy(6) sobre la tabla hwExtSrvFlowTable (1.3.6.1.4.1.2011.5.14.5.2.1) para cada service port HSI creado, y sobre la tabla hwExtSrvFlowBundleTable (1.3.6.1.4.1.2011.5.14.5.6.1) para el bundle asociado.
2. WHEN se desaprovisiona un cliente en Huawei MA5800, THE Aplicación SHALL ejecutar la eliminación del Service_Port_Management mediante un SNMP SET con rowStatus=destroy(6) sobre la tabla hwExtSrvFlowTable (1.3.6.1.4.1.2011.5.14.5.2.1).
3. WHEN se desaprovisiona un cliente en Huawei MA5800, THE Aplicación SHALL ejecutar la eliminación de la ONT mediante un SNMP SET con rowStatus=destroy(6) sobre la tabla hwGponDeviceOntConfigInfoTable (1.3.6.1.4.1.2011.6.128.1.1.2.43).
4. THE Aplicación SHALL ejecutar las operaciones de desaprovisionamiento en Huawei en orden inverso al aprovisionamiento: primero HSI, luego Management, y finalmente la ONT.
5. THE Aplicación SHALL registrar el timestamp de inicio y fin de cada operación SNMP DELETE individual durante el desaprovisionamiento.
6. THE Aplicación SHALL utilizar los mismos números de serie y parámetros de la ejecución de aprovisionamiento previa para identificar los objetos a eliminar.

### Requerimiento 3: Desaprovisionamiento de ONT en ZTE C600

**Historia de Usuario:** Como ingeniero de red, quiero poder eliminar la configuración de ONTs previamente aprovisionadas en una OLT ZTE C600 mediante SNMP, para limpiar la OLT antes de re-aprovisionar durante la migración.

#### Criterios de Aceptación

1. WHEN se desaprovisiona un cliente en ZTE C600, THE Aplicación SHALL ejecutar la eliminación de los Service_Port_HSI mediante operaciones SNMP SET con rowStatus=destroy(6) sobre la tabla ZxAnSrvPortConfTable (1.3.6.1.4.1.3902.1082.110.5.2.2.1) y la deshabilitación de estadísticas en ZxAnSrvPortCurrStatsTable.
2. WHEN se desaprovisiona un cliente en ZTE C600, THE Aplicación SHALL ejecutar la eliminación del Service_Port_Management mediante un SNMP SET con rowStatus=destroy(6) sobre la tabla ZxAnSrvPortConfTable y la deshabilitación de estadísticas en ZxAnSrvPortCurrStatsTable.
3. WHEN se desaprovisiona un cliente en ZTE C600, THE Aplicación SHALL ejecutar la eliminación de la ONT mediante un SNMP SET con rowStatus=destroy(6) sobre la tabla ZxAnGponSrvOnuMgmtTable (1.3.6.1.4.1.3902.1082.500.10.2.3.3).
4. THE Aplicación SHALL ejecutar las operaciones de desaprovisionamiento en ZTE en orden inverso al aprovisionamiento: primero HSI, luego Management, y finalmente la ONT.
5. THE Aplicación SHALL registrar el timestamp de inicio y fin de cada operación SNMP DELETE individual durante el desaprovisionamiento.
6. THE Aplicación SHALL utilizar los mismos números de serie y parámetros de la ejecución de aprovisionamiento previa para identificar los objetos a eliminar.

### Requerimiento 4: Motor de Desaprovisionamiento en la Capa de Servicio

**Historia de Usuario:** Como ingeniero de red, quiero que el proceso de desaprovisionamiento esté integrado en la capa de servicio existente, para poder invocarlo tanto desde la CLI como desde la GUI web.

#### Criterios de Aceptación

1. THE Capa_Servicio SHALL exponer un método para ejecutar el desaprovisionamiento de un conjunto de ONTs, recibiendo los mismos parámetros (números de serie, puertos PON, shelf, slot) utilizados en el aprovisionamiento previo.
2. THE Capa_Servicio SHALL retornar un Resultado_Desaprovisionamiento por cada ONT procesada, incluyendo: puerto PON, ONT ID, número de serie, tiempo total de eliminación, tiempos por operación individual (delete HSI, delete Management, delete ONT) y estado (éxito/error).
3. IF una operación SNMP DELETE falla durante el desaprovisionamiento de una ONT, THEN THE Aplicación SHALL registrar el error con el OID afectado y el código de error SNMP, y continuar con la siguiente ONT.
4. THE Capa_Servicio SHALL soportar desaprovisionamiento concurrente con el mismo mecanismo de Nivel_Concurrencia utilizado para el aprovisionamiento.
5. THE Capa_Servicio SHALL emitir eventos de progreso durante el desaprovisionamiento, consumibles tanto por la CLI como por la GUI_Web.

### Requerimiento 5: Flujo de Prueba de Migración Completo

**Historia de Usuario:** Como ingeniero de red, quiero ejecutar un flujo de prueba de migración completo (provisionar → desaprovisionar → re-provisionar), para medir el tiempo real que tomará la ventana de migración en producción.

#### Criterios de Aceptación

1. THE Aplicación SHALL implementar un Flujo_Migración que ejecute tres fases secuenciales: Fase 1 (aprovisionamiento inicial de ONTs), Fase 2 (desaprovisionamiento de las mismas ONTs), y Fase 3 (re-aprovisionamiento de las mismas ONTs con los mismos seriales).
2. THE Aplicación SHALL utilizar los mismos números de serie generados en la Fase 1 para las Fases 2 y 3 del Flujo_Migración.
3. THE Aplicación SHALL medir y registrar el tiempo total de cada fase del Flujo_Migración de forma independiente.
4. THE Aplicación SHALL calcular el Tiempo_Ventana_Migración como la suma de los tiempos de la Fase 2 (desaprovisionamiento) y la Fase 3 (re-aprovisionamiento).
5. WHEN finaliza el Flujo_Migración, THE Aplicación SHALL generar un Reporte_Migración que destaque el Tiempo_Ventana_Migración como métrica principal, además de los tiempos individuales de cada fase.
6. THE Aplicación SHALL permitir ejecutar el Flujo_Migración tanto desde la CLI (mediante un argumento de modo de ejecución) como desde la GUI_Web.
7. THE Aplicación SHALL soportar la ejecución del Flujo_Migración con el nivel de concurrencia configurado, aplicando la misma concurrencia a las tres fases.

### Requerimiento 6: Reporte de Migración Extendido

**Historia de Usuario:** Como ingeniero de red, quiero un reporte detallado del flujo de migración que destaque el tiempo de la ventana de migración, para poder planificar las ventanas de mantenimiento en producción.

#### Criterios de Aceptación

1. WHEN finaliza el Flujo_Migración, THE Aplicación SHALL generar un Reporte_Migración en consola que incluya: tiempo total de Fase 1 (aprovisionamiento), tiempo total de Fase 2 (desaprovisionamiento), tiempo total de Fase 3 (re-aprovisionamiento), y el Tiempo_Ventana_Migración (Fase 2 + Fase 3) destacado como métrica principal.
2. WHEN finaliza el Flujo_Migración, THE Aplicación SHALL exportar el Reporte_Migración a un archivo CSV con una fila por cada ONT y columnas que incluyan: puerto PON, ONT ID, tiempos de aprovisionamiento (Fase 1), tiempos de desaprovisionamiento (Fase 2), tiempos de re-aprovisionamiento (Fase 3), y estado de cada fase.
3. THE Aplicación SHALL incluir en el Reporte_Migración estadísticas por ONT para cada fase: tiempo promedio, mínimo y máximo.
4. THE Aplicación SHALL incluir en el Reporte_Migración el nivel de concurrencia utilizado y el wall-clock time de cada fase.
5. IF ocurre un error en alguna fase del Flujo_Migración para una ONT específica, THEN THE Aplicación SHALL registrar el error en la fase correspondiente del Reporte_Migración y continuar con las siguientes ONTs.

### Requerimiento 7: Interfaz Gráfica Web (GUI)

**Historia de Usuario:** Como ingeniero de red, quiero una interfaz gráfica web amigable para configurar y ejecutar pruebas de rendimiento, para no depender exclusivamente de la línea de comandos.

#### Criterios de Aceptación

1. THE GUI_Web SHALL ser un servicio independiente de la CLI, ejecutable como un proceso separado.
2. THE GUI_Web SHALL permitir configurar todos los parámetros disponibles en la CLI: modelo de OLT, dirección IP, comunidad SNMP, shelf, slot, puertos PON, ONTs por puerto, prefijo de seriales, perfiles, VLANs, timeout SNMP, reintentos, nivel de concurrencia y monitoreo de CPU.
3. THE GUI_Web SHALL permitir seleccionar el modo de ejecución: aprovisionamiento simple o Flujo_Migración completo.
4. THE GUI_Web SHALL mostrar el progreso de la prueba en tiempo real, incluyendo: fase actual (en modo migración), puerto PON actual, ONT actual, porcentaje de avance y errores encontrados.
5. THE GUI_Web SHALL mostrar los resultados de la prueba al finalizar, incluyendo el reporte completo con tiempos por ONT, estadísticas y el Tiempo_Ventana_Migración cuando se ejecuta en modo migración.
6. THE GUI_Web SHALL permitir exportar los resultados a formato CSV desde la interfaz.
7. THE GUI_Web SHALL consumir la Capa_Servicio existente a través del Servidor_Web, sin duplicar lógica de negocio.
8. THE GUI_Web SHALL ser accesible desde un navegador web estándar sin requerir instalación de plugins adicionales.

### Requerimiento 8: Servidor Web (Backend API)

**Historia de Usuario:** Como ingeniero de red, quiero que la GUI web se comunique con el backend mediante una API REST, para mantener la separación entre interfaz y lógica de negocio.

#### Criterios de Aceptación

1. THE Servidor_Web SHALL exponer una API REST que permita: configurar parámetros de prueba, iniciar una prueba (aprovisionamiento simple o Flujo_Migración), consultar el progreso de una prueba en ejecución, obtener los resultados de una prueba finalizada, y exportar resultados a CSV.
2. THE Servidor_Web SHALL delegar toda la lógica de aprovisionamiento, desaprovisionamiento y generación de reportes a la Capa_Servicio existente.
3. THE Servidor_Web SHALL transmitir eventos de progreso en tiempo real a la GUI_Web mediante WebSocket o Server-Sent Events (SSE).
4. IF la GUI_Web solicita iniciar una prueba mientras otra prueba está en ejecución, THEN THE Servidor_Web SHALL rechazar la solicitud con un mensaje indicando que una prueba ya está en curso.
5. THE Servidor_Web SHALL validar los parámetros de configuración recibidos de la GUI_Web antes de iniciar una prueba, retornando mensajes de error descriptivos para parámetros inválidos.

### Requerimiento 9: Contenerización con Docker

**Historia de Usuario:** Como ingeniero de red, quiero desplegar la aplicación en contenedores Docker, para facilitar la instalación y ejecución en diferentes entornos sin problemas de dependencias.

#### Criterios de Aceptación

1. THE Aplicación SHALL incluir un Dockerfile que construya una imagen Docker con la Aplicación CLI y todas sus dependencias Python.
2. THE Aplicación SHALL incluir un Dockerfile separado (o multi-stage) para la GUI_Web y el Servidor_Web.
3. THE Aplicación SHALL incluir un archivo docker-compose.yml que defina los servicios: CLI (para ejecución bajo demanda), GUI_Web con Servidor_Web (servicio persistente), y Simulador_OLT (para pruebas locales).
4. WHEN se ejecuta docker-compose up, THE Docker_Compose SHALL iniciar la GUI_Web y el Simulador_OLT como servicios accesibles, permitiendo ejecutar pruebas desde el navegador.
5. THE Docker_Compose SHALL permitir ejecutar la CLI como un comando ad-hoc mediante docker-compose run, pasando los argumentos de la prueba como parámetros del contenedor.
6. THE Docker_Compose SHALL configurar la red entre contenedores para que la GUI_Web y la CLI puedan comunicarse con el Simulador_OLT sin configuración adicional.
7. THE Aplicación SHALL documentar en el README.md las instrucciones de construcción y ejecución con Docker y docker-compose.

### Requerimiento 10: Extensión del Motor de Aprovisionamiento Base

**Historia de Usuario:** Como desarrollador, quiero que el motor de aprovisionamiento base (ABC) incluya métodos abstractos para desaprovisionamiento, para mantener la consistencia arquitectónica entre Huawei y ZTE.

#### Criterios de Aceptación

1. THE Aplicación SHALL extender la clase abstracta ProvisioningEngine con métodos abstractos para: eliminar ONT (delete_ont), eliminar service port de gestión (delete_management_service_port) y eliminar service ports HSI (delete_hsi_service_ports).
2. THE Aplicación SHALL implementar un método deprovision_ont en la clase base ProvisioningEngine que ejecute la secuencia de eliminación en orden inverso: delete_hsi → delete_management → delete_ont, análogo al método provision_ont existente.
3. THE Aplicación SHALL implementar los métodos abstractos de desaprovisionamiento en HuaweiEngine utilizando las operaciones SNMP SET con rowStatus=destroy(6) sobre las tablas correspondientes.
4. THE Aplicación SHALL implementar los métodos abstractos de desaprovisionamiento en ZteEngine utilizando las operaciones SNMP SET con rowStatus=destroy(6) sobre las tablas correspondientes.
5. WHEN se ejecuta deprovision_ont, THE Aplicación SHALL registrar mediante el Sistema_Logging los mismos niveles de detalle que provision_ont: INFO al inicio y fin, DEBUG para cada operación SNMP, y ERROR con contexto completo en caso de fallo.

### Requerimiento 11: Extensión del Simulador OLT para Desaprovisionamiento

**Historia de Usuario:** Como desarrollador, quiero que el simulador OLT soporte operaciones SNMP DELETE (rowStatus=destroy), para poder probar el flujo de desaprovisionamiento y migración sin equipos reales.

#### Criterios de Aceptación

1. THE Simulador_OLT SHALL responder a operaciones SNMP SET con rowStatus=destroy(6) sobre las tablas de ONT, Management y HSI de Huawei y ZTE, emulando la eliminación exitosa de los objetos.
2. WHEN el Simulador_OLT recibe una operación SNMP SET con rowStatus=destroy(6), THE Simulador_OLT SHALL responder con un acknowledgment exitoso cuando el Escenario_Simulación es "success".
3. WHEN el Escenario_Simulación está configurado como timeout y se recibe una operación de destroy, THE Simulador_OLT SHALL no responder, provocando un timeout.
4. WHEN el Escenario_Simulación está configurado como error y se recibe una operación de destroy, THE Simulador_OLT SHALL responder con el código de error SNMP configurado.

### Requerimiento 12: Extensión de la CLI para Flujo de Migración

**Historia de Usuario:** Como ingeniero de red, quiero poder ejecutar el flujo de migración completo desde la línea de comandos, para automatizar las pruebas de rendimiento de migración.

#### Criterios de Aceptación

1. THE Aplicación SHALL aceptar un argumento CLI --mode con valores "provision" (por defecto) y "migration" para seleccionar el modo de ejecución.
2. WHEN el modo es "provision", THE Aplicación SHALL ejecutar únicamente el aprovisionamiento, manteniendo el comportamiento actual.
3. WHEN el modo es "migration", THE Aplicación SHALL ejecutar el Flujo_Migración completo (Fase 1 → Fase 2 → Fase 3) y generar el Reporte_Migración.
4. WHEN el modo es "migration", THE Aplicación SHALL mostrar el progreso de cada fase en la salida estándar, indicando la fase actual y el porcentaje de avance.
5. WHEN el modo es "migration" y se especifica --csv-output, THE Aplicación SHALL exportar el Reporte_Migración extendido al archivo CSV indicado.
