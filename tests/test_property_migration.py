# Feature: migration-workflow-enhancements
# Properties 9, 10, 11, 18: Migration workflow property tests
"""
Property tests for MigrationService covering:

- Property 9: Serial consistency across migration phases
- Property 10: Phase sequencing and timing
- Property 11: Migration window time calculation
- Property 18: Concurrency consistency across phases

Uses Hypothesis with at least 100 iterations per property.
"""

from __future__ import annotations

import time
from unittest.mock import MagicMock, patch

from hypothesis import given, settings
from hypothesis import strategies as st

from olt_perf_tester.config import LoggingConfig, TestConfig
from olt_perf_tester.engines.snmp_client import SNMPResponse
from olt_perf_tester.events import EventEmitter
from olt_perf_tester.models import (
    DeprovisionResult,
    MigrationReport,
    OntParams,
    OperationResult,
    ProvisionResult,
)
from olt_perf_tester.service import MigrationService, ProvisioningService


# ---------------------------------------------------------------------------
# Strategies
# ---------------------------------------------------------------------------

pon_ports_st = st.lists(
    st.integers(min_value=0, max_value=7),
    min_size=1,
    max_size=3,
    unique=True,
)

onts_per_port_st = st.integers(min_value=1, max_value=4)

concurrency_st = st.sampled_from([1, 2, 4])


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_config(
    pon_ports: list[int],
    onts_per_port: int,
    concurrency: int,
) -> TestConfig:
    return TestConfig(
        olt_model="huawei",
        olt_host="127.0.0.1",
        snmp_community="public",
        pon_ports=pon_ports,
        onts_per_port=onts_per_port,
        concurrency_level=concurrency,
        mode="migration",
        logging=LoggingConfig(log_file_path="/dev/null"),
    )


def _fake_provision(params: OntParams) -> ProvisionResult:
    """Produce a successful ProvisionResult preserving serial_number."""
    now = time.perf_counter()
    op = OperationResult(
        operation="ont_creation",
        success=True,
        start_time=now,
        end_time=now + 0.0005,
        duration_ms=0.5,
    )
    return ProvisionResult(
        pon_port=params.pon_port,
        ont_id=params.ont_id,
        serial_number=params.serial_number,
        trace_id=params.trace_id,
        operations=[op],
        total_duration_ms=0.5,
        success=True,
    )


def _fake_deprovision(params: OntParams) -> DeprovisionResult:
    """Produce a successful DeprovisionResult preserving serial_number."""
    now = time.perf_counter()
    ops = [
        OperationResult(
            operation=name,
            success=True,
            start_time=now,
            end_time=now + 0.0003,
            duration_ms=0.3,
        )
        for name in ("delete_hsi", "delete_management", "delete_ont")
    ]
    return DeprovisionResult(
        pon_port=params.pon_port,
        ont_id=params.ont_id,
        serial_number=params.serial_number,
        trace_id=params.trace_id,
        operations=ops,
        total_duration_ms=0.9,
        success=True,
    )


def _run_migration(config: TestConfig) -> MigrationReport:
    """Run a full migration with mocked SNMP, returning the MigrationReport."""
    emitter = EventEmitter()
    svc = MigrationService(config, emitter)

    mock_engine = MagicMock()
    mock_engine.provision_ont.side_effect = _fake_provision
    mock_engine.deprovision_ont.side_effect = _fake_deprovision

    with patch.object(ProvisioningService, "_create_engine", return_value=mock_engine), \
         patch.object(ProvisioningService, "_check_connectivity"):
        return svc.run_migration()


# ---------------------------------------------------------------------------
# Property 9 — Consistencia de seriales entre fases de migración
# ---------------------------------------------------------------------------

@settings(max_examples=100)
@given(
    pon_ports=pon_ports_st,
    onts_per_port=onts_per_port_st,
    concurrency=concurrency_st,
)
def test_property_9_serial_consistency_across_phases(
    pon_ports: list[int],
    onts_per_port: int,
    concurrency: int,
) -> None:
    """For any migration execution, serial numbers used in Phase 2 (deprovision)
    and Phase 3 (re-provision) must be identical to those generated in Phase 1
    (provision). Formally: set(phase1_serials) == set(phase2_serials) == set(phase3_serials).

    **Validates: Requirements 2.6, 3.6, 5.2**
    """
    config = _make_config(pon_ports, onts_per_port, concurrency)
    report = _run_migration(config)

    phase1_serials = {r.serial_number for r in report.phase1_provision.results}
    phase2_serials = {r.serial_number for r in report.phase2_deprovision.results}
    phase3_serials = {r.serial_number for r in report.phase3_reprovision.results}

    expected_count = len(pon_ports) * onts_per_port

    # All three phases must have the same number of results
    assert len(report.phase1_provision.results) == expected_count
    assert len(report.phase2_deprovision.results) == expected_count
    assert len(report.phase3_reprovision.results) == expected_count

    # Serial sets must be identical across all three phases
    assert phase1_serials == phase2_serials, (
        f"Phase 1 serials != Phase 2 serials.\n"
        f"Only in P1: {phase1_serials - phase2_serials}\n"
        f"Only in P2: {phase2_serials - phase1_serials}"
    )
    assert phase1_serials == phase3_serials, (
        f"Phase 1 serials != Phase 3 serials.\n"
        f"Only in P1: {phase1_serials - phase3_serials}\n"
        f"Only in P3: {phase3_serials - phase1_serials}"
    )


# ---------------------------------------------------------------------------
# Property 10 — Secuenciación y temporización de fases de migración
# ---------------------------------------------------------------------------

@settings(max_examples=100)
@given(
    pon_ports=pon_ports_st,
    onts_per_port=onts_per_port_st,
    concurrency=concurrency_st,
)
def test_property_10_phase_sequencing_and_timing(
    pon_ports: list[int],
    onts_per_port: int,
    concurrency: int,
) -> None:
    """For any MigrationReport, the three phases must be sequential:
    phase1.end_time <= phase2.start_time and phase2.end_time <= phase3.start_time.
    Each phase must have wall_clock_time_s > 0 and phase_number equal to 1, 2, 3
    respectively.

    **Validates: Requirements 5.1, 5.3, 12.3**
    """
    config = _make_config(pon_ports, onts_per_port, concurrency)
    report = _run_migration(config)

    p1 = report.phase1_provision
    p2 = report.phase2_deprovision
    p3 = report.phase3_reprovision

    # Phase numbers must be 1, 2, 3
    assert p1.phase_number == 1, f"Phase 1 number: {p1.phase_number}"
    assert p2.phase_number == 2, f"Phase 2 number: {p2.phase_number}"
    assert p3.phase_number == 3, f"Phase 3 number: {p3.phase_number}"

    # Phases must be sequential
    assert p1.end_time <= p2.start_time, (
        f"Phase 1 end ({p1.end_time}) > Phase 2 start ({p2.start_time})"
    )
    assert p2.end_time <= p3.start_time, (
        f"Phase 2 end ({p2.end_time}) > Phase 3 start ({p3.start_time})"
    )

    # Each phase must have positive wall clock time
    assert p1.wall_clock_time_s > 0, f"Phase 1 wall_clock_time_s: {p1.wall_clock_time_s}"
    assert p2.wall_clock_time_s > 0, f"Phase 2 wall_clock_time_s: {p2.wall_clock_time_s}"
    assert p3.wall_clock_time_s > 0, f"Phase 3 wall_clock_time_s: {p3.wall_clock_time_s}"


# ---------------------------------------------------------------------------
# Property 11 — Cálculo del Tiempo de Ventana de Migración
# ---------------------------------------------------------------------------

@settings(max_examples=100)
@given(
    pon_ports=pon_ports_st,
    onts_per_port=onts_per_port_st,
    concurrency=concurrency_st,
)
def test_property_11_migration_window_time_calculation(
    pon_ports: list[int],
    onts_per_port: int,
    concurrency: int,
) -> None:
    """For any MigrationReport, migration_window_time_s must equal
    phase2_deprovision.wall_clock_time_s + phase3_reprovision.wall_clock_time_s,
    with tolerance ±0.001 seconds.

    **Validates: Requirement 5.4**
    """
    config = _make_config(pon_ports, onts_per_port, concurrency)
    report = _run_migration(config)

    expected_window = (
        report.phase2_deprovision.wall_clock_time_s
        + report.phase3_reprovision.wall_clock_time_s
    )

    assert abs(report.migration_window_time_s - expected_window) < 0.001, (
        f"migration_window_time_s={report.migration_window_time_s} != "
        f"phase2({report.phase2_deprovision.wall_clock_time_s}) + "
        f"phase3({report.phase3_reprovision.wall_clock_time_s}) = {expected_window}"
    )


# ---------------------------------------------------------------------------
# Property 18 — Concurrencia consistente entre fases de migración
# ---------------------------------------------------------------------------

@settings(max_examples=100)
@given(
    pon_ports=pon_ports_st,
    onts_per_port=onts_per_port_st,
    concurrency=concurrency_st,
)
def test_property_18_concurrency_consistency_across_phases(
    pon_ports: list[int],
    onts_per_port: int,
    concurrency: int,
) -> None:
    """For any migration execution with concurrency level N, all three phases
    must execute with the same concurrency level N. The concurrency_level field
    of MigrationReport must equal N.

    **Validates: Requirement 5.7**
    """
    config = _make_config(pon_ports, onts_per_port, concurrency)
    emitter = EventEmitter()
    svc = MigrationService(config, emitter)

    mock_engine = MagicMock()
    mock_engine.provision_ont.side_effect = _fake_provision
    mock_engine.deprovision_ont.side_effect = _fake_deprovision

    # Track the max_workers passed to ConcurrencyExecutor for each instantiation
    executor_concurrencies: list[int] = []
    original_init = None

    if concurrency > 1:
        # For concurrent execution, we need to intercept ConcurrencyExecutor
        # to verify the concurrency level passed to each phase
        from olt_perf_tester.concurrency import ConcurrencyExecutor

        real_init = ConcurrencyExecutor.__init__

        def tracking_init(self_exec, engine, max_workers, event_emitter):
            executor_concurrencies.append(max_workers)
            real_init(self_exec, engine, max_workers, event_emitter)

        with patch.object(ProvisioningService, "_create_engine", return_value=mock_engine), \
             patch.object(ProvisioningService, "_check_connectivity"), \
             patch.object(ConcurrencyExecutor, "__init__", tracking_init):
            report = svc.run_migration()

        # All ConcurrencyExecutor instances must use the same concurrency level
        assert all(c == concurrency for c in executor_concurrencies), (
            f"Expected all executors to use concurrency={concurrency}, "
            f"got: {executor_concurrencies}"
        )
        # There should be 3 executor instantiations (one per phase)
        assert len(executor_concurrencies) == 3, (
            f"Expected 3 ConcurrencyExecutor instantiations, got {len(executor_concurrencies)}"
        )
    else:
        # For sequential execution (concurrency=1), no ConcurrencyExecutor is used
        with patch.object(ProvisioningService, "_create_engine", return_value=mock_engine), \
             patch.object(ProvisioningService, "_check_connectivity"):
            report = svc.run_migration()

    # The report must reflect the configured concurrency level
    assert report.concurrency_level == concurrency, (
        f"Report concurrency_level={report.concurrency_level} != config={concurrency}"
    )
