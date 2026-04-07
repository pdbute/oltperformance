"""Unit tests para olt_routes.py — endpoints CRUD de dispositivos OLT."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from olt_perf_tester.web.olt_routes import init_olt_store
from olt_perf_tester.web.olt_store import OLTDeviceStore


@pytest.fixture(autouse=True)
def _disable_auth(monkeypatch):
    """Desactiva auth para simplificar tests de rutas OLT."""
    monkeypatch.setenv("AUTH_DISABLED", "1")


@pytest.fixture()
def olt_store(tmp_path):
    """Crea un OLTDeviceStore temporal e inyecta en el módulo de rutas."""
    db_path = str(tmp_path / "test_olt_routes.db")
    store = OLTDeviceStore(db_path=db_path)
    store.initialize()
    init_olt_store(store)
    yield store
    store.close()


@pytest.fixture()
def client():
    from olt_perf_tester.web.app import app
    return TestClient(app, raise_server_exceptions=False)


def _valid_olt_payload(**overrides) -> dict:
    defaults = {
        "name": "olt-test",
        "ip_address": "192.168.1.1",
        "snmp_community": "public",
        "snmp_port": 161,
        "model": "huawei",
        "shelf": 0,
        "slot": 0,
    }
    defaults.update(overrides)
    return defaults


# -----------------------------------------------------------------------
# GET /api/olts
# -----------------------------------------------------------------------

class TestListOLTs:
    def test_empty_list(self, client, olt_store):
        resp = client.get("/api/olts")
        assert resp.status_code == 200
        assert resp.json() == []

    def test_list_after_create(self, client, olt_store):
        client.post("/api/olts", json=_valid_olt_payload(name="olt-a"))
        client.post("/api/olts", json=_valid_olt_payload(name="olt-b", ip_address="10.0.0.1"))
        resp = client.get("/api/olts")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 2
        names = [d["name"] for d in data]
        assert "olt-a" in names
        assert "olt-b" in names


# -----------------------------------------------------------------------
# POST /api/olts
# -----------------------------------------------------------------------

class TestCreateOLT:
    def test_create_success(self, client, olt_store):
        resp = client.post("/api/olts", json=_valid_olt_payload())
        assert resp.status_code == 201
        data = resp.json()
        assert data["name"] == "olt-test"
        assert data["ip_address"] == "192.168.1.1"
        assert data["model"] == "huawei"
        assert "id" in data
        assert "created_at" in data

    def test_create_with_cli_fields(self, client, olt_store):
        payload = _valid_olt_payload(
            cli_username="admin",
            cli_password="secret",
            cli_protocol="ssh",
            cli_port=22,
        )
        resp = client.post("/api/olts", json=payload)
        assert resp.status_code == 201
        data = resp.json()
        assert data["cli_username"] == "admin"
        assert data["cli_protocol"] == "ssh"
        assert data["cli_port"] == 22

    def test_create_duplicate_name_returns_409(self, client, olt_store):
        client.post("/api/olts", json=_valid_olt_payload(name="dup"))
        resp = client.post("/api/olts", json=_valid_olt_payload(name="dup", ip_address="10.0.0.2"))
        assert resp.status_code == 409
        assert "Ya existe" in resp.json()["detail"]

    def test_create_invalid_ip_returns_422(self, client, olt_store):
        resp = client.post("/api/olts", json=_valid_olt_payload(ip_address="999.999.999.999"))
        assert resp.status_code == 422
        assert "inválido" in resp.json()["detail"]

    def test_create_invalid_model_returns_422(self, client, olt_store):
        resp = client.post("/api/olts", json=_valid_olt_payload(model="nokia"))
        assert resp.status_code == 422
        assert "Modelo inválido" in resp.json()["detail"]

    def test_create_with_hostname(self, client, olt_store):
        resp = client.post("/api/olts", json=_valid_olt_payload(ip_address="olt-huawei-01"))
        assert resp.status_code == 201
        assert resp.json()["ip_address"] == "olt-huawei-01"

    def test_create_zte_model(self, client, olt_store):
        resp = client.post("/api/olts", json=_valid_olt_payload(model="zte"))
        assert resp.status_code == 201
        assert resp.json()["model"] == "zte"


# -----------------------------------------------------------------------
# GET /api/olts/{id}
# -----------------------------------------------------------------------

class TestGetOLT:
    def test_get_existing(self, client, olt_store):
        create_resp = client.post("/api/olts", json=_valid_olt_payload())
        olt_id = create_resp.json()["id"]
        resp = client.get(f"/api/olts/{olt_id}")
        assert resp.status_code == 200
        assert resp.json()["id"] == olt_id
        assert resp.json()["name"] == "olt-test"

    def test_get_not_found(self, client, olt_store):
        resp = client.get("/api/olts/9999")
        assert resp.status_code == 404
        assert "no encontrada" in resp.json()["detail"]


# -----------------------------------------------------------------------
# PUT /api/olts/{id}
# -----------------------------------------------------------------------

class TestUpdateOLT:
    def test_update_success(self, client, olt_store):
        create_resp = client.post("/api/olts", json=_valid_olt_payload())
        olt_id = create_resp.json()["id"]
        updated_payload = _valid_olt_payload(name="olt-updated", ip_address="10.0.0.99")
        resp = client.put(f"/api/olts/{olt_id}", json=updated_payload)
        assert resp.status_code == 200
        data = resp.json()
        assert data["name"] == "olt-updated"
        assert data["ip_address"] == "10.0.0.99"

    def test_update_not_found(self, client, olt_store):
        resp = client.put("/api/olts/9999", json=_valid_olt_payload())
        assert resp.status_code == 404

    def test_update_invalid_ip_returns_422(self, client, olt_store):
        create_resp = client.post("/api/olts", json=_valid_olt_payload())
        olt_id = create_resp.json()["id"]
        resp = client.put(
            f"/api/olts/{olt_id}",
            json=_valid_olt_payload(ip_address="bad-ip-!@#"),
        )
        assert resp.status_code == 422

    def test_update_duplicate_name_returns_409(self, client, olt_store):
        client.post("/api/olts", json=_valid_olt_payload(name="olt-a"))
        create_resp = client.post("/api/olts", json=_valid_olt_payload(name="olt-b", ip_address="10.0.0.2"))
        olt_id = create_resp.json()["id"]
        resp = client.put(f"/api/olts/{olt_id}", json=_valid_olt_payload(name="olt-a"))
        assert resp.status_code == 409


# -----------------------------------------------------------------------
# DELETE /api/olts/{id}
# -----------------------------------------------------------------------

class TestDeleteOLT:
    def test_delete_success(self, client, olt_store):
        create_resp = client.post("/api/olts", json=_valid_olt_payload())
        olt_id = create_resp.json()["id"]
        resp = client.delete(f"/api/olts/{olt_id}")
        assert resp.status_code == 200
        assert "eliminada" in resp.json()["detail"]
        # Verify it's gone
        get_resp = client.get(f"/api/olts/{olt_id}")
        assert get_resp.status_code == 404

    def test_delete_not_found(self, client, olt_store):
        resp = client.delete("/api/olts/9999")
        assert resp.status_code == 404
        assert "no encontrada" in resp.json()["detail"]
