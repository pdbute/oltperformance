"""Endpoints para verificación CLI en OLTs vía Telnet/SSH."""

from __future__ import annotations

import asyncio
import logging

import asyncssh
from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect
from pydantic import BaseModel

from olt_perf_tester.web.cli_verify import (
    CLIConnectionParams,
    CLIVerificationService,
    SUPPORTED_COMMANDS,
)

logger = logging.getLogger("olt_perf_tester.web.cli_routes")

cli_router = APIRouter(tags=["Verificación CLI"])

# ---------------------------------------------------------------------------
# Singleton del servicio CLI
# ---------------------------------------------------------------------------
_cli_service: CLIVerificationService | None = None


def get_cli_service() -> CLIVerificationService:
    """Retorna o crea la instancia singleton del CLIVerificationService."""
    global _cli_service
    if _cli_service is None:
        _cli_service = CLIVerificationService()
    return _cli_service


def init_cli_service(service: CLIVerificationService) -> None:
    """Inyecta un CLIVerificationService (útil para testing)."""
    global _cli_service
    _cli_service = service


# ---------------------------------------------------------------------------
# Pydantic models
# ---------------------------------------------------------------------------

class CLIExecuteRequest(BaseModel):
    """Request para ejecutar un comando CLI en una OLT."""
    olt_id: int | None = None
    protocol: str
    host: str
    port: int = 23
    username: str
    password: str
    command: str
    olt_model: str


class CLIExecuteResponse(BaseModel):
    """Respuesta de la ejecución de un comando CLI."""
    success: bool
    output: str
    error_message: str | None
    execution_time_ms: float


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@cli_router.post(
    "/api/cli/execute",
    response_model=CLIExecuteResponse,
    summary="Ejecutar comando CLI en OLT",
    description="Ejecuta un comando CLI en la OLT usando Telnet o SSH y retorna la salida.",
)
async def execute_cli(req: CLIExecuteRequest):
    """Ejecuta un comando CLI en la OLT especificada."""
    # Validar protocolo
    protocol = req.protocol.lower()
    if protocol not in ("telnet", "ssh"):
        raise HTTPException(
            status_code=422,
            detail=f"Protocolo inválido: {req.protocol}. Use 'telnet' o 'ssh'.",
        )

    model = req.olt_model.lower()

    params = CLIConnectionParams(
        protocol=protocol,
        host=req.host,
        port=req.port,
        username=req.username,
        password=req.password,
        olt_model=model,
    )

    service = get_cli_service()
    result = await service.execute_command(params, req.command)

    return CLIExecuteResponse(
        success=result.success,
        output=result.output,
        error_message=result.error_message,
        execution_time_ms=result.execution_time_ms,
    )


@cli_router.get(
    "/api/cli/commands/{olt_model}",
    summary="Listar comandos CLI soportados",
    description="Retorna la lista de comandos CLI soportados para un modelo de OLT.",
)
async def list_cli_commands(olt_model: str):
    """Lista los comandos CLI soportados para el modelo de OLT indicado."""
    model = olt_model.lower()
    if model not in SUPPORTED_COMMANDS:
        raise HTTPException(
            status_code=404,
            detail=f"Modelo OLT no soportado: {olt_model}. Modelos válidos: {', '.join(SUPPORTED_COMMANDS.keys())}",
        )
    return {"olt_model": model, "commands": SUPPORTED_COMMANDS[model]}


# ---------------------------------------------------------------------------
# WebSocket: Terminal interactiva SSH
# ---------------------------------------------------------------------------

@cli_router.websocket("/api/cli/terminal")
async def cli_terminal_ws(ws: WebSocket):
    """Terminal SSH interactiva vía WebSocket.

    El cliente envía JSON con la conexión inicial:
      {"action": "connect", "host": "...", "port": 22, "username": "...",
       "password": "...", "olt_model": "huawei"}

    Después envía input del usuario:
      {"action": "input", "data": "display board 0\n"}

    El servidor envía la salida SSH como texto plano.
    """
    await ws.accept()
    conn = None
    proc = None

    try:
        # Esperar mensaje de conexión
        msg = await ws.receive_json()
        if msg.get("action") != "connect":
            await ws.send_json({"error": "Primer mensaje debe ser action=connect"})
            await ws.close()
            return

        host = msg.get("host", "")
        port = msg.get("port", 22)
        username = msg.get("username", "")
        password = msg.get("password", "")
        olt_model = msg.get("olt_model", "huawei").lower()

        if not host or not username:
            await ws.send_json({"error": "host y username son requeridos"})
            await ws.close()
            return

        # Conectar SSH
        try:
            conn = await asyncio.wait_for(
                asyncssh.connect(
                    host, port=port,
                    username=username, password=password,
                    known_hosts=None,
                ),
                timeout=15,
            )
        except Exception as exc:
            await ws.send_json({"error": f"Error conectando: {exc}"})
            await ws.close()
            return

        proc = await conn.create_process(term_type="xterm", term_size=(200, 50))

        # Enviar enable para Huawei
        if olt_model == "huawei":
            proc.stdin.write("enable\n")

        # Task para leer salida SSH y enviarla al WebSocket
        async def _read_ssh():
            try:
                while True:
                    chunk = await proc.stdout.read(4096)
                    if not chunk:
                        break
                    text = chunk if isinstance(chunk, str) else chunk.decode("utf-8", errors="replace")
                    await ws.send_text(text)
            except (asyncio.CancelledError, WebSocketDisconnect):
                pass
            except Exception:
                pass

        read_task = asyncio.create_task(_read_ssh())

        # Loop principal: leer input del WebSocket y enviarlo a SSH
        try:
            while True:
                msg = await ws.receive_json()
                action = msg.get("action", "")
                if action == "input":
                    data = msg.get("data", "")
                    if data:
                        proc.stdin.write(data)
                elif action == "resize":
                    cols = msg.get("cols", 200)
                    rows = msg.get("rows", 50)
                    proc.change_terminal_size(cols, rows)
                elif action == "disconnect":
                    break
        except WebSocketDisconnect:
            pass
        finally:
            read_task.cancel()

    except WebSocketDisconnect:
        pass
    except Exception as exc:
        logger.error("Error en terminal WebSocket: %s", exc, exc_info=True)
        try:
            await ws.send_json({"error": str(exc)})
        except Exception:
            pass
    finally:
        if proc is not None:
            try:
                proc.stdin.write("quit\n")
                await asyncio.sleep(0.2)
                proc.close()
            except Exception:
                pass
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass
        try:
            await ws.close()
        except Exception:
            pass
