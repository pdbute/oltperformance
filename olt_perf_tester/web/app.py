"""Aplicación FastAPI para OLT Perf Tester API."""

from __future__ import annotations

import logging
import os
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from olt_perf_tester.web.alarm_routes import alarm_router, init_alarm_service as init_alarm_routes
from olt_perf_tester.web.alarm_service import AlarmService
from olt_perf_tester.web.auth import AuthService
from olt_perf_tester.web.auth_routes import auth_router
from olt_perf_tester.web.cli_routes import cli_router
from olt_perf_tester.web.csv_routes import csv_router
from olt_perf_tester.web.health_routes import health_router
from olt_perf_tester.web.history_routes import history_router
from olt_perf_tester.web.history_store import TestHistoryStore
from olt_perf_tester.web.multi_olt_routes import multi_olt_router
from olt_perf_tester.web.olt_routes import init_olt_store, olt_router
from olt_perf_tester.web.olt_store import OLTDeviceStore
from olt_perf_tester.web.routes import init_alarm_service, init_history_store, router
from olt_perf_tester.web.scheduler import SchedulerService
from olt_perf_tester.web.scheduler_routes import init_scheduler_service, scheduler_router
from olt_perf_tester.web.sse import sse_router

logger = logging.getLogger("olt_perf_tester.web")

app = FastAPI(
    title="OLT Perf Tester API",
    description=(
        "API REST para pruebas de rendimiento de aprovisionamiento SNMP en OLTs Huawei y ZTE. "
        "Permite ejecutar pruebas de aprovisionamiento, migración, consulta de ONTs, "
        "gestión de dispositivos OLT, monitoreo de salud, alarmas, ejecuciones programadas, "
        "importación CSV batch, verificación CLI y testing multi-OLT en paralelo."
    ),
    version="2.0.0",
    openapi_tags=[
        {
            "name": "Pruebas",
            "description": "Ejecución de pruebas de aprovisionamiento y migración SNMP, consulta de estado y resultados.",
        },
        {
            "name": "Consulta ONT",
            "description": "Consulta de configuración de ONTs por serial number vía SNMP y gestión del ONT Store.",
        },
        {
            "name": "Migración",
            "description": "Flujo de migración paso 2: desaprovisionamiento y re-aprovisionamiento de ONTs desde CSV.",
        },
        {
            "name": "Gestión OLT",
            "description": "CRUD de dispositivos OLT: crear, listar, actualizar y eliminar OLTs guardadas.",
        },
        {
            "name": "Salud",
            "description": "Monitoreo de salud de OLTs: CPU, memoria y temperatura vía SNMP con clasificación por umbrales.",
        },
        {
            "name": "Alarmas",
            "description": "Gestión de alarmas del sistema: listado, marcado como leída y conteo de no leídas.",
        },
        {
            "name": "Auth",
            "description": "Autenticación de usuarios: login con JWT, logout e invalidación de tokens, creación de usuarios.",
        },
        {
            "name": "Programador",
            "description": "Programación de ejecuciones automáticas: crear, listar y cancelar jobs programados.",
        },
        {
            "name": "Dashboard Histórico",
            "description": "Historial de ejecuciones de pruebas con filtros, detalle y datos para gráficos Chart.js.",
        },
        {
            "name": "Importación CSV",
            "description": "Importación batch de ONTs desde archivos CSV: validación y ejecución de aprovisionamiento.",
        },
        {
            "name": "Multi-OLT",
            "description": "Testing en paralelo contra múltiples OLTs simultáneamente con aislamiento de fallos.",
        },
        {
            "name": "Verificación CLI",
            "description": "Ejecución de comandos CLI en OLTs vía Telnet o SSH para verificación post-aprovisionamiento.",
        },
        {
            "name": "Eventos SSE",
            "description": "Stream de eventos en tiempo real (Server-Sent Events) para progreso de pruebas.",
        },
    ],
)

# ---------------------------------------------------------------------------
# Auth service singleton (inicializado en startup)
# ---------------------------------------------------------------------------
_auth_service: AuthService | None = None
_scheduler_service: SchedulerService | None = None


def get_auth_service() -> AuthService | None:
    """Retorna la instancia global de AuthService."""
    return _auth_service


# ---------------------------------------------------------------------------
# Rutas públicas que no requieren autenticación
# ---------------------------------------------------------------------------
PUBLIC_PATHS: set[str] = {
    "/api/auth/login",
    "/api/cli/terminal",
    "/docs",
    "/openapi.json",
    "/api/events",
    "/redoc",
}

PUBLIC_PREFIXES: tuple[str, ...] = (
    "/static/",
)


def _is_public_path(path: str) -> bool:
    """Determina si una ruta es pública (no requiere JWT).

    Solo las rutas bajo /api/ (excepto las explícitamente públicas) requieren
    autenticación. Todo lo demás (archivos estáticos, index.html, /docs, etc.)
    se sirve sin token — el login se maneja dentro del SPA.
    """
    if path in PUBLIC_PATHS:
        return True
    for prefix in PUBLIC_PREFIXES:
        if path.startswith(prefix):
            return True
    # Rutas que NO empiezan con /api/ son públicas (archivos estáticos, SPA)
    if not path.startswith("/api/"):
        return True
    return False


# ---------------------------------------------------------------------------
# JWT Auth Middleware
# ---------------------------------------------------------------------------
@app.middleware("http")
async def jwt_auth_middleware(request: Request, call_next):
    """Middleware que verifica el token JWT en cada request protegido.

    Se desactiva cuando la variable de entorno AUTH_DISABLED=1 (útil para tests).
    """
    # Permitir desactivar auth para testing
    if os.environ.get("AUTH_DISABLED", "").strip() == "1":
        response = await call_next(request)
        return response

    # Si no hay auth_service inicializado, dejar pasar (modo degradado)
    if _auth_service is None:
        response = await call_next(request)
        return response

    path = request.url.path

    # Rutas públicas: no requieren autenticación
    if _is_public_path(path):
        response = await call_next(request)
        return response

    # Extraer token del header Authorization
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        return JSONResponse(
            status_code=401,
            content={"detail": "Token de autenticación requerido"},
        )

    token = auth_header[len("Bearer "):]
    if not token:
        return JSONResponse(
            status_code=401,
            content={"detail": "Token de autenticación requerido"},
        )

    # Verificar token
    payload = _auth_service.verify_token(token)
    if payload is None:
        return JSONResponse(
            status_code=401,
            content={"detail": "Token inválido o expirado"},
        )

    # Token válido — almacenar usuario en request state
    request.state.user = payload.get("sub")
    response = await call_next(request)
    return response


# ---------------------------------------------------------------------------
# Startup / Shutdown
# ---------------------------------------------------------------------------
@app.on_event("startup")
async def _startup():
    """Inicializa el AuthService, OLTDeviceStore y SchedulerService al arrancar la aplicación."""
    global _auth_service, _scheduler_service
    db_path = os.environ.get("OLT_DB_PATH", "data/olt_perf_tester.db")

    # Inicializar OLT Device Store
    try:
        olt_store = OLTDeviceStore(db_path=db_path)
        olt_store.initialize()
        init_olt_store(olt_store)
        logger.info("OLTDeviceStore inicializado correctamente")
    except Exception:
        logger.error("Error inicializando OLTDeviceStore", exc_info=True)

    # Inicializar TestHistoryStore
    try:
        history_store = TestHistoryStore(db_path=db_path)
        history_store.initialize()
        init_history_store(history_store)
        logger.info("TestHistoryStore inicializado correctamente")
    except Exception:
        logger.error("Error inicializando TestHistoryStore", exc_info=True)

    # Inicializar AlarmService
    alarm_svc: AlarmService | None = None
    try:
        alarm_svc = AlarmService(db_path=db_path)
        alarm_svc.initialize()
        init_alarm_service(alarm_svc)
        init_alarm_routes(alarm_svc)
        logger.info("AlarmService inicializado correctamente")
    except Exception:
        logger.error("Error inicializando AlarmService", exc_info=True)
        alarm_svc = None

    # Inicializar SchedulerService
    try:
        from olt_perf_tester.web.scheduler_routes import get_scheduler_service as _get_sched
        if _get_sched() is None:
            _scheduler_service = SchedulerService(db_path=db_path, alarm_service=alarm_svc)
            _scheduler_service.start()
            init_scheduler_service(_scheduler_service)
            logger.info("SchedulerService inicializado correctamente")
        else:
            _scheduler_service = _get_sched()
            logger.info("SchedulerService ya inicializado (inyectado externamente)")
    except Exception:
        logger.error("Error inicializando SchedulerService", exc_info=True)
        _scheduler_service = None

    if os.environ.get("AUTH_DISABLED", "").strip() == "1":
        logger.info("Auth desactivado (AUTH_DISABLED=1)")
        return
    secret_key = os.environ.get("JWT_SECRET_KEY", "olt-perf-tester-default-secret-key")
    try:
        _auth_service = AuthService(db_path=db_path, secret_key=secret_key)
        logger.info("AuthService inicializado correctamente")
    except Exception:
        logger.error("Error inicializando AuthService, auth desactivado", exc_info=True)
        _auth_service = None


@app.on_event("shutdown")
async def _shutdown():
    """Cierra el AuthService y SchedulerService al detener la aplicación."""
    global _auth_service, _scheduler_service
    if _scheduler_service is not None:
        _scheduler_service.stop()
        _scheduler_service = None
    if _auth_service is not None:
        _auth_service.close()
        _auth_service = None


# Include API routers
app.include_router(alarm_router)
app.include_router(auth_router)
app.include_router(cli_router)
app.include_router(csv_router)
app.include_router(health_router)
app.include_router(history_router)
app.include_router(multi_olt_router)
app.include_router(olt_router)
app.include_router(router)
app.include_router(scheduler_router)
app.include_router(sse_router)

# Mount static files for the frontend SPA
_static_dir = Path(__file__).parent / "static"
if _static_dir.is_dir():
    app.mount("/", StaticFiles(directory=str(_static_dir), html=True), name="static")
