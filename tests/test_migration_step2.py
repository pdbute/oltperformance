"""Tests for POST /api/migration/step2 and GET /api/ont/store endpoints."""

from __future__ import annotations

import io
import os
import tempfile
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from olt_perf_tester.store import OntRecord, OntStore
from olt_perf_tester.web.app import app

client = TestClient(app)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_csv(columns: list[str], rows: list[list[str]]) -> bytes:
    """Build a CSV file as bytes."""
    buf = io.StringIO()
    buf.write(",".join(columns) + "\n")
    for row in rows:
        buf.write(",".join(row) + "\n")
    return buf.getvalue().encode("utf-8")


def _seed_store(db_path: str, records: list[OntRecord]) -> None:
    """Insert records into a temporary OntStore."""
    store = OntStore(db_path=db_path)
    store.initialize()
    store.insert_provisioned(records)
    store.close()


def _make_record(
    serial: str = "TEST00000001",
    olt_host: str = "10.0.0.1",
    pon_port: int = 0,
    ont_id: int = 0,
) -> OntRecord:
    return OntRecord(
        serial_number=serial,
        pon_port=pon_port,
        ont_id=ont_id,
        shelf=0,
        slot=0,
        line_profile="LINE-1",
        service_profile="SRV-1",
        mgmt_vlan=100,
        mgmt_user_vlan=101,
        hsi_vlan=200,
        hsi_user_vlan=201,
        olt_host=olt_host,
        olt_model="huawei",
        provisioned_at="2024-01-01T00:00:00Z",
        status="provisioned",
    )


# ---------------------------------------------------------------------------
# POST /api/migration/step2 — validation tests
# ---------------------------------------------------------------------------

class TestMigrationStep2Validation:
    """Tests for CSV validation in migration step2."""

    def test_missing_columns_returns_422(self):
        """CSV without required columns returns 422."""
        csv_data = _make_csv(["serial_number", "pon_port"], [["TEST00000001", "0"]])
        resp = client.post(
            "/api/migration/step2",
            files={"csv_file": ("test.csv", csv_data, "text/csv")},
            data={
                "olt_host": "10.0.0.1",
                "olt_model": "huawei",
                "snmp_community": "public",
            },
        )
        assert resp.status_code == 422
        assert "ont_id" in resp.json()["detail"]

    def test_empty_csv_returns_422(self):
        """CSV with headers but no rows returns 422."""
        csv_data = _make_csv(["serial_number", "pon_port", "ont_id"], [])
        resp = client.post(
            "/api/migration/step2",
            files={"csv_file": ("test.csv", csv_data, "text/csv")},
            data={
                "olt_host": "10.0.0.1",
                "olt_model": "huawei",
                "snmp_community": "public",
            },
        )
        assert resp.status_code == 422
        assert "sin filas" in resp.json()["detail"]

    def test_unknown_serials_returns_422(self):
        """CSV with serials not in store returns 422."""
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = os.path.join(tmpdir, "test.db")
            # Seed store with one record
            _seed_store(db_path, [_make_record(serial="TEST00000001")])

            csv_data = _make_csv(
                ["serial_number", "pon_port", "ont_id"],
                [["UNKNOWN_SERIAL", "0", "0"]],
            )

            with patch("olt_perf_tester.web.routes.OntStore") as MockStore:
                mock_instance = MagicMock()
                MockStore.return_value = mock_instance
                mock_instance.get_by_serials.return_value = []

                resp = client.post(
                    "/api/migration/step2",
                    files={"csv_file": ("test.csv", csv_data, "text/csv")},
                    data={
                        "olt_host": "10.0.0.1",
                        "olt_model": "huawei",
                        "snmp_community": "public",
                    },
                )

            assert resp.status_code == 422
            assert "UNKNOWN_SERIAL" in resp.json()["detail"]

    def test_all_required_columns_present_passes_validation(self):
        """CSV with all required columns passes column validation."""
        csv_data = _make_csv(
            ["serial_number", "pon_port", "ont_id"],
            [["TEST00000001", "0", "0"]],
        )

        with patch("olt_perf_tester.web.routes.OntStore") as MockStore:
            mock_instance = MagicMock()
            MockStore.return_value = mock_instance
            mock_instance.get_by_serials.return_value = [
                _make_record(serial="TEST00000001"),
            ]

            with patch("olt_perf_tester.web.routes.ProvisioningService") as MockSvc:
                mock_svc = MagicMock()
                MockSvc.return_value = mock_svc
                mock_svc.run_deprovision.return_value = []
                mock_svc.run_provision.return_value = []

                resp = client.post(
                    "/api/migration/step2",
                    files={"csv_file": ("test.csv", csv_data, "text/csv")},
                    data={
                        "olt_host": "10.0.0.1",
                        "olt_model": "huawei",
                        "snmp_community": "public",
                    },
                )

        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "completed"
        assert "deprovision" in body
        assert "reprovision" in body


# ---------------------------------------------------------------------------
# GET /api/ont/store
# ---------------------------------------------------------------------------

class TestOntStoreEndpoint:
    """Tests for GET /api/ont/store."""

    def test_returns_empty_list_when_no_records(self):
        with patch("olt_perf_tester.web.routes.OntStore") as MockStore:
            mock_instance = MagicMock()
            MockStore.return_value = mock_instance
            mock_instance.list_records.return_value = []

            resp = client.get("/api/ont/store")

        assert resp.status_code == 200
        assert resp.json() == []

    def test_returns_records_with_all_fields(self):
        rec = _make_record()
        with patch("olt_perf_tester.web.routes.OntStore") as MockStore:
            mock_instance = MagicMock()
            MockStore.return_value = mock_instance
            mock_instance.list_records.return_value = [rec]

            resp = client.get("/api/ont/store")

        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 1
        assert data[0]["serial_number"] == "TEST00000001"
        assert data[0]["olt_host"] == "10.0.0.1"
        assert data[0]["status"] == "provisioned"

    def test_passes_filter_params(self):
        with patch("olt_perf_tester.web.routes.OntStore") as MockStore:
            mock_instance = MagicMock()
            MockStore.return_value = mock_instance
            mock_instance.list_records.return_value = []

            resp = client.get(
                "/api/ont/store",
                params={"olt_host": "10.0.0.1", "status": "provisioned"},
            )

        assert resp.status_code == 200
        mock_instance.list_records.assert_called_once_with(
            olt_host="10.0.0.1", olt_model=None, status="provisioned",
        )
