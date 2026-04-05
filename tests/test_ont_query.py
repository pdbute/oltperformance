"""Unit tests for OntQueryService (Task 5.1)."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from olt_perf_tester.engines.snmp_client import SNMPResponse
from olt_perf_tester.index_calc import huawei_if_index, zte_if_index, zte_srv_port_index
from olt_perf_tester.web.ont_query import (
    OntQueryResult,
    OntQueryService,
    _HW_ONT_TABLE,
    _HW_SRV_FLOW_TABLE,
    _ZTE_ONT_TABLE,
    _ZTE_SRV_PORT_TABLE,
    _is_usable_value,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_snmp_response(var_binds: list[tuple[str, object]]) -> SNMPResponse:
    return SNMPResponse(success=True, var_binds=var_binds)


def _make_mock_client() -> MagicMock:
    return MagicMock()


# ---------------------------------------------------------------------------
# OntQueryResult dataclass
# ---------------------------------------------------------------------------

class TestOntQueryResult:
    def test_defaults(self):
        r = OntQueryResult(found=True, serial_number="HWTC12345678", olt_model="huawei")
        assert r.found is True
        assert r.serial_number == "HWTC12345678"
        assert r.olt_model == "huawei"
        assert r.ont_info == {}
        assert r.service_ports == []

    def test_with_data(self):
        r = OntQueryResult(
            found=True,
            serial_number="ZTEG00001111",
            olt_model="zte",
            ont_info={"typeName": "HG8245H"},
            service_ports=[{"srv_port_id": 1, "userVid": 100}],
        )
        assert r.ont_info["typeName"] == "HG8245H"
        assert len(r.service_ports) == 1


# ---------------------------------------------------------------------------
# _is_usable_value
# ---------------------------------------------------------------------------

class TestIsUsableValue:
    def test_nosuchinstance(self):
        assert _is_usable_value("noSuchInstance") is False

    def test_nosuchobject(self):
        assert _is_usable_value("noSuchObject") is False

    def test_endofmibview(self):
        assert _is_usable_value("endOfMibView") is False

    def test_empty_string(self):
        assert _is_usable_value("") is False

    def test_valid_integer(self):
        assert _is_usable_value(42) is True

    def test_valid_string(self):
        assert _is_usable_value("HWTC12345678") is True


# ---------------------------------------------------------------------------
# query_huawei
# ---------------------------------------------------------------------------

class TestQueryHuawei:
    def test_successful_query(self):
        client = _make_mock_client()
        shelf, slot, pon_port, ont_id = 0, 1, 0, 5
        if_index = huawei_if_index(shelf, slot, pon_port)
        suffix = f"{if_index}.{ont_id}"

        # Mock ONT table GET
        ont_response = _make_snmp_response([
            (f"{_HW_ONT_TABLE}.2.{suffix}", 1),       # authMethod
            (f"{_HW_ONT_TABLE}.3.{suffix}", "HWTC12345678"),  # sn
            (f"{_HW_ONT_TABLE}.6.{suffix}", 1),       # mgntMode
            (f"{_HW_ONT_TABLE}.7.{suffix}", "HSI_LINE"),  # linePrfName
            (f"{_HW_ONT_TABLE}.8.{suffix}", "HSI_SRV"),   # srvPrfName
            (f"{_HW_ONT_TABLE}.9.{suffix}", "Test ONT"),  # despt
            (f"{_HW_ONT_TABLE}.10.{suffix}", 1),      # rowStatus (active)
        ])

        # Mock service flow GETs — index 1 matches, others don't
        def mock_get(oids):
            first_oid = oids[0]
            # Filter check for index 1 — matches our ONT
            if f"{_HW_SRV_FLOW_TABLE}.2.1" in first_oid and len(oids) == 5:
                return _make_snmp_response([
                    (f"{_HW_SRV_FLOW_TABLE}.2.1", shelf),
                    (f"{_HW_SRV_FLOW_TABLE}.3.1", slot),
                    (f"{_HW_SRV_FLOW_TABLE}.4.1", pon_port),
                    (f"{_HW_SRV_FLOW_TABLE}.5.1", ont_id),
                    (f"{_HW_SRV_FLOW_TABLE}.15.1", 1),  # rowStatus active
                ])
            # Detail fetch for index 1
            if f"{_HW_SRV_FLOW_TABLE}.2.1" in first_oid and len(oids) > 5:
                return _make_snmp_response([
                    (f"{_HW_SRV_FLOW_TABLE}.2.1", shelf),
                    (f"{_HW_SRV_FLOW_TABLE}.3.1", slot),
                    (f"{_HW_SRV_FLOW_TABLE}.4.1", pon_port),
                    (f"{_HW_SRV_FLOW_TABLE}.5.1", ont_id),
                    (f"{_HW_SRV_FLOW_TABLE}.6.1", 2),    # gemPort
                    (f"{_HW_SRV_FLOW_TABLE}.8.1", 100),  # vlanId
                    (f"{_HW_SRV_FLOW_TABLE}.12.1", 200), # userVlan
                    (f"{_HW_SRV_FLOW_TABLE}.18.1", 2),   # tagTransform
                    (f"{_HW_SRV_FLOW_TABLE}.15.1", 1),   # rowStatus
                ])
            # ONT table GET
            if _HW_ONT_TABLE in first_oid:
                return ont_response
            # Other indices — return noSuchInstance
            return _make_snmp_response([
                (oid, "noSuchInstance") for oid in oids
            ])

        client.get = mock_get

        svc = OntQueryService(client)
        result = svc.query_huawei(shelf, slot, pon_port, ont_id)

        assert result.found is True
        assert result.serial_number == "HWTC12345678"
        assert result.olt_model == "huawei"
        assert result.ont_info["authMethod"] == 1
        assert result.ont_info["linePrfName"] == "HSI_LINE"
        assert len(result.service_ports) >= 1
        assert result.service_ports[0]["vlanId"] == 100


# ---------------------------------------------------------------------------
# query_zte
# ---------------------------------------------------------------------------

class TestQueryZte:
    def test_successful_query(self):
        client = _make_mock_client()
        shelf, slot, pon_port, ont_id = 1, 1, 1, 3
        if_index = zte_if_index(shelf, slot, pon_port)
        suffix = f"{if_index}.{ont_id}"

        # Mock ONT table GET
        ont_response = _make_snmp_response([
            (f"{_ZTE_ONT_TABLE}.1.{suffix}", "HG8245H"),     # typeName
            (f"{_ZTE_ONT_TABLE}.3.{suffix}", "Test ZTE ONT"),  # desc
            (f"{_ZTE_ONT_TABLE}.5.{suffix}", 1),             # regMode
            (f"{_ZTE_ONT_TABLE}.6.{suffix}", "ZTEG00001111"),  # sn
            (f"{_ZTE_ONT_TABLE}.50.{suffix}", 1),            # rowStatus
        ])

        # Mock service port GETs for srv_port_id 1 and 2
        srv_idx_1 = zte_srv_port_index(ont_id, 1)
        srv_idx_2 = zte_srv_port_index(ont_id, 2)

        def mock_get(oids):
            first_oid = oids[0]
            if _ZTE_ONT_TABLE in first_oid:
                return ont_response
            if str(srv_idx_1) in first_oid:
                idx_suffix = f"{if_index}.{srv_idx_1}"
                return _make_snmp_response([
                    (f"{_ZTE_SRV_PORT_TABLE}.1.{idx_suffix}", "Datos"),
                    (f"{_ZTE_SRV_PORT_TABLE}.2.{idx_suffix}", 1),
                    (f"{_ZTE_SRV_PORT_TABLE}.4.{idx_suffix}", 4),
                    (f"{_ZTE_SRV_PORT_TABLE}.5.{idx_suffix}", 1),
                    (f"{_ZTE_SRV_PORT_TABLE}.8.{idx_suffix}", 100),
                    (f"{_ZTE_SRV_PORT_TABLE}.18.{idx_suffix}", 200),
                    (f"{_ZTE_SRV_PORT_TABLE}.50.{idx_suffix}", 1),
                ])
            if str(srv_idx_2) in first_oid:
                idx_suffix = f"{if_index}.{srv_idx_2}"
                return _make_snmp_response([
                    (f"{_ZTE_SRV_PORT_TABLE}.1.{idx_suffix}", "Gestion"),
                    (f"{_ZTE_SRV_PORT_TABLE}.2.{idx_suffix}", 1),
                    (f"{_ZTE_SRV_PORT_TABLE}.4.{idx_suffix}", 4),
                    (f"{_ZTE_SRV_PORT_TABLE}.5.{idx_suffix}", 2),
                    (f"{_ZTE_SRV_PORT_TABLE}.8.{idx_suffix}", 300),
                    (f"{_ZTE_SRV_PORT_TABLE}.18.{idx_suffix}", 400),
                    (f"{_ZTE_SRV_PORT_TABLE}.50.{idx_suffix}", 1),
                ])
            return _make_snmp_response([(oid, "noSuchInstance") for oid in oids])

        client.get = mock_get

        svc = OntQueryService(client)
        result = svc.query_zte(shelf, slot, pon_port, ont_id)

        assert result.found is True
        assert result.serial_number == "ZTEG00001111"
        assert result.olt_model == "zte"
        assert result.ont_info["typeName"] == "HG8245H"
        assert len(result.service_ports) == 2


# ---------------------------------------------------------------------------
# resolve_ont_id (serial number resolution)
# ---------------------------------------------------------------------------

class TestResolveOntId:
    def test_huawei_found_in_first_batch(self):
        client = _make_mock_client()
        shelf, slot, pon_port = 0, 1, 0
        if_index = huawei_if_index(shelf, slot, pon_port)
        target_ont_id = 3
        target_sn = "HWTC12345678"

        def mock_get(oids):
            binds = []
            for oid in oids:
                # Extract ont_id from OID suffix
                parts = oid.rsplit(".", 1)
                oid_ont_id = int(parts[-1])
                if oid_ont_id == target_ont_id:
                    binds.append((oid, target_sn))
                else:
                    binds.append((oid, "noSuchInstance"))
            return _make_snmp_response(binds)

        client.get = mock_get

        svc = OntQueryService(client)
        result = svc.resolve_ont_id_huawei(shelf, slot, pon_port, target_sn)
        assert result == target_ont_id

    def test_huawei_not_found(self):
        client = _make_mock_client()
        client.get = MagicMock(return_value=_make_snmp_response([
            ("oid", "noSuchInstance"),
        ] * 10))

        svc = OntQueryService(client)
        result = svc.resolve_ont_id_huawei(0, 0, 0, "NONEXISTENT00")
        assert result is None

    def test_zte_found(self):
        client = _make_mock_client()
        shelf, slot, pon_port = 1, 1, 1
        if_index = zte_if_index(shelf, slot, pon_port)
        target_ont_id = 15
        target_sn = "ZTEG99998888"

        def mock_get(oids):
            binds = []
            for oid in oids:
                parts = oid.rsplit(".", 1)
                oid_ont_id = int(parts[-1])
                if oid_ont_id == target_ont_id:
                    binds.append((oid, target_sn))
                else:
                    binds.append((oid, "noSuchInstance"))
            return _make_snmp_response(binds)

        client.get = mock_get

        svc = OntQueryService(client)
        result = svc.resolve_ont_id_zte(shelf, slot, pon_port, target_sn)
        assert result == target_ont_id

    def test_case_insensitive_match(self):
        """Serial number comparison should be case-insensitive."""
        client = _make_mock_client()
        shelf, slot, pon_port = 0, 0, 0
        target_ont_id = 0

        def mock_get(oids):
            binds = []
            for oid in oids:
                parts = oid.rsplit(".", 1)
                oid_ont_id = int(parts[-1])
                if oid_ont_id == target_ont_id:
                    binds.append((oid, "hwtc12345678"))  # lowercase
                else:
                    binds.append((oid, "noSuchInstance"))
            return _make_snmp_response(binds)

        client.get = mock_get

        svc = OntQueryService(client)
        result = svc.resolve_ont_id_huawei(shelf, slot, pon_port, "HWTC12345678")
        assert result == target_ont_id


# ---------------------------------------------------------------------------
# GET /api/ont/query endpoint tests (Task 5.2)
# ---------------------------------------------------------------------------

from fastapi.testclient import TestClient
from unittest.mock import patch

from olt_perf_tester.web.app import app

client = TestClient(app)


class TestOntQueryEndpoint:
    """Tests for the GET /api/ont/query endpoint."""

    def test_successful_huawei_query(self):
        """Successful query returns ONT info with 200."""
        fake_result = OntQueryResult(
            found=True,
            serial_number="HWTC12345678",
            olt_model="huawei",
            ont_info={"linePrfName": "HSI_LINE", "srvPrfName": "HSI_SRV"},
            service_ports=[{"vlanId": 100}],
        )

        with patch("olt_perf_tester.web.routes.SNMPClient"), \
             patch("olt_perf_tester.web.routes.OntQueryService") as mock_svc_cls:
            mock_svc = mock_svc_cls.return_value
            mock_svc.resolve_ont_id_huawei.return_value = 5
            mock_svc.query_huawei.return_value = fake_result

            resp = client.get("/api/ont/query", params={
                "serial_number": "HWTC12345678",
                "olt_host": "10.0.0.1",
                "snmp_community": "public",
                "olt_model": "huawei",
                "shelf": 0,
                "slot": 1,
                "pon_port": 0,
            })

        assert resp.status_code == 200
        data = resp.json()
        assert data["found"] is True
        assert data["serial_number"] == "HWTC12345678"
        assert data["olt_model"] == "huawei"
        assert data["ont_info"]["linePrfName"] == "HSI_LINE"
        assert len(data["service_ports"]) == 1

    def test_successful_zte_query(self):
        """Successful ZTE query returns ONT info with 200."""
        fake_result = OntQueryResult(
            found=True,
            serial_number="ZTEG00001111",
            olt_model="zte",
            ont_info={"typeName": "HG8245H"},
            service_ports=[],
        )

        with patch("olt_perf_tester.web.routes.SNMPClient"), \
             patch("olt_perf_tester.web.routes.OntQueryService") as mock_svc_cls:
            mock_svc = mock_svc_cls.return_value
            mock_svc.resolve_ont_id_zte.return_value = 3
            mock_svc.query_zte.return_value = fake_result

            resp = client.get("/api/ont/query", params={
                "serial_number": "ZTEG00001111",
                "olt_host": "10.0.0.1",
                "snmp_community": "public",
                "olt_model": "zte",
            })

        assert resp.status_code == 200
        data = resp.json()
        assert data["olt_model"] == "zte"

    def test_ont_not_found_returns_404(self):
        """When ONT is not found, returns 404 with descriptive message."""
        with patch("olt_perf_tester.web.routes.SNMPClient"), \
             patch("olt_perf_tester.web.routes.OntQueryService") as mock_svc_cls:
            mock_svc = mock_svc_cls.return_value
            mock_svc.resolve_ont_id_huawei.return_value = None

            resp = client.get("/api/ont/query", params={
                "serial_number": "NONEXISTENT00",
                "olt_host": "10.0.0.1",
                "snmp_community": "public",
                "olt_model": "huawei",
            })

        assert resp.status_code == 404
        assert "NONEXISTENT00" in resp.json()["detail"]

    def test_snmp_connection_error_returns_502(self):
        """When SNMP connection fails, returns 502."""
        from olt_perf_tester.engines.snmp_client import SNMPConnectionError as ConnErr

        with patch("olt_perf_tester.web.routes.SNMPClient"), \
             patch("olt_perf_tester.web.routes.OntQueryService") as mock_svc_cls:
            mock_svc = mock_svc_cls.return_value
            mock_svc.resolve_ont_id_huawei.side_effect = ConnErr("Connection refused")

            resp = client.get("/api/ont/query", params={
                "serial_number": "HWTC12345678",
                "olt_host": "10.0.0.1",
                "snmp_community": "public",
                "olt_model": "huawei",
            })

        assert resp.status_code == 502
        assert "SNMP" in resp.json()["detail"]

    def test_snmp_timeout_error_returns_502(self):
        """When SNMP times out, returns 502."""
        from olt_perf_tester.engines.snmp_client import SNMPTimeoutError as TimeErr

        with patch("olt_perf_tester.web.routes.SNMPClient"), \
             patch("olt_perf_tester.web.routes.OntQueryService") as mock_svc_cls:
            mock_svc = mock_svc_cls.return_value
            mock_svc.resolve_ont_id_zte.side_effect = TimeErr("Timed out")

            resp = client.get("/api/ont/query", params={
                "serial_number": "ZTEG00001111",
                "olt_host": "10.0.0.1",
                "snmp_community": "public",
                "olt_model": "zte",
            })

        assert resp.status_code == 502
        assert "SNMP" in resp.json()["detail"]

    def test_invalid_olt_model_returns_422(self):
        """Invalid olt_model returns 422 validation error."""
        resp = client.get("/api/ont/query", params={
            "serial_number": "HWTC12345678",
            "olt_host": "10.0.0.1",
            "snmp_community": "public",
            "olt_model": "nokia",
        })
        assert resp.status_code == 422

    def test_missing_required_params_returns_422(self):
        """Missing required parameters returns 422."""
        resp = client.get("/api/ont/query", params={
            "serial_number": "HWTC12345678",
            # missing olt_host, snmp_community, olt_model
        })
        assert resp.status_code == 422
