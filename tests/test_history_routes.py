"""Unit tests para history_routes.py — endpoints de historial de pruebas."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from olt_perf_tester.web.history_store import TestHistoryRecord, TestHistoryStore
from olt_perf_tester.web.routes import init_history_store


@pytest.fixture(autouse=True)
def _disable_auth(monkeypatch):
    """Desactiva auth para simplificar tests."""
    monkeypatch.setenv("AUTH_DISABLED", "1")


@pytest.fixture()
def history_store(tmp_path):
    db_path = str(tmp_path / "test_history_routes.db")
    store = TestHistoryStore(db_path=db_path)
    store.initialize()
    init_history_store(store)
    yield store
    store.close()


@pytest.fixture()
def client():
    from olt_perf_tester.web.app import app
    return TestClient(app, raise_server_exceptions=False)


def _make_record(**overrides) -> TestHistoryRecord:
    defaults = dict(
        id=None,
        timestamp="2024-06-01T10:00:00Z",
        mode="provision",
        olt_model="huawei",
        olt_host="10.0.0.1",
        total_onts=10,
        success_count=9,
        error_count=1,
        wall_clock_time_s=5.0,
        avg_ont_time_ms=450.0,
        concurrency_level=2,
        config_json=json.dumps({"olt_model": "huawei"}),
        migration_window_s=None,
        console_report="Test report",
        created_at="2024-06-01T10:00:00Z",
    )
    defaults.update(overrides)
    return TestHistoryRecord(**defaults)


# -----------------------------------------------------------------------
# GET /api/history
# -----------------------------------------------------------------------

class TestListHistory:
    def test_empty_list(self, client, history_store):
        resp = client.get("/api/history")
        assert resp.status_code == 200
        assert resp.json() == []

    def test_list_returns_records(self, client, history_store):
        history_store.save(_make_record(olt_model="huawei"))
        history_store.save(_make_record(olt_model="zte", olt_host="10.0.0.2"))
        resp = client.get("/api/history")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 2

    def test_filter_by_olt_model(self, client, history_store):
        history_store.save(_make_record(olt_model="huawei"))
        history_store.save(_make_record(olt_model="zte", olt_host="10.0.0.2"))
        resp = client.get("/api/history", params={"olt_model": "huawei"})
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 1
        assert data[0]["olt_model"] == "huawei"

    def test_filter_by_mode(self, client, history_store):
        history_store.save(_make_record(mode="provision"))
        history_store.save(_make_record(mode="migration", migration_window_s=2.0))
        resp = client.get("/api/history", params={"mode": "migration"})
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 1
        assert data[0]["mode"] == "migration"

    def test_filter_by_date_range(self, client, history_store):
        history_store.save(_make_record(timestamp="2024-01-01T00:00:00Z"))
        history_store.save(_make_record(timestamp="2024-06-15T00:00:00Z"))
        history_store.save(_make_record(timestamp="2024-12-01T00:00:00Z"))
        resp = client.get(
            "/api/history",
            params={"date_from": "2024-06-01T00:00:00Z", "date_to": "2024-06-30T00:00:00Z"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 1
        assert data[0]["timestamp"] == "2024-06-15T00:00:00Z"

    def test_filter_combined(self, client, history_store):
        history_store.save(_make_record(olt_model="huawei", mode="provision"))
        history_store.save(_make_record(olt_model="huawei", mode="migration", migration_window_s=1.0))
        history_store.save(_make_record(olt_model="zte", mode="provision", olt_host="10.0.0.2"))
        resp = client.get(
            "/api/history",
            params={"olt_model": "huawei", "mode": "provision"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 1
        assert data[0]["olt_model"] == "huawei"
        assert data[0]["mode"] == "provision"

    def test_store_unavailable_returns_503(self, client):
        init_history_store(None)
        resp = client.get("/api/history")
        assert resp.status_code == 503


# -----------------------------------------------------------------------
# GET /api/history/{id}
# -----------------------------------------------------------------------

class TestGetHistoryDetail:
    def test_get_existing_record(self, client, history_store):
        saved = history_store.save(_make_record())
        resp = client.get(f"/api/history/{saved.id}")
        assert resp.status_code == 200
        data = resp.json()
        assert data["id"] == saved.id
        assert data["olt_model"] == "huawei"
        assert data["total_onts"] == 10
        assert data["console_report"] == "Test report"

    def test_get_not_found(self, client, history_store):
        resp = client.get("/api/history/9999")
        assert resp.status_code == 404
        assert "no encontrado" in resp.json()["detail"]

    def test_response_contains_all_fields(self, client, history_store):
        saved = history_store.save(_make_record(migration_window_s=3.5))
        resp = client.get(f"/api/history/{saved.id}")
        assert resp.status_code == 200
        data = resp.json()
        expected_keys = {
            "id", "timestamp", "mode", "olt_model", "olt_host",
            "total_onts", "success_count", "error_count",
            "wall_clock_time_s", "avg_ont_time_ms", "concurrency_level",
            "config_json", "migration_window_s", "console_report", "created_at",
        }
        assert expected_keys == set(data.keys())
        assert data["migration_window_s"] == 3.5


# -----------------------------------------------------------------------
# GET /api/history/chart-data
# -----------------------------------------------------------------------

class TestChartData:
    def test_empty_chart_data(self, client, history_store):
        resp = client.get("/api/history/chart-data")
        assert resp.status_code == 200
        data = resp.json()
        assert data["labels"] == []
        assert data["datasets"]["avg_ont_time_ms"] == []
        assert data["datasets"]["success_count"] == []
        assert data["datasets"]["error_count"] == []

    def test_chart_data_returns_chronological_order(self, client, history_store):
        history_store.save(_make_record(timestamp="2024-01-01T00:00:00Z", avg_ont_time_ms=100.0))
        history_store.save(_make_record(timestamp="2024-06-01T00:00:00Z", avg_ont_time_ms=200.0))
        history_store.save(_make_record(timestamp="2024-12-01T00:00:00Z", avg_ont_time_ms=300.0))
        resp = client.get("/api/history/chart-data")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data["labels"]) == 3
        # Chronological order (oldest first)
        assert data["labels"][0] == "2024-01-01T00:00:00Z"
        assert data["labels"][-1] == "2024-12-01T00:00:00Z"
        assert data["datasets"]["avg_ont_time_ms"] == [100.0, 200.0, 300.0]

    def test_chart_data_limited_to_50(self, client, history_store):
        for i in range(60):
            history_store.save(
                _make_record(timestamp=f"2024-01-{(i % 28) + 1:02d}T{i % 24:02d}:00:00Z")
            )
        resp = client.get("/api/history/chart-data")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data["labels"]) == 50

    def test_chart_data_includes_success_and_error(self, client, history_store):
        history_store.save(_make_record(success_count=8, error_count=2))
        resp = client.get("/api/history/chart-data")
        assert resp.status_code == 200
        data = resp.json()
        assert data["datasets"]["success_count"] == [8]
        assert data["datasets"]["error_count"] == [2]

    def test_chart_data_store_unavailable_returns_503(self, client):
        init_history_store(None)
        resp = client.get("/api/history/chart-data")
        assert resp.status_code == 503
