"""Endpoints CRUD para gestión de dispositivos OLT."""

from __future__ import annotations

import logging
import sqlite3

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from olt_perf_tester.web.olt_store import OLTDevice, OLTDeviceStore

logger = logging.getLogger("olt_perf_tester.web.olt_routes")

olt_router = APIRouter(tags=["Gestión OLT"])

# ---------------------------------------------------------------------------
# Store singleton — inicializado en startup de app.py
# ---------------------------------------------------------------------------
_olt_store: OLTDeviceStore | None = None


def init_olt_store(store: OLTDeviceStore) -> None:
    """Inyecta el OLTDeviceStore singleton."""
    global _olt_store
    _olt_store = store


def get_olt_store() -> OLTDeviceStore:
    """Retorna el store o lanza 503 si no está disponible."""
    if _olt_store is None:
        raise HTTPException(status_code=503, detail="OLT Store no disponible")
    return _olt_store


# ---------------------------------------------------------------------------
# Pydantic models
# ---------------------------------------------------------------------------

class OLTDeviceRequest(BaseModel):
    """Modelo de request para crear/actualizar un dispositivo OLT."""
    name: str
    ip_address: str
    snmp_community: str = "public"
    snmp_port: int = 161
    model: str  # "huawei" | "zte"
    shelf: int = 0
    slot: int = 0
    cli_username: str | None = None
    cli_password: str | None = None
    cli_protocol: str | None = None
    cli_port: int | None = None


class OLTDeviceResponse(BaseModel):
    """Modelo de respuesta para un dispositivo OLT."""
    id: int
    name: str
    ip_address: str
    snmp_community: str
    snmp_port: int
    model: str
    shelf: int
    slot: int
    cli_username: str | None
    cli_password: str | None
    cli_protocol: str | None
    cli_port: int | None
    created_at: str
    updated_at: str


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _device_to_response(device: OLTDevice) -> OLTDeviceResponse:
    """Convierte un OLTDevice dataclass a OLTDeviceResponse."""
    return OLTDeviceResponse(
        id=device.id,  # type: ignore[arg-type]
        name=device.name,
        ip_address=device.ip_address,
        snmp_community=device.snmp_community,
        snmp_port=device.snmp_port,
        model=device.model,
        shelf=device.shelf,
        slot=device.slot,
        cli_username=device.cli_username,
        cli_password=device.cli_password,
        cli_protocol=device.cli_protocol,
        cli_port=device.cli_port,
        created_at=device.created_at,
        updated_at=device.updated_at,
    )


def _request_to_device(req: OLTDeviceRequest, device_id: int | None = None) -> OLTDevice:
    """Convierte un OLTDeviceRequest a OLTDevice dataclass."""
    return OLTDevice(
        id=device_id,
        name=req.name,
        ip_address=req.ip_address,
        snmp_community=req.snmp_community,
        snmp_port=req.snmp_port,
        model=req.model,
        shelf=req.shelf,
        slot=req.slot,
        cli_username=req.cli_username,
        cli_password=req.cli_password,
        cli_protocol=req.cli_protocol,
        cli_port=req.cli_port,
        created_at="",
        updated_at="",
    )


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@olt_router.get(
    "/api/olts",
    response_model=list[OLTDeviceResponse],
    summary="Listar todas las OLTs",
    description="Retorna la lista completa de dispositivos OLT guardados en el sistema.",
)
async def list_olts():
    """Lista todas las OLTs guardadas."""
    store = get_olt_store()
    devices = store.list_all()
    return [_device_to_response(d) for d in devices]


@olt_router.post(
    "/api/olts",
    response_model=OLTDeviceResponse,
    status_code=201,
    summary="Crear dispositivo OLT",
    description=(
        "Crea un nuevo dispositivo OLT en el sistema. "
        "Valida la dirección IP/hostname y la unicidad del nombre. "
        "Retorna 422 si la IP es inválida, 409 si el nombre ya existe."
    ),
)
async def create_olt(req: OLTDeviceRequest):
    """Crea un nuevo dispositivo OLT.

    Valida IP/hostname y unicidad de nombre.
    Retorna 422 si la IP es inválida, 409 si el nombre ya existe.
    """
    store = get_olt_store()

    # Validar IP/hostname
    if not store.validate_ip(req.ip_address):
        raise HTTPException(
            status_code=422,
            detail=f"Dirección IP o hostname inválido: {req.ip_address}",
        )

    # Validar modelo
    if req.model not in ("huawei", "zte"):
        raise HTTPException(
            status_code=422,
            detail=f"Modelo inválido: {req.model}. Debe ser 'huawei' o 'zte'",
        )

    device = _request_to_device(req)
    try:
        created = store.create(device)
    except sqlite3.IntegrityError:
        raise HTTPException(
            status_code=409,
            detail=f"Ya existe una OLT con el nombre '{req.name}'",
        )
    return _device_to_response(created)


@olt_router.get(
    "/api/olts/{olt_id}",
    response_model=OLTDeviceResponse,
    summary="Obtener OLT por ID",
    description="Retorna los datos completos de un dispositivo OLT por su ID. Retorna 404 si no existe.",
)
async def get_olt(olt_id: int):
    """Obtiene un dispositivo OLT por ID."""
    store = get_olt_store()
    device = store.get_by_id(olt_id)
    if device is None:
        raise HTTPException(status_code=404, detail=f"OLT con ID {olt_id} no encontrada")
    return _device_to_response(device)


@olt_router.put(
    "/api/olts/{olt_id}",
    response_model=OLTDeviceResponse,
    summary="Actualizar dispositivo OLT",
    description="Actualiza los datos de un dispositivo OLT existente. Valida IP/hostname y unicidad de nombre.",
)
async def update_olt(olt_id: int, req: OLTDeviceRequest):
    """Actualiza un dispositivo OLT existente."""
    store = get_olt_store()

    # Verificar que existe
    existing = store.get_by_id(olt_id)
    if existing is None:
        raise HTTPException(status_code=404, detail=f"OLT con ID {olt_id} no encontrada")

    # Validar IP/hostname
    if not store.validate_ip(req.ip_address):
        raise HTTPException(
            status_code=422,
            detail=f"Dirección IP o hostname inválido: {req.ip_address}",
        )

    # Validar modelo
    if req.model not in ("huawei", "zte"):
        raise HTTPException(
            status_code=422,
            detail=f"Modelo inválido: {req.model}. Debe ser 'huawei' o 'zte'",
        )

    device = _request_to_device(req, device_id=olt_id)
    try:
        updated = store.update(device)
    except sqlite3.IntegrityError:
        raise HTTPException(
            status_code=409,
            detail=f"Ya existe una OLT con el nombre '{req.name}'",
        )
    return _device_to_response(updated)


@olt_router.delete(
    "/api/olts/{olt_id}",
    summary="Eliminar dispositivo OLT",
    description="Elimina un dispositivo OLT del sistema por su ID. Retorna 404 si no existe.",
)
async def delete_olt(olt_id: int):
    """Elimina un dispositivo OLT por ID."""
    store = get_olt_store()

    # Verificar que existe
    existing = store.get_by_id(olt_id)
    if existing is None:
        raise HTTPException(status_code=404, detail=f"OLT con ID {olt_id} no encontrada")

    store.delete(olt_id)
    return {"detail": f"OLT '{existing.name}' eliminada"}
