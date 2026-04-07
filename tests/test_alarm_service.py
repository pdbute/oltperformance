"""Unit tests for AlarmService."""

from __future__ import annotations

import sqlite3

import pytest

from olt_perf_tester.web.alarm_service import Alarm, AlarmService


def _make_alarm(**overrides) -> Alarm:
    defaults = dict(
        id=None,
        severity="error",
        message="Provisioning failed for ONT 1",
        detail="SNMP timeout on OID 1.3.6.1.4.1.2011",
        source="provision",
        read=False,
        created_at="",
    )
    defaults.update(overrides)
    return Alarm(**defaults)


@pytest.fixture()
def service(tmp_path):
    db_path = str(tmp_path / "test.db")
    s = AlarmService(db_path=db_path)
    s.initialize()
    yield s
    s.close()


class TestCreateAlarm:
    def test_create_returns_alarm_with_id(self, service):
        alarm = _make_alarm()
        created = service.create_alarm(alarm)
        assert created.id is not None
        assert created.severity == "error"
        assert created.message == "Provisioning failed for ONT 1"
        assert created.source == "provision"

    def test_created_alarm_is_unread(self, service):
        created = service.create_alarm(_make_alarm())
        assert created.read is False

    def test_create_with_none_detail(self, service):
        created = service.create_alarm(_make_alarm(detail=None))
        assert created.detail is None

    def test_create_info_severity(self, service):
        created = service.create_alarm(_make_alarm(severity="info"))
        assert created.severity == "info"

    def test_create_warning_severity(self, service):
        created = service.create_alarm(_make_alarm(severity="warning"))
        assert created.severity == "warning"


class TestSeverityConstraint:
    def test_invalid_severity_raises(self, service):
        with pytest.raises(sqlite3.IntegrityError):
            service.create_alarm(_make_alarm(severity="critical"))


class TestListAlarms:
    def test_empty(self, service):
        assert service.list_alarms() == []

    def test_list_all(self, service):
        service.create_alarm(_make_alarm(message="alarm 1"))
        service.create_alarm(_make_alarm(message="alarm 2"))
        alarms = service.list_alarms()
        assert len(alarms) == 2

    def test_list_unread_only(self, service):
        a1 = service.create_alarm(_make_alarm(message="alarm 1"))
        service.create_alarm(_make_alarm(message="alarm 2"))
        service.mark_read(a1.id)
        unread = service.list_alarms(unread_only=True)
        assert len(unread) == 1
        assert unread[0].message == "alarm 2"

    def test_list_all_includes_read(self, service):
        a1 = service.create_alarm(_make_alarm(message="alarm 1"))
        service.create_alarm(_make_alarm(message="alarm 2"))
        service.mark_read(a1.id)
        all_alarms = service.list_alarms(unread_only=False)
        assert len(all_alarms) == 2


class TestMarkRead:
    def test_mark_read_returns_true(self, service):
        created = service.create_alarm(_make_alarm())
        assert service.mark_read(created.id) is True

    def test_mark_read_nonexistent_returns_false(self, service):
        assert service.mark_read(9999) is False

    def test_mark_already_read_returns_false(self, service):
        created = service.create_alarm(_make_alarm())
        service.mark_read(created.id)
        # Second call should return False (already read)
        assert service.mark_read(created.id) is False


class TestGetUnreadCount:
    def test_zero_when_empty(self, service):
        assert service.get_unread_count() == 0

    def test_counts_unread(self, service):
        service.create_alarm(_make_alarm(message="a1"))
        service.create_alarm(_make_alarm(message="a2"))
        service.create_alarm(_make_alarm(message="a3"))
        assert service.get_unread_count() == 3

    def test_decrements_after_mark_read(self, service):
        a1 = service.create_alarm(_make_alarm(message="a1"))
        service.create_alarm(_make_alarm(message="a2"))
        assert service.get_unread_count() == 2
        service.mark_read(a1.id)
        assert service.get_unread_count() == 1


class TestMultipleSources:
    def test_different_sources(self, service):
        for src in ("provision", "migration", "health", "scheduler"):
            service.create_alarm(_make_alarm(source=src, message=f"from {src}"))
        alarms = service.list_alarms()
        sources = {a.source for a in alarms}
        assert sources == {"provision", "migration", "health", "scheduler"}


class TestDegradedMode:
    def test_degraded_mode_on_bad_path(self):
        svc = AlarmService(db_path="/nonexistent/path/db.sqlite")
        svc.initialize()
        assert svc.list_alarms() == []
        assert svc.get_unread_count() == 0
        assert svc.mark_read(1) is False
        with pytest.raises(RuntimeError, match="modo degradado"):
            svc.create_alarm(_make_alarm())
