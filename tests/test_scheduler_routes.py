"""Unit tests for scheduler_routes endpoints."""
from __future__ import annotations
import os
from datetime import datetime, timedelta, timezone
import pytest
from fastapi.testclient import TestClient

os.environ["AUTH_DISABLED"] = "1"

from olt_perf_tester.web.app import app
from olt_perf_tester.web.scheduler import SchedulerService
from olt_perf_tester.web.scheduler_routes import init_scheduler_service


@pytest.fixture(autouse=True)
def _isolate_scheduler(tmp_path):
    db = str(tmp_path / "sched_test.db")
    svc = SchedulerService(db_path=db)
    svc.start()
    init_scheduler_service(svc)
    yield svc
    svc.stop()
    init_scheduler_service(None)


@pytest.fixture()
def client():
    return TestClient(app, raise_server_exceptions=False)


def _future_iso():
    return (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat()


def _body(name="test-job", stype="once"):
    return {
        "name": name,
        "schedule_type": stype,
        "scheduled_at": _future_iso(),
        "config": {
            "olt_model": "huawei",
            "olt_host": "10.0.0.1",
            "snmp_community": "public",
            "mode": "provision",
        },
    }


class TestListJobs:
    def test_empty(self, client):
        r = client.get("/api/scheduler/jobs")
        assert r.status_code == 200
        assert r.json() == []

    def test_after_create(self, client):
        client.post("/api/scheduler/jobs", json=_body("a"))
        client.post("/api/scheduler/jobs", json=_body("b"))
        r = client.get("/api/scheduler/jobs")
        assert r.status_code == 200
        assert len(r.json()) == 2
        assert {j["name"] for j in r.json()} == {"a", "b"}


class TestCreateJob:
    def test_201(self, client):
        assert client.post("/api/scheduler/jobs", json=_body()).status_code == 201

    def test_fields(self, client):
        d = client.post("/api/scheduler/jobs", json=_body("x")).json()
        assert d["id"] is not None
        assert d["name"] == "x"
        assert d["status"] == "pending"
        assert d["schedule_type"] == "once"

    def test_daily(self, client):
        r = client.post("/api/scheduler/jobs", json=_body("d", "daily"))
        assert r.status_code == 201
        assert r.json()["schedule_type"] == "daily"

    def test_weekly(self, client):
        r = client.post("/api/scheduler/jobs", json=_body("w", "weekly"))
        assert r.status_code == 201
        assert r.json()["schedule_type"] == "weekly"

    def test_invalid_type(self, client):
        b = _body()
        b["schedule_type"] = "monthly"
        assert client.post("/api/scheduler/jobs", json=b).status_code == 422

    def test_missing_name(self, client):
        b = _body()
        del b["name"]
        assert client.post("/api/scheduler/jobs", json=b).status_code == 422

    def test_config_persisted(self, client):
        b = _body()
        b["config"]["olt_host"] = "192.168.1.100"
        r = client.post("/api/scheduler/jobs", json=b)
        assert r.status_code == 201
        assert r.json()["config"]["olt_host"] == "192.168.1.100"


class TestCancelJob:
    def test_cancel_pending(self, client):
        jid = client.post("/api/scheduler/jobs", json=_body()).json()["id"]
        assert client.delete(f"/api/scheduler/jobs/{jid}").status_code == 200
        assert len(client.get("/api/scheduler/jobs").json()) == 0

    def test_nonexistent(self, client):
        assert client.delete("/api/scheduler/jobs/9999").status_code == 404

    def test_non_pending(self, client, _isolate_scheduler):
        jid = client.post("/api/scheduler/jobs", json=_body()).json()["id"]
        _isolate_scheduler._store.update_status(jid, "completed")
        assert client.delete(f"/api/scheduler/jobs/{jid}").status_code == 404


class TestServiceUnavailable:
    def test_list_503(self, client):
        init_scheduler_service(None)
        assert client.get("/api/scheduler/jobs").status_code == 503

    def test_create_503(self, client):
        init_scheduler_service(None)
        assert client.post("/api/scheduler/jobs", json=_body()).status_code == 503

    def test_cancel_503(self, client):
        init_scheduler_service(None)
        assert client.delete("/api/scheduler/jobs/1").status_code == 503
