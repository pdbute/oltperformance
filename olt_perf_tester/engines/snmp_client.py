"""Cliente SNMP wrapper sobre pysnmp para operaciones SET/GET."""

from __future__ import annotations

import asyncio
import datetime
import logging
import time
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from pysnmp.hlapi.v1arch import (
    Integer,
    Integer32,
    ObjectIdentity,
    ObjectType,
    OctetString,
    Slim,
    Unsigned32,
)

if TYPE_CHECKING:
    from olt_perf_tester.events import EventEmitter


logger = logging.getLogger("olt_perf_tester")

# Map of type name strings to pysnmp ASN.1 types
_TYPE_MAP: dict[str, type] = {
    "integer": Integer,
    "integer32": Integer32,
    "unsigned32": Unsigned32,
    "octetstring": OctetString,
    "octet_string": OctetString,
    "string": OctetString,
}


class SNMPError(Exception):
    """Error base para operaciones SNMP."""

    def __init__(self, message: str, error_code: str | None = None) -> None:
        super().__init__(message)
        self.error_code = error_code


class SNMPTimeoutError(SNMPError):
    """Timeout en operación SNMP."""

    def __init__(self, message: str) -> None:
        super().__init__(message, error_code="timeout")


class SNMPConnectionError(SNMPError):
    """Fallo de conexión SNMP."""

    def __init__(self, message: str) -> None:
        super().__init__(message, error_code="connectionFailed")


class SNMPOLTError(SNMPError):
    """Error retornado por la OLT."""

    pass


@dataclass
class SNMPResponse:
    """Respuesta de una operación SNMP."""

    success: bool
    var_binds: list[tuple[str, Any]]
    error_message: str | None = None
    error_code: str | None = None
    duration_ms: float = 0.0


def _coerce_value(value: Any, type_hint: str) -> Any:
    """Convert a value to the appropriate pysnmp ASN.1 type."""
    type_key = type_hint.lower()
    asn1_type = _TYPE_MAP.get(type_key)
    if asn1_type is not None:
        return asn1_type(value)
    # If no mapping found, return value as-is (already an ASN.1 object)
    return value


def _run_async(coro: Any) -> Any:
    """Run an async coroutine from synchronous code.

    pysnmp 7.x Slim methods are async. This helper bridges sync→async
    safely. Always creates a fresh event loop to avoid conflicts with
    any running loop (e.g. uvicorn's loop when called via asyncio.to_thread).
    """
    new_loop = asyncio.new_event_loop()
    try:
        return new_loop.run_until_complete(coro)
    finally:
        new_loop.close()


class SNMPClient:
    """Wrapper sobre pysnmp para operaciones SET/GET.

    Soporta timeout configurable, reintentos con intervalo configurable,
    logging DEBUG de request/response, y manejo de errores.
    """

    # Shared event loop for running async pysnmp calls from sync code.
    _loop: asyncio.AbstractEventLoop | None = None

    def __init__(
        self,
        host: str,
        port: int,
        community: str,
        timeout: float,
        retries: int = 0,
        retry_interval: float = 1.0,
        event_emitter: EventEmitter | None = None,
    ) -> None:
        # Resolve hostname to IP address so pysnmp doesn't need async DNS
        import socket
        try:
            resolved = socket.gethostbyname(host)
        except socket.gaierror:
            resolved = host  # Let pysnmp handle the error
        self._host = resolved
        self._port = port
        self._community = community
        self._timeout = timeout
        self._retries = retries
        self._retry_interval = retry_interval
        self._event_emitter = event_emitter

    def set(self, oid_values: list[tuple[str, Any, str]]) -> SNMPResponse:
        """Ejecuta SNMP SET atómico con múltiples OID-valor.

        Args:
            oid_values: Lista de tuplas (oid_string, value, type_hint).
                        type_hint puede ser: "integer", "integer32",
                        "unsigned32", "octetstring", "string".

        Returns:
            SNMPResponse con el resultado de la operación.

        Raises:
            SNMPTimeoutError: Si la operación excede el timeout tras reintentos.
            SNMPConnectionError: Si no se puede conectar a la OLT.
            SNMPOLTError: Si la OLT retorna un error SNMP.
        """
        var_binds = [
            ObjectType(ObjectIdentity(oid), _coerce_value(val, type_hint))
            for oid, val, type_hint in oid_values
        ]

        oid_list = [oid for oid, _, _ in oid_values]
        value_list = [val for _, val, _ in oid_values]

        return self._execute_with_retries("SET", var_binds, oid_list, value_list)

    def get(self, oids: list[str]) -> SNMPResponse:
        """Ejecuta SNMP GET para una lista de OIDs.

        Args:
            oids: Lista de OID strings a consultar.

        Returns:
            SNMPResponse con el resultado de la operación.

        Raises:
            SNMPTimeoutError: Si la operación excede el timeout tras reintentos.
            SNMPConnectionError: Si no se puede conectar a la OLT.
            SNMPOLTError: Si la OLT retorna un error SNMP.
        """
        var_binds = [ObjectType(ObjectIdentity(oid)) for oid in oids]

        return self._execute_with_retries("GET", var_binds, oids, [])

    def get_next(self, oids: list[str]) -> SNMPResponse:
        """Ejecuta SNMP GETNEXT para una lista de OIDs.

        Retorna el siguiente OID/valor en el árbol MIB para cada OID dado.
        Útil para consultar la primera instancia de OIDs de tabla.

        Args:
            oids: Lista de OID strings base.

        Returns:
            SNMPResponse con el resultado de la operación.
        """
        var_binds = [ObjectType(ObjectIdentity(oid)) for oid in oids]

        return self._execute_with_retries("GETNEXT", var_binds, oids, [])

    def _execute_with_retries(
        self,
        operation: str,
        var_binds: list[ObjectType],
        oid_list: list[str],
        value_list: list[Any],
    ) -> SNMPResponse:
        """Execute an SNMP operation with retry logic.

        Performs 1 original attempt + N retries (total N+1 attempts).
        """
        max_attempts = 1 + self._retries
        last_error: Exception | None = None

        for attempt in range(max_attempts):
            if attempt > 0:
                logger.debug(
                    "SNMP %s retry %d/%d to %s:%d after %.1fs interval",
                    operation,
                    attempt,
                    self._retries,
                    self._host,
                    self._port,
                    self._retry_interval,
                )
                time.sleep(self._retry_interval)

            try:
                return self._execute_single(
                    operation, var_binds, oid_list, value_list
                )
            except SNMPError as exc:
                last_error = exc
                logger.debug(
                    "SNMP %s attempt %d/%d failed: %s",
                    operation,
                    attempt + 1,
                    max_attempts,
                    exc,
                )

        # All attempts exhausted — raise the last error
        assert last_error is not None
        raise last_error

    def _execute_single(
        self,
        operation: str,
        var_binds: list[ObjectType],
        oid_list: list[str],
        value_list: list[Any],
    ) -> SNMPResponse:
        """Execute a single SNMP operation (no retries)."""
        # Log request at DEBUG level
        timestamp_str = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime())
        logger.debug(
            "SNMP %s request: OIDs=%s, values=%s, IP=%s:%d, timestamp=%s",
            operation,
            oid_list,
            value_list,
            self._host,
            self._port,
            timestamp_str,
        )

        start = time.perf_counter()

        try:
            # pysnmp 7.x Slim methods are async coroutines.
            # We run the full lifecycle (create, execute, close) inside
            # a single coroutine so the event loop is still alive for close().
            timeout_int = max(1, int(self._timeout))

            async def _do_snmp() -> tuple:
                slim = Slim()
                try:
                    if operation == "SET":
                        return await slim.set(
                            self._community,
                            self._host,
                            self._port,
                            *var_binds,
                            timeout=timeout_int,
                            retries=0,
                        )
                    elif operation == "GETNEXT":
                        return await slim.next(
                            self._community,
                            self._host,
                            self._port,
                            *var_binds,
                            timeout=timeout_int,
                            retries=0,
                        )
                    else:
                        return await slim.get(
                            self._community,
                            self._host,
                            self._port,
                            *var_binds,
                            timeout=timeout_int,
                            retries=0,
                        )
                finally:
                    slim.close()

            error_indication, error_status, error_index, result_var_binds = (
                _run_async(_do_snmp())
            )
        except Exception as exc:
            elapsed_ms = (time.perf_counter() - start) * 1000
            error_msg = str(exc)

            logger.debug(
                "SNMP %s error: %s, IP=%s:%d, time_ms=%.2f",
                operation,
                error_msg,
                self._host,
                self._port,
                elapsed_ms,
            )

            if "timeout" in error_msg.lower() or "timed out" in error_msg.lower():
                snmp_exc = SNMPTimeoutError(
                    f"SNMP {operation} timeout after {self._timeout}s "
                    f"to {self._host}:{self._port}: {error_msg}"
                )
                self._emit_snmp_event(
                    operation, oid_list, value_list,
                    success=False, error_code="timeout",
                    error_message=str(snmp_exc), duration_ms=elapsed_ms,
                )
                raise snmp_exc from exc

            snmp_exc_conn = SNMPConnectionError(
                f"SNMP {operation} connection failed "
                f"to {self._host}:{self._port}: {error_msg}"
            )
            self._emit_snmp_event(
                operation, oid_list, value_list,
                success=False, error_code="connectionFailed",
                error_message=str(snmp_exc_conn), duration_ms=elapsed_ms,
            )
            raise snmp_exc_conn from exc

        elapsed_ms = (time.perf_counter() - start) * 1000

        # Check for error indication (transport-level errors like timeout)
        if error_indication:
            error_msg = str(error_indication)

            logger.debug(
                "SNMP %s error indication: %s, IP=%s:%d, time_ms=%.2f",
                operation,
                error_msg,
                self._host,
                self._port,
                elapsed_ms,
            )

            if "timeout" in error_msg.lower() or "timed out" in error_msg.lower():
                snmp_exc_to = SNMPTimeoutError(
                    f"SNMP {operation} timeout after {self._timeout}s "
                    f"to {self._host}:{self._port}: {error_msg}"
                )
                self._emit_snmp_event(
                    operation, oid_list, value_list,
                    success=False, error_code="timeout",
                    error_message=str(snmp_exc_to), duration_ms=elapsed_ms,
                )
                raise snmp_exc_to

            snmp_exc_conn2 = SNMPConnectionError(
                f"SNMP {operation} connection failed "
                f"to {self._host}:{self._port}: {error_msg}"
            )
            self._emit_snmp_event(
                operation, oid_list, value_list,
                success=False, error_code="connectionFailed",
                error_message=str(snmp_exc_conn2), duration_ms=elapsed_ms,
            )
            raise snmp_exc_conn2

        # Check for error status (SNMP-level errors from the OLT)
        if error_status:
            error_code_str = str(error_status.prettyPrint())
            error_idx = int(error_index) if error_index else 0
            oid_affected = oid_list[error_idx - 1] if 0 < error_idx <= len(oid_list) else None

            logger.debug(
                "SNMP %s OLT error: code=%s, index=%d, oid=%s, IP=%s:%d, time_ms=%.2f",
                operation,
                error_code_str,
                error_idx,
                oid_affected,
                self._host,
                self._port,
                elapsed_ms,
            )

            snmp_exc_olt = SNMPOLTError(
                f"SNMP {operation} OLT error: {error_code_str} "
                f"at index {error_idx} (OID: {oid_affected})",
                error_code=error_code_str,
            )
            self._emit_snmp_event(
                operation, oid_list, value_list,
                success=False, error_code=error_code_str,
                error_message=str(snmp_exc_olt), duration_ms=elapsed_ms,
            )
            raise snmp_exc_olt

        # Success — parse response var binds
        response_binds: list[tuple[str, Any]] = []
        for var_bind in result_var_binds:
            oid_str = str(var_bind[0])
            val = var_bind[1]
            response_binds.append((oid_str, val))

        response_oids = [oid for oid, _ in response_binds]
        response_values = [val for _, val in response_binds]

        # Log response at DEBUG level
        logger.debug(
            "SNMP %s response: OIDs=%s, values=%s, IP=%s:%d, time_ms=%.2f",
            operation,
            response_oids,
            response_values,
            self._host,
            self._port,
            elapsed_ms,
        )

        # Emit success event for each OID
        self._emit_snmp_event(
            operation, response_oids,
            value_list if operation == "SET" else [str(v) for v in response_values],
            success=True, error_code=None,
            error_message=None, duration_ms=elapsed_ms,
        )

        return SNMPResponse(
            success=True,
            var_binds=response_binds,
            duration_ms=elapsed_ms,
        )

    def _emit_snmp_event(
        self,
        operation: str,
        oid_list: list[str],
        value_list: list[Any],
        *,
        success: bool,
        error_code: str | None,
        error_message: str | None,
        duration_ms: float,
    ) -> None:
        """Emit snmp_operation events via the EventEmitter if available."""
        if self._event_emitter is None:
            return

        timestamp = datetime.datetime.now(datetime.timezone.utc).strftime(
            "%Y-%m-%dT%H:%M:%S.%f"
        )[:-3] + "Z"

        # Emit one event per OID in the operation
        for i, oid in enumerate(oid_list):
            value = value_list[i] if i < len(value_list) else None
            self._event_emitter.emit("snmp_operation", {
                "timestamp": timestamp,
                "operation": operation,
                "oid": oid,
                "value": str(value) if value is not None else None,
                "success": success,
                "error_code": error_code,
                "error_message": error_message,
                "duration_ms": round(duration_ms, 2),
            })
