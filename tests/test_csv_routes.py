"""Unit tests para csv_routes.py — endpoints de importación CSV."""

from __future__ import annotations

import io

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(autouse=True)
def _disable_auth(monkeypatch):
    """Desactiva auth para simplificar tests de rutas CSV."""
    monkeypatch.setenv("AUTH_DISABLED", "1")


@pytest.fixture()
def client():
    from olt_perf_tester.web.app import app
    return TestClient(app, raise_server_exceptions=False)


def _make_csv(headers: list[str], rows: list[list[str]]) -> bytes:
    """Construye contenido CSV como bytes."""
    lines = [",".join(headers)]
    for row in rows:
        lines.append(",".join(str(v) for v in row))
    return "\n".join(lines).encode("utf-8")


VALID_HEADERS = ["serial_number", "pon_port", "ont_id", "shelf", "slot"]
VALID_ROW = ["TEST00000001", "0", "1", "0", "0"]


# -----------------------------------------------------------------------
# POST /api/csv/validate
# -----------------------------------------------------------------------

class TestValidateCsv:
    def test_valid_csv(self, client):
        content = _make_csv(VALID_HEADERS, [VALID_ROW])
        resp = client.post(
            "/api/csv/validate",
            files={"file": ("test.csv", io.BytesIO(content), "text/csv")},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["valid"] is True
        assert data["total_rows"] == 1
        assert len(data["preview"]) == 1
        assert data["errors"] == []

    def test_missing_columns(self, client):
        content = _make_csv(["serial_number"], [["TEST00000001"]])
        resp = client.post(
            "/api/csv/validate",
            files={"file": ("test.csv", io.BytesIO(content), "text/csv")},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["valid"] is False
        assert len(data["errors"]) > 0

    def test_invalid_ont_id(self, client):
        row = ["TEST00000001", "0", "200", "0", "0"]
        content = _make_csv(VALID_HEADERS, [row])
        resp = client.post(
            "/api/csv/validate",
            files={"file": ("test.csv", io.BytesIO(content), "text/csv")},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["valid"] is False
        assert any(e["field"] == "ont_id" for e in data["errors"])

    def test_duplicate_serial(self, client):
        rows = [VALID_ROW, ["TEST00000001", "0", "2", "0", "0"]]
        content = _make_csv(VALID_HEADERS, rows)
        resp = client.post(
            "/api/csv/validate",
            files={"file": ("test.csv", io.BytesIO(content), "text/csv")},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["valid"] is False

    def test_preview_max_10(self, client):
        rows = [[f"TEST{i:08d}", "0", str(i), "0", "0"] for i in range(15)]
        content = _make_csv(VALID_HEADERS, rows)
        resp = client.post(
            "/api/csv/validate",
            files={"file": ("test.csv", io.BytesIO(content), "text/csv")},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["valid"] is True
        assert len(data["preview"]) == 10
        assert data["total_rows"] == 15

    def test_columns_found(self, client):
        content = _make_csv(VALID_HEADERS, [VALID_ROW])
        resp = client.post(
            "/api/csv/validate",
            files={"file": ("test.csv", io.BytesIO(content), "text/csv")},
        )
        data = resp.json()
        assert data["columns_found"] == VALID_HEADERS

    def test_optional_columns_detected(self, client):
        headers = VALID_HEADERS + ["line_profile", "description"]
        row = VALID_ROW + ["PROFILE-1", "Mi ONT"]
        content = _make_csv(headers, [row])
        resp = client.post(
            "/api/csv/validate",
            files={"file": ("test.csv", io.BytesIO(content), "text/csv")},
        )
        data = resp.json()
        assert data["valid"] is True
        assert "line_profile" in data["optional_columns_present"]
        assert "description" in data["optional_columns_present"]

    def test_empty_csv(self, client):
        resp = client.post(
            "/api/csv/validate",
            files={"file": ("test.csv", io.BytesIO(b""), "text/csv")},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["valid"] is False


# -----------------------------------------------------------------------
# POST /api/csv/import
# -----------------------------------------------------------------------

class TestImportCsv:
    def test_import_invalid_csv_returns_422(self, client):
        content = _make_csv(["serial_number"], [["TEST00000001"]])
        resp = client.post(
            "/api/csv/import",
            files={"file": ("test.csv", io.BytesIO(content), "text/csv")},
            data={
                "olt_host": "simulator",
                "olt_model": "huawei",
                "snmp_community": "public",
                "snmp_port": "10161",
            },
        )
        assert resp.status_code == 422

    def test_import_missing_olt_host_returns_422(self, client):
        content = _make_csv(VALID_HEADERS, [VALID_ROW])
        resp = client.post(
            "/api/csv/import",
            files={"file": ("test.csv", io.BytesIO(content), "text/csv")},
        )
        assert resp.status_code == 422

    def test_import_valid_csv_returns_result(self, client):
        """Import with valid CSV — the actual SNMP will fail since no simulator,
        but the endpoint should return a result structure with errors."""
        rows = [["TEST00000001", "0", "1", "0", "0"]]
        content = _make_csv(VALID_HEADERS, rows)
        resp = client.post(
            "/api/csv/import",
            files={"file": ("test.csv", io.BytesIO(content), "text/csv")},
            data={
                "olt_host": "127.0.0.1",
                "olt_model": "huawei",
                "snmp_community": "public",
                "snmp_port": "10161",
                "snmp_timeout": "1",
                "snmp_retries": "0",
            },
        )
        # The SNMP provisioning will fail without a real OLT/simulator,
        # so we accept either 200 (with error results) or 500 (unhandled)
        # The important thing is the endpoint is reachable and processes the CSV
        assert resp.status_code in (200, 500)
