"""Endpoints de autenticación — login, logout, creación de usuarios."""

from __future__ import annotations

import logging
import sqlite3

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from olt_perf_tester.web.auth import TOKEN_EXPIRY_SECONDS

logger = logging.getLogger("olt_perf_tester.web.auth_routes")

auth_router = APIRouter(tags=["Auth"])


# ---------------------------------------------------------------------------
# Pydantic models
# ---------------------------------------------------------------------------

class LoginRequest(BaseModel):
    username: str
    password: str


class LoginResponse(BaseModel):
    token: str
    expires_in: int  # segundos (28800 = 8h)


class CreateUserRequest(BaseModel):
    username: str
    password: str


# ---------------------------------------------------------------------------
# Helper para obtener AuthService desde app state
# ---------------------------------------------------------------------------

def _get_auth_service(request: Request):
    """Obtiene el AuthService global desde el módulo app."""
    import olt_perf_tester.web.app as app_module

    svc = app_module.get_auth_service()
    if svc is None:
        raise HTTPException(
            status_code=503,
            detail="Servicio de autenticación no disponible",
        )
    return svc


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@auth_router.post(
    "/api/auth/login",
    response_model=LoginResponse,
    summary="Iniciar sesión",
    description="Autentica un usuario con username y password. Retorna un token JWT con expiración de 8 horas. Retorna 401 si las credenciales son inválidas.",
)
async def login(body: LoginRequest, request: Request):
    """Autentica un usuario y retorna un token JWT."""
    svc = _get_auth_service(request)
    token = svc.authenticate(body.username, body.password)
    if token is None:
        raise HTTPException(status_code=401, detail="Credenciales inválidas")
    return LoginResponse(token=token, expires_in=TOKEN_EXPIRY_SECONDS)


@auth_router.post(
    "/api/auth/logout",
    summary="Cerrar sesión",
    description="Invalida el token JWT activo del usuario. Requiere el header Authorization con el token Bearer.",
)
async def logout(request: Request):
    """Invalida el token JWT activo del usuario."""
    svc = _get_auth_service(request)
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Token de autenticación requerido")
    token = auth_header[len("Bearer "):]
    if not token:
        raise HTTPException(status_code=401, detail="Token de autenticación requerido")
    svc.invalidate_token(token)
    return {"detail": "Sesión cerrada"}


@auth_router.post(
    "/api/auth/users",
    status_code=201,
    summary="Crear usuario",
    description="Crea un nuevo usuario en el sistema. Endpoint protegido por JWT. Retorna 409 si el usuario ya existe.",
)
async def create_user(body: CreateUserRequest, request: Request):
    """Crea un nuevo usuario (endpoint protegido por JWT middleware)."""
    svc = _get_auth_service(request)
    try:
        user = svc.create_user(body.username, body.password)
    except sqlite3.IntegrityError:
        raise HTTPException(
            status_code=409,
            detail=f"El usuario '{body.username}' ya existe",
        )
    return {
        "id": user.id,
        "username": user.username,
        "created_at": user.created_at,
    }
