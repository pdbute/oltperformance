"""Unit tests para multi_olt_routes.py — endpoints de testing multi-OLT en paralelo."""

from __future__ import annotations

import threading
import time
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from olt_perf_tester.web.multi_olt_routes import (
    MultiOLTTestRequest,
    OLTTestState,
    OLTTestStatus,
    _run_single_olt_test,
    get_multi_olt_results,
    reset_multi_olt_state,
)
from olt_perf_tester.web.olt_routes import init_olt_store
from olt_perf_tester.web.olt_store import OLTDevice, OLTDeviceStore
from olt_perf_tester.events import EventEmitter
from olt_perf_tester.config import TestConfig


@pytest.fixture(autouse=True)
def _disable_auth(monkeypatch):
    """Desactiva auth para simplificar tests."""
    monkeypatch.setenv("AUTH_DISABLED", "1")


@pytest.fixture(autouse=True)
def _reset_state():
    """Resetea el estado multi-OLT antes y después de cada test."""
    reset_multi_olt_state()
    yield
    reset_multi_olt_state()


@pytest.fixture()
def olt_store(tmp_path):
    """Crea un OLTDeviceStore temporal e inyecta en el módulo de rutas."""
    db_path = str(tmp_path / "test_multi_olt.db")
    store = OLTDeviceStore(db_path=db_path)
    store.initialize()
    init_olt_store(store)
    yield store
    store.close()


@pytest.fixture()
def client():
    from olt_perf_tester.web.app import app
    return TestClient(app, raise_server_exceptions=False)


def _create_olt(store: OLTDeviceStore, name: str, ip: str, model: str = "huawei") -> OLTDevice:
    """Helper para crear una OLT en el store."""
    device = OLTDevice(
        id=None,
        name=name,
        ip_address=ip,
        snmp_community="public",
        snmp_port=161,
        model=model,
        shelf=0,
        slot=0,
        cli_username=None,
        cli_password=None,
        cli_protocol=None,
        cli_port=None,
        created_at="",
        updated_at="",
    )
    return store.create(device)


def _valid_multi_payload(olt_ids: list[int]) -> dict:
    return {
        "olt_ids": olt_ids,
        "config": {
            "olt_model": "huawei",
            "olt_host": "10.0.0.1",
            "snmp_community": "public",
            "mode": "provision",
            "pon_ports": [0],
            "onts_per_port": 2,
            "serial_prefix": "TEST",
            "line_profile": "DEFAULT-LINE",
            "service_profile": "DEFAULT-SRV",
            "mgmt_vlan": 100,
            "hsi_vlan": 200,
            "snmp_timeout": 5.0,
            "snmp_retries": 0,
            "concurrency_level": 1,
        },
    }


# -----------------------------------------------------------------------
# POST /api/test/multi
# -----------------------------------------------------------------------

class TestStartMultiOLT:
    def test_empty_olt_ids_returns_422(self, client, olt_store):
        resp = client.post("/api/test/multi", json=_valid_multi_payload([]))
        assert resp.status_code == 422
        assert "al menos una OLT" in resp.json()["detail"]

    def test_nonexistent_olt_returns_404(self, client, olt_store):
        resp = client.post("/api/test/multi", json=_valid_multi_payload([9999]))
        assert resp.status_code == 404
        assert "no encontrada" in resp.json()["detail"]

    @patch("olt_perf_tester.web.multi_olt_routes._run_single_olt_test")
    def test_start_success(self, mock_run, client, olt_store):
        olt1 = _create_olt(olt_store, "olt-1", "10.0.0.1")
        olt2 = _create_olt(olt_store, "olt-2", "10.0.0.2")

        resp = client.post(
            "/api/test/multi",
            json=_valid_multi_payload([olt1.id, olt2.id]),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "started"
        assert data["olt_count"] == 2
        assert set(data["olt_ids"]) == {olt1.id, olt2.id}

    @patch("olt_perf_tester.web.multi_olt_routes._run_single_olt_test")
    def test_concurrent_start_returns_409(self, mock_run, client, olt_store):
        """No se puede iniciar otra prueba multi-OLT si ya hay una en curso."""
        import olt_perf_tester.web.multi_olt_routes as mod

        olt1 = _create_olt(olt_store, "olt-1", "10.0.0.1")

        # Simulate running state
        with mod._multi_olt_lock:
            mod._multi_olt_running = True

        resp = client.post(
            "/api/test/multi",
            json=_valid_multi_payload([olt1.id]),
        )
        assert resp.status_code == 409
        assert "en curso" in resp.json()["detail"]

    @patch("olt_perf_tester.web.multi_olt_routes._run_single_olt_test")
    def test_start_initializes_per_olt_state(self, mock_run, client, olt_store):
        olt1 = _create_olt(olt_store, "olt-1", "10.0.0.1")
        olt2 = _create_olt(olt_store, "olt-2", "10.0.0.2", model="zte")

        client.post(
            "/api/test/multi",
            json=_valid_multi_payload([olt1.id, olt2.id]),
        )

        results = get_multi_olt_results()
        assert olt1.id in results
        assert olt2.id in results
        assert results[olt1.id].olt_name == "olt-1"
        assert results[olt2.id].olt_name == "olt-2"


# -----------------------------------------------------------------------
# GET /api/test/multi/status
# -----------------------------------------------------------------------

class TestMultiOLTStatus:
    def test_empty_status(self, client, olt_store):
        resp = client.get("/api/test/multi/status")
        assert resp.status_code == 200
        data = resp.json()
        assert data["running"] is False
        assert data["all_done"] is True
        assert data["olts"] == {}

    def test_status_with_results(self, client, olt_store):
        """Verifica que el status refleja el estado de cada OLT."""
        import olt_perf_tester.web.multi_olt_routes as mod

        with mod._multi_olt_lock:
            mod._multi_olt_results[1] = OLTTestState(
                olt_id=1,
                olt_name="olt-a",
                status=OLTTestStatus.COMPLETED,
            )
            mod._multi_olt_results[2] = OLTTestState(
                olt_id=2,
                olt_name="olt-b",
                status=OLTTestStatus.FAILED,
                error="Connection timeout",
            )

        resp = client.get("/api/test/multi/status")
        assert resp.status_code == 200
        data = resp.json()
        assert data["all_done"] is True
        assert data["olts"]["1"]["status"] == "completed"
        assert data["olts"]["2"]["status"] == "failed"
        assert data["olts"]["2"]["error"] == "Connection timeout"

    def test_status_running_not_all_done(self, client, olt_store):
        import olt_perf_tester.web.multi_olt_routes as mod

        with mod._multi_olt_lock:
            mod._multi_olt_running = True
            mod._multi_olt_results[1] = OLTTestState(
                olt_id=1,
                olt_name="olt-a",
                status=OLTTestStatus.RUNNING,
                progress={"percent_complete": 50.0},
            )
            mod._multi_olt_results[2] = OLTTestState(
                olt_id=2,
                olt_name="olt-b",
                status=OLTTestStatus.COMPLETED,
            )

        resp = client.get("/api/test/multi/status")
        data = resp.json()
        assert data["running"] is True
        assert data["all_done"] is False
        assert data["olts"]["1"]["progress"]["percent_complete"] == 50.0


# -----------------------------------------------------------------------
# _run_single_olt_test — unit tests
# -----------------------------------------------------------------------

class TestRunSingleOLT:
    def test_successful_provision(self):
        """Verifica que una prueba exitosa actualiza el estado correctamente."""
        import olt_perf_tester.web.multi_olt_routes as mod

        olt_id = 42
        mod._multi_olt_results[olt_id] = OLTTestState(
            olt_id=olt_id, olt_name="test-olt"
        )

        emitter = EventEmitter()
        config = TestConfig(
            olt_model="huawei",
            olt_host="10.0.0.1",
            snmp_community="public",
        )

        mock_result = MagicMock()
        mock_result.results = []
        mock_result.success_count = 0
        mock_result.error_count = 0
        mock_result.wall_clock_time_s = 1.0
        mock_result.avg_ont_time_ms = 0.0
        mock_result.concurrency_level = 1

        with patch(
            "olt_perf_tester.web.multi_olt_routes.ProvisioningService"
        ) as MockSvc:
            MockSvc.return_value.run_test.return_value = mock_result
            _run_single_olt_test(olt_id, config, emitter)

        state = mod._multi_olt_results[olt_id]
        assert state.status == OLTTestStatus.COMPLETED
        assert state.result is mock_result
        assert state.error is None

    def test_failed_provision(self):
        """Verifica que un fallo actualiza el estado con error."""
        import olt_perf_tester.web.multi_olt_routes as mod

        olt_id = 43
        mod._multi_olt_results[olt_id] = OLTTestState(
            olt_id=olt_id, olt_name="fail-olt"
        )

        emitter = EventEmitter()
        config = TestConfig(
            olt_model="huawei",
            olt_host="10.0.0.1",
            snmp_community="public",
        )

        with patch(
            "olt_perf_tester.web.multi_olt_routes.ProvisioningService"
        ) as MockSvc:
            MockSvc.return_value.run_test.side_effect = RuntimeError("SNMP timeout")
            _run_single_olt_test(olt_id, config, emitter)

        state = mod._multi_olt_results[olt_id]
        assert state.status == OLTTestStatus.FAILED
        assert state.error == "SNMP timeout"
        assert state.result is None

    def test_failure_isolation(self):
        """Si una OLT falla, la otra completa normalmente."""
        import olt_perf_tester.web.multi_olt_routes as mod

        # Set up two OLTs
        mod._multi_olt_results[1] = OLTTestState(olt_id=1, olt_name="ok-olt")
        mod._multi_olt_results[2] = OLTTestState(olt_id=2, olt_name="fail-olt")

        mock_result = MagicMock()
        mock_result.results = []
        mock_result.success_count = 0
        mock_result.error_count = 0
        mock_result.wall_clock_time_s = 0.5
        mock_result.avg_ont_time_ms = 0.0
        mock_result.concurrency_level = 1

        config = TestConfig(
            olt_model="huawei",
            olt_host="10.0.0.1",
            snmp_community="public",
        )

        def run_ok():
            with patch(
                "olt_perf_tester.web.multi_olt_routes.ProvisioningService"
            ) as MockSvc:
                MockSvc.return_value.run_test.return_value = mock_result
                _run_single_olt_test(1, config, EventEmitter())

        def run_fail():
            with patch(
                "olt_perf_tester.web.multi_olt_routes.ProvisioningService"
            ) as MockSvc:
                MockSvc.return_value.run_test.side_effect = RuntimeError("Fail!")
                _run_single_olt_test(2, config, EventEmitter())

        t1 = threading.Thread(target=run_ok)
        t2 = threading.Thread(target=run_fail)
        t1.start()
        t2.start()
        t1.join(timeout=5)
        t2.join(timeout=5)

        assert mod._multi_olt_results[1].status == OLTTestStatus.COMPLETED
        assert mod._multi_olt_results[1].result is not None
        assert mod._multi_olt_results[2].status == OLTTestStatus.FAILED
        assert mod._multi_olt_results[2].error == "Fail!"

    def test_each_olt_gets_own_emitter(self):
        """Cada OLT tiene su propio EventEmitter."""
        import olt_perf_tester.web.multi_olt_routes as mod

        mod._multi_olt_results[1] = OLTTestState(olt_id=1, olt_name="olt-1")
        mod._multi_olt_results[2] = OLTTestState(olt_id=2, olt_name="olt-2")

        emitter1 = EventEmitter()
        emitter2 = EventEmitter()

        config = TestConfig(
            olt_model="huawei",
            olt_host="10.0.0.1",
            snmp_community="public",
        )

        mock_result = MagicMock()
        mock_result.results = []

        with patch(
            "olt_perf_tester.web.multi_olt_routes.ProvisioningService"
        ) as MockSvc:
            MockSvc.return_value.run_test.return_value = mock_result
            _run_single_olt_test(1, config, emitter1)
            _run_single_olt_test(2, config, emitter2)

        assert mod._multi_olt_results[1].emitter is emitter1
        assert mod._multi_olt_results[2].emitter is emitter2
        assert emitter1 is not emitter2
