# Feature: olt-provision-performance, Property 13: Mecanismo de reintentos
"""
Propiedad 13: Mecanismo de reintentos.

Para cualquier configuración con N reintentos y una operación SNMP que falla
consistentemente, el sistema debe ejecutar exactamente N + 1 intentos
(1 original + N reintentos) antes de registrar el error final.

Además, si la operación tiene éxito en el intento K (donde K <= N+1),
solo se realizan K intentos.

**Validates: Requirements 7.4**
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from olt_perf_tester.engines.snmp_client import (
    SNMPClient,
    SNMPResponse,
    SNMPTimeoutError,
)


# --- Strategies ---

retry_count = st.integers(min_value=0, max_value=10)


# --- Tests ---


@settings(max_examples=100)
@given(n_retries=retry_count)
def test_consistent_failure_makes_n_plus_1_attempts(n_retries: int) -> None:
    """When _execute_single always fails, exactly N+1 attempts are made.

    **Validates: Requirements 7.4**
    """
    client = SNMPClient(
        host="127.0.0.1",
        port=161,
        community="public",
        timeout=1.0,
        retries=n_retries,
        retry_interval=0.0,
    )

    call_count = 0

    def mock_execute_single(*args, **kwargs):
        nonlocal call_count
        call_count += 1
        raise SNMPTimeoutError("timeout")

    client._execute_single = mock_execute_single

    with pytest.raises(SNMPTimeoutError):
        client.set([("1.3.6.1.2.1.1.1.0", 1, "integer")])

    assert call_count == n_retries + 1, (
        f"Expected {n_retries + 1} attempts for retries={n_retries}, "
        f"got {call_count}"
    )


@settings(max_examples=100)
@given(
    n_retries=retry_count,
    succeed_on=st.data(),
)
def test_success_on_attempt_k_makes_exactly_k_attempts(
    n_retries: int,
    succeed_on: st.DataObject,
) -> None:
    """If the operation succeeds on attempt K (1-indexed, K <= N+1), only K attempts are made.

    **Validates: Requirements 7.4**
    """
    max_attempts = n_retries + 1
    # K is the 1-indexed attempt number where success occurs
    k = succeed_on.draw(st.integers(min_value=1, max_value=max_attempts))

    client = SNMPClient(
        host="127.0.0.1",
        port=161,
        community="public",
        timeout=1.0,
        retries=n_retries,
        retry_interval=0.0,
    )

    call_count = 0

    def mock_execute_single(*args, **kwargs):
        nonlocal call_count
        call_count += 1
        if call_count < k:
            raise SNMPTimeoutError("timeout")
        return SNMPResponse(
            success=True,
            var_binds=[("1.3.6.1.2.1.1.1.0", 1)],
            duration_ms=10.0,
        )

    client._execute_single = mock_execute_single

    result = client.set([("1.3.6.1.2.1.1.1.0", 1, "integer")])

    assert result.success is True
    assert call_count == k, (
        f"Expected exactly {k} attempts (succeed on attempt {k} "
        f"with retries={n_retries}), got {call_count}"
    )
