"""CLI Verification Service — Conexión Telnet/SSH a OLTs para verificación post-aprovisionamiento."""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass

import asyncssh

logger = logging.getLogger(__name__)

# Timeout por defecto para conexiones CLI (segundos)
DEFAULT_TIMEOUT = 30

# Comandos soportados por modelo de OLT
SUPPORTED_COMMANDS: dict[str, list[str]] = {
    "huawei": [
        "display ont info",
        "display service-port all",
        "display ont optical-info",
        "display ont version",
        "display ont wan-info",
    ],
    "zte": [
        "show gpon onu detail-info",
        "show service-port",
        "show gpon onu state",
        "show gpon onu optical-info",
    ],
}


@dataclass
class CLIConnectionParams:
    """Parámetros de conexión CLI hacia una OLT."""

    protocol: str  # "telnet" | "ssh"
    host: str
    port: int  # default: 23 (telnet) o 22 (ssh)
    username: str
    password: str
    olt_model: str  # "huawei" | "zte"
    timeout: int = DEFAULT_TIMEOUT


@dataclass
class CLIResult:
    """Resultado de la ejecución de un comando CLI."""

    success: bool
    output: str  # Salida completa del comando
    error_message: str | None
    execution_time_ms: float


class CLIVerificationService:
    """Servicio de verificación CLI para OLTs vía Telnet o SSH."""

    async def execute_command(
        self, params: CLIConnectionParams, command: str
    ) -> CLIResult:
        """Ejecuta un comando CLI en la OLT usando el protocolo especificado.

        Acepta cualquier comando — la OLT se encarga de validar la sintaxis.
        """
        start = time.monotonic()

        # Validar protocolo
        protocol = params.protocol.lower()
        if protocol not in ("telnet", "ssh"):
            elapsed = (time.monotonic() - start) * 1000
            return CLIResult(
                success=False,
                output="",
                error_message=f"Protocolo no soportado: {params.protocol}. Use 'telnet' o 'ssh'.",
                execution_time_ms=elapsed,
            )

        try:
            if protocol == "telnet":
                output = await self._execute_telnet(params, command)
            else:
                output = await self._execute_ssh(params, command)

            elapsed = (time.monotonic() - start) * 1000

            # Detectar errores del equipo en la salida
            equipment_error = self._detect_equipment_error(output, params.olt_model)
            if equipment_error:
                return CLIResult(
                    success=False,
                    output=output,
                    error_message=f"equipment_error: {equipment_error}",
                    execution_time_ms=elapsed,
                )

            return CLIResult(
                success=True,
                output=output,
                error_message=None,
                execution_time_ms=elapsed,
            )

        except asyncio.TimeoutError:
            elapsed = (time.monotonic() - start) * 1000
            logger.warning("Timeout conectando a %s:%d", params.host, params.port)
            return CLIResult(
                success=False,
                output="",
                error_message=f"timeout: Conexión a {params.host}:{params.port} excedió {params.timeout}s",
                execution_time_ms=elapsed,
            )
        except ConnectionRefusedError:
            elapsed = (time.monotonic() - start) * 1000
            logger.warning("Conexión rechazada a %s:%d", params.host, params.port)
            return CLIResult(
                success=False,
                output="",
                error_message=f"connection_refused: No se pudo conectar a {params.host}:{params.port}",
                execution_time_ms=elapsed,
            )
        except asyncssh.PermissionDenied:
            elapsed = (time.monotonic() - start) * 1000
            logger.warning("Autenticación fallida en %s:%d", params.host, params.port)
            return CLIResult(
                success=False,
                output="",
                error_message=f"authentication_failed: Credenciales inválidas para {params.host}:{params.port}",
                execution_time_ms=elapsed,
            )
        except asyncssh.DisconnectError as exc:
            elapsed = (time.monotonic() - start) * 1000
            logger.warning("Desconexión SSH de %s:%d: %s", params.host, params.port, exc)
            return CLIResult(
                success=False,
                output="",
                error_message=f"connection_refused: {exc}",
                execution_time_ms=elapsed,
            )
        except OSError as exc:
            elapsed = (time.monotonic() - start) * 1000
            logger.warning("Error de conexión a %s:%d: %s", params.host, params.port, exc)
            return CLIResult(
                success=False,
                output="",
                error_message=f"connection_refused: {exc}",
                execution_time_ms=elapsed,
            )
        except Exception as exc:  # noqa: BLE001
            elapsed = (time.monotonic() - start) * 1000
            logger.error(
                "Error inesperado ejecutando CLI en %s:%d: %s",
                params.host,
                params.port,
                exc,
                exc_info=True,
            )
            return CLIResult(
                success=False,
                output="",
                error_message=f"unexpected_error: {exc}",
                execution_time_ms=elapsed,
            )

    # ------------------------------------------------------------------
    # Conexión Telnet (asyncio raw sockets — telnetlib removido en 3.13)
    # ------------------------------------------------------------------

    async def _execute_telnet(
        self, params: CLIConnectionParams, command: str
    ) -> str:
        """Ejecuta un comando vía Telnet usando asyncio streams."""
        reader, writer = await asyncio.wait_for(
            asyncio.open_connection(params.host, params.port),
            timeout=params.timeout,
        )
        try:
            return await asyncio.wait_for(
                self._telnet_session(reader, writer, params, command),
                timeout=params.timeout,
            )
        finally:
            writer.close()
            try:
                await writer.wait_closed()
            except Exception:  # noqa: BLE001
                pass

    async def _telnet_session(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
        params: CLIConnectionParams,
        command: str,
    ) -> str:
        """Maneja la sesión Telnet: login + ejecución de comando."""
        # Esperar prompt de login
        await self._read_until(reader, b"Username:")
        writer.write(params.username.encode("ascii") + b"\n")
        await writer.drain()

        await self._read_until(reader, b"Password:")
        writer.write(params.password.encode("ascii") + b"\n")
        await writer.drain()

        # Esperar prompt del equipo (> o #)
        await self._read_until_prompt(reader)

        # Enviar comando
        writer.write(command.encode("ascii") + b"\n")
        await writer.drain()

        # Leer salida hasta el siguiente prompt
        output = await self._read_until_prompt(reader)
        return output.decode("ascii", errors="replace").strip()

    @staticmethod
    async def _read_until(reader: asyncio.StreamReader, marker: bytes) -> bytes:
        """Lee del stream hasta encontrar el marcador."""
        buf = b""
        while marker not in buf:
            chunk = await reader.read(4096)
            if not chunk:
                break
            buf += chunk
        return buf

    @staticmethod
    async def _read_until_prompt(reader: asyncio.StreamReader) -> bytes:
        """Lee del stream hasta encontrar un prompt de OLT (> o #)."""
        buf = b""
        while True:
            chunk = await reader.read(4096)
            if not chunk:
                break
            buf += chunk
            # Buscar prompt al final de la salida
            stripped = buf.rstrip()
            if stripped.endswith(b">") or stripped.endswith(b"#"):
                break
        return buf

    # ------------------------------------------------------------------
    # Conexión SSH
    # ------------------------------------------------------------------

    async def _execute_ssh(
        self, params: CLIConnectionParams, command: str
    ) -> str:
        """Ejecuta un comando vía SSH usando asyncssh con sesión interactiva.

        Las OLTs Huawei requieren enviar 'enable' antes de cualquier comando.
        Se usa un pseudo-terminal interactivo en vez de conn.run().
        """
        logger.info("SSH conectando a %s:%d user=%s", params.host, params.port, params.username)
        async with asyncio.timeout(params.timeout):
            async with asyncssh.connect(
                params.host,
                port=params.port,
                username=params.username,
                password=params.password,
                known_hosts=None,
            ) as conn:
                logger.info("SSH conectado, abriendo sesión interactiva")
                async with conn.create_process(
                    term_type="vt100", term_size=(200, 50)
                ) as proc:
                    # Leer banner/prompt inicial
                    logger.info("SSH leyendo banner inicial")
                    await self._ssh_read_until_prompt(proc, timeout=10)

                    # Huawei requiere 'enable' antes de comandos
                    if params.olt_model.lower() == "huawei":
                        logger.info("SSH enviando 'enable'")
                        proc.stdin.write("enable\n")
                        await self._ssh_read_until_prompt(proc, timeout=5)
                        # Esperar y drenar notificaciones de alarma pendientes
                        await asyncio.sleep(0.5)
                        try:
                            async with asyncio.timeout(0.5):
                                await proc.stdout.read(4096)
                        except asyncio.TimeoutError:
                            pass

                    # Enviar el comando
                    logger.info("SSH enviando comando: %s", command)
                    proc.stdin.write(command + "\n")
                    output = await self._ssh_read_until_prompt(
                        proc, timeout=params.timeout
                    )

                    # Limpiar: remover ANSI escapes, eco del comando y prompt
                    import re
                    output = re.sub(r"\x1b\[[0-9;]*[a-zA-Z]", "", output)
                    # Remover secuencias ANSI de borrado de línea
                    output = re.sub(r"\x1b\[[\d;]*[JKH]", "", output)
                    # Remover caracteres de control restantes (excepto \n, \r, \t)
                    output = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", output)
                    lines = output.splitlines()

                    # Remover líneas de prompt interactivo Huawei { <cr>... }:
                    lines = [
                        ln for ln in lines
                        if not (ln.strip().startswith("{") and "}:" in ln)
                    ]
                    # Remover líneas "Command:" que son eco del prompt
                    lines = [
                        ln for ln in lines
                        if not ln.strip().startswith("Command:")
                    ]
                    # Remover líneas de paginación "---- More ..."
                    lines = [
                        ln for ln in lines
                        if "---- More" not in ln
                    ]
                    # Remover eco del comando (puede estar en las primeras líneas)
                    cmd_words = command.strip().split()
                    while lines:
                        first = lines[0].strip()
                        if not first:
                            lines.pop(0)  # Línea vacía al inicio
                        elif cmd_words and cmd_words[0] in first and len(first) <= len(command) + 10:
                            lines.pop(0)  # Eco del comando
                        else:
                            break
                    # Remover líneas de prompt al final
                    while lines:
                        last = lines[-1].rstrip()
                        if not last or last.endswith(">") or last.endswith("#"):
                            lines.pop()
                        else:
                            break

                    return "\n".join(lines).strip()

    @staticmethod
    async def _ssh_read_until_prompt(proc, timeout: int = 10) -> str:
        """Lee la salida SSH hasta encontrar un prompt de OLT (>, #).

        Maneja automáticamente:
        - Prompts interactivos de Huawei: '{ <cr>..}:' → envía Enter
        - Paginación: '---- More ----' → envía espacio
        """
        buf = ""
        try:
            async with asyncio.timeout(timeout):
                while True:
                    chunk = await proc.stdout.read(4096)
                    if not chunk:
                        break
                    buf += chunk if isinstance(chunk, str) else chunk.decode(
                        "utf-8", errors="replace"
                    )
                    tail = buf[-120:]
                    # Huawei interactive prompt: { <cr>|..}: → send Enter
                    if "}:" in tail[-20:] and "{ <cr>" in tail:
                        proc.stdin.write("\n")
                        continue
                    # Pagination: ---- More ---- → send space
                    if "---- More" in tail:
                        proc.stdin.write(" ")
                        continue
                    # Normal prompt
                    stripped = buf.rstrip()
                    if stripped.endswith(">") or stripped.endswith("#"):
                        break
        except asyncio.TimeoutError:
            pass
        return buf

    # ------------------------------------------------------------------
    # Detección de errores del equipo
    # ------------------------------------------------------------------

    @staticmethod
    def _detect_equipment_error(output: str, model: str) -> str | None:
        """Detecta mensajes de error conocidos en la salida del equipo.

        Retorna el mensaje de error si se detecta, None si la salida es normal.
        """
        output_lower = output.lower()

        # Patrones de error comunes en Huawei
        huawei_errors = [
            "% parameter error",
            "% unknown command",
            "error: ",
            "failure:",
            "the item does not exist",
            "command is incomplete",
        ]

        # Patrones de error comunes en ZTE
        zte_errors = [
            "% invalid input",
            "% unknown command",
            "error:",
            "command incomplete",
            "no such onu",
        ]

        error_patterns = huawei_errors if model == "huawei" else zte_errors

        for pattern in error_patterns:
            if pattern in output_lower:
                # Retornar la línea que contiene el error
                for line in output.splitlines():
                    if pattern in line.lower():
                        return line.strip()
                return pattern

        return None
