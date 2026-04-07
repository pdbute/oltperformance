# Feature: web-pro-enhancements
# Property 16: Aislamiento de fallos multi-OLT
"""
Property tests for multi-OLT parallel testing covering:

- Property 16: Aislamiento de fallos multi-OLT

For any set of N OLTs (N >= 2) where one or more OLTs fail during the test,
the final result must contain exactly N entries (one per OLT), successful OLTs
must have complete results, and failed OLTs must have the error reported
without affecting the results of the others.

Uses Hypothesis with at least 100 iterations.

**Validates: Requirements 9.2, 9.4, 9.5**
"""

from __future__ import annotations

import threading
from unittest.mock import MagicMock, patch

from hypothesis import given, settings
from hypothesis import strategies as st

import olt_perf_tester.web.multi_olt_routes as multi_mod
from olt_perf_tester.config import TestConfig
from olt_perf_tester.events import EventEmitter
from olt_perf_tester.web.multi_olt_routes import (
    OLTTestState,
    OLTTestStatus,
    _run_single_olt_test,
    reset_multi_olt_state,
)


# ---------------------------------------------------------------------------
# Strategies
# ---------------------------------------------------------------------------

_olt_model_st = st.sampled_from(["huawei", "zte"])

_ip_st = st.builds(
    lambda a, b, c, d: f"{a}.{b}.{c}.{d}",
    a=st.integers(min_value=1, max_value=254),
    b=st.integers(min_value=0, max_value=255),
    c=st.integers(min_value=0, max_value=255),
    d=st.integers(min_value=1, max_value=254),
)

_error_message_st = st.text(
    alphabet="abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 _-:.",
    min_size=1,
    max_size=80,
)

_olt_name_st = st.text(
    alphabet="abcdefghijklmnopqrstuvwxyz0123456789-",
    min_size=1,
    max_size=20,
)


def _olt_entry_st():
    """Strategy for a single OLT entry: (name, ip, model, should_fail, error_msg)."""
    return st.tuples(
        _olt_name_st,
        _ip_st,
        _olt_model_st,
        st.booleans(),          # should_fail
        _error_message_st,      # error message (used only when should_fail=True)
    )


# ---------------------------------------------------------------------------
# Property 16 — Aislamiento de fallos multi-OLT
# ---------------------------------------------------------------------------


@settings(max_examples=100)
@given(
    olt_entries=st.lists(_olt_entry_st(), min_size=2, max_size=6),
)
def test_property_16_multi_olt_fault_isolation(
    olt_entries,
) -> None:
    # Feature: web-pro-enhancements, Property 16: Aislamiento de fallos multi-OLT
    """For any set of N OLTs (N >= 2) where one or more OLTs fail during the
    test, the final result must contain exactly N entries (one per OLT),
    successful OLTs must have complete results, and failed OLTs must have the
    error reported without affecting the results of the others.

    **Validates: Requirements 9.2, 9.4, 9.5**
    """
    n = len(olt_entries)

    # Ensure at least one OLT fails
    has_any_fail = any(entry[3] for entry in olt_entries)
    if not has_any_fail:
        name, ip, model, _, err = olt_entries[0]
        olt_entries[0] = (name, ip, model, True, err)

    # Reset module state — this replaces the module-level dict
    reset_multi_olt_state()

    # Build config list with unique integer IDs
    olt_configs = []
    for idx, (name, ip, model, should_fail, err_msg) in enumerate(olt_entries):
        olt_id = idx + 1
        olt_configs.append((olt_id, name, ip, model, should_fail, err_msg))

    # Access the module-level dict through the module reference (not a stale import)
    results_dict = multi_mod._multi_olt_results

    # Initialize per-OLT state (mimics what the endpoint does)
    with multi_mod._multi_olt_lock:
        results_dict.clear()
        for olt_id, name, ip, model, should_fail, err_msg in olt_configs:
            results_dict[olt_id] = OLTTestState(
                olt_id=olt_id,
                olt_name=name,
            )

    # Run each OLT test in its own thread (as the real code does)
    threads: list[threading.Thread] = []
    for olt_id, name, ip, model, should_fail, err_msg in olt_configs:
        config = TestConfig(
            olt_model=model,
            olt_host=ip,
            snmp_community="public",
            mode="provision",
        )
        emitter = EventEmitter()

        if should_fail:
            def make_fail_runner(oid, cfg, em, error=err_msg):
                def runner():
                    with patch(
                        "olt_perf_tester.web.multi_olt_routes.ProvisioningService"
                    ) as MockSvc:
                        MockSvc.return_value.run_test.side_effect = RuntimeError(error)
                        _run_single_olt_test(oid, cfg, em)
                return runner
            target = make_fail_runner(olt_id, config, emitter)
        else:
            def make_success_runner(oid, cfg, em):
                def runner():
                    mock_result = MagicMock()
                    mock_result.results = [MagicMock()]
                    mock_result.success_count = 1
                    mock_result.error_count = 0
                    mock_result.wall_clock_time_s = 0.5
                    mock_result.avg_ont_time_ms = 10.0
                    mock_result.concurrency_level = 1
                    with patch(
                        "olt_perf_tester.web.multi_olt_routes.ProvisioningService"
                    ) as MockSvc:
                        MockSvc.return_value.run_test.return_value = mock_result
                        _run_single_olt_test(oid, cfg, em)
                return runner
            target = make_success_runner(olt_id, config, emitter)

        t = threading.Thread(target=target, daemon=True)
        threads.append(t)

    # Start all threads
    for t in threads:
        t.start()

    # Wait for all to finish
    for t in threads:
        t.join(timeout=10)

    # Re-read the module-level dict (in case reset_multi_olt_state replaced it)
    results_dict = multi_mod._multi_olt_results

    # --- Assertions ---

    # 1. Exactly N entries in results
    assert len(results_dict) == n, (
        f"Expected {n} entries, got {len(results_dict)}"
    )

    # 2. Each OLT has an entry and is in a terminal state
    for olt_id, name, ip, model, should_fail, err_msg in olt_configs:
        state = results_dict.get(olt_id)
        assert state is not None, f"Missing result for OLT {olt_id}"
        assert state.status in (OLTTestStatus.COMPLETED, OLTTestStatus.FAILED), (
            f"OLT {olt_id} in non-terminal status: {state.status}"
        )

        if should_fail:
            # Failed OLTs must report the error
            assert state.status == OLTTestStatus.FAILED, (
                f"OLT {olt_id} should have failed but status is {state.status}"
            )
            assert state.error is not None and len(state.error) > 0, (
                f"OLT {olt_id} failed but has no error message"
            )
            assert state.error == err_msg, (
                f"OLT {olt_id} error mismatch: expected '{err_msg}', got '{state.error}'"
            )
        else:
            # Successful OLTs must have complete results
            assert state.status == OLTTestStatus.COMPLETED, (
                f"OLT {olt_id} should have completed but status is {state.status}"
            )
            assert state.result is not None, (
                f"OLT {olt_id} completed but has no result"
            )
            assert state.error is None, (
                f"OLT {olt_id} completed but has error: {state.error}"
            )

    # 3. Verify isolation: successful OLTs are unaffected by failures
    successful_olts = [
        (olt_id, name) for olt_id, name, ip, model, sf, em in olt_configs if not sf
    ]
    failed_olts = [
        (olt_id, name) for olt_id, name, ip, model, sf, em in olt_configs if sf
    ]

    for olt_id, name in successful_olts:
        state = results_dict[olt_id]
        assert state.status == OLTTestStatus.COMPLETED, (
            f"Successful OLT {olt_id} ({name}) was affected by failures"
        )
        assert state.result is not None, (
            f"Successful OLT {olt_id} ({name}) lost its result due to other failures"
        )

    for olt_id, name in failed_olts:
        state = results_dict[olt_id]
        assert state.status == OLTTestStatus.FAILED, (
            f"Failed OLT {olt_id} ({name}) not properly marked as failed"
        )

    # Cleanup
    reset_multi_olt_state()
