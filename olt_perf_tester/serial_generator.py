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
    def to_snmp_hex(serial_ascii: str) -> str:
        """Convierte un serial ASCII de 12 chars a formato hex de 16 chars para SNMP.

        Proceso (formato GPON estándar):
        - Primeros 4 chars ASCII (vendor ID) se convierten a representación hex
          (cada char → 2 dígitos hex = 8 hex chars)
        - Últimos 8 chars se mantienen tal cual (representan 4 bytes en hex)
        - Resultado: cadena de 16 caracteres hexadecimales

        Ejemplo:
            "TEST00000001" → "54455354" + "00000001" = "5445535400000001"
            donde "54455354" = hex("TEST")
        """
        if len(serial_ascii) != 12:
            raise ValueError(
                f"El serial debe tener exactamente 12 caracteres, "
                f"recibido: '{serial_ascii}' ({len(serial_ascii)} chars)"
            )

        prefix = serial_ascii[:4]
        suffix = serial_ascii[4:]

        hex_prefix = "".join(f"{ord(c):02x}" for c in prefix)

        return hex_prefix + suffix
