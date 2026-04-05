"""Simulador OLT – agente SNMP ligero para testing (Reqs 10.1, 10.5–10.10).

Implementa un mock/stub que procesa operaciones SNMP SET sin necesidad de
levantar un agente SNMP real (que requiere privilegios root para el puerto 161).
Se usa directamente en tests mediante el método ``handle_set``.
"""

from __future__ import annotations

from olt_perf_tester.config import SimulatorConfig
from olt_perf_tester.simulator.huawei_handler import GetResponse, HuaweiOIDHandler, SetResponse
from olt_perf_tester.simulator.zte_handler import ZteOIDHandler

# rowStatus value for createAndGo per SNMPv2-TC
_ROW_STATUS_CREATE_AND_GO = 6
# Huawei ONT table uses rowStatus value 4 for createAndGo
_HUAWEI_ONT_ROW_STATUS = 4
# rowStatus value for destroy per SNMPv2-TC (standard)
_ROW_STATUS_DESTROY = 6
# Huawei ONT table uses rowStatus value 5 for destroy
_HUAWEI_ONT_ROW_STATUS_DESTROY = 5


class OLTSimulator:
    """Simulador OLT ligero que procesa SNMP SETs en memoria.

    Parámetros
    ----------
    config : SimulatorConfig
        Configuración del simulador (host, port, community, olt_model,
        scenario, error_code).

    Uso típico en tests::

        sim = OLTSimulator(SimulatorConfig(olt_model="huawei"))
        resp = sim.handle_set([
            ("1.3.6.1.4.1.2011.6.128.1.1.2.43.1.10.100.1", 4, "integer"),
        ])
        assert resp.success
    """

    def __init__(self, config: SimulatorConfig | None = None) -> None:
        self._config = config or SimulatorConfig()
        if self._config.olt_model == "huawei":
            self._handler: HuaweiOIDHandler | ZteOIDHandler = HuaweiOIDHandler()
        elif self._config.olt_model == "zte":
            self._handler = ZteOIDHandler()
        else:
            raise ValueError(
                f"Modelo OLT no soportado: '{self._config.olt_model}'. "
                f"Modelos válidos: huawei, zte"
            )

    # ------------------------------------------------------------------
    # Public properties
    # ------------------------------------------------------------------

    @property
    def host(self) -> str:
        return self._config.host

    @property
    def port(self) -> int:
        return self._config.port

    @property
    def community(self) -> str:
        return self._config.community

    @property
    def olt_model(self) -> str:
        return self._config.olt_model

    @property
    def scenario(self) -> str:
        return self._config.scenario

    # ------------------------------------------------------------------
    # Core API
    # ------------------------------------------------------------------

    def handle_get(self, oids: list[str]) -> GetResponse:
        """Process an SNMP GET request, returning stored values from prior SETs.

        Parameters
        ----------
        oids : list[str]
            List of OID strings to look up.

        Returns
        -------
        GetResponse
            Contains var_binds with (oid, value) pairs. Unknown OIDs
            return ``"noSuchInstance"``.
        """
        return self._handler.handle_get(oids)

    def handle_set(
        self, oid_values: list[tuple[str, object, str]]
    ) -> SetResponse:
        """Process an SNMP SET request according to the configured scenario.

        Parameters
        ----------
        oid_values : list[tuple[str, object, str]]
            List of (OID, value, type_hint) tuples, same format used by
            ``SNMPClient.set``.

        Returns
        -------
        SetResponse
            - scenario *success*: validates rowStatus and delegates to the
              vendor handler, returning an ACK with the OIDs/values.
            - scenario *timeout*: returns a timeout error (simulates no
              response from the OLT).
            - scenario *error*: returns an SNMP error with the configured
              error_code.
        """
        # --- Scenario: timeout (Req 10.7) ---
        if self._config.scenario == "timeout":
            return SetResponse(
                success=False,
                oid_values=oid_values,
                error_message="Request timeout",
                error_code="timeout",
            )

        # --- Scenario: error (Req 10.8) ---
        if self._config.scenario == "error":
            return SetResponse(
                success=False,
                oid_values=oid_values,
                error_message=f"SNMP error: {self._config.error_code}",
                error_code=self._config.error_code,
            )

        # --- Scenario: success (default, Req 10.5, 10.6) ---
        if not oid_values:
            return SetResponse(
                success=False,
                error_message="Empty OID list",
                error_code="genErr",
            )

        # Validate rowStatus is present: createAndGo or destroy (Req 10.6, 11.1)
        if not (
            self._has_row_status_create_and_go(oid_values)
            or self._has_row_status_destroy(oid_values)
        ):
            return SetResponse(
                success=False,
                oid_values=oid_values,
                error_message="Missing rowStatus=createAndGo or rowStatus=destroy in SET request",
                error_code="inconsistentValue",
            )

        # Delegate to vendor-specific handler
        return self._handler.handle_set(oid_values)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _has_row_status_create_and_go(
        oid_values: list[tuple[str, object, str]],
    ) -> bool:
        """Check if any OID-value pair contains rowStatus=createAndGo.

        Accepts both value 6 (standard SNMPv2-TC createAndGo) and value 4
        (used by Huawei ONT table for createAndGo).
        """
        for _oid, value, _typ in oid_values:
            if value in (_ROW_STATUS_CREATE_AND_GO, _HUAWEI_ONT_ROW_STATUS):
                return True
        return False

    @staticmethod
    def _has_row_status_destroy(
        oid_values: list[tuple[str, object, str]],
    ) -> bool:
        """Check if any OID-value pair contains rowStatus=destroy.

        Accepts value 6 (standard SNMPv2-TC destroy) and value 5
        (used by Huawei ONT table for destroy).
        """
        for _oid, value, _typ in oid_values:
            if value in (_ROW_STATUS_DESTROY, _HUAWEI_ONT_ROW_STATUS_DESTROY):
                return True
        return False
