"""Unit tests for ScheduledJobStore."""

from __future__ import annotations

import sqlite3

import pytest

from olt_perf_tester.web.scheduler import ScheduledJob, ScheduledJobStore


def _make_job(**overrides) -> ScheduledJob:
    defaults = dict(
        id=None,
        name="nightly-test",
        config_json='{"host": "10.0.0.1", "model": "huawei"}',
        schedule_type="once",
        scheduled_at="2025-01-15T22:00:00",
        cron_expression=None,
        status="pending",
        last_run_at=None,
        result_id=None,
        created_at="",
    )
    defaults.update(overrides)
    return ScheduledJob(**defaults)


@pytest.fixture()
def store(tmp_path):
    db_path = str(tmp_path / "test.db")
    s = ScheduledJobStore(db_path=db_path)
    s.initialize()
    yield s
    s.close()


class TestCreateAndRetrieve:
    def test_create_returns_job_with_id(self, store):
        job = _make_job()
        created = store.create(job)
        assert created.id is not None
        assert created.name == "nightly-test"
        assert created.config_json == '{"host": "10.0.0.1", "model": "huawei"}'
        assert created.schedule_type == "once"
        assert created.status == "pending"

    def test_get_by_id(self, store):
        created = store.create(_make_job())
        fetched = store.get_by_id(created.id)
        assert fetched is not None
        assert fetched.id == created.id
        assert fetched.name == created.name

    def test_get_by_id_not_found(self, store):
        assert store.get_by_id(9999) is None

    def test_created_at_populated(self, store):
        created = store.create(_make_job())
        assert created.created_at != ""

    def test_cron_expression_stored(self, store):
        job = _make_job(schedule_type="daily", cron_expression="0 22 * * *")
        created = store.create(job)
        fetched = store.get_by_id(created.id)
        assert fetched.cron_expression == "0 22 * * *"
        assert fetched.schedule_type == "daily"


class TestListAll:
    def test_empty(self, store):
        assert store.list_all() == []

    def test_multiple_jobs(self, store):
        store.create(_make_job(name="job-a"))
        store.create(_make_job(name="job-b"))
        jobs = store.list_all()
        assert len(jobs) == 2

    def test_returns_all_jobs(self, store):
        store.create(_make_job(name="first"))
        store.create(_make_job(name="second"))
        jobs = store.list_all()
        names = {j.name for j in jobs}
        assert names == {"first", "second"}


class TestUpdateStatus:
    def test_update_status_only(self, store):
        created = store.create(_make_job())
        updated = store.update_status(created.id, "running")
        assert updated is not None
        assert updated.status == "running"
        assert updated.last_run_at is None
        assert updated.result_id is None

    def test_update_status_with_last_run(self, store):
        created = store.create(_make_job())
        updated = store.update_status(
            created.id, "completed", last_run_at="2025-01-15T22:05:00"
        )
        assert updated.status == "completed"
        assert updated.last_run_at == "2025-01-15T22:05:00"

    def test_update_status_with_result_id(self, store):
        created = store.create(_make_job())
        updated = store.update_status(
            created.id, "completed", last_run_at="2025-01-15T22:05:00", result_id=42
        )
        assert updated.status == "completed"
        assert updated.result_id == 42

    def test_update_nonexistent_returns_none(self, store):
        result = store.update_status(9999, "running")
        assert result is None


class TestDelete:
    def test_delete_existing(self, store):
        created = store.create(_make_job())
        assert store.delete(created.id) is True
        assert store.get_by_id(created.id) is None

    def test_delete_nonexistent(self, store):
        assert store.delete(9999) is False


class TestScheduleTypeConstraint:
    def test_invalid_schedule_type_raises(self, store):
        with pytest.raises(sqlite3.IntegrityError):
            store.create(_make_job(schedule_type="monthly"))


class TestStatusConstraint:
    def test_invalid_status_raises(self, store):
        created = store.create(_make_job())
        with pytest.raises(sqlite3.IntegrityError):
            store.update_status(created.id, "cancelled")


class TestDegradedMode:
    def test_degraded_mode_on_bad_path(self):
        s = ScheduledJobStore(db_path="/nonexistent/path/db.sqlite")
        s.initialize()
        assert s.list_all() == []
        assert s.get_by_id(1) is None
        assert s.delete(1) is False
        assert s.update_status(1, "running") is None
        with pytest.raises(RuntimeError, match="modo degradado"):
            s.create(_make_job())
