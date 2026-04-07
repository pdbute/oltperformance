"""Tests unitarios para CSVImportService."""

from __future__ import annotations

import pytest

from olt_perf_tester.web.csv_import import (
    CSVImportService,
    CSVValidationResult,
    REQUIRED_COLUMNS,
    OPTIONAL_COLUMNS,
)


@pytest.fixture
def svc() -> CSVImportService:
    return CSVImportService()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_csv(headers: list[str], rows: list[list[str]]) -> str:
    """Construye contenido CSV a partir de headers y filas."""
    lines = [",".join(headers)]
    for row in rows:
        lines.append(",".join(str(v) for v in row))
    return "\n".join(lines)


VALID_HEADERS = ["serial_number", "pon_port", "ont_id", "shelf", "slot"]
VALID_ROW = ["TEST00000001", "0", "1", "0", "0"]


# ---------------------------------------------------------------------------
# validate() — columnas requeridas
# ---------------------------------------------------------------------------

class TestValidateRequiredColumns:
    def test_all_required_present(self, svc: CSVImportService):
        csv = _make_csv(VALID_HEADERS, [VALID_ROW])
        result = svc.validate(csv)
        assert result.valid is True
        assert result.total_rows == 1
        assert result.errors == []

    def test_missing_one_column(self, svc: CSVImportService):
        headers = ["serial_number", "pon_port", "ont_id", "shelf"]
        csv = _make_csv(headers, [["TEST00000001", "0", "1", "0"]])
        result = svc.validate(csv)
        assert result.valid is False
        assert any(e["field"] == "slot" for e in result.errors)

    def test_missing_multiple_columns(self, svc: CSVImportService):
        headers = ["serial_number"]
        csv = _make_csv(headers, [["TEST00000001"]])
        result = svc.validate(csv)
        assert result.valid is False
        missing_fields = {e["field"] for e in result.errors}
        assert {"pon_port", "ont_id", "shelf", "slot"} <= missing_fields

    def test_empty_csv(self, svc: CSVImportService):
        result = svc.validate("")
        assert result.valid is False


# ---------------------------------------------------------------------------
# validate() — ont_id rango 0-127
# ---------------------------------------------------------------------------

class TestValidateOntIdRange:
    def test_ont_id_zero_valid(self, svc: CSVImportService):
        row = ["TEST00000001", "0", "0", "0", "0"]
        csv = _make_csv(VALID_HEADERS, [row])
        result = svc.validate(csv)
        assert result.valid is True

    def test_ont_id_127_valid(self, svc: CSVImportService):
        row = ["TEST00000001", "0", "127", "0", "0"]
        csv = _make_csv(VALID_HEADERS, [row])
        result = svc.validate(csv)
        assert result.valid is True

    def test_ont_id_128_invalid(self, svc: CSVImportService):
        row = ["TEST00000001", "0", "128", "0", "0"]
        csv = _make_csv(VALID_HEADERS, [row])
        result = svc.validate(csv)
        assert result.valid is False
        assert any(e["field"] == "ont_id" for e in result.errors)

    def test_ont_id_negative_invalid(self, svc: CSVImportService):
        row = ["TEST00000001", "0", "-1", "0", "0"]
        csv = _make_csv(VALID_HEADERS, [row])
        result = svc.validate(csv)
        assert result.valid is False

    def test_ont_id_non_numeric(self, svc: CSVImportService):
        row = ["TEST00000001", "0", "abc", "0", "0"]
        csv = _make_csv(VALID_HEADERS, [row])
        result = svc.validate(csv)
        assert result.valid is False
        assert any("ont_id" in e["field"] for e in result.errors)


# ---------------------------------------------------------------------------
# validate() — campos vacíos
# ---------------------------------------------------------------------------

class TestValidateEmptyFields:
    def test_empty_serial_number(self, svc: CSVImportService):
        row = ["", "0", "1", "0", "0"]
        csv = _make_csv(VALID_HEADERS, [row])
        result = svc.validate(csv)
        assert result.valid is False
        assert any(
            e["field"] == "serial_number" and "vacío" in e["message"].lower()
            for e in result.errors
        )

    def test_empty_pon_port(self, svc: CSVImportService):
        row = ["TEST00000001", "", "1", "0", "0"]
        csv = _make_csv(VALID_HEADERS, [row])
        result = svc.validate(csv)
        assert result.valid is False


# ---------------------------------------------------------------------------
# validate() — duplicados
# ---------------------------------------------------------------------------

class TestValidateDuplicates:
    def test_duplicate_serial(self, svc: CSVImportService):
        rows = [
            ["TEST00000001", "0", "1", "0", "0"],
            ["TEST00000001", "0", "2", "0", "0"],
        ]
        csv = _make_csv(VALID_HEADERS, rows)
        result = svc.validate(csv)
        assert result.valid is False
        assert any("duplicado" in e["message"].lower() for e in result.errors)

    def test_unique_serials_valid(self, svc: CSVImportService):
        rows = [
            ["TEST00000001", "0", "1", "0", "0"],
            ["TEST00000002", "0", "2", "0", "0"],
        ]
        csv = _make_csv(VALID_HEADERS, rows)
        result = svc.validate(csv)
        assert result.valid is True


# ---------------------------------------------------------------------------
# validate() — vista previa
# ---------------------------------------------------------------------------

class TestValidatePreview:
    def test_preview_max_10(self, svc: CSVImportService):
        rows = [
            [f"TEST{i:08d}", "0", str(i), "0", "0"]
            for i in range(15)
        ]
        csv = _make_csv(VALID_HEADERS, rows)
        result = svc.validate(csv)
        assert len(result.preview) == 10
        assert result.total_rows == 15

    def test_preview_less_than_10(self, svc: CSVImportService):
        rows = [
            [f"TEST{i:08d}", "0", str(i), "0", "0"]
            for i in range(3)
        ]
        csv = _make_csv(VALID_HEADERS, rows)
        result = svc.validate(csv)
        assert len(result.preview) == 3
        assert result.total_rows == 3

    def test_preview_single_row(self, svc: CSVImportService):
        csv = _make_csv(VALID_HEADERS, [VALID_ROW])
        result = svc.validate(csv)
        assert len(result.preview) == 1
        assert result.total_rows == 1


# ---------------------------------------------------------------------------
# validate() — columnas opcionales
# ---------------------------------------------------------------------------

class TestValidateOptionalColumns:
    def test_optional_columns_detected(self, svc: CSVImportService):
        headers = VALID_HEADERS + ["line_profile", "description"]
        row = VALID_ROW + ["PROFILE-1", "Mi ONT"]
        csv = _make_csv(headers, [row])
        result = svc.validate(csv)
        assert result.valid is True
        assert "line_profile" in result.optional_columns_present
        assert "description" in result.optional_columns_present

    def test_no_optional_columns(self, svc: CSVImportService):
        csv = _make_csv(VALID_HEADERS, [VALID_ROW])
        result = svc.validate(csv)
        assert result.optional_columns_present == []


# ---------------------------------------------------------------------------
# validate() — columns_found
# ---------------------------------------------------------------------------

class TestValidateColumnsFound:
    def test_columns_found_matches_csv(self, svc: CSVImportService):
        csv = _make_csv(VALID_HEADERS, [VALID_ROW])
        result = svc.validate(csv)
        assert result.columns_found == VALID_HEADERS


# ---------------------------------------------------------------------------
# validate() — error row numbers
# ---------------------------------------------------------------------------

class TestValidateErrorRows:
    def test_error_row_number_is_correct(self, svc: CSVImportService):
        """Row numbers should be 1-based with header as row 1."""
        rows = [
            ["TEST00000001", "0", "1", "0", "0"],  # row 2 - valid
            ["TEST00000002", "0", "200", "0", "0"],  # row 3 - invalid ont_id
        ]
        csv = _make_csv(VALID_HEADERS, rows)
        result = svc.validate(csv)
        assert result.valid is False
        assert result.errors[0]["row"] == 3
