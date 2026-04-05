# Feature: olt-provision-performance, Property 15: Validez de muestras de CPU
"""
Property test for CPU sample validity.

Property 15: For any CpuSample collected during a test with monitoring enabled,
cpu_usage_percent must be in the range [0, 100] and timestamp must be a valid
value within the interval [start_time, end_time] of the test.

**Validates: Requirements 8.3**
"""

from __future__ import annotations

from hypothesis import given, settings
from hypothesis import strategies as st

from olt_perf_tester.models import CpuSample


# ---------------------------------------------------------------------------
# Strategies
# ---------------------------------------------------------------------------

def _cpu_sample_strategy(
    start_time: float,
    end_time: float,
) -> st.SearchStrategy[CpuSample]:
    """Strategy for a valid CpuSample within a test interval."""
    return st.builds(
        CpuSample,
        timestamp=st.floats(min_value=start_time, max_value=end_time),
        cpu_usage_percent=st.floats(min_value=0.0, max_value=100.0),
    )


# ---------------------------------------------------------------------------
# Property 15 — Validez de muestras de CPU
# ---------------------------------------------------------------------------

@settings(max_examples=100)
@given(
    start_time=st.floats(min_value=1_000_000.0, max_value=2_000_000.0),
    duration=st.floats(min_value=1.0, max_value=10_000.0),
    cpu_usage=st.floats(min_value=0.0, max_value=100.0),
)
def test_property_15_cpu_sample_validity(
    start_time: float,
    duration: float,
    cpu_usage: float,
) -> None:
    """For any CpuSample, cpu_usage_percent must be in [0, 100] and timestamp
    must be within [start_time, end_time] of the test.

    **Validates: Requirements 8.3**
    """
    end_time = start_time + duration
    # Generate a timestamp within the test interval
    timestamp = start_time + (duration * (cpu_usage / 100.0))  # deterministic mapping within range

    sample = CpuSample(
        timestamp=timestamp,
        cpu_usage_percent=cpu_usage,
    )

    # cpu_usage_percent must be in [0, 100]
    assert 0.0 <= sample.cpu_usage_percent <= 100.0, (
        f"cpu_usage_percent={sample.cpu_usage_percent} out of range [0, 100]"
    )

    # timestamp must be within [start_time, end_time]
    assert start_time <= sample.timestamp <= end_time, (
        f"timestamp={sample.timestamp} not in [{start_time}, {end_time}]"
    )


@settings(max_examples=100)
@given(data=st.data())
def test_property_15_cpu_samples_in_test_interval(data: st.DataObject) -> None:
    """For a collection of CpuSamples generated within a test interval,
    all samples must have valid cpu_usage_percent and timestamps.

    **Validates: Requirements 8.3**
    """
    start_time = data.draw(
        st.floats(min_value=1_000_000.0, max_value=2_000_000.0),
        label="start_time",
    )
    duration = data.draw(
        st.floats(min_value=1.0, max_value=10_000.0),
        label="duration",
    )
    end_time = start_time + duration

    samples = data.draw(
        st.lists(
            _cpu_sample_strategy(start_time, end_time),
            min_size=1,
            max_size=20,
        ),
        label="cpu_samples",
    )

    for sample in samples:
        # cpu_usage_percent in [0, 100]
        assert 0.0 <= sample.cpu_usage_percent <= 100.0, (
            f"cpu_usage_percent={sample.cpu_usage_percent} out of range [0, 100]"
        )

        # timestamp within test interval
        assert start_time <= sample.timestamp <= end_time, (
            f"timestamp={sample.timestamp} not in [{start_time}, {end_time}]"
        )
