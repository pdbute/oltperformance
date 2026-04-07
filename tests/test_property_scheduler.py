# Feature: web-pro-enhancements
# Property 11: Round-trip de ejecuciones programadas
"""
Property tests for ScheduledJobStore covering:

- Property 11: Round-trip de ejecuciones programadas

Uses Hypothesis with at least 100 iterations.
"""

from __future__ import annotations

from hypothesis import given, settings
from hypothesis import strategies as st

from olt_perf_tester.web.scheduler import ScheduledJob, ScheduledJobStore


# ---------------------------------------------------------------------------
# Strategies
# ---------------------------------------------------------------------------

_name_st = st.text(
    alphabet="abcdefghijklmnopqrstuvwxyz0123456789-_",
    min_size=1,
    max_size=30,
)

_config_json_st = st.text(
    alphabet="abcdefghijklmnopqrstuvwxyz0123456789{}\":, ",
    min_size=2,
    max_size=200,
)

_schedule_type_st = st.sampled_from(["once", "daily", "weekly"])

# ISO 8601 datetime strings
_scheduled_at_st = st.builds(
    lambda y, mo, d, h, mi, s: (
        f"{y:04d}-{mo:02d}-{d:02d}T{h:02d}:{mi:02d}:{s:02d}"
    ),
    y=st.integers(min_value=2020, max_value=2035),
    mo=st.integers(min_value=1, max_value=12),
    d=st.integers(min_value=1, max_value=28),
    h=st.integers(min_value=0, max_value=23),
    mi=st.integers(min_value=0, max_value=59),
    s=st.integers(min_value=0, max_value=59),
)

_cron_expression_st = st.one_of(
    st.none(),
    st.just("0 22 * * *"),
    st.just("0 6 * * 1"),
    st.just("30 18 * * *"),
)


def _scheduled_job_st() -> st.SearchStrategy[ScheduledJob]:
    """Strategy that generates a valid ScheduledJob for creation."""
    return st.builds(
        ScheduledJob,
        id=st.none(),
        name=_name_st,
        config_json=_config_json_st,
        schedule_type=_schedule_type_st,
        scheduled_at=_scheduled_at_st,
        cron_expression=_cron_expression_st,
        status=st.just("pending"),
        last_run_at=st.none(),
        result_id=st.none(),
        created_at=st.just(""),
    )


# ---------------------------------------------------------------------------
# Property 11 — Round-trip de ejecuciones programadas
# ---------------------------------------------------------------------------


@settings(max_examples=100)
@given(job=_scheduled_job_st())
def test_property_11_round_trip_scheduled_job(
    job: ScheduledJob,
    tmp_path_factory,
) -> None:
    # Feature: web-pro-enhancements, Property 11: Round-trip de ejecuciones programadas
    """For any valid ScheduledJob with name, config, schedule type and start date,
    creating it in the store and retrieving it must return identical fields and
    status must be "pending".

    **Validates: Requirements 6.1**
    """
    db_path = str(tmp_path_factory.mktemp("db") / "test.db")
    store = ScheduledJobStore(db_path=db_path)
    store.initialize()
    try:
        created = store.create(job)
        assert created.id is not None, "Created job must have an ID"

        fetched = store.get_by_id(created.id)
        assert fetched is not None, f"Job with ID {created.id} not found"

        # All user-provided fields must match
        assert fetched.name == job.name
        assert fetched.config_json == job.config_json
        assert fetched.schedule_type == job.schedule_type
        assert fetched.scheduled_at == job.scheduled_at
        assert fetched.cron_expression == job.cron_expression

        # Status must be "pending" for a newly created job
        assert fetched.status == "pending"

        # last_run_at and result_id must be None for a new job
        assert fetched.last_run_at is None
        assert fetched.result_id is None

        # created_at must be populated by the DB
        assert fetched.created_at != ""
    finally:
        store.close()
