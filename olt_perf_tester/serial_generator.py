"""Generación de números de serie ficticios para ONTs."""

from __future__ import annotations


class SerialNumberGenerator:
    """Genera números de serie ficticios únicos para pruebas de aprovisionamiento.

    Cada serial tiene 12 caracteres ASCII: prefijo de 4 chars + 8 dígitos secuenciales.
    """

    def __init__(self, prefix: str = "TEST") -> None:
        if len(prefix) != 4:
            raise ValueError(
                f"El prefijo debe tener exactamente 4 caracteres, "
                f"recibido: '{prefix}' ({len(prefix)} chars)"
            )
        self._prefix = prefix
        self._counter = 0

    def generate(self, count: int) -> list[str]:
        """Genera *count* seriales únicos de 12 caracteres ASCII.

        Cada llamada continúa desde donde terminó la anterior, garantizando
        unicidad entre llamadas sucesivas.
        """
        if count < 1:
            raise ValueError(f"count debe ser >= 1, recibido: {count}")

        serials: list[str] = []
        for _ in range(count):
            serial = f"{self._prefix}{self._counter:08d}"
            serials.append(serial)
            self._counter += 1
        return serials

    @staticmethod
    def to_snmp_hex(serial_ascii: str) -> bytes:
        """Convierte un serial ASCII de 12 chars a bytes para SNMP OctetString.

        Proceso (formato GPON estándar):
        - Primeros 4 chars ASCII (vendor ID) se convierten a sus bytes ASCII
        - Últimos 8 chars se interpretan como 4 bytes hex
        - Resultado: 8 bytes (vendor 4 bytes + serial 4 bytes)

        Ejemplo:
            "TEST00000001" → b"TEST" + bytes.fromhex("00000001") = 8 bytes
            donde b"TEST" = b'\\x54\\x45\\x53\\x54'
        """
        if len(serial_ascii) != 12:
            raise ValueError(
                f"El serial debe tener exactamente 12 caracteres, "
                f"recibido: '{serial_ascii}' ({len(serial_ascii)} chars)"
            )

        prefix = serial_ascii[:4]
        suffix = serial_ascii[4:]

        # Vendor ID: 4 ASCII chars → 4 bytes
        vendor_bytes = prefix.encode("ascii")
        # Serial: 8 hex chars → 4 bytes
        serial_bytes = bytes.fromhex(suffix)

        return vendor_bytes + serial_bytes
