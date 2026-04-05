# Feature: olt-web-enhancements
# Property 8: Validación de CSV rechaza columnas faltantes
# Property 9: CSV con seriales desconocidos retorna 422
"""
Property tests for POST /api/migration/step2 endpoint covering:

- Property 8: CSV missing required columns → HTTP 422
- Property 9: CSV with unknown serial numbers → HTTP 422

Uses Hypothesis with at least 100 iterations per property.
"""

from __future__ import annotations

import io
from itertools import combinations
from unittest.mock import MagicMock, patch

from hypothesis import given, settings, assume
from hypothesis import strategies as st
from fastapi.testclient import TestClient

from olt_perf_tester.store import OntRecord
from olt_perf_tester.web.app import app

client = TestClient(app)

REQUIRED_COLUMNS = {"serial_number", "pon_port", "ont_id"}

# ---------------------------------------------------------------------------
# Strategies
# ---------------------------------------------------------------------------

# Strategy: generate a non-empty set of extra column names (not in required set)
_extra_col_name_st = st.text(
    alphabet=st.sampled_from("abcdefghijklmnopqrstuvwxyz_"),
    min_size=1,
    max_size=12,
).filter(lambda c: c not in REQUIRED_COLUMNS)

# Strategy: generate a subset of required columns that is MISSING at least one
# We enumerate all proper subsets of {serial_number, pon_port, ont_id}
_proper_subsets: list[frozenset[str]] = []
for r in range(0, len(REQUIRED_COLUMNS)):
    for combo in combinations(REQUIRED_COLUMNS, r):
        _proper_subsets.append(frozenset(combo))

_missing_columns_st = st.sampled_from(_proper_subsets)

# Strategy: generate extra columns to add alongside the incomplete required set
_extra_columns_st = st.lists(_extra_col_name_st, min_size=0, max_size=3, unique=True)

# Strategy: generate serial numbers that look realistic
_serial_st = st.text(
    alphabet=st.sampled_from("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"),
    min_size=8,
    max_size=16,
)

# Strategy: generate 1-5 unknown serial numbers
_unknown_serials_st = st.lists(_serial_st, min_size=1, max_size=5, unique=True)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _build_csv_bytes(columns: list[str], rows: list[list[str]]) -> bytes:
    """Build a CSV file as bytes from column names and row data."""
    buf = io.StringIO()
    buf.write(",".join(columns) + "\n")
    for row in rows:
        buf.write(",".join(row) + "\n")
    return buf.getvalue().encode("utf-8")


# ---------------------------------------------------------------------------
# Property 8: Validación de CSV rechaza columnas faltantes
# **Validates: Requirement 4.6**
# ---------------------------------------------------------------------------

@settings(max_examples=100)
@given(
    present_required=_missing_columns_st,
    extra_cols=_extra_columns_st,
)
def test_property_8_csv_missing_columns_returns_422(
    present_required: frozenset[str],
    extra_cols: list[str],
) -> None:
    """For any CSV that does NOT contain at least the three columns
    serial_number, pon_port, ont_id, the endpoint POST /api/migration/step2
    must return HTTP 422 with a message indicating the missing columns.

    **Validates: Requirement 4.6**
    """
    # Build column list: some (but not all) required columns + optional extras
    columns = list(present_required) + extra_cols
    # Ensure we have at least one column so the CSV is parseable
    if not columns:
        columns = ["dummy_col"]

    # Build a single data row with placeholder values
    row_data = ["val"] * len(columns)
    csv_bytes = _build_csv_bytes(columns, [row_data])

    expected_missing = REQUIRED_COLUMNS - present_required

    resp = client.post(
        "/api/migration/step2",
        files={"csv_file": ("test.csv", csv_bytes, "text/csv")},
        data={
            "olt_host": "10.0.0.1",
            "olt_model": "huawei",
            "snmp_community": "public",
        },
    )

    assert resp.status_code == 422, (
        f"Expected 422 for columns={columns}, got {resp.status_code}: {resp.text}"
    )
    detail = resp.json()["detail"]
    # Verify each missing column is mentioned in the error detail
    for col in expected_missing:
        assert col in detail, (
            f"Missing column '{col}' not mentioned in detail: {detail}"
        )


# ---------------------------------------------------------------------------
# Property 9: CSV con seriales desconocidos retorna 422
# **Validates: Requirement 4.7**
# ---------------------------------------------------------------------------

@settings(max_examples=100)
@given(
    unknown_serials=_unknown_serials_st,
)
def test_property_9_csv_unknown_serials_returns_422(
    unknown_serials: list[str],
) -> None:
    """For any valid CSV (with required columns) that contains at least one
    serial_number that doesn't exist in the ONT Store for the given olt_host,
    the endpoint must return HTTP 422 indicating the unknown serial numbers.

    **Validates: Requirement 4.7**
    """
    columns = ["serial_number", "pon_port", "ont_id"]
    rows = [[sn, "0", str(i)] for i, sn in enumerate(unknown_serials)]
    csv_bytes = _build_csv_bytes(columns, rows)

    with patch("olt_perf_tester.web.routes.OntStore") as MockStore:
        mock_instance = MagicMock()
        MockStore.return_value = mock_instance
        # Store returns empty — none of the serials are found
        mock_instance.get_by_serials.return_value = []

        resp = client.post(
            "/api/migration/step2",
            files={"csv_file": ("test.csv", csv_bytes, "text/csv")},
            data={
                "olt_host": "10.0.0.1",
                "olt_model": "huawei",
                "snmp_community": "public",
            },
        )

    assert resp.status_code == 422, (
        f"Expected 422 for unknown serials {unknown_serials}, "
        f"got {resp.status_code}: {resp.text}"
    )
    detail = resp.json()["detail"]
    # Verify each unknown serial is mentioned in the error detail
    for sn in unknown_serials:
        assert sn in detail, (
            f"Unknown serial '{sn}' not mentioned in detail: {detail}"
        )
