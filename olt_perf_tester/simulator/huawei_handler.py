"""Handler de OIDs Huawei MA5800 para el simulador OLT (Reqs 10.2, 10.4)."""

from __future__ import annotations

from dataclasses import dataclass, field


# OID bases for Huawei tables
_ONT_TABLE = "1.3.6.1.4.1.2011.6.128.1.1.2.43.1"
_SRV_FLOW_TABLE = "1.3.6.1.4.1.2011.5.14.5.2.1"
_BUNDLE_TABLE = "1.3.6.1.4.1.2011.5.14.5.6.1"

_KNOWN_TABLES = {
    "hwGponDeviceOntConfigInfoTable": _ONT_TABLE,
    "hwExtSrvFlowTable": _SRV_FLOW_TABLE,
    "hwExtSrvFlowBundleTable": _BUNDLE_TABLE,
}

# rowStatus values that mean "createAndGo" — stored as active(1) on GET
_CREATE_AND_GO_VALUES = {4, 6}


@dataclass
class SetResponse:
    """Respuesta a una operación SNMP SET."""

    success: bool
    oid_values: list[tuple[str, object, str]] = field(default_factory=list)
    error_message: str | None = None
    error_code: str | None = None


@dataclass
class GetResponse:
    """Respuesta a una operación SNMP GET."""

    success: bool
    var_binds: list[tuple[str, object]] = field(default_factory=list)
    error_message: str | None = None


class HuaweiOIDHandler:
    """Reconoce OIDs de tablas Huawei y genera respuestas ACK.

    Tablas reconocidas:
    - hwGponDeviceOntConfigInfoTable (1.3.6.1.4.1.2011.6.128.1.1.2.43.1)
    - hwExtSrvFlowTable (1.3.6.1.4.1.2011.5.14.5.2.1)
    - hwExtSrvFlowBundleTable (1.3.6.1.4.1.2011.5.14.5.6.1)
    """

    def __init__(self) -> None:
        # OID → value store, accumulated across SET operations
        self._oid_store: dict[str, object] = {}

    def recognizes(self, oid: str) -> bool:
        """Return True if the OID belongs to a known Huawei table."""
        return any(oid.startswith(base) for base in _KNOWN_TABLES.values())

    def table_for_oid(self, oid: str) -> str | None:
        """Return the table name for a given OID, or None."""
        for name, base in _KNOWN_TABLES.items():
            if oid.startswith(base):
                return name
        return None

    def handle_set(
        self, oid_values: list[tuple[str, object, str]]
    ) -> SetResponse:
        """Process a SET request and return an ACK with the OIDs and values.

        Returns a successful SetResponse echoing back the OID-values sent,
        which emulates the behaviour of a real Huawei OLT acknowledging
        a createAndGo SET.  Also stores OID→value mappings for later GET.
        """
        if not oid_values:
            return SetResponse(
                success=False,
                error_message="Empty OID list",
                error_code="genErr",
            )

        # Verify all OIDs belong to known Huawei tables
        for oid, _val, _typ in oid_values:
            if not self.recognizes(oid):
                return SetResponse(
                    success=False,
                    oid_values=oid_values,
                    error_message=f"Unrecognized OID: {oid}",
                    error_code="noAccess",
                )

        # Store OID→value for GET support
        for oid, val, _typ in oid_values:
            if isinstance(val, int) and val in _CREATE_AND_GO_VALUES:
                # rowStatus createAndGo → store as active(1)
                self._oid_store[oid] = 1
            else:
                self._oid_store[oid] = val

        return SetResponse(success=True, oid_values=list(oid_values))

    def handle_get(self, oids: list[str]) -> GetResponse:
        """Process a GET request, returning stored values for known OIDs."""
        var_binds: list[tuple[str, object]] = []
        for oid in oids:
            if oid in self._oid_store:
                var_binds.append((oid, self._oid_store[oid]))
            else:
                var_binds.append((oid, "noSuchInstance"))
        return GetResponse(success=True, var_binds=var_binds)
