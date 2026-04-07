"""Unit tests for SchedulerService."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock

import pytest

from olt_perf_tester.web.alarm_service import AlarmService
from olt_perf_tester.web.history_store import TestHistoryRecord, TestHistoryStore
from olt_perf_tester.web.scheduler import ScheduledJob, SchedulerService


def _make_job(**overrides) -> ScheduledJob:
    future = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()
    defaults = dict(
        id=None,
        name="nightly-test",
        config_json='{"olt_model": "huawei", "olt_host": "10.0.0.1", "snmp_community": "public"}',
        schedule_type="once",
        scheduled_at=future,
        cron_expression=None,
        status="pending",
        last_run_at=None,
        result_id=None,
        created_at="",
    )
    defaults.update(overrides)
    return ScheduledJob(**defaults)


def _make_past_job(**overrides) -> ScheduledJob:
    past = (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat()
    return _make_job(scheduled_at=past, **overrides)


def _make_history_record() -> TestHistoryRecord:
    return TestHistoryRecord(
        id=42,
        timestamp="2025-01-15T22:00:00",
        mode="provision",
        olt_model="huawei",
        olt_host="10.0.0.1",
        total_onts=10,
        success_count=10,
        error_count=0,
        wall_clock_time_s=5.0,
        avg_ont_time_ms=500.0,
        concurrency_level=1,
        config_json="{}",
        migration_window_s=None,
        console_report="",
        created_at="2025-01-15T22:00:00",
    )


@pytest.fixture()
def db_path(tmp_path):
    return str(tmp_path / "test.db")


@pytest.fixture()
def alarm_service(db_path):
    svc = AlarmService(db_path=db_path)
    svc.initialize()
    yield svc
    svc.close()


@pytest.fixture()
def history_store(db_path):
    store = TestHistoryStore(db_path=db_path)
    store.initialize()
    yield store
    store.close()


@pytest.fixture()
def service(db_path, alarm_service):
    """SchedulerService without run_test_fn (no real test execution)."""
    svc = SchedulerService(
        db_path=db_path,
        alarm_service=alarm_service,
    )
    svc.start()
    yield svc
    svc.stop()


class TestStartStop:
    def test_start_initializes_store(self, db_path):
        svc = SchedulerService(db_path=db_path)
        svc.start()
        # Should be able to list jobs (store initialized)
        assert svc.list_jobs() == []
        svc.stop()

    def test_stop_is_idempotent(self, db_path):
        svc = SchedulerService(db_path=db_path)
        svc.start()
        svc.stop()
        svc.stop()  # Should not raise

    def test_start_reschedules_pending_jobs(self, db_path, alarm_service):
        # Pre-create a pending job in the store
        svc1 = SchedulerService(db_path=db_path, alarm_service=alarm_service)
        svc1.start()
        future = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()
        svc1.add_job(_make_job(scheduled_at=future))
        svc1.stop()

        # Start a new service — it should pick up the pending job
        svc2 = SchedulerService(db_path=db_path, alarm_service=alarm_service)
        svc2.start()
        jobs = svc2.list_jobs()
        assert len(jobs) == 1
        assert jobs[0].status == "pending"
        svc2.stop()


class TestAddJob:
    def test_add_job_returns_with_id(self, service):
        job = _make_job()
        created = service.add_job(job)
        assert created.id is not None
        assert created.name == "nightly-test"
        assert created.status == "pending"

    def test_add_job_appears_in_list(self, service):
        service.add_job(_make_job(name="job-a"))
        service.add_job(_make_job(name="job-b"))
        jobs = service.list_jobs()
        assert len(jobs) == 2
        names = {j.name for j in jobs}
        assert names == {"job-a", "job-b"}

    def test_add_job_daily(self, service):
        job = _make_job(schedule_type="daily", cron_expression="0 22 * * *")
        created = service.add_job(job)
        assert created.schedule_type == "daily"
        assert created.cron_expression == "0 22 * * *"

    def test_add_job_weekly(self, service):
        job = _make_job(schedule_type="weekly", cron_expression="0 6 * * 1")
        created = service.add_job(job)
        assert created.schedule_type == "weekly"


class TestCancelJob:
    def test_cancel_pending_job(self, service):
        created = service.add_job(_make_job())
        assert service.cancel_job(created.id) is True
        assert service.list_jobs() == []

    def test_cancel_nonexistent_returns_false(self, service):
        assert service.cancel_job(9999) is False

    def test_cancel_non_pending_returns_false(self, db_path, alarm_service):
        svc = SchedulerService(db_path=db_path, alarm_service=alarm_service)
        svc.start()
        created = svc.add_job(_make_job())
        # Manually mark as completed
        svc._store.update_status(created.id, "completed")
        assert svc.cancel_job(created.id) is False
        svc.stop()


class TestListJobs:
    def test_empty_list(self, service):
        assert service.list_jobs() == []

    def test_list_returns_all(self, service):
        service.add_job(_make_job(name="a"))
        service.add_job(_make_job(name="b"))
        service.add_job(_make_job(name="c"))
        assert len(service.list_jobs()) == 3


class TestCheckMissedJobs:
    def test_past_pending_jobs_marked_missed(self, db_path, alarm_service):
        svc = SchedulerService(db_path=db_path, alarm_service=alarm_service)
        svc._store.initialize()
        # Create a job in the past directly in the store
        past = (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat()
        svc._store.create(_make_job(scheduled_at=past, name="old-job"))

        svc.check_missed_jobs()

        jobs = svc._store.list_all()
        assert len(jobs) == 1
        assert jobs[0].status == "missed"
        svc._store.close()

    def test_future_pending_jobs_not_marked(self, db_path, alarm_service):
        svc = SchedulerService(db_path=db_path, alarm_service=alarm_service)
        svc._store.initialize()
        future = (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat()
        svc._store.create(_make_job(scheduled_at=future, name="future-job"))

        svc.check_missed_jobs()

        jobs = svc._store.list_all()
        assert len(jobs) == 1
        assert jobs[0].status == "pending"
        svc._store.close()

    def test_missed_jobs_generate_alarm(self, db_path, alarm_service):
        svc = SchedulerService(db_path=db_path, alarm_service=alarm_service)
        svc._store.initialize()
        past = (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat()
        svc._store.create(_make_job(scheduled_at=past, name="missed-job"))

        svc.check_missed_jobs()

        alarms = alarm_service.list_alarms()
        assert len(alarms) == 1
        assert alarms[0].severity == "info"
        assert "missed-job" in alarms[0].message
        assert alarms[0].source == "scheduler"
        svc._store.close()

    def test_completed_jobs_not_affected(self, db_path, alarm_service):
        svc = SchedulerService(db_path=db_path, alarm_service=alarm_service)
        svc._store.initialize()
        past = (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat()
        created = svc._store.create(_make_job(scheduled_at=past))
        svc._store.update_status(created.id, "completed")

        svc.check_missed_jobs()

        job = svc._store.get_by_id(created.id)
        assert job.status == "completed"
        svc._store.close()


class TestExecuteJob:
    def test_successful_execution(self, db_path, alarm_service):
        record = _make_history_record()
        run_fn = MagicMock(return_value=record)

        svc = SchedulerService(
            db_path=db_path,
            alarm_service=alarm_service,
            run_test_fn=run_fn,
        )
        svc._store.initialize()
        created = svc._store.create(_make_job())

        svc._execute_job(created.id)

        updated = svc._store.get_by_id(created.id)
        assert updated.status == "completed"
        assert updated.result_id == 42
        assert updated.last_run_at is not None
        run_fn.assert_called_once()
        svc._store.close()

    def test_failed_execution_marks_failed(self, db_path, alarm_service):
        run_fn = MagicMock(side_effect=RuntimeError("SNMP timeout"))

        svc = SchedulerService(
            db_path=db_path,
            alarm_service=alarm_service,
            run_test_fn=run_fn,
        )
        svc._store.initialize()
        created = svc._store.create(_make_job())

        svc._execute_job(created.id)

        updated = svc._store.get_by_id(created.id)
        assert updated.status == "failed"
        assert updated.last_run_at is not None
        svc._store.close()

    def test_failed_execution_creates_alarm(self, db_path, alarm_service):
        run_fn = MagicMock(side_effect=RuntimeError("Connection refused"))

        svc = SchedulerService(
            db_path=db_path,
            alarm_service=alarm_service,
            run_test_fn=run_fn,
        )
        svc._store.initialize()
        created = svc._store.create(_make_job())

        svc._execute_job(created.id)

        alarms = alarm_service.list_alarms()
        assert len(alarms) == 1
        assert alarms[0].severity == "error"
        assert "Connection refused" in alarms[0].detail
        assert alarms[0].source == "scheduler"
        svc._store.close()

    def test_execute_nonexistent_job_noop(self, db_path):
        svc = SchedulerService(db_path=db_path)
        svc._store.initialize()
        # Should not raise
        svc._execute_job(9999)
        svc._store.close()

    def test_execute_already_completed_noop(self, db_path):
        svc = SchedulerService(db_path=db_path, run_test_fn=MagicMock())
        svc._store.initialize()
        created = svc._store.create(_make_job())
        svc._store.update_status(created.id, "completed")

        svc._execute_job(created.id)

        # run_test_fn should NOT have been called
        svc._run_test_fn.assert_not_called()
        svc._store.close()

    def test_execute_without_run_fn(self, db_path):
        """When no run_test_fn is provided, job completes with no result_id."""
        svc = SchedulerService(db_path=db_path)
        svc._store.initialize()
        created = svc._store.create(_make_job())

        svc._execute_job(created.id)

        updated = svc._store.get_by_id(created.id)
        assert updated.status == "completed"
        assert updated.result_id is None
        svc._store.close()

    def test_execute_passes_config_dict(self, db_path):
        config = {"olt_model": "huawei", "olt_host": "10.0.0.1"}
        run_fn = MagicMock(return_value=_make_history_record())

        svc = SchedulerService(db_path=db_path, run_test_fn=run_fn)
        svc._store.initialize()
        created = svc._store.create(_make_job(config_json=json.dumps(config)))

        svc._execute_job(created.id)

        run_fn.assert_called_once_with(config)
        svc._store.close()


class TestBuildTrigger:
    def test_once_trigger(self, service):
        job = _make_job(schedule_type="once")
        job = service.add_job(job)
        trigger = service._build_trigger(job)
        assert trigger is not None

    def test_daily_with_cron(self, service):
        job = _make_job(schedule_type="daily", cron_expression="0 22 * * *")
        trigger = service._build_trigger(job)
        assert trigger is not None

    def test_daily_without_cron(self, service):
        job = _make_job(schedule_type="daily")
        trigger = service._build_trigger(job)
        assert trigger is not None

    def test_weekly_with_cron(self, service):
        job = _make_job(schedule_type="weekly", cron_expression="0 6 * * 1")
        trigger = service._build_trigger(job)
        assert trigger is not None

    def test_weekly_without_cron(self, service):
        job = _make_job(schedule_type="weekly")
        trigger = service._build_trigger(job)
        assert trigger is not None

    def test_invalid_date_returns_none(self, service):
        job = _make_job(scheduled_at="not-a-date")
        trigger = service._build_trigger(job)
        assert trigger is None
