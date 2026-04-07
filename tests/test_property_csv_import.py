# Feature: web-pro-enhancements
"""
Property-based tests for CSVImportService.

Properties tested:
- Property 7: Validación de columnas CSV
- Property 8: Vista previa CSV
- Property 9: Validación de filas CSV
- Property 10: Valores por defecto CSV

Uses Hypothesis with @settings(max_examples=100).
"""

from __future__ import annotations

from hypothesis import given, settings, assume
from hypothesis import strategies as st

from olt_perf_tester.web.csv_import import (
    CSVImportService,
    REQUIRED_COLUMNS,
    OPTIONAL_COLUMNS,
)
from olt_perf_tester.config import TestConfig


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_csv(headers: list[str], rows: list[list[str]]) -> str:
    """Build CSV content from headers and rows."""
    lines = [",".join(headers)]
    for row in rows:
        lines.append(",".join(str(v) for v in row))
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Strategies
# ---------------------------------------------------------------------------

_serial_st = st.text(
    alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789",
    min_size=4,
    max_size=16,
)

_valid_ont_id_st = st.integers(min_value=0, max_value=127)
_pon_port_st = st.integers(min_value=0, max_value=15)
_shelf_st = st.integers(min_value=0, max_value=7)
_slot_st = st.integers(min_value=0, max_value=15)


@st.composite
def _valid_row_st(draw: st.DrawFn, serial: str | None = None) -> list[str]:
    """Generate a valid CSV row with required columns."""
    s = serial if serial is not None else draw(_serial_st)
    pon = str(draw(_pon_port_st))
    ont = str(draw(_valid_ont_id_st))
    shelf = str(draw(_shelf_st))
    slot = str(draw(_slot_st))
    return [s, pon, ont, shelf, slot]



# ---------------------------------------------------------------------------
# Property 7 — Validación de columnas CSV
# ---------------------------------------------------------------------------


@st.composite
def _missing_columns_st(draw: st.DrawFn):
    """Generate a CSV with at least one required column missing but still
    having at least one column so the CSV is structurally parseable."""
    # Pick a non-empty subset of required columns to remove
    to_remove = draw(
        st.lists(
            st.sampled_from(REQUIRED_COLUMNS),
            min_size=1,
            max_size=len(REQUIRED_COLUMNS),
            unique=True,
        )
    )
    remaining = [c for c in REQUIRED_COLUMNS if c not in to_remove]
    # Optionally add some optional columns
    extras = draw(
        st.lists(st.sampled_from(OPTIONAL_COLUMNS), max_size=2, unique=True)
    )
    headers = remaining + extras
    # Ensure at least one column so CSV is parseable
    if not headers:
        extras = [draw(st.sampled_from(OPTIONAL_COLUMNS))]
        headers = extras
    # Generate 1-3 rows of dummy data
    n_rows = draw(st.integers(min_value=1, max_value=3))
    rows = []
    for _ in range(n_rows):
        rows.append([f"val{i}" for i in range(len(headers))])
    csv_content = _make_csv(headers, rows)
    return csv_content, set(to_remove)


@settings(max_examples=100)
@given(data=_missing_columns_st())
def test_property_7_missing_required_columns_detected(
    data: tuple[str, set[str]],
) -> None:
    """For any CSV content missing required columns, validation must return
    valid=False with the list of missing columns.

    **Validates: Requirements 5.1**
    """
    csv_content, expected_missing = data
    svc = CSVImportService()
    result = svc.validate(csv_content)

    assert result.valid is False, "CSV with missing required columns should be invalid"

    # All missing columns must appear in errors
    error_fields = {e["field"] for e in result.errors}
    assert expected_missing <= error_fields, (
        f"Expected missing columns {expected_missing} in errors, "
        f"got fields {error_fields}"
    )


@st.composite
def _all_required_columns_st(draw: st.DrawFn):
    """Generate a valid CSV with all required columns and unique serials."""
    n_rows = draw(st.integers(min_value=1, max_value=5))
    rows = []
    serials: set[str] = set()
    for _ in range(n_rows):
        # Ensure unique serials
        serial = draw(_serial_st)
        while serial in serials:
            serial = draw(_serial_st)
        serials.add(serial)
        row = draw(_valid_row_st(serial=serial))
        rows.append(row)
    return _make_csv(REQUIRED_COLUMNS, rows)


@settings(max_examples=100)
@given(csv_content=_all_required_columns_st())
def test_property_7_all_required_columns_pass(csv_content: str) -> None:
    """When all required columns are present with valid data, structural
    validation must pass.

    **Validates: Requirements 5.1**
    """
    svc = CSVImportService()
    result = svc.validate(csv_content)

    assert result.valid is True, (
        f"CSV with all required columns should be valid, errors: {result.errors}"
    )



# ---------------------------------------------------------------------------
# Property 8 — Vista previa CSV
# ---------------------------------------------------------------------------


@st.composite
def _valid_csv_n_rows_st(draw: st.DrawFn):
    """Generate a valid CSV with N rows (1 <= N <= 30), unique serials."""
    n_rows = draw(st.integers(min_value=1, max_value=30))
    rows = []
    serials: set[str] = set()
    for _ in range(n_rows):
        serial = draw(_serial_st)
        while serial in serials:
            serial = draw(_serial_st)
        serials.add(serial)
        row = draw(_valid_row_st(serial=serial))
        rows.append(row)
    csv_content = _make_csv(REQUIRED_COLUMNS, rows)
    return csv_content, n_rows


@settings(max_examples=100)
@given(data=_valid_csv_n_rows_st())
def test_property_8_preview_size_and_total_rows(
    data: tuple[str, int],
) -> None:
    """For any valid CSV with N rows (N>=1), preview must contain exactly
    min(10, N) rows and total_rows must equal N.

    **Validates: Requirements 5.2**
    """
    csv_content, n_rows = data
    svc = CSVImportService()
    result = svc.validate(csv_content)

    # Must be valid to check preview
    assert result.valid is True, (
        f"Expected valid CSV, got errors: {result.errors}"
    )
    expected_preview = min(10, n_rows)
    assert len(result.preview) == expected_preview, (
        f"Expected preview of {expected_preview} rows, got {len(result.preview)}"
    )
    assert result.total_rows == n_rows, (
        f"Expected total_rows={n_rows}, got {result.total_rows}"
    )



# ---------------------------------------------------------------------------
# Property 9 — Validación de filas CSV
# ---------------------------------------------------------------------------


@st.composite
def _csv_with_duplicate_serial_st(draw: st.DrawFn):
    """Generate a CSV where at least one serial_number is duplicated."""
    serial = draw(_serial_st)
    n_extra = draw(st.integers(min_value=1, max_value=3))
    rows = []
    # First row with the serial
    rows.append(draw(_valid_row_st(serial=serial)))
    # Duplicate row(s) with same serial
    for _ in range(n_extra):
        row = draw(_valid_row_st(serial=serial))
        rows.append(row)
    return _make_csv(REQUIRED_COLUMNS, rows)


@settings(max_examples=100)
@given(csv_content=_csv_with_duplicate_serial_st())
def test_property_9_duplicate_serial_detected(csv_content: str) -> None:
    """For any CSV with duplicate serial_number, validation must return
    valid=False with errors indicating the duplicate.

    **Validates: Requirements 5.4**
    """
    svc = CSVImportService()
    result = svc.validate(csv_content)

    assert result.valid is False, "CSV with duplicate serials should be invalid"
    assert any(
        "duplicado" in e["message"].lower() for e in result.errors
    ), f"Expected duplicate error, got: {result.errors}"


@st.composite
def _csv_with_invalid_ont_id_st(draw: st.DrawFn):
    """Generate a CSV where at least one ont_id is out of range 0-127."""
    invalid_ont_id = draw(
        st.one_of(
            st.integers(min_value=128, max_value=999),
            st.integers(min_value=-100, max_value=-1),
        )
    )
    serial = draw(_serial_st)
    pon = str(draw(_pon_port_st))
    shelf = str(draw(_shelf_st))
    slot = str(draw(_slot_st))
    row = [serial, pon, str(invalid_ont_id), shelf, slot]
    return _make_csv(REQUIRED_COLUMNS, [row])


@settings(max_examples=100)
@given(csv_content=_csv_with_invalid_ont_id_st())
def test_property_9_invalid_ont_id_detected(csv_content: str) -> None:
    """For any CSV with ont_id outside 0-127, validation must return
    valid=False with errors indicating the field.

    **Validates: Requirements 5.4**
    """
    svc = CSVImportService()
    result = svc.validate(csv_content)

    assert result.valid is False, "CSV with invalid ont_id should be invalid"
    assert any(
        e["field"] == "ont_id" for e in result.errors
    ), f"Expected ont_id error, got: {result.errors}"


@st.composite
def _csv_with_empty_required_field_st(draw: st.DrawFn):
    """Generate a CSV where at least one required field is empty."""
    field_to_empty = draw(st.sampled_from(REQUIRED_COLUMNS))
    serial = draw(_serial_st)
    row_values = {
        "serial_number": serial,
        "pon_port": str(draw(_pon_port_st)),
        "ont_id": str(draw(_valid_ont_id_st)),
        "shelf": str(draw(_shelf_st)),
        "slot": str(draw(_slot_st)),
    }
    row_values[field_to_empty] = ""
    row = [row_values[c] for c in REQUIRED_COLUMNS]
    return _make_csv(REQUIRED_COLUMNS, [row]), field_to_empty


@settings(max_examples=100)
@given(data=_csv_with_empty_required_field_st())
def test_property_9_empty_required_field_detected(
    data: tuple[str, str],
) -> None:
    """For any CSV with an empty required field, validation must return
    valid=False with errors indicating the empty field.

    **Validates: Requirements 5.4**
    """
    csv_content, empty_field = data
    svc = CSVImportService()
    result = svc.validate(csv_content)

    assert result.valid is False, (
        f"CSV with empty {empty_field} should be invalid"
    )
    assert any(
        e["field"] == empty_field for e in result.errors
    ), f"Expected error for field '{empty_field}', got: {result.errors}"



# ---------------------------------------------------------------------------
# Property 10 — Valores por defecto CSV
# ---------------------------------------------------------------------------


@st.composite
def _valid_csv_without_optional_columns_st(draw: st.DrawFn):
    """Generate a valid CSV with only required columns (no optional) and
    a TestConfig with random default values for optional fields."""
    n_rows = draw(st.integers(min_value=1, max_value=5))
    rows = []
    serials: set[str] = set()
    for _ in range(n_rows):
        serial = draw(_serial_st)
        while serial in serials:
            serial = draw(_serial_st)
        serials.add(serial)
        row = draw(_valid_row_st(serial=serial))
        rows.append(row)

    csv_content = _make_csv(REQUIRED_COLUMNS, rows)

    # Build a config with random defaults for optional fields
    config = TestConfig(
        olt_model="huawei",
        olt_host="10.0.0.1",
        snmp_community="public",
        line_profile=draw(st.text(
            alphabet="abcdefghijklmnopqrstuvwxyz0123456789-_",
            min_size=1, max_size=20,
        )),
        service_profile=draw(st.text(
            alphabet="abcdefghijklmnopqrstuvwxyz0123456789-_",
            min_size=1, max_size=20,
        )),
        mgmt_vlan=draw(st.integers(min_value=1, max_value=4094)),
        hsi_vlan=draw(st.integers(min_value=1, max_value=4094)),
    )

    return csv_content, config, n_rows


@settings(max_examples=100)
@given(data=_valid_csv_without_optional_columns_st())
def test_property_10_defaults_applied_for_absent_optional_columns(
    data: tuple[str, TestConfig, int],
) -> None:
    """For any valid CSV without optional columns, the generated OntParams
    must use config defaults for each absent optional field.

    **Validates: Requirements 5.6**
    """
    csv_content, config, n_rows = data
    svc = CSVImportService()

    # Validate first to ensure it's valid
    validation = svc.validate(csv_content)
    assert validation.valid is True, (
        f"Expected valid CSV, got errors: {validation.errors}"
    )

    # Build OntParams using the internal method
    import csv as csv_mod
    import io

    reader = csv_mod.DictReader(io.StringIO(csv_content))
    raw_rows = []
    for row in reader:
        normalized = {k.strip(): v.strip() if v else "" for k, v in row.items()}
        raw_rows.append(normalized)
    columns_found = [c.strip() for c in (reader.fieldnames or [])]

    params_list = svc._build_ont_params(raw_rows, columns_found, config)

    assert len(params_list) == n_rows, (
        f"Expected {n_rows} OntParams, got {len(params_list)}"
    )

    for params in params_list:
        # Optional columns not in CSV → must use config defaults
        assert params.line_profile == config.line_profile, (
            f"Expected line_profile='{config.line_profile}', "
            f"got '{params.line_profile}'"
        )
        assert params.service_profile == config.service_profile, (
            f"Expected service_profile='{config.service_profile}', "
            f"got '{params.service_profile}'"
        )
        assert params.mgmt_vlan == config.mgmt_vlan, (
            f"Expected mgmt_vlan={config.mgmt_vlan}, "
            f"got {params.mgmt_vlan}"
        )
        assert params.hsi_vlan == config.hsi_vlan, (
            f"Expected hsi_vlan={config.hsi_vlan}, "
            f"got {params.hsi_vlan}"
        )
