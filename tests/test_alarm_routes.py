"""Unit tests para los endpoints de alarmas (tarea 18.2).

Valida: Requerimientos 10.3, 10.4, 10.5
"""

from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient

from olt_perf_tester.web.alarm_routes import init_alarm_service as init_alarm_routes
from olt_perf_tester.web.alarm_service import Alarm, AlarmService
from olt_perf_tester.web.app import app


@pytest.fixture(autouse=True)
def _disable_auth():
    """Desactiva autenticación para los tests."""
    os.environ["AUTH_DISABLED"] = "1"
    yield
    os.environ.pop("AUTH_DISABLED", None)


@pytest.fixture()
def alarm_service(tmp_path):
    db_path = str(tmp_path / "test_alarms.db")
    svc = AlarmService(db_path=db_path)
    svc.initialize()
    init_alarm_routes(svc)
    yield svc
    svc.close()
    init_alarm_routes(None)


@pytest.fixture()
def client(alarm_service):
    return TestClient(app, raise_server_exceptions=False)


def _make_alarm(**overrides) -> Alarm:
    defaults = dict(
        id=None,
        severity="error",
        message="Fallo de aprovisionamiento ONT 1",
        detail="SNMP timeout en OID 1.3.6.1.4.1.2011",
        source="provision",
        read=False,
        created_at="",
    )
    defaults.update(overrides)
    return Alarm(**defaults)


# -----------------------------------------------------------------------
# GET /api/alarms
# -----------------------------------------------------------------------

class TestListAlarms:
    def test_empty_list(self, client, alarm_service):
        resp = client.get("/api/alarms")
        assert resp.status_code == 200
        assert resp.json() == []

    def test_returns_all_alarms(self, client, alarm_service):
        alarm_service.create_alarm(_make_alarm(message="alarma 1"))
        alarm_service.create_alarm(_make_alarm(message="alarma 2"))
        resp = client.get("/api/alarms")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 2

    def test_filter_unread_only(self, client, alarm_service):
        a1 = alarm_service.create_alarm(_make_alarm(message="alarma 1"))
        alarm_service.create_alarm(_make_alarm(message="alarma 2"))
        alarm_service.mark_read(a1.id)

        resp = client.get("/api/alarms?unread=true")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 1
        assert data[0]["message"] == "alarma 2"

    def test_unread_false_returns_all(self, client, alarm_service):
        a1 = alarm_service.create_alarm(_make_alarm(message="alarma 1"))
        alarm_service.create_alarm(_make_alarm(message="alarma 2"))
        alarm_service.mark_read(a1.id)

        resp = client.get("/api/alarms?unread=false")
        assert resp.status_code == 200
        assert len(resp.json()) == 2

    def test_alarm_response_fields(self, client, alarm_service):
        alarm_service.create_alarm(_make_alarm(severity="warning", source="health"))
        resp = client.get("/api/alarms")
        data = resp.json()[0]
        assert "id" in data
        assert data["severity"] == "warning"
        assert data["source"] == "health"
        assert data["read"] is False
        assert "created_at" in data


# -----------------------------------------------------------------------
# PUT /api/alarms/{id}/read
# -----------------------------------------------------------------------

class TestMarkAlarmRead:
    def test_mark_read_success(self, client, alarm_service):
        a = alarm_service.create_alarm(_make_alarm())
        resp = client.put(f"/api/alarms/{a.id}/read")
        assert resp.status_code == 200
        assert resp.json()["success"] is True

    def test_mark_read_nonexistent(self, client, alarm_service):
        resp = client.put("/api/alarms/9999/read")
        assert resp.status_code == 404

    def test_mark_already_read(self, client, alarm_service):
        a = alarm_service.create_alarm(_make_alarm())
        alarm_service.mark_read(a.id)
        resp = client.put(f"/api/alarms/{a.id}/read")
        assert resp.status_code == 404

    def test_mark_read_decrements_count(self, client, alarm_service):
        a = alarm_service.create_alarm(_make_alarm())
        alarm_service.create_alarm(_make_alarm(message="otra"))
        assert alarm_service.get_unread_count() == 2

        client.put(f"/api/alarms/{a.id}/read")
        assert alarm_service.get_unread_count() == 1


# -----------------------------------------------------------------------
# GET /api/alarms/count
# -----------------------------------------------------------------------

class TestAlarmCount:
    def test_zero_when_empty(self, client, alarm_service):
        resp = client.get("/api/alarms/count")
        assert resp.status_code == 200
        assert resp.json()["count"] == 0

    def test_counts_unread(self, client, alarm_service):
        alarm_service.create_alarm(_make_alarm(message="a1"))
        alarm_service.create_alarm(_make_alarm(message="a2"))
        alarm_service.create_alarm(_make_alarm(message="a3"))
        resp = client.get("/api/alarms/count")
        assert resp.json()["count"] == 3

    def test_count_after_mark_read(self, client, alarm_service):
        a1 = alarm_service.create_alarm(_make_alarm(message="a1"))
        alarm_service.create_alarm(_make_alarm(message="a2"))
        alarm_service.mark_read(a1.id)
        resp = client.get("/api/alarms/count")
        assert resp.json()["count"] == 1


# -----------------------------------------------------------------------
# Service no disponible (503)
# -----------------------------------------------------------------------

class TestServiceUnavailable:
    def test_list_503_when_no_service(self):
        init_alarm_routes(None)
        c = TestClient(app, raise_server_exceptions=False)
        resp = c.get("/api/alarms")
        assert resp.status_code == 503

    def test_count_503_when_no_service(self):
        init_alarm_routes(None)
        c = TestClient(app, raise_server_exceptions=False)
        resp = c.get("/api/alarms/count")
        assert resp.status_code == 503

    def test_mark_read_503_when_no_service(self):
        init_alarm_routes(None)
        c = TestClient(app, raise_server_exceptions=False)
        resp = c.put("/api/alarms/1/read")
        assert resp.status_code == 503
