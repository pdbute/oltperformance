"""Network SNMP agent for the OLT simulator.

Starts a UDP server that speaks SNMPv2c and delegates SET/GET operations
to the in-memory OLTSimulator. This allows the CLI and web GUI to connect
via standard SNMP protocol.

Usage:
    python -m olt_perf_tester.simulator [--host 0.0.0.0] [--port 161] \
        [--community public] [--model huawei]
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys

from pyasn1.codec.ber import decoder, encoder
from pysnmp.proto.api import v2c
from pysnmp.proto.rfc1902 import Integer32, OctetString, ObjectIdentifier

from olt_perf_tester.config import SimulatorConfig
from olt_perf_tester.simulator.server import OLTSimulator

logger = logging.getLogger("olt_perf_tester.simulator.network")

_SYS_DESCR_OID = "1.3.6.1.2.1.1.1.0"
_SYS_DESCR_VALUE = "OLT Simulator"


class SNMPAgentProtocol(asyncio.DatagramProtocol):
    """UDP protocol handler for SNMPv2c GET and SET messages."""

    def __init__(self, simulator: OLTSimulator, community: str) -> None:
        self._simulator = simulator
        self._community = community
        self._transport: asyncio.DatagramTransport | None = None

    def connection_made(self, transport: asyncio.DatagramTransport) -> None:  # type: ignore[override]
        self._transport = transport

    def datagram_received(self, data: bytes, addr: tuple[str, int]) -> None:
        try:
            response = self._process_message(data)
            if response is not None and self._transport is not None:
                self._transport.sendto(response, addr)
        except Exception:
            logger.exception("Error processing SNMP message from %s", addr)

    def _process_message(self, data: bytes) -> bytes | None:
        """Decode SNMPv2c message, process it, return encoded response."""
        msg = v2c.Message()
        try:
            msg, _ = decoder.decode(data, asn1Spec=msg)
        except Exception:
            logger.warning("Failed to decode SNMP message")
            return None

        community = str(v2c.apiMessage.get_community(msg))
        if community != self._community:
            logger.debug("Community mismatch: '%s' != '%s'", community, self._community)
            return None

        pdu = v2c.apiMessage.get_pdu(msg)
        pdu_type = pdu.__class__.__name__

        if pdu_type == "GetRequestPDU":
            return self._handle_get(pdu)
        elif pdu_type == "SetRequestPDU":
            return self._handle_set(pdu)
        else:
            logger.debug("Unsupported PDU type: %s", pdu_type)
            return None

    def _handle_get(self, pdu: object) -> bytes:
        """Handle SNMP GET — return sysDescr or stored data from simulator."""
        resp_pdu = v2c.apiPDU.get_response(pdu)
        var_binds = v2c.apiPDU.get_varbinds(pdu)

        # Separate sysDescr from OIDs that the simulator should handle
        sim_oids: list[str] = []
        sys_descr_indices: set[int] = set()
        for i, (oid, _) in enumerate(var_binds):
            oid_str = str(oid)
            if oid_str == _SYS_DESCR_OID:
                sys_descr_indices.add(i)
            else:
                sim_oids.append(oid_str)

        # Query the simulator for non-sysDescr OIDs
        sim_result = self._simulator.handle_get(sim_oids) if sim_oids else None
        sim_iter = iter(sim_result.var_binds) if sim_result else iter([])

        resp_var_binds = []
        for i, (oid, _) in enumerate(var_binds):
            if i in sys_descr_indices:
                resp_var_binds.append((oid, OctetString(_SYS_DESCR_VALUE)))
            else:
                _, val = next(sim_iter)
                if isinstance(val, int) and -2147483648 <= val <= 2147483647:
                    resp_var_binds.append((oid, Integer32(val)))
                else:
                    resp_var_binds.append((oid, OctetString(str(val))))

        v2c.apiPDU.set_error_status(resp_pdu, 0)
        v2c.apiPDU.set_error_index(resp_pdu, 0)
        v2c.apiPDU.set_varbinds(resp_pdu, resp_var_binds)
        return self._encode_response(resp_pdu)

    def _handle_set(self, pdu: object) -> bytes | None:
        """Handle SNMP SET — delegate to OLTSimulator."""
        var_binds = v2c.apiPDU.get_varbinds(pdu)

        # If simulator scenario is timeout, don't respond at all
        if self._simulator.scenario == "timeout":
            logger.debug("Timeout scenario — dropping SET request")
            return None

        # Convert to OLTSimulator format: list[(oid_str, value, type_hint)]
        oid_values: list[tuple[str, object, str]] = []
        for oid, val in var_binds:
            oid_str = str(oid)
            try:
                py_val = int(val)
                type_hint = "integer"
            except (ValueError, TypeError):
                py_val = str(val)
                type_hint = "string"
            oid_values.append((oid_str, py_val, type_hint))

        logger.debug("SET: %s", [(o, v) for o, v, _ in oid_values])

        sim_resp = self._simulator.handle_set(oid_values)

        resp_pdu = v2c.apiPDU.get_response(pdu)

        if sim_resp.success:
            v2c.apiPDU.set_error_status(resp_pdu, 0)
            v2c.apiPDU.set_error_index(resp_pdu, 0)
        else:
            error_code = _map_error_code(sim_resp.error_code)
            v2c.apiPDU.set_error_status(resp_pdu, error_code)
            v2c.apiPDU.set_error_index(resp_pdu, 1)

        # Echo back original var binds
        v2c.apiPDU.set_varbinds(resp_pdu, var_binds)
        return self._encode_response(resp_pdu)

    def _encode_response(self, resp_pdu: object) -> bytes:
        """Wrap a response PDU in an SNMPv2c message and encode."""
        resp_msg = v2c.Message()
        v2c.apiMessage.set_defaults(resp_msg)
        v2c.apiMessage.set_community(resp_msg, OctetString(self._community))
        v2c.apiMessage.set_pdu(resp_msg, resp_pdu)
        return encoder.encode(resp_msg)


def _map_error_code(code: str | None) -> int:
    """Map simulator error codes to SNMP error-status integers."""
    return {"genErr": 5, "noAccess": 6, "inconsistentValue": 12}.get(code or "", 5)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="olt_perf_tester.simulator",
        description="OLT Simulator — SNMP network agent for testing",
    )
    parser.add_argument("--host", default="0.0.0.0", help="Bind address (default: 0.0.0.0)")
    parser.add_argument("--port", type=int, default=161, help="UDP port (default: 161)")
    parser.add_argument("--community", default="public", help="SNMP community (default: public)")
    parser.add_argument(
        "--model", default="huawei", choices=["huawei", "zte"],
        help="OLT model to simulate (default: huawei)",
    )
    parser.add_argument(
        "--scenario", default="success", choices=["success", "timeout", "error"],
        help="Simulation scenario (default: success)",
    )
    return parser


async def _run_server(host: str, port: int, simulator: OLTSimulator, community: str) -> None:
    """Start the UDP SNMP agent."""
    loop = asyncio.get_running_loop()
    transport, _ = await loop.create_datagram_endpoint(
        lambda: SNMPAgentProtocol(simulator, community),
        local_addr=(host, port),
    )
    print(
        f"OLT Simulator listening on {host}:{port} "
        f"(model={simulator.olt_model}, scenario={simulator.scenario}, "
        f"community={community})"
    )
    print("Press Ctrl+C to stop.")
    try:
        await asyncio.Future()  # run forever
    except asyncio.CancelledError:
        pass
    finally:
        transport.close()


def main() -> int:
    parser = _build_parser()
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.DEBUG,
        format="%(asctime)s | %(name)s | %(levelname)s | %(message)s",
    )

    sim_config = SimulatorConfig(
        host=args.host,
        port=args.port,
        community=args.community,
        olt_model=args.model,
        scenario=args.scenario,
    )
    simulator = OLTSimulator(sim_config)

    try:
        asyncio.run(_run_server(args.host, args.port, simulator, args.community))
    except KeyboardInterrupt:
        print("\nSimulator stopped.")

    return 0


if __name__ == "__main__":
    sys.exit(main())
