"""Unit tests para health_routes.py — endpoint de salud de OLT."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from olt_perf_tester.engines.snmp_client import SNMPResponse
from olt_perf_tester.web.olt_routes import init_olt_store
from olt_perf_tester.web.olt_store import OLTDeviceStore


@pytest.fixture(autouse=True)
def _disable_auth(monkeypatch):
    """Desactiva auth para simplificar tests."""
    monkeypatch.setenv("AUTH_DISABLED", "1")


@pytest.fixture()
def olt_store(tmp_path):
    """Crea un OLTDeviceStore temporal e inyecta en el módulo de rutas."""
    db_path = str(tmp_path / "test_health.db")
    store = OLTDeviceStore(db_path=db_path)
    store.initialize()
    init_olt_store(store)
    yield store
    store.close()


@pytest.fixture()
def client():
    from olt_perf_tester.web.app import app
    return TestClient(app, raise_server_exceptions=False)


def _create_olt(client, name="olt-test", model="huawei", ip="192.168.1.1"):
    """Helper para crear una OLT y retornar su ID."""
    resp = client.post("/api/olts", json={
        "name": name,
        "ip_address": ip,
        "snmp_community": "public",
        "snmp_port": 161,
        "model": model,
        "shelf": 0,
        "slot": 0,
    })
    return resp.json()["id"]


def _mock_snmp_response(value, success=True, error_message=None):
    """Crea un SNMPResponse mock."""
    return SNMPResponse(
        success=success,
        var_binds=[("1.3.6.1.x", value)] if success else [],
        error_message=error_message,
        duration_ms=5.0,
    )


def _mock_getnext_side_effect(values: list):
    """Build a side_effect for get_next that returns child OIDs."""
    call_idx = [0]

    def _side_effect(oids):
        idx = call_idx[0]
        call_idx[0] += 1
        val = values[idx]
        if isinstance(val, Exception):
            raise val
        if isinstance(val, SNMPResponse):
            return val
        base_oid = oids[0] if oids else "1.3.6.1.4.1.0"
        return SNMPResponse(
            success=True,
            var_binds=[(f"{base_oid}.67108867", val)],
            duration_ms=5.0,
        )

    return _side_effect


# -----------------------------------------------------------------------
# GET /api/health/{olt_id} — OLT no encontrada
# -----------------------------------------------------------------------

class TestHealthNotFound:
    def test_olt_not_found_returns_404(self, client, olt_store):
        resp = client.get("/api/health/9999")
        assert resp.status_code == 404
        assert "no encontrada" in resp.json()["detail"]


# -----------------------------------------------------------------------
# GET /api/health/{olt_id} — Métricas exitosas
# -----------------------------------------------------------------------

class TestHealthSuccess:
    @patch("olt_perf_tester.web.health_routes.SNMPClient")
    def test_all_metrics_green(self, mock_snmp_cls, client, olt_store):
        olt_id = _create_olt(client)
        mock_instance = MagicMock()
        mock_instance.get_next.side_effect = _mock_getnext_side_effect([30, 45, 25])
        mock_snmp_cls.return_value = mock_instance

        resp = client.get(f"/api/health/{olt_id}")
        assert resp.status_code == 200
        data = resp.json()
        assert data["olt_id"] == olt_id
        assert data["olt_name"] == "olt-test"
        assert data["model"] == "huawei"
        assert data["cpu"]["value"] == 30.0
        assert data["cpu"]["color"] == "green"
        assert data["cpu"]["error"] is None
        assert data["memory"]["value"] == 45.0
        assert data["memory"]["color"] == "green"
        assert data["temperature"]["value"] == 25.0
        assert data["temperature"]["color"] == "green"

    @patch("olt_perf_tester.web.health_routes.SNMPClient")
    def test_yellow_threshold(self, mock_snmp_cls, client, olt_store):
        olt_id = _create_olt(client)
        mock_instance = MagicMock()
        mock_instance.get_next.side_effect = _mock_getnext_side_effect([75, 70, 65])
        mock_snmp_cls.return_value = mock_instance

        resp = client.get(f"/api/health/{olt_id}")
        assert resp.status_code == 200
        data = resp.json()
        assert data["cpu"]["color"] == "yellow"
        assert data["memory"]["color"] == "yellow"
        assert data["temperature"]["color"] == "yellow"

    @patch("olt_perf_tester.web.health_routes.SNMPClient")
    def test_red_threshold(self, mock_snmp_cls, client, olt_store):
        olt_id = _create_olt(client)
        mock_instance = MagicMock()
        mock_instance.get_next.side_effect = _mock_getnext_side_effect([95, 85, 90])
        mock_snmp_cls.return_value = mock_instance

        resp = client.get(f"/api/health/{olt_id}")
        assert resp.status_code == 200
        data = resp.json()
        assert data["cpu"]["color"] == "red"
        assert data["memory"]["color"] == "red"
        assert data["temperature"]["color"] == "red"

    @patch("olt_perf_tester.web.health_routes.SNMPClient")
    def test_zte_model(self, mock_snmp_cls, client, olt_store):
        olt_id = _create_olt(client, name="olt-zte", model="zte")
        mock_instance = MagicMock()
        mock_instance.get_next.side_effect = _mock_getnext_side_effect([50, 60, 40])
        mock_snmp_cls.return_value = mock_instance

        resp = client.get(f"/api/health/{olt_id}")
        assert resp.status_code == 200
        data = resp.json()
        assert data["model"] == "zte"
        assert data["cpu"]["value"] == 50.0
        assert data["memory"]["value"] == 60.0
        assert data["temperature"]["value"] == 40.0


# -----------------------------------------------------------------------
# GET /api/health/{olt_id} — Fallos parciales
# -----------------------------------------------------------------------

class TestHealthPartialFailure:
    @patch("olt_perf_tester.web.health_routes.SNMPClient")
    def test_cpu_failure(self, mock_snmp_cls, client, olt_store):
        olt_id = _create_olt(client)
        mock_instance = MagicMock()
        mock_instance.get_next.side_effect = _mock_getnext_side_effect([
            Exception("SNMP timeout"), 55, 35,
        ])
        mock_snmp_cls.return_value = mock_instance

        resp = client.get(f"/api/health/{olt_id}")
        assert resp.status_code == 200
        data = resp.json()
        assert data["cpu"]["value"] is None
        assert data["cpu"]["color"] is None
        assert data["cpu"]["error"] is not None
        assert data["memory"]["value"] == 55.0
        assert data["temperature"]["value"] == 35.0

    @patch("olt_perf_tester.web.health_routes.SNMPClient")
    def test_all_metrics_fail(self, mock_snmp_cls, client, olt_store):
        olt_id = _create_olt(client)
        mock_instance = MagicMock()
        mock_instance.get_next.side_effect = _mock_getnext_side_effect([
            Exception("timeout"),
            Exception("timeout"),
            Exception("timeout"),
        ])
        mock_snmp_cls.return_value = mock_instance

        resp = client.get(f"/api/health/{olt_id}")
        assert resp.status_code == 200
        data = resp.json()
        assert data["cpu"]["value"] is None
        assert data["memory"]["value"] is None
        assert data["temperature"]["value"] is None
        assert data["cpu"]["error"] is not None
        assert data["memory"]["error"] is not None
        assert data["temperature"]["error"] is not None


# -----------------------------------------------------------------------
# GET /api/health/{olt_id} — Respuesta contiene timestamp
# -----------------------------------------------------------------------

class TestHealthTimestamp:
    @patch("olt_perf_tester.web.health_routes.SNMPClient")
    def test_response_has_timestamp(self, mock_snmp_cls, client, olt_store):
        olt_id = _create_olt(client)
        mock_instance = MagicMock()
        mock_instance.get_next.side_effect = _mock_getnext_side_effect([10, 20, 30])
        mock_snmp_cls.return_value = mock_instance

        resp = client.get(f"/api/health/{olt_id}")
        assert resp.status_code == 200
        data = resp.json()
        assert "timestamp" in data
        assert data["timestamp"].endswith("Z")
