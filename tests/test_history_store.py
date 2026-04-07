"""Unit tests for TestHistoryStore."""

from __future__ import annotations

import sqlite3

import pytest

from olt_perf_tester.web.history_store import TestHistoryRecord, TestHistoryStore


def _make_record(**overrides) -> TestHistoryRecord:
    defaults = dict(
        id=None,
        timestamp="2024-06-15T10:30:00",
        mode="provision",
        olt_model="huawei",
        olt_host="192.168.1.1",
        total_onts=100,
        success_count=95,
        error_count=5,
        wall_clock_time_s=120.5,
        avg_ont_time_ms=1205.0,
        concurrency_level=4,
        config_json='{"key": "value"}',
        migration_window_s=None,
        console_report="Test completed",
        created_at="",
    )
    defaults.update(overrides)
    return TestHistoryRecord(**defaults)


@pytest.fixture()
def store(tmp_path):
    db_path = str(tmp_path / "test.db")
    s = TestHistoryStore(db_path=db_path)
    s.initialize()
    yield s
    s.close()


class TestSaveAndRetrieve:
    def test_save_returns_record_with_id(self, store):
        record = _make_record()
        saved = store.save(record)
        assert saved.id is not None
        assert saved.mode == "provision"
        assert saved.olt_model == "huawei"
        assert saved.total_onts == 100
        assert saved.success_count == 95
        assert saved.error_count == 5

    def test_get_by_id(self, store):
        saved = store.save(_make_record())
        fetched = store.get_by_id(saved.id)
        assert fetched is not None
        assert fetched.id == saved.id
        assert fetched.timestamp == saved.timestamp
        assert fetched.config_json == saved.config_json

    def test_get_by_id_not_found(self, store):
        assert store.get_by_id(9999) is None

    def test_round_trip_all_fields(self, store):
        record = _make_record(
            timestamp="2024-06-15T12:00:00",
            mode="migration",
            olt_model="zte",
            olt_host="10.0.0.1",
            total_onts=50,
            success_count=48,
            error_count=2,
            wall_clock_time_s=60.0,
            avg_ont_time_ms=1200.0,
            concurrency_level=8,
            config_json='{"concurrency": 8}',
            migration_window_s=45.5,
            console_report="Migration done",
        )
        saved = store.save(record)
        fetched = store.get_by_id(saved.id)
        assert fetched.timestamp == "2024-06-15T12:00:00"
        assert fetched.mode == "migration"
        assert fetched.olt_model == "zte"
        assert fetched.olt_host == "10.0.0.1"
        assert fetched.total_onts == 50
        assert fetched.success_count == 48
        assert fetched.error_count == 2
        assert fetched.wall_clock_time_s == 60.0
        assert fetched.avg_ont_time_ms == 1200.0
        assert fetched.concurrency_level == 8
        assert fetched.config_json == '{"concurrency": 8}'
        assert fetched.migration_window_s == 45.5
        assert fetched.console_report == "Migration done"
        assert fetched.created_at != ""

    def test_migration_window_nullable(self, store):
        saved = store.save(_make_record(migration_window_s=None))
        fetched = store.get_by_id(saved.id)
        assert fetched.migration_window_s is None

    def test_console_report_nullable(self, store):
        saved = store.save(_make_record(console_report=None))
        fetched = store.get_by_id(saved.id)
        # _row_to_record coalesces None to ""
        assert fetched.console_report == ""


class TestListRecent:
    def test_empty(self, store):
        assert store.list_recent() == []

    def test_returns_most_recent(self, store):
        for i in range(5):
            store.save(_make_record(
                timestamp=f"2024-06-{15 + i:02d}T10:00:00",
                total_onts=10 + i,
            ))
        recent = store.list_recent(limit=3)
        assert len(recent) == 3

    def test_default_limit_50(self, store):
        for i in range(5):
            store.save(_make_record(timestamp=f"2024-06-{15 + i:02d}T10:00:00"))
        recent = store.list_recent()
        assert len(recent) == 5


class TestFilter:
    def test_filter_by_olt_model(self, store):
        store.save(_make_record(olt_model="huawei"))
        store.save(_make_record(olt_model="zte"))
        results = store.filter(olt_model="huawei")
        assert len(results) == 1
        assert results[0].olt_model == "huawei"

    def test_filter_by_mode(self, store):
        store.save(_make_record(mode="provision"))
        store.save(_make_record(mode="migration", migration_window_s=30.0))
        results = store.filter(mode="migration")
        assert len(results) == 1
        assert results[0].mode == "migration"

    def test_filter_by_date_range(self, store):
        store.save(_make_record(timestamp="2024-06-10T10:00:00"))
        store.save(_make_record(timestamp="2024-06-15T10:00:00"))
        store.save(_make_record(timestamp="2024-06-20T10:00:00"))
        results = store.filter(date_from="2024-06-12", date_to="2024-06-18")
        assert len(results) == 1
        assert results[0].timestamp == "2024-06-15T10:00:00"

    def test_filter_combined(self, store):
        store.save(_make_record(olt_model="huawei", mode="provision", timestamp="2024-06-15T10:00:00"))
        store.save(_make_record(olt_model="huawei", mode="migration", timestamp="2024-06-15T10:00:00", migration_window_s=30.0))
        store.save(_make_record(olt_model="zte", mode="provision", timestamp="2024-06-15T10:00:00"))
        results = store.filter(olt_model="huawei", mode="provision")
        assert len(results) == 1
        assert results[0].olt_model == "huawei"
        assert results[0].mode == "provision"

    def test_filter_no_match(self, store):
        store.save(_make_record(olt_model="huawei"))
        results = store.filter(olt_model="zte")
        assert len(results) == 0

    def test_filter_no_criteria_returns_all(self, store):
        store.save(_make_record(olt_model="huawei"))
        store.save(_make_record(olt_model="zte"))
        results = store.filter()
        assert len(results) == 2


class TestDegradedMode:
    def test_degraded_mode_on_bad_path(self):
        s = TestHistoryStore(db_path="/nonexistent/path/db.sqlite")
        s.initialize()
        assert s.list_recent() == []
        assert s.get_by_id(1) is None
        assert s.filter() == []
        with pytest.raises(RuntimeError, match="modo degradado"):
            s.save(_make_record())
