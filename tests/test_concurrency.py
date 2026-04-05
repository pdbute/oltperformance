"""Unit tests for ConcurrencyExecutor."""

from __future__ import annotations

import threading
import time
import uuid
from unittest.mock import MagicMock

import pytest

from olt_perf_tester.concurrency import ConcurrencyExecutor
from olt_perf_tester.events import EventEmitter
from olt_perf_tester.models import OntParams, OperationResult, ProvisionResult


def _make_ont_params(ont_id: int = 0, pon_port: int = 0, trace_id: str = "") -> OntParams:
    return OntParams(
        pon_port=pon_port,
        ont_id=ont_id,
        serial_number=f"TEST{ont_id:08d}",
        serial_hex=b"5445535430303030",
        shelf=0,
        slot=0,
        line_profile="LP",
        service_profile="SP",
        description=f"ONT-{ont_id}",
        mgmt_vlan=100,
        mgmt_user_vlan=101,
        hsi_vlan=200,
        hsi_user_vlan=201,
        traffic_profile_index=1,
        iptv_us_traffic_index=2,
        iptv_ds_traffic_index=3,
        trace_id=trace_id,
    )


def _make_provision_result(params: OntParams) -> ProvisionResult:
    return ProvisionResult(
        pon_port=params.pon_port,
        ont_id=params.ont_id,
        serial_number=params.serial_number,
        trace_id=params.trace_id,
        operations=[
            OperationResult(
                operation="ont_creation",
                success=True,
                start_time=time.perf_counter(),
                end_time=time.perf_counter(),
                duration_ms=1.0,
            )
        ],
        total_duration_ms=1.0,
        success=True,
    )


class TestConcurrencyExecutor:
    """Tests for ConcurrencyExecutor."""

    def test_returns_all_results(self):
        """execute() returns one result per ONT, no losses."""
        engine = MagicMock()
        engine.provision_ont.side_effect = lambda p: _make_provision_result(p)
        emitter = EventEmitter()
        executor = ConcurrencyExecutor(engine, max_workers=2, event_emitter=emitter)

        params_list = [_make_ont_params(ont_id=i) for i in range(5)]
        results = executor.execute(params_list)

        assert len(results) == 5
        assert all(isinstance(r, ProvisionResult) for r in results)

    def test_assigns_unique_trace_ids(self):
        """Each ONT gets a unique UUID trace_id."""
        engine = MagicMock()
        engine.provision_ont.side_effect = lambda p: _make_provision_result(p)
        emitter = EventEmitter()
        executor = ConcurrencyExecutor(engine, max_workers=2, event_emitter=emitter)

        params_list = [_make_ont_params(ont_id=i) for i in range(4)]
        results = executor.execute(params_list)

        trace_ids = {r.trace_id for r in results}
        assert len(trace_ids) == 4
        # All should be valid UUIDs
        for tid in trace_ids:
            uuid.UUID(tid)

    def test_preserves_existing_trace_id(self):
        """If trace_id is already set, it is preserved."""
        engine = MagicMock()
        engine.provision_ont.side_effect = lambda p: _make_provision_result(p)
        emitter = EventEmitter()
        executor = ConcurrencyExecutor(engine, max_workers=1, event_emitter=emitter)

        existing_id = "my-custom-trace-id"
        params_list = [_make_ont_params(ont_id=0, trace_id=existing_id)]
        results = executor.execute(params_list)

        assert results[0].trace_id == existing_id

    def test_emits_ont_start_and_complete_events(self):
        """Events ont_start and ont_complete are emitted for each ONT."""
        engine = MagicMock()
        engine.provision_ont.side_effect = lambda p: _make_provision_result(p)
        emitter = EventEmitter()
        events_log: list[tuple[str, dict]] = []
        emitter.on("ont_start", lambda d: events_log.append(("ont_start", d)))
        emitter.on("ont_complete", lambda d: events_log.append(("ont_complete", d)))

        executor = ConcurrencyExecutor(engine, max_workers=1, event_emitter=emitter)
        params_list = [_make_ont_params(ont_id=i) for i in range(2)]
        executor.execute(params_list)

        start_events = [e for e in events_log if e[0] == "ont_start"]
        complete_events = [e for e in events_log if e[0] == "ont_complete"]
        assert len(start_events) == 2
        assert len(complete_events) == 2

    def test_error_in_one_thread_does_not_cancel_others(self):
        """A failure in one ONT does not prevent others from completing."""
        call_count = 0

        def provision_side_effect(params: OntParams) -> ProvisionResult:
            nonlocal call_count
            call_count += 1
            if params.ont_id == 1:
                raise RuntimeError("Simulated failure")
            return _make_provision_result(params)

        engine = MagicMock()
        engine.provision_ont.side_effect = provision_side_effect
        emitter = EventEmitter()
        executor = ConcurrencyExecutor(engine, max_workers=2, event_emitter=emitter)

        params_list = [_make_ont_params(ont_id=i) for i in range(3)]
        results = executor.execute(params_list)

        assert len(results) == 3
        # ONT 1 should have failed
        failed = [r for r in results if r.ont_id == 1]
        assert len(failed) == 1
        assert not failed[0].success
        # Others should have succeeded
        succeeded = [r for r in results if r.ont_id != 1]
        assert all(r.success for r in succeeded)

    def test_max_workers_limits_concurrency(self):
        """No more than max_workers threads run simultaneously."""
        max_workers = 2
        active_count = 0
        peak_count = 0
        lock = threading.Lock()

        def provision_side_effect(params: OntParams) -> ProvisionResult:
            nonlocal active_count, peak_count
            with lock:
                active_count += 1
                peak_count = max(peak_count, active_count)
            time.sleep(0.05)
            with lock:
                active_count -= 1
            return _make_provision_result(params)

        engine = MagicMock()
        engine.provision_ont.side_effect = provision_side_effect
        emitter = EventEmitter()
        executor = ConcurrencyExecutor(engine, max_workers=max_workers, event_emitter=emitter)

        params_list = [_make_ont_params(ont_id=i) for i in range(6)]
        executor.execute(params_list)

        assert peak_count <= max_workers

    def test_result_data_matches_input(self):
        """Each result's pon_port, ont_id, serial_number match the input params."""
        engine = MagicMock()
        engine.provision_ont.side_effect = lambda p: _make_provision_result(p)
        emitter = EventEmitter()
        executor = ConcurrencyExecutor(engine, max_workers=3, event_emitter=emitter)

        params_list = [_make_ont_params(ont_id=i, pon_port=i % 2) for i in range(4)]
        results = executor.execute(params_list)

        result_ids = {(r.pon_port, r.ont_id, r.serial_number) for r in results}
        expected_ids = {(p.pon_port, p.ont_id, p.serial_number) for p in params_list}
        assert result_ids == expected_ids

    def test_empty_list_returns_empty(self):
        """Passing an empty list returns an empty result list."""
        engine = MagicMock()
        emitter = EventEmitter()
        executor = ConcurrencyExecutor(engine, max_workers=2, event_emitter=emitter)

        results = executor.execute([])
        assert results == []


from olt_perf_tester.models import DeprovisionResult


def _make_deprovision_result(params: OntParams) -> DeprovisionResult:
    return DeprovisionResult(
        pon_port=params.pon_port,
        ont_id=params.ont_id,
        serial_number=params.serial_number,
        trace_id=params.trace_id,
        operations=[
            OperationResult(
                operation="delete_hsi",
                success=True,
                start_time=time.perf_counter(),
                end_time=time.perf_counter(),
                duration_ms=1.0,
            )
        ],
        total_duration_ms=1.0,
        success=True,
    )


class TestConcurrencyExecutorDeprovision:
    """Tests for ConcurrencyExecutor.execute_deprovision."""

    def test_returns_all_deprovision_results(self):
        """execute_deprovision() returns one DeprovisionResult per ONT."""
        engine = MagicMock()
        engine.deprovision_ont.side_effect = lambda p: _make_deprovision_result(p)
        emitter = EventEmitter()
        executor = ConcurrencyExecutor(engine, max_workers=2, event_emitter=emitter)

        params_list = [_make_ont_params(ont_id=i) for i in range(5)]
        results = executor.execute_deprovision(params_list)

        assert len(results) == 5
        assert all(isinstance(r, DeprovisionResult) for r in results)

    def test_deprovision_assigns_unique_trace_ids(self):
        """Each ONT gets a unique UUID trace_id during deprovision."""
        engine = MagicMock()
        engine.deprovision_ont.side_effect = lambda p: _make_deprovision_result(p)
        emitter = EventEmitter()
        executor = ConcurrencyExecutor(engine, max_workers=2, event_emitter=emitter)

        params_list = [_make_ont_params(ont_id=i) for i in range(4)]
        results = executor.execute_deprovision(params_list)

        trace_ids = {r.trace_id for r in results}
        assert len(trace_ids) == 4
        for tid in trace_ids:
            uuid.UUID(tid)

    def test_deprovision_preserves_existing_trace_id(self):
        """If trace_id is already set, it is preserved during deprovision."""
        engine = MagicMock()
        engine.deprovision_ont.side_effect = lambda p: _make_deprovision_result(p)
        emitter = EventEmitter()
        executor = ConcurrencyExecutor(engine, max_workers=1, event_emitter=emitter)

        existing_id = "my-custom-deprovision-trace"
        params_list = [_make_ont_params(ont_id=0, trace_id=existing_id)]
        results = executor.execute_deprovision(params_list)

        assert results[0].trace_id == existing_id

    def test_deprovision_emits_start_and_complete_events(self):
        """Events deprovision_ont_start and deprovision_ont_complete are emitted."""
        engine = MagicMock()
        engine.deprovision_ont.side_effect = lambda p: _make_deprovision_result(p)
        emitter = EventEmitter()
        events_log: list[tuple[str, dict]] = []
        emitter.on("deprovision_ont_start", lambda d: events_log.append(("deprovision_ont_start", d)))
        emitter.on("deprovision_ont_complete", lambda d: events_log.append(("deprovision_ont_complete", d)))

        executor = ConcurrencyExecutor(engine, max_workers=1, event_emitter=emitter)
        params_list = [_make_ont_params(ont_id=i) for i in range(2)]
        executor.execute_deprovision(params_list)

        start_events = [e for e in events_log if e[0] == "deprovision_ont_start"]
        complete_events = [e for e in events_log if e[0] == "deprovision_ont_complete"]
        assert len(start_events) == 2
        assert len(complete_events) == 2

    def test_deprovision_error_does_not_cancel_others(self):
        """A failure in one ONT deprovision does not prevent others."""
        def deprovision_side_effect(params: OntParams) -> DeprovisionResult:
            if params.ont_id == 1:
                raise RuntimeError("Simulated deprovision failure")
            return _make_deprovision_result(params)

        engine = MagicMock()
        engine.deprovision_ont.side_effect = deprovision_side_effect
        emitter = EventEmitter()
        executor = ConcurrencyExecutor(engine, max_workers=2, event_emitter=emitter)

        params_list = [_make_ont_params(ont_id=i) for i in range(3)]
        results = executor.execute_deprovision(params_list)

        assert len(results) == 3
        failed = [r for r in results if r.ont_id == 1]
        assert len(failed) == 1
        assert not failed[0].success
        succeeded = [r for r in results if r.ont_id != 1]
        assert all(r.success for r in succeeded)

    def test_deprovision_result_data_matches_input(self):
        """Each deprovision result matches its input params."""
        engine = MagicMock()
        engine.deprovision_ont.side_effect = lambda p: _make_deprovision_result(p)
        emitter = EventEmitter()
        executor = ConcurrencyExecutor(engine, max_workers=3, event_emitter=emitter)

        params_list = [_make_ont_params(ont_id=i, pon_port=i % 2) for i in range(4)]
        results = executor.execute_deprovision(params_list)

        result_ids = {(r.pon_port, r.ont_id, r.serial_number) for r in results}
        expected_ids = {(p.pon_port, p.ont_id, p.serial_number) for p in params_list}
        assert result_ids == expected_ids

    def test_deprovision_empty_list_returns_empty(self):
        """Passing an empty list to execute_deprovision returns empty."""
        engine = MagicMock()
        emitter = EventEmitter()
        executor = ConcurrencyExecutor(engine, max_workers=2, event_emitter=emitter)

        results = executor.execute_deprovision([])
        assert results == []
