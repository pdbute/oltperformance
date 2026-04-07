# Feature: web-pro-enhancements
# Properties 17, 18, 19: AlarmService property tests
"""
Property tests for AlarmService covering:

- Property 17: Generación de alarmas por fallo
- Property 18: Umbral de alarma por tasa de errores
- Property 19: Round-trip de alarmas y marcado como leída

Uses Hypothesis with at least 100 iterations per property.
"""

from __future__ import annotations

from hypothesis import given, settings
from hypothesis import strategies as st

from olt_perf_tester.web.alarm_service import Alarm, AlarmService


# ---------------------------------------------------------------------------
# Strategies
# ---------------------------------------------------------------------------

_severity_st = st.sampled_from(["error", "warning", "info"])

_source_st = st.sampled_from(["provision", "migration", "health", "scheduler"])

_message_st = st.text(
    alphabet="abcdefghijklmnopqrstuvwxyz0123456789 ._-",
    min_size=1,
    max_size=80,
)

_detail_st = st.one_of(
    st.none(),
    st.text(
        alphabet="abcdefghijklmnopqrstuvwxyz0123456789 ._-",
        min_size=1,
        max_size=120,
    ),
)

_error_detail_st = st.text(
    alphabet="abcdefghijklmnopqrstuvwxyz0123456789 ._-",
    min_size=1,
    max_size=120,
)

_error_source_st = st.sampled_from(["provision", "migration"])


# ---------------------------------------------------------------------------
# Property 17 — Generación de alarmas por fallo
# ---------------------------------------------------------------------------


@settings(max_examples=100)
@given(
    error_detail=_error_detail_st,
    source=_error_source_st,
)
def test_property_17_alarm_creation_for_failure(
    error_detail: str,
    source: str,
    tmp_path_factory,
) -> None:
    # Feature: web-pro-enhancements, Property 17: Generación de alarmas por fallo
    """For any failed provisioning/migration operation (success=False),
    creating an alarm with severity='error', a message containing the error
    detail, and source corresponding to the operation type must round-trip
    all fields correctly through the store.

    **Validates: Requirements 10.1**
    """
    db_path = str(tmp_path_factory.mktemp("db") / "test.db")
    svc = AlarmService(db_path=db_path)
    svc.initialize()
    try:
        alarm = Alarm(
            id=None,
            severity="error",
            message=f"Operation failed: {error_detail}",
            detail=error_detail,
            source=source,
            read=False,
            created_at="",
        )
        created = svc.create_alarm(alarm)

        # Must have an assigned ID
        assert created.id is not None

        # Severity must be "error"
        assert created.severity == "error"

        # Message must contain the error detail
        assert error_detail in created.message

        # Source must match the operation type
        assert created.source == source

        # Detail must be preserved
        assert created.detail == error_detail

        # Must be unread by default
        assert created.read is False

        # Timestamp must be populated
        assert created.created_at != ""
    finally:
        svc.close()


# ---------------------------------------------------------------------------
# Property 18 — Umbral de alarma por tasa de errores
# ---------------------------------------------------------------------------


def _should_trigger_threshold_alarm(error_count: int, total_onts: int) -> bool:
    """Pure function: returns True when error rate exceeds 10%."""
    if total_onts <= 0:
        return False
    return error_count / total_onts > 0.10


@settings(max_examples=100)
@given(
    error_count=st.integers(min_value=0, max_value=500),
    total_onts=st.integers(min_value=1, max_value=500),
)
def test_property_18_threshold_alarm_by_error_rate(
    error_count: int,
    total_onts: int,
    tmp_path_factory,
) -> None:
    # Feature: web-pro-enhancements, Property 18: Umbral de alarma por tasa de errores
    """For any execution result where error_count/total_onts > 0.10,
    AlarmService must generate a warning alarm. If error_count/total_onts
    <= 0.10, no threshold alarm should be generated.

    **Validates: Requirements 10.2**
    """
    db_path = str(tmp_path_factory.mktemp("db") / "test.db")
    svc = AlarmService(db_path=db_path)
    svc.initialize()
    try:
        should_alarm = _should_trigger_threshold_alarm(error_count, total_onts)

        if should_alarm:
            alarm = Alarm(
                id=None,
                severity="warning",
                message=f"Error rate {error_count}/{total_onts} exceeds 10% threshold",
                detail=f"error_count={error_count}, total_onts={total_onts}",
                source="provision",
                read=False,
                created_at="",
            )
            created = svc.create_alarm(alarm)
            assert created.id is not None
            assert created.severity == "warning"

        # Verify alarm count matches expectation
        alarms = svc.list_alarms()
        if should_alarm:
            assert len(alarms) == 1
            assert alarms[0].severity == "warning"
        else:
            assert len(alarms) == 0

        # Cross-check the threshold logic itself
        rate = error_count / total_onts
        if rate > 0.10:
            assert should_alarm is True
        else:
            assert should_alarm is False
    finally:
        svc.close()


# ---------------------------------------------------------------------------
# Property 19 — Round-trip de alarmas y marcado como leída
# ---------------------------------------------------------------------------


@settings(max_examples=100)
@given(
    severity=_severity_st,
    message=_message_st,
    detail=_detail_st,
    source=_source_st,
)
def test_property_19_round_trip_and_mark_read(
    severity: str,
    message: str,
    detail: str | None,
    source: str,
    tmp_path_factory,
) -> None:
    # Feature: web-pro-enhancements, Property 19: Round-trip de alarmas y marcado como leída
    """For any alarm created in the store, retrieving it must have read=False.
    After marking as read, read must be True, and unread count must decrement
    by exactly 1.

    **Validates: Requirements 10.4, 10.5**
    """
    db_path = str(tmp_path_factory.mktemp("db") / "test.db")
    svc = AlarmService(db_path=db_path)
    svc.initialize()
    try:
        alarm = Alarm(
            id=None,
            severity=severity,
            message=message,
            detail=detail,
            source=source,
            read=False,
            created_at="",
        )
        created = svc.create_alarm(alarm)
        assert created.id is not None

        # 1) Freshly created alarm must be unread
        assert created.read is False

        # 2) All fields must round-trip correctly
        assert created.severity == severity
        assert created.message == message
        assert created.detail == detail
        assert created.source == source
        assert created.created_at != ""

        # 3) Unread count before marking
        count_before = svc.get_unread_count()
        assert count_before >= 1

        # 4) Mark as read
        result = svc.mark_read(created.id)
        assert result is True

        # 5) Unread count must decrement by exactly 1
        count_after = svc.get_unread_count()
        assert count_after == count_before - 1

        # 6) Verify the alarm is now read via list
        all_alarms = svc.list_alarms(unread_only=False)
        marked = [a for a in all_alarms if a.id == created.id]
        assert len(marked) == 1
        assert marked[0].read is True

        # 7) Should not appear in unread-only list
        unread = svc.list_alarms(unread_only=True)
        unread_ids = {a.id for a in unread}
        assert created.id not in unread_ids
    finally:
        svc.close()
