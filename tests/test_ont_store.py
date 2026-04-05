"""Unit tests for olt_perf_tester.store.OntStore."""

from __future__ import annotations

import os
import tempfile

import pytest

from olt_perf_tester.store import OntRecord, OntStore


def _make_record(**overrides) -> OntRecord:
    defaults = dict(
        serial_number="HWTC00000001",
        pon_port=0,
        ont_id=1,
        shelf=0,
        slot=1,
        line_profile="ftth",
        service_profile="hsi",
        mgmt_vlan=100,
        mgmt_user_vlan=101,
        hsi_vlan=200,
        hsi_user_vlan=201,
        olt_host="10.0.0.1",
        olt_model="huawei",
        provisioned_at="2025-01-01T00:00:00",
        status="provisioned",
    )
    defaults.update(overrides)
    return OntRecord(**defaults)


@pytest.fixture()
def store(tmp_path):
    db_path = str(tmp_path / "test.db")
    s = OntStore(db_path=db_path)
    s.initialize()
    yield s
    s.close()


# ------------------------------------------------------------------
# Task 1.1 — Initialization & degraded mode
# ------------------------------------------------------------------


class TestInitialization:
    def test_creates_db_file(self, tmp_path):
        db_path = str(tmp_path / "subdir" / "test.db")
        s = OntStore(db_path=db_path)
        s.initialize()
        assert os.path.exists(db_path)
        s.close()

    def test_wal_mode_enabled(self, store):
        row = store._conn.execute("PRAGMA journal_mode").fetchone()
        assert row[0] == "wal"

    def test_table_exists(self, store):
        rows = store._conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='ont_records'"
        ).fetchall()
        assert len(rows) == 1

    def test_degraded_mode_on_bad_path(self):
        s = OntStore(db_path="/nonexistent/path/that/cannot/be/created/test.db")
        s.initialize()
        assert s._degraded is True
        # Writes are no-op
        s.insert_provisioned([_make_record()])
        # Reads return empty
        assert s.list_records() == []
        assert s.get_by_serials(["HWTC00000001"], "10.0.0.1") == []
        s.close()


# ------------------------------------------------------------------
# Task 1.2 — CRUD operations
# ------------------------------------------------------------------


class TestInsertProvisioned:
    def test_insert_and_retrieve(self, store):
        rec = _make_record()
        store.insert_provisioned([rec])
        results = store.get_by_serials(["HWTC00000001"], "10.0.0.1")
        assert len(results) == 1
        assert results[0].serial_number == "HWTC00000001"
        assert results[0].status == "provisioned"

    def test_insert_multiple(self, store):
        recs = [
            _make_record(serial_number="HWTC00000001", ont_id=1),
            _make_record(serial_number="HWTC00000002", ont_id=2),
        ]
        store.insert_provisioned(recs)
        results = store.list_records()
        assert len(results) == 2

    def test_upsert_on_duplicate(self, store):
        rec = _make_record(status="provisioned")
        store.insert_provisioned([rec])
        rec2 = _make_record(status="provisioned", ont_id=99)
        store.insert_provisioned([rec2])
        results = store.get_by_serials(["HWTC00000001"], "10.0.0.1")
        assert len(results) == 1
        assert results[0].ont_id == 99


class TestUpdateStatus:
    def test_update_single(self, store):
        store.insert_provisioned([_make_record()])
        store.update_status(["HWTC00000001"], "10.0.0.1", "deprovisioned")
        results = store.get_by_serials(["HWTC00000001"], "10.0.0.1")
        assert results[0].status == "deprovisioned"

    def test_update_multiple(self, store):
        recs = [
            _make_record(serial_number="HWTC00000001", ont_id=1),
            _make_record(serial_number="HWTC00000002", ont_id=2),
        ]
        store.insert_provisioned(recs)
        store.update_status(["HWTC00000001", "HWTC00000002"], "10.0.0.1", "reprovisioned")
        results = store.list_records()
        assert all(r.status == "reprovisioned" for r in results)

    def test_update_nonexistent_is_noop(self, store):
        store.update_status(["DOESNOTEXIST"], "10.0.0.1", "deprovisioned")
        assert store.list_records() == []


class TestGetBySerials:
    def test_empty_serials_returns_empty(self, store):
        store.insert_provisioned([_make_record()])
        assert store.get_by_serials([], "10.0.0.1") == []

    def test_filters_by_olt_host(self, store):
        store.insert_provisioned([
            _make_record(serial_number="HWTC00000001", olt_host="10.0.0.1"),
            _make_record(serial_number="HWTC00000002", olt_host="10.0.0.2"),
        ])
        results = store.get_by_serials(["HWTC00000001", "HWTC00000002"], "10.0.0.1")
        assert len(results) == 1
        assert results[0].olt_host == "10.0.0.1"


class TestListRecords:
    def test_no_filter(self, store):
        store.insert_provisioned([
            _make_record(serial_number="A", olt_host="10.0.0.1", olt_model="huawei"),
            _make_record(serial_number="B", olt_host="10.0.0.2", olt_model="zte"),
        ])
        assert len(store.list_records()) == 2

    def test_filter_by_olt_host(self, store):
        store.insert_provisioned([
            _make_record(serial_number="A", olt_host="10.0.0.1"),
            _make_record(serial_number="B", olt_host="10.0.0.2"),
        ])
        results = store.list_records(olt_host="10.0.0.1")
        assert len(results) == 1
        assert results[0].serial_number == "A"

    def test_filter_by_model(self, store):
        store.insert_provisioned([
            _make_record(serial_number="A", olt_model="huawei"),
            _make_record(serial_number="B", olt_host="10.0.0.2", olt_model="zte"),
        ])
        results = store.list_records(olt_model="zte")
        assert len(results) == 1
        assert results[0].serial_number == "B"

    def test_filter_by_status(self, store):
        store.insert_provisioned([
            _make_record(serial_number="A"),
            _make_record(serial_number="B", olt_host="10.0.0.2"),
        ])
        store.update_status(["A"], "10.0.0.1", "deprovisioned")
        results = store.list_records(status="provisioned")
        assert len(results) == 1
        assert results[0].serial_number == "B"

    def test_combined_filters(self, store):
        store.insert_provisioned([
            _make_record(serial_number="A", olt_host="10.0.0.1", olt_model="huawei"),
            _make_record(serial_number="B", olt_host="10.0.0.1", olt_model="zte"),
            _make_record(serial_number="C", olt_host="10.0.0.2", olt_model="huawei"),
        ])
        results = store.list_records(olt_host="10.0.0.1", olt_model="huawei")
        assert len(results) == 1
        assert results[0].serial_number == "A"


class TestClose:
    def test_close_and_reopen(self, tmp_path):
        db_path = str(tmp_path / "test.db")
        s = OntStore(db_path=db_path)
        s.initialize()
        s.insert_provisioned([_make_record()])
        s.close()

        s2 = OntStore(db_path=db_path)
        s2.initialize()
        results = s2.list_records()
        assert len(results) == 1
        s2.close()
