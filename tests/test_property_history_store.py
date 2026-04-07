# Feature: web-pro-enhancements
# Properties 12, 13: TestHistoryStore property tests
"""
Property tests for TestHistoryStore covering:

- Property 12: Datos de gráficos históricos
- Property 13: Filtrado de historial

Uses Hypothesis with at least 100 iterations per property.

**Validates: Requirements 7.1, 7.2, 7.3, 7.5**
"""

from __future__ import annotations

from hypothesis import given, settings
from hypothesis import strategies as st

from olt_perf_tester.web.history_store import TestHistoryRecord, TestHistoryStore


# ---------------------------------------------------------------------------
# Strategies
# ---------------------------------------------------------------------------

_mode_st = st.sampled_from(["provision", "migration"])
_olt_model_st = st.sampled_from(["huawei", "zte"])

_olt_host_st = st.tuples(
    st.integers(min_value=1, max_value=254),
    st.integers(min_value=0, max_value=255),
    st.integers(min_value=0, max_value=255),
    st.integers(min_value=1, max_value=254),
).map(lambda t: f"{t[0]}.{t[1]}.{t[2]}.{t[3]}")

# Generate timestamps as ISO-like strings with distinct values for ordering
_year_st = st.just(2024)
_month_st = st.integers(min_value=1, max_value=12)
_day_st = st.integers(min_value=1, max_value=28)
_hour_st = st.integers(min_value=0, max_value=23)
_minute_st = st.integers(min_value=0, max_value=59)

_timestamp_st = st.tuples(_year_st, _month_st, _day_st, _hour_st, _minute_st).map(
    lambda t: f"{t[0]}-{t[1]:02d}-{t[2]:02d}T{t[3]:02d}:{t[4]:02d}:00"
)

_total_onts_st = st.integers(min_value=1, max_value=500)
_success_count_st = st.integers(min_value=0, max_value=500)
_error_count_st = st.integers(min_value=0, max_value=500)
_wall_clock_st = st.floats(min_value=0.1, max_value=3600.0, allow_nan=False, allow_infinity=False)
_avg_ont_time_st = st.floats(min_value=0.1, max_value=60000.0, allow_nan=False, allow_infinity=False)
_concurrency_st = st.integers(min_value=1, max_value=32)
_config_json_st = st.just('{"key": "value"}')
_migration_window_st = st.one_of(st.none(), st.floats(min_value=0.1, max_value=3600.0, allow_nan=False, allow_infinity=False))
_console_report_st = st.text(
    alphabet="abcdefghijklmnopqrstuvwxyz0123456789 ",
    min_size=0,
    max_size=50,
)


def _history_record_st() -> st.SearchStrategy[TestHistoryRecord]:
    """Strategy that generates a valid TestHistoryRecord."""
    return st.builds(
        TestHistoryRecord,
        id=st.none(),
        timestamp=_timestamp_st,
        mode=_mode_st,
        olt_model=_olt_model_st,
        olt_host=_olt_host_st,
        total_onts=_total_onts_st,
        success_count=_success_count_st,
        error_count=_error_count_st,
        wall_clock_time_s=_wall_clock_st,
        avg_ont_time_ms=_avg_ont_time_st,
        concurrency_level=_concurrency_st,
        config_json=_config_json_st,
        migration_window_s=_migration_window_st,
        console_report=_console_report_st,
        created_at=st.just(""),
    )


# ---------------------------------------------------------------------------
# Property 12 — Datos de gráficos históricos
# ---------------------------------------------------------------------------


@settings(max_examples=100)
@given(
    records=st.lists(
        _history_record_st(),
        min_size=1,
        max_size=50,
    )
)
def test_property_12_chart_data_completeness(
    records: list[TestHistoryRecord],
    tmp_path_factory,
) -> None:
    # Feature: web-pro-enhancements, Property 12: Datos de gráficos históricos
    """For any set of N TestHistory records (1 ≤ N ≤ 50), list_recent must
    return exactly N records, each containing timestamp, avg_ont_time_ms,
    success_count, and error_count, ordered chronologically (most recent first
    by created_at).

    **Validates: Requirements 7.1, 7.2, 7.3**
    """
    db_path = str(tmp_path_factory.mktemp("db") / "test.db")
    store = TestHistoryStore(db_path=db_path)
    store.initialize()
    try:
        n = len(records)

        # Save all records
        for rec in records:
            store.save(rec)

        # Retrieve via list_recent with limit >= N
        result = store.list_recent(limit=n)

        # Must return exactly N records
        assert len(result) == n, (
            f"Expected {n} records, got {len(result)}"
        )

        # Each record must contain the required chart-data fields
        for rec in result:
            assert rec.timestamp is not None and rec.timestamp != "", (
                "Record missing timestamp"
            )
            assert rec.avg_ont_time_ms is not None, (
                "Record missing avg_ont_time_ms"
            )
            assert rec.success_count is not None, (
                "Record missing success_count"
            )
            assert rec.error_count is not None, (
                "Record missing error_count"
            )

        # Must be ordered by created_at descending (most recent first)
        created_ats = [rec.created_at for rec in result]
        assert created_ats == sorted(created_ats, reverse=True), (
            f"Records not ordered by created_at DESC: {created_ats}"
        )
    finally:
        store.close()


# ---------------------------------------------------------------------------
# Property 13 — Filtrado de historial
# ---------------------------------------------------------------------------


@settings(max_examples=100)
@given(
    records=st.lists(
        _history_record_st(),
        min_size=1,
        max_size=30,
    ),
    filter_model=st.one_of(st.none(), _olt_model_st),
    filter_mode=st.one_of(st.none(), _mode_st),
    filter_date_from=st.one_of(
        st.none(),
        st.sampled_from(["2024-01-01T00:00:00", "2024-06-01T00:00:00", "2024-09-01T00:00:00"]),
    ),
    filter_date_to=st.one_of(
        st.none(),
        st.sampled_from(["2024-06-30T23:59:59", "2024-09-30T23:59:59", "2024-12-31T23:59:59"]),
    ),
)
def test_property_13_filter_correctness(
    records: list[TestHistoryRecord],
    filter_model: str | None,
    filter_mode: str | None,
    filter_date_from: str | None,
    filter_date_to: str | None,
    tmp_path_factory,
) -> None:
    # Feature: web-pro-enhancements, Property 13: Filtrado de historial
    """For any set of TestHistory records and combination of filters
    (olt_model, mode, date_from, date_to), all returned records must satisfy
    all applied filters simultaneously, and no record satisfying the filters
    should be omitted.

    **Validates: Requirements 7.5**
    """
    db_path = str(tmp_path_factory.mktemp("db") / "test.db")
    store = TestHistoryStore(db_path=db_path)
    store.initialize()
    try:
        # Save all records and collect them with their DB-assigned data
        saved_records: list[TestHistoryRecord] = []
        for rec in records:
            saved = store.save(rec)
            saved_records.append(saved)

        # Apply filter via the store
        filtered = store.filter(
            olt_model=filter_model,
            mode=filter_mode,
            date_from=filter_date_from,
            date_to=filter_date_to,
        )

        # Compute expected matches from saved records
        def matches(rec: TestHistoryRecord) -> bool:
            if filter_model is not None and rec.olt_model != filter_model:
                return False
            if filter_mode is not None and rec.mode != filter_mode:
                return False
            if filter_date_from is not None and rec.timestamp < filter_date_from:
                return False
            if filter_date_to is not None and rec.timestamp > filter_date_to:
                return False
            return True

        expected_ids = {r.id for r in saved_records if matches(r)}
        actual_ids = {r.id for r in filtered}

        # All returned records must satisfy all filters (no false positives)
        for rec in filtered:
            assert matches(rec), (
                f"Record id={rec.id} does not match filters: "
                f"model={filter_model}, mode={filter_mode}, "
                f"date_from={filter_date_from}, date_to={filter_date_to}. "
                f"Record: model={rec.olt_model}, mode={rec.mode}, ts={rec.timestamp}"
            )

        # No matching record should be omitted (no false negatives)
        assert expected_ids == actual_ids, (
            f"Filter missed records. Expected IDs: {expected_ids}, Got: {actual_ids}. "
            f"Missing: {expected_ids - actual_ids}, Extra: {actual_ids - expected_ids}"
        )
    finally:
        store.close()
