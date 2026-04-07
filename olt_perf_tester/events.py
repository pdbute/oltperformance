"""Sistema de eventos para progreso y notificaciones."""

from __future__ import annotations

from collections import defaultdict
from typing import Any, Callable

# Tipos de eventos soportados
EVENT_TYPES = frozenset({
    "ont_start",
    "ont_complete",
    "port_start",
    "port_complete",
    "test_progress",
    "error",
    "migration_start",
    "migration_phase_start",
    "migration_phase_complete",
    "migration_complete",
    "deprovision_ont_start",
    "deprovision_ont_complete",
    "snmp_operation",
})


class EventEmitter:
    """Sistema de eventos pub/sub para progreso y notificaciones."""

    def __init__(self) -> None:
        self._listeners: dict[str, list[Callable]] = defaultdict(list)

    def on(self, event_type: str, callback: Callable) -> None:
        """Registra un callback para un tipo de evento.

        Args:
            event_type: Tipo de evento (e.g. 'ont_start', 'port_complete').
            callback: Función a invocar cuando se emita el evento.
        """
        self._listeners[event_type].append(callback)

    def emit(self, event_type: str, data: Any = None) -> None:
        """Emite un evento, invocando todos los callbacks registrados.

        Args:
            event_type: Tipo de evento a emitir.
            data: Datos asociados al evento.
        """
        for callback in self._listeners.get(event_type, []):
            callback(data)
