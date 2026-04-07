# Documento de Requerimientos — Web Pro Enhancements

## Introducción

Este documento define los requerimientos para la evolución profesional de la interfaz web del OLT Perf Tester. Incluye verificación post-aprovisionamiento vía CLI (Telnet/SSH), rediseño profesional de la UI con navegación estructurada, gestión persistente de dispositivos OLT, log de operaciones SNMP en tiempo real durante migraciones, y funcionalidades adicionales propuestas (importación CSV batch, ejecuciones programadas, dashboard histórico, monitoreo de salud OLT, testing multi-OLT paralelo, sistema de alarmas, autenticación, documentación API, modo oscuro y exportación PDF).

## Glosario

- **Sistema_Web**: La aplicación web OLT Perf Tester compuesta por el backend FastAPI y el frontend Vue.js 3 SPA.
- **CLI_Verificador**: Módulo del backend que establece conexiones Telnet o SSH hacia OLTs reales para ejecutar comandos CLI vendor-specific y retornar la salida.
- **OLT**: Optical Line Terminal, equipo de red GPON. Modelos soportados: Huawei MA5800 y ZTE C600.
- **ONT**: Optical Network Terminal, equipo de cliente conectado a la OLT vía GPON.
- **Gestor_OLT**: Módulo de persistencia SQLite que almacena configuraciones de dispositivos OLT (IP, comunidad SNMP, puerto, modelo, shelf, slot) para reutilización entre sesiones.
- **Panel_Log**: Componente de la interfaz web que muestra en tiempo real las operaciones SNMP ejecutadas durante una migración.
- **Navegador_UI**: Sistema de navegación de la interfaz web (sidebar o tabs superiores) que organiza las secciones funcionales.
- **SSE**: Server-Sent Events, protocolo utilizado para enviar actualizaciones en tiempo real del backend al frontend.
- **SNMP**: Simple Network Management Protocol, protocolo utilizado para comunicación con las OLTs.
- **Importador_CSV**: Módulo que procesa archivos CSV para aprovisionamiento batch de ONTs.
- **Programador**: Módulo que permite agendar ejecuciones automáticas de pruebas en horarios definidos.
- **Dashboard_Historico**: Vista que presenta resultados históricos de pruebas con gráficos y estadísticas.
- **Monitor_Salud**: Módulo que consulta métricas de salud de la OLT (CPU, memoria, temperatura) vía SNMP.
- **Gestor_Alarmas**: Módulo que detecta operaciones fallidas y envía notificaciones al usuario.

## Requerimientos

### Requerimiento 1: Verificación Post-Aprovisionamiento vía CLI

**Historia de Usuario:** Como ingeniero de red, quiero verificar la configuración de ONTs aprovisionadas ejecutando comandos CLI directamente en la OLT vía Telnet o SSH, para confirmar que el aprovisionamiento SNMP se reflejó correctamente en el equipo.

#### Criterios de Aceptación

1. WHEN el usuario solicita una verificación CLI, THE CLI_Verificador SHALL establecer una conexión Telnet o SSH hacia la OLT utilizando la IP, puerto y credenciales proporcionadas.
2. WHEN la conexión se establece exitosamente con una OLT Huawei MA5800, THE CLI_Verificador SHALL soportar la ejecución de los siguientes comandos: `display ont info <frame/slot/port> <ont_id> all`, `display service-port all`, `display ont optical-info <frame/slot/port> <ont_id>`, `display ont version <frame/slot/port> <ont_id>`, `display ont wan-info <frame/slot/port> <ont_id>`.
3. WHEN la conexión se establece exitosamente con una OLT ZTE C600, THE CLI_Verificador SHALL soportar la ejecución de los siguientes comandos: `show gpon onu detail-info gpon-olt_<frame/slot/port>`, `show service-port gpon-olt_<frame/slot/port>`, `show gpon onu state gpon-olt_<frame/slot/port>`, `show gpon onu optical-info gpon-olt_<frame/slot/port> <ont_id>`.
4. WHEN un comando CLI se ejecuta exitosamente, THE Sistema_Web SHALL presentar la salida completa del comando en un panel con formato monoespaciado en la interfaz web.
5. IF la conexión Telnet o SSH falla, THEN THE CLI_Verificador SHALL retornar un mensaje de error descriptivo indicando el tipo de fallo (timeout, autenticación, conexión rechazada).
6. IF un comando CLI retorna un error del equipo, THEN THE CLI_Verificador SHALL presentar el mensaje de error del equipo al usuario.
7. THE Sistema_Web SHALL proporcionar un formulario en la interfaz web para ingresar los parámetros de conexión CLI: protocolo (Telnet/SSH), IP, puerto, usuario, contraseña, y el comando a ejecutar.
8. WHEN el usuario selecciona una OLT guardada en el Gestor_OLT, THE Sistema_Web SHALL pre-rellenar los campos de IP y modelo en el formulario de verificación CLI.

### Requerimiento 2: Rediseño Profesional de la Interfaz Web

**Historia de Usuario:** Como usuario de la herramienta, quiero una interfaz web organizada profesionalmente con navegación clara, para acceder eficientemente a las distintas funcionalidades sin scroll excesivo.

#### Criterios de Aceptación

1. THE Navegador_UI SHALL presentar un menú de navegación lateral (sidebar) o tabs superiores que permita acceder a las siguientes secciones: Configuración de Prueba, Consulta ONT, Migración, Resultados, Gestión de OLTs, Verificación CLI.
2. THE Sistema_Web SHALL renderizar cada sección funcional como una vista independiente, mostrando solo el contenido de la sección activa.
3. WHEN el usuario hace clic en un elemento del Navegador_UI, THE Sistema_Web SHALL mostrar la vista correspondiente en un tiempo inferior a 200ms sin recarga de página.
4. THE Sistema_Web SHALL implementar secciones colapsables y expandibles dentro de cada vista para organizar formularios extensos.
5. THE Sistema_Web SHALL aplicar un diseño visual consistente con paleta de colores profesional, tipografía legible, espaciado uniforme y componentes con bordes redondeados.
6. THE Sistema_Web SHALL ser responsivo, adaptando el layout a pantallas de escritorio (mayor a 1024px) y tablets (768px a 1024px).
7. WHILE una operación está en ejecución, THE Navegador_UI SHALL indicar visualmente la sección activa con un indicador de estado (spinner o badge).

### Requerimiento 3: Gestión de Dispositivos OLT con Persistencia

**Historia de Usuario:** Como ingeniero de red, quiero guardar las configuraciones de mis OLTs permanentemente, para seleccionarlas desde un dropdown en lugar de ingresar los datos manualmente cada vez.

#### Criterios de Aceptación

1. THE Gestor_OLT SHALL almacenar configuraciones de dispositivos OLT en una tabla SQLite con los campos: nombre descriptivo, dirección IP, comunidad SNMP, puerto SNMP, modelo (huawei/zte), shelf, slot, y credenciales CLI opcionales (usuario, contraseña, protocolo, puerto CLI).
2. WHEN el usuario completa el formulario de alta de OLT y confirma, THE Gestor_OLT SHALL persistir la configuración en la base de datos SQLite.
3. THE Sistema_Web SHALL presentar un dropdown de selección de OLT en las vistas de Configuración de Prueba, Consulta ONT, Migración y Verificación CLI.
4. WHEN el usuario selecciona una OLT del dropdown, THE Sistema_Web SHALL auto-rellenar todos los campos del formulario con los valores almacenados de la OLT seleccionada.
5. THE Sistema_Web SHALL proporcionar una vista de Gestión de OLTs que liste todas las OLTs guardadas con opciones de crear, editar y eliminar.
6. WHEN el usuario elimina una OLT, THE Gestor_OLT SHALL solicitar confirmación antes de eliminar el registro de la base de datos.
7. THE Gestor_OLT SHALL validar que la dirección IP sea una IPv4 válida o un hostname válido antes de persistir el registro.
8. THE Gestor_OLT SHALL garantizar que el nombre descriptivo de cada OLT sea único en la base de datos.
9. IF la base de datos SQLite no está disponible, THEN THE Gestor_OLT SHALL operar en modo degradado permitiendo ingreso manual de parámetros sin persistencia.

### Requerimiento 4: Log de Operaciones SNMP en Tiempo Real

**Historia de Usuario:** Como ingeniero de red, quiero ver en tiempo real las operaciones SNMP que se ejecutan durante una migración, para diagnosticar problemas y entender el flujo de comunicación con la OLT.

#### Criterios de Aceptación

1. WHILE una operación de migración o aprovisionamiento está en ejecución, THE Panel_Log SHALL mostrar cada operación SNMP individual en un log con scroll automático.
2. WHEN una operación SNMP SET se ejecuta, THE Panel_Log SHALL mostrar: timestamp, tipo de operación (SET/GET), OID afectado, valor enviado, y resultado (éxito/fallo).
3. WHEN una operación SNMP GET se ejecuta, THE Panel_Log SHALL mostrar: timestamp, tipo de operación (GET), OID consultado, y valor retornado.
4. IF una operación SNMP falla, THEN THE Panel_Log SHALL resaltar la entrada con color rojo e incluir el código de error SNMP y mensaje descriptivo.
5. THE Sistema_Web SHALL transmitir los eventos de operación SNMP al frontend mediante SSE utilizando un tipo de evento dedicado `snmp_operation`.
6. THE Panel_Log SHALL soportar un máximo de 2000 entradas visibles, descartando las más antiguas cuando se alcance el límite.
7. THE Panel_Log SHALL proporcionar un botón para pausar y reanudar el scroll automático sin perder eventos.
8. THE Panel_Log SHALL proporcionar un botón para copiar el contenido completo del log al portapapeles.

### Requerimiento 5: Importación CSV para Aprovisionamiento Batch

**Historia de Usuario:** Como ingeniero de red, quiero importar un archivo CSV con datos de ONTs para aprovisionar múltiples ONTs en lote, para automatizar despliegues masivos.

#### Criterios de Aceptación

1. WHEN el usuario sube un archivo CSV, THE Importador_CSV SHALL validar que contenga las columnas requeridas: serial_number, pon_port, ont_id, shelf, slot.
2. WHEN el CSV es válido, THE Importador_CSV SHALL presentar una vista previa con las primeras 10 filas y el total de ONTs a aprovisionar.
3. WHEN el usuario confirma la importación, THE Sistema_Web SHALL ejecutar el aprovisionamiento de todas las ONTs del CSV utilizando la configuración SNMP activa.
4. IF el CSV contiene filas con datos inválidos (serial duplicado, ont_id fuera de rango 0-127, campos vacíos), THEN THE Importador_CSV SHALL reportar los errores por fila sin procesar el archivo.
5. THE Importador_CSV SHALL soportar columnas opcionales: line_profile, service_profile, mgmt_vlan, hsi_vlan, description.
6. WHEN las columnas opcionales no están presentes en el CSV, THE Importador_CSV SHALL utilizar los valores por defecto de la configuración activa.

### Requerimiento 6: Ejecuciones Programadas de Pruebas

**Historia de Usuario:** Como ingeniero de red, quiero programar ejecuciones automáticas de pruebas en horarios específicos, para realizar pruebas de rendimiento en ventanas de mantenimiento sin intervención manual.

#### Criterios de Aceptación

1. THE Programador SHALL permitir al usuario definir una ejecución programada especificando: configuración de prueba, fecha y hora de inicio, y opcionalmente recurrencia (única, diaria, semanal).
2. WHEN llega la hora programada, THE Programador SHALL iniciar la prueba automáticamente utilizando la configuración guardada.
3. THE Sistema_Web SHALL presentar una lista de ejecuciones programadas con estado (pendiente, en ejecución, completada, fallida).
4. WHEN una ejecución programada finaliza, THE Programador SHALL almacenar los resultados en la base de datos para consulta posterior.
5. THE Programador SHALL permitir cancelar una ejecución programada pendiente.
6. IF el Sistema_Web no está activo al momento de una ejecución programada, THEN THE Programador SHALL marcar la ejecución como perdida al reiniciar.

### Requerimiento 7: Dashboard Histórico de Resultados

**Historia de Usuario:** Como ingeniero de red, quiero visualizar resultados históricos de pruebas con gráficos, para analizar tendencias de rendimiento a lo largo del tiempo.

#### Criterios de Aceptación

1. THE Dashboard_Historico SHALL almacenar los resultados de cada prueba completada en la base de datos SQLite con timestamp, configuración utilizada y métricas de resultado.
2. THE Dashboard_Historico SHALL presentar un gráfico de líneas mostrando el tiempo promedio de aprovisionamiento por ONT a lo largo de las últimas 50 ejecuciones.
3. THE Dashboard_Historico SHALL presentar un gráfico de barras comparando tasas de éxito y error por ejecución.
4. WHEN el usuario selecciona una ejecución histórica, THE Dashboard_Historico SHALL mostrar el reporte detallado completo de esa ejecución.
5. THE Dashboard_Historico SHALL permitir filtrar resultados por modelo de OLT, modo de ejecución y rango de fechas.
6. THE Dashboard_Historico SHALL utilizar una librería de gráficos JavaScript ligera (Chart.js) cargada desde CDN, consistente con la arquitectura SPA existente.

### Requerimiento 8: Monitoreo de Salud de OLT

**Historia de Usuario:** Como ingeniero de red, quiero monitorear métricas de salud de la OLT (CPU, memoria, temperatura) desde la interfaz web, para verificar el estado del equipo antes y durante las pruebas.

#### Criterios de Aceptación

1. WHEN el usuario solicita el estado de salud de una OLT Huawei MA5800, THE Monitor_Salud SHALL consultar vía SNMP los OIDs de CPU (`1.3.6.1.4.1.2011.6.3.4.1.2`), memoria (`1.3.6.1.4.1.2011.6.3.4.1.3`) y temperatura (`1.3.6.1.4.1.2011.6.3.4.1.4`).
2. WHEN el usuario solicita el estado de salud de una OLT ZTE C600, THE Monitor_Salud SHALL consultar vía SNMP los OIDs de CPU (`1.3.6.1.4.1.3902.1082.500.1.2.1.1.7`), memoria (`1.3.6.1.4.1.3902.1082.500.1.2.1.1.8`) y temperatura (`1.3.6.1.4.1.3902.1082.500.1.2.1.1.9`).
3. THE Sistema_Web SHALL presentar las métricas de salud en indicadores visuales (gauges o barras de progreso) con umbrales de color: verde (0-60%), amarillo (61-80%), rojo (81-100%).
4. IF la consulta SNMP de salud falla, THEN THE Monitor_Salud SHALL mostrar un indicador de "no disponible" para la métrica afectada.
5. WHERE el usuario habilita monitoreo continuo, THE Monitor_Salud SHALL actualizar las métricas cada 10 segundos mediante polling.

### Requerimiento 9: Testing Multi-OLT en Paralelo

**Historia de Usuario:** Como ingeniero de red, quiero ejecutar pruebas de aprovisionamiento contra múltiples OLTs simultáneamente, para comparar rendimiento entre equipos o realizar despliegues masivos.

#### Criterios de Aceptación

1. THE Sistema_Web SHALL permitir al usuario seleccionar múltiples OLTs del Gestor_OLT para una ejecución paralela.
2. WHEN el usuario inicia una prueba multi-OLT, THE Sistema_Web SHALL ejecutar las pruebas contra cada OLT en threads independientes.
3. WHILE las pruebas multi-OLT están en ejecución, THE Sistema_Web SHALL mostrar el progreso individual de cada OLT en paneles separados.
4. WHEN todas las pruebas multi-OLT finalizan, THE Sistema_Web SHALL presentar un reporte comparativo con métricas lado a lado por OLT.
5. IF una prueba individual falla contra una OLT, THEN THE Sistema_Web SHALL continuar la ejecución contra las demás OLTs y reportar el error de la OLT fallida.

### Requerimiento 10: Sistema de Alarmas y Notificaciones

**Historia de Usuario:** Como ingeniero de red, quiero recibir notificaciones cuando operaciones fallan o se superan umbrales de rendimiento, para reaccionar rápidamente ante problemas.

#### Criterios de Aceptación

1. WHEN una operación de aprovisionamiento o migración falla, THE Gestor_Alarmas SHALL generar una notificación visual en la interfaz web con el detalle del error.
2. WHEN el porcentaje de errores en una ejecución supera el 10% del total de ONTs, THE Gestor_Alarmas SHALL mostrar una alerta prominente en la interfaz.
3. THE Sistema_Web SHALL presentar las notificaciones en un panel de alarmas accesible desde el Navegador_UI con badge indicando el número de alarmas no leídas.
4. THE Gestor_Alarmas SHALL almacenar el historial de alarmas en la base de datos SQLite para consulta posterior.
5. WHEN el usuario marca una alarma como leída, THE Gestor_Alarmas SHALL actualizar el estado de la alarma y decrementar el badge del Navegador_UI.

### Requerimiento 11: Autenticación de Usuarios

**Historia de Usuario:** Como administrador, quiero que la interfaz web requiera autenticación, para controlar el acceso a las operaciones de aprovisionamiento en la OLT.

#### Criterios de Aceptación

1. WHEN un usuario accede al Sistema_Web sin sesión activa, THE Sistema_Web SHALL redirigir al usuario a una página de login.
2. WHEN el usuario ingresa credenciales válidas, THE Sistema_Web SHALL crear una sesión autenticada mediante token JWT con expiración de 8 horas.
3. IF el usuario ingresa credenciales inválidas, THEN THE Sistema_Web SHALL mostrar un mensaje de error "Credenciales inválidas" sin revelar si el usuario o la contraseña son incorrectos.
4. THE Sistema_Web SHALL almacenar las credenciales de usuario en la base de datos SQLite con la contraseña hasheada usando bcrypt.
5. WHEN el token JWT expira, THE Sistema_Web SHALL redirigir al usuario a la página de login.
6. THE Sistema_Web SHALL proporcionar un endpoint para cerrar sesión que invalide el token activo.

### Requerimiento 12: Documentación API (OpenAPI/Swagger)

**Historia de Usuario:** Como desarrollador, quiero acceder a documentación interactiva de la API REST, para integrar el sistema con herramientas externas.

#### Criterios de Aceptación

1. THE Sistema_Web SHALL exponer la documentación OpenAPI/Swagger en la ruta `/docs` utilizando la funcionalidad nativa de FastAPI.
2. THE Sistema_Web SHALL incluir descripciones en español para cada endpoint, parámetros de entrada y modelos de respuesta.
3. THE Sistema_Web SHALL agrupar los endpoints por categoría: Pruebas, Consulta ONT, Migración, Gestión OLT, Salud, Alarmas.
4. WHEN un usuario accede a `/docs`, THE Sistema_Web SHALL presentar la interfaz Swagger UI con capacidad de ejecutar requests de prueba.

### Requerimiento 13: Modo Oscuro

**Historia de Usuario:** Como usuario, quiero alternar entre modo claro y modo oscuro en la interfaz web, para reducir la fatiga visual durante sesiones prolongadas.

#### Criterios de Aceptación

1. THE Sistema_Web SHALL proporcionar un botón toggle en el Navegador_UI para alternar entre modo claro y modo oscuro.
2. WHEN el usuario activa el modo oscuro, THE Sistema_Web SHALL aplicar una paleta de colores oscura a todos los componentes de la interfaz en un tiempo inferior a 100ms.
3. THE Sistema_Web SHALL persistir la preferencia de modo (claro/oscuro) en localStorage del navegador.
4. WHEN el usuario recarga la página, THE Sistema_Web SHALL restaurar la preferencia de modo almacenada en localStorage.

### Requerimiento 14: Exportación de Resultados a PDF

**Historia de Usuario:** Como ingeniero de red, quiero exportar los resultados de las pruebas a formato PDF, para generar reportes formales para documentación y presentaciones.

#### Criterios de Aceptación

1. WHEN el usuario solicita exportar a PDF desde la vista de Resultados, THE Sistema_Web SHALL generar un documento PDF con las estadísticas de la prueba, tabla de resultados por ONT y el reporte de consola.
2. THE Sistema_Web SHALL incluir en el PDF: encabezado con fecha y configuración de la prueba, métricas resumen, y tabla detallada de resultados.
3. THE Sistema_Web SHALL generar el PDF en el lado del cliente utilizando una librería JavaScript (jsPDF) cargada desde CDN.
4. IF la prueba es de tipo migración, THEN THE Sistema_Web SHALL incluir en el PDF las métricas de las tres fases (aprovisionamiento, desaprovisionamiento, re-aprovisionamiento) y el Migration Window Time.
