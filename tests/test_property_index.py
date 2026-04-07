# Feature: olt-provision-performance, Property 7 & 8: Index calculations
"""
Propiedad 7: Cálculo de ifIndex para Huawei.

Para cualquier combinación válida de shelf ≥ 0, slot ≥ 0 y port ≥ 0, el cálculo de
ifIndex para Huawei debe producir un valor consistente con la fórmula estándar de
shelf/slot/port, y el resultado debe ser un entero positivo de 32 bits.

**Validates: Requirement 3.4**

Propiedad 8: Cálculo de índices para ZTE.

Para cualquier combinación válida de shelf ≥ 1, slot ≥ 1 y port ≥ 1, el cálculo de
ifIndex para ZTE debe ser igual a int("0x11" + hex(shelf)[2:].zfill(2) +
hex(slot)[2:].zfill(2) + hex(port)[2:].zfill(2), 16). Además, para cualquier
onuId ≥ 1 y srvPortId ≥ 1, el srvPortIndex debe ser igual a int("0x18" +
hex(onuId)[2:].zfill(2) + hex(srvPortId)[2:].zfill(2) + "00", 16).

**Validates: Requirements 4.4, 4.5**
"""

from hypothesis import given, settings
from hypothesis import strategies as st

from olt_perf_tester.index_calc import (
    huawei_if_index,
    zte_if_index,
    zte_srv_port_index,
)

# ---------------------------------------------------------------------------
# Strategies
# ---------------------------------------------------------------------------

hw_shelf = st.integers(min_value=0, max_value=255)
hw_slot = st.integers(min_value=0, max_value=255)
hw_port = st.integers(min_value=0, max_value=255)

zte_shelf = st.integers(min_value=1, max_value=255)
zte_slot = st.integers(min_value=1, max_value=255)
zte_port = st.integers(min_value=1, max_value=255)

onu_id = st.integers(min_value=1, max_value=255)
srv_port_id = st.integers(min_value=1, max_value=255)


# ---------------------------------------------------------------------------
# Property 7: Cálculo de ifIndex para Huawei
# **Validates: Requirement 3.4**
# ---------------------------------------------------------------------------


@settings(max_examples=100)
@given(shelf=hw_shelf, slot=hw_slot, port=hw_port)
def test_huawei_if_index_matches_formula(shelf: int, slot: int, port: int) -> None:
    """huawei_if_index must match the MA5800 GPON ifIndex formula.

    Format: 0xFA00 + byte(slot*32 + port) + 0x00

    **Validates: Requirement 3.4**
    """
    result = huawei_if_index(shelf, slot, port)
    slot_port_byte = slot * 32 + port
    expected = (0xFA << 24) | (shelf << 16) | (slot_port_byte << 8)
    assert result == expected, (
        f"huawei_if_index({shelf}, {slot}, {port}) = {result}, expected {expected}"
    )


@settings(max_examples=100)
@given(shelf=hw_shelf, slot=hw_slot, port=hw_port)
def test_huawei_if_index_is_positive_32bit(shelf: int, slot: int, port: int) -> None:
    """huawei_if_index result must be a positive 32-bit integer.

    **Validates: Requirement 3.4**
    """
    result = huawei_if_index(shelf, slot, port)
    assert result > 0, f"Expected positive, got {result}"
    assert result <= 0xFFFFFFFF, f"Expected 32-bit, got {result} ({hex(result)})"


# ---------------------------------------------------------------------------
# Property 8: Cálculo de índices para ZTE
# **Validates: Requirements 4.4, 4.5**
# ---------------------------------------------------------------------------


@settings(max_examples=100)
@given(shelf=zte_shelf, slot=zte_slot, port=zte_port)
def test_zte_if_index_matches_formula(shelf: int, slot: int, port: int) -> None:
    """zte_if_index must equal int('0x11' + hex(shelf).zfill(2) + hex(slot).zfill(2) + hex(port).zfill(2), 16).

    **Validates: Requirement 4.4**
    """
    result = zte_if_index(shelf, slot, port)
    expected = int(
        "0x11" + hex(shelf)[2:].zfill(2) + hex(slot)[2:].zfill(2) + hex(port)[2:].zfill(2),
        16,
    )
    assert result == expected, (
        f"zte_if_index({shelf}, {slot}, {port}) = {result}, expected {expected}"
    )


@settings(max_examples=100)
@given(shelf=zte_shelf, slot=zte_slot, port=zte_port)
def test_zte_if_index_is_positive_32bit(shelf: int, slot: int, port: int) -> None:
    """zte_if_index result must be a positive 32-bit integer.

    **Validates: Requirement 4.4**
    """
    result = zte_if_index(shelf, slot, port)
    assert result > 0, f"Expected positive, got {result}"
    assert result <= 0xFFFFFFFF, f"Expected 32-bit, got {result} ({hex(result)})"


@settings(max_examples=100)
@given(onu=onu_id, srv=srv_port_id)
def test_zte_srv_port_index_matches_formula(onu: int, srv: int) -> None:
    """zte_srv_port_index must equal int('0x18' + hex(onuId).zfill(2) + hex(srvPortId).zfill(2) + '00', 16).

    **Validates: Requirement 4.5**
    """
    result = zte_srv_port_index(onu, srv)
    expected = int(
        "0x18" + hex(onu)[2:].zfill(2) + hex(srv)[2:].zfill(2) + "00",
        16,
    )
    assert result == expected, (
        f"zte_srv_port_index({onu}, {srv}) = {result}, expected {expected}"
    )


@settings(max_examples=100)
@given(onu=onu_id, srv=srv_port_id)
def test_zte_srv_port_index_is_positive_32bit(onu: int, srv: int) -> None:
    """zte_srv_port_index result must be a positive 32-bit integer.

    **Validates: Requirement 4.5**
    """
    result = zte_srv_port_index(onu, srv)
    assert result > 0, f"Expected positive, got {result}"
    assert result <= 0xFFFFFFFF, f"Expected 32-bit, got {result} ({hex(result)})"
