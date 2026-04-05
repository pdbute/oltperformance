# Feature: olt-web-enhancements
# Properties 10, 11, 12, 13: OntStore property tests
"""
Property tests for OntStore covering:

- Property 10: Round-trip de OntStore
- Property 11: OntStore crea tablas automáticamente
- Property 12: Transiciones de estado en OntStore
- Property 13: Filtrado del OntStore

Uses Hypothesis with at least 100 iterations per property.
"""

from __future__ import annotations

import os
import sqlite3

from hypothesis import given, settings
from hypothesis import strategies as st

from olt_perf_tester.store import OntRecord, OntStore


# ---------------------------------------------------------------------------
# Strategies
# ---------------------------------------------------------------------------

_serial_st = st.text(
    alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789",
    min_size=4,
    max_size=12,
)

_olt_host_st = st.sampled_from(["10.0.0.1", "10.0.0.2", "10.0.0.3", "192.168.1.1"])

_olt_model_st = st.sampled_from(["huawei", "zte"])

_status_st = st.sampled_from(["provisioned", "deprovisioned", "reprovisioned"])

_profile_st = st.text(
    alphabet="abcdefghijklmnopqrstuvwxyz0123456789_-",
    min_size=1,
    max_size=20,
)

_vlan_st = st.integers(min_value=1, max_value=4094)


def _ont_record_st(
    olt_host: str = "10.0.0.1",
    olt_model: str = "huawei",
) -> st.SearchStrategy[OntRecord]:
    """Strategy that generates a valid OntRecord with a fixed olt_host."""
    return st.builds(
        OntRecord,
        serial_number=_serial_st,
        pon_port=st.integers(min_value=0, max_value=15),
        ont_id=st.integers(min_value=0, max_value=127),
        shelf=st.integers(min_value=0, max_value=3),
        slot=st.integers(min_value=0, max_value=15),
        line_profile=_profile_st,
        service_profile=_profile_st,
        mgmt_vlan=_vlan_st,
        mgmt_user_vlan=_vlan_st,
        hsi_vlan=_vlan_st,
        hsi_user_vlan=_vlan_st,
        olt_host=st.just(olt_host),
        olt_model=st.just(olt_model),
        provisioned_at=st.just("2025-01-01T00:00:00"),
        status=st.just("provisioned"),
    )


def _ont_records_unique_serial_st(
    olt_host: str = "10.0.0.1",
    olt_model: str = "huawei",
    min_size: int = 1,
    max_size: int = 10,
) -> st.SearchStrategy[list[OntRecord]]:
    """Strategy that generates a list of OntRecords with unique serial_numbers."""
    return st.lists(
        _ont_record_st(olt_host=olt_host, olt_model=olt_model),
        min_size=min_size,
        max_size=max_size,
    ).filter(
        lambda recs: len({r.serial_number for r in recs}) == len(recs)
    )


# ---------------------------------------------------------------------------
# Property 10 — Round-trip de OntStore
# ---------------------------------------------------------------------------


@settings(max_examples=100)
@given(records=_ont_records_unique_serial_st())
def test_property_10_round_trip_ont_store(
    records: list[OntRecord],
    tmp_path_factory,
) -> None:
    # Feature: olt-web-enhancements, Property 10: Round-trip de OntStore
    """For any list of valid OntRecords, inserting them with insert_provisioned
    and reading with get_by_serials returns records with the same field values
    and status='provisioned'.

    **Validates: Requirement 5.3**
    """
    db_path = str(tmp_path_factory.mktemp("db") / "test.db")
    store = OntStore(db_path=db_path)
    store.initialize()
    try:
        store.insert_provisioned(records)

        serials = [r.serial_number for r in records]
        retrieved = store.get_by_serials(serials, "10.0.0.1")

        assert len(retrieved) == len(records), (
            f"Expected {len(records)} records, got {len(retrieved)}"
        )

        retrieved_by_sn = {r.serial_number: r for r in retrieved}

        for original in records:
            assert original.serial_number in retrieved_by_sn, (
                f"Serial {original.serial_number} not found in retrieved records"
            )
            got = retrieved_by_sn[original.serial_number]
            assert got.pon_port == original.pon_port
            assert got.ont_id == original.ont_id
            assert got.shelf == original.shelf
            assert got.slot == original.slot
            assert got.line_profile == original.line_profile
            assert got.service_profile == original.service_profile
            assert got.mgmt_vlan == original.mgmt_vlan
            assert got.mgmt_user_vlan == original.mgmt_user_vlan
            assert got.hsi_vlan == original.hsi_vlan
            assert got.hsi_user_vlan == original.hsi_user_vlan
            assert got.olt_host == original.olt_host
            assert got.olt_model == original.olt_model
            assert got.status == "provisioned"
    finally:
        store.close()


# ---------------------------------------------------------------------------
# Property 11 — OntStore crea tablas automáticamente
# ---------------------------------------------------------------------------

_EXPECTED_COLUMNS = {
    "id",
    "serial_number",
    "pon_port",
    "ont_id",
    "shelf",
    "slot",
    "line_profile",
    "service_profile",
    "mgmt_vlan",
    "mgmt_user_vlan",
    "hsi_vlan",
    "hsi_user_vlan",
    "olt_host",
    "olt_model",
    "provisioned_at",
    "status",
}


@settings(max_examples=100)
@given(subdir=st.text(
    alphabet="abcdefghijklmnopqrstuvwxyz0123456789",
    min_size=1,
    max_size=10,
))
def test_property_11_ont_store_auto_creates_tables(
    subdir: str,
    tmp_path_factory,
) -> None:
    # Feature: olt-web-enhancements, Property 11: OntStore crea tablas automáticamente
    """For any valid temp DB path, after OntStore(path).initialize(), the DB
    file exists and contains the ont_records table with all expected columns.

    **Validates: Requirement 5.2**
    """
    base = tmp_path_factory.mktemp("db")
    db_path = str(base / subdir / "test.db")

    store = OntStore(db_path=db_path)
    store.initialize()
    try:
        # DB file must exist
        assert os.path.exists(db_path), f"DB file not created at {db_path}"

        # ont_records table must exist with all columns
        conn = sqlite3.connect(db_path)
        try:
            cursor = conn.execute("PRAGMA table_info(ont_records)")
            columns = {row[1] for row in cursor.fetchall()}
            assert columns == _EXPECTED_COLUMNS, (
                f"Missing columns: {_EXPECTED_COLUMNS - columns}, "
                f"Extra columns: {columns - _EXPECTED_COLUMNS}"
            )
        finally:
            conn.close()
    finally:
        store.close()


# ---------------------------------------------------------------------------
# Property 12 — Transiciones de estado en OntStore
# ---------------------------------------------------------------------------


@settings(max_examples=100)
@given(records=_ont_records_unique_serial_st())
def test_property_12_state_transitions_in_ont_store(
    records: list[OntRecord],
    tmp_path_factory,
) -> None:
    # Feature: olt-web-enhancements, Property 12: Transiciones de estado en OntStore
    """For any set of ONTs inserted as 'provisioned', calling update_status
    with 'deprovisioned' then 'reprovisioned' results in final status
    'reprovisioned'. Each intermediate transition is reflected correctly.

    **Validates: Requirements 5.5, 5.6**
    """
    db_path = str(tmp_path_factory.mktemp("db") / "test.db")
    store = OntStore(db_path=db_path)
    store.initialize()
    try:
        store.insert_provisioned(records)
        serials = [r.serial_number for r in records]
        olt_host = "10.0.0.1"

        # Initial state: all provisioned
        initial = store.get_by_serials(serials, olt_host)
        assert all(r.status == "provisioned" for r in initial), (
            f"Expected all provisioned, got: {[r.status for r in initial]}"
        )

        # Transition to deprovisioned
        store.update_status(serials, olt_host, "deprovisioned")
        after_deprov = store.get_by_serials(serials, olt_host)
        assert all(r.status == "deprovisioned" for r in after_deprov), (
            f"Expected all deprovisioned, got: {[r.status for r in after_deprov]}"
        )

        # Transition to reprovisioned
        store.update_status(serials, olt_host, "reprovisioned")
        after_reprov = store.get_by_serials(serials, olt_host)
        assert all(r.status == "reprovisioned" for r in after_reprov), (
            f"Expected all reprovisioned, got: {[r.status for r in after_reprov]}"
        )
    finally:
        store.close()


# ---------------------------------------------------------------------------
# Property 13 — Filtrado del OntStore
# ---------------------------------------------------------------------------


@settings(max_examples=100)
@given(
    records_h1=_ont_records_unique_serial_st(
        olt_host="10.0.0.1", olt_model="huawei", min_size=1, max_size=5,
    ),
    records_z1=_ont_records_unique_serial_st(
        olt_host="10.0.0.1", olt_model="zte", min_size=1, max_size=5,
    ),
    records_h2=_ont_records_unique_serial_st(
        olt_host="10.0.0.2", olt_model="huawei", min_size=1, max_size=5,
    ),
    filter_host=st.sampled_from([None, "10.0.0.1", "10.0.0.2"]),
    filter_model=st.sampled_from([None, "huawei", "zte"]),
    filter_status=st.sampled_from([None, "provisioned", "deprovisioned"]),
)
def test_property_13_ont_store_filtering(
    records_h1: list[OntRecord],
    records_z1: list[OntRecord],
    records_h2: list[OntRecord],
    filter_host: str | None,
    filter_model: str | None,
    filter_status: str | None,
    tmp_path_factory,
) -> None:
    # Feature: olt-web-enhancements, Property 13: Filtrado del OntStore
    """For any set of ONTs with different olt_host, olt_model, status
    combinations, list_records with filters returns only matching records
    and all matching records.

    **Validates: Requirement 5.7**
    """
    # Ensure unique serials across all groups
    all_serials = (
        [r.serial_number for r in records_h1]
        + [r.serial_number for r in records_z1]
        + [r.serial_number for r in records_h2]
    )
    if len(set(all_serials)) != len(all_serials):
        return  # skip if serials collide across groups

    db_path = str(tmp_path_factory.mktemp("db") / "test.db")
    store = OntStore(db_path=db_path)
    store.initialize()
    try:
        all_records = records_h1 + records_z1 + records_h2
        store.insert_provisioned(all_records)

        # Deprovision the h2 group to create status diversity
        h2_serials = [r.serial_number for r in records_h2]
        store.update_status(h2_serials, "10.0.0.2", "deprovisioned")

        # Build expected set: re-read all records to get current state
        all_current = store.list_records()

        # Apply filters manually to compute expected results
        expected = all_current
        if filter_host is not None:
            expected = [r for r in expected if r.olt_host == filter_host]
        if filter_model is not None:
            expected = [r for r in expected if r.olt_model == filter_model]
        if filter_status is not None:
            expected = [r for r in expected if r.status == filter_status]

        # Query with filters
        results = store.list_records(
            olt_host=filter_host,
            olt_model=filter_model,
            status=filter_status,
        )

        expected_serials = sorted(r.serial_number for r in expected)
        result_serials = sorted(r.serial_number for r in results)

        assert result_serials == expected_serials, (
            f"Filter(host={filter_host}, model={filter_model}, status={filter_status})\n"
            f"Expected serials: {expected_serials}\n"
            f"Got serials: {result_serials}"
        )
    finally:
        store.close()
