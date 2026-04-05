# Feature: olt-provision-performance, Property 3 & 4: Serial generation and hex conversion
"""
Propiedad 3: Unicidad y formato de seriales generados.

Para cualquier prefijo de 4 caracteres ASCII y cualquier cantidad N ≥ 1, la generación
de N números de serie debe producir exactamente N cadenas únicas de 12 caracteres, donde
cada una comienza con el prefijo seguido de 8 dígitos numéricos secuenciales.

**Validates: Requirements 2.1, 2.3, 2.4**

Propiedad 4: Conversión de serial a formato hex SNMP (round-trip parcial).

Para cualquier número de serie válido de 12 caracteres ASCII, la conversión a formato
hexadecimal SNMP debe producir exactamente 16 caracteres hex, donde los primeros 8
caracteres hex son la codificación hexadecimal de los primeros 4 caracteres ASCII del
serial, y los últimos 8 caracteres hex corresponden a los últimos 8 caracteres del
serial original.

**Validates: Requirement 2.2**
"""

from hypothesis import given, settings
from hypothesis import strategies as st

from olt_perf_tester.serial_generator import SerialNumberGenerator


# ---------------------------------------------------------------------------
# Strategies
# ---------------------------------------------------------------------------

serial_prefix = st.text(
    alphabet=st.characters(whitelist_categories=("Lu",)),
    min_size=4,
    max_size=4,
)

count = st.integers(min_value=1, max_value=200)

# Valid 12-char serial: 4 ASCII uppercase letters + 8 ASCII digits
_ascii_upper = st.text(
    alphabet=st.characters(
        whitelist_categories=("Lu",),
        max_codepoint=127,
    ),
    min_size=4,
    max_size=4,
)

valid_serial = st.builds(
    lambda prefix, digits: prefix + digits,
    prefix=_ascii_upper,
    digits=st.from_regex(r"[0-9]{8}", fullmatch=True),
)


# ---------------------------------------------------------------------------
# Property 3: Unicidad y formato de seriales generados
# **Validates: Requirements 2.1, 2.3, 2.4**
# ---------------------------------------------------------------------------


@settings(max_examples=100)
@given(prefix=serial_prefix, n=count)
def test_serial_count_matches(prefix: str, n: int) -> None:
    """generate(N) returns exactly N serials.

    **Validates: Requirements 2.1**
    """
    gen = SerialNumberGenerator(prefix)
    serials = gen.generate(n)
    assert len(serials) == n


@settings(max_examples=100)
@given(prefix=serial_prefix, n=count)
def test_serial_uniqueness(prefix: str, n: int) -> None:
    """All N serials are unique.

    **Validates: Requirements 2.3**
    """
    gen = SerialNumberGenerator(prefix)
    serials = gen.generate(n)
    assert len(set(serials)) == n


@settings(max_examples=100)
@given(prefix=serial_prefix, n=count)
def test_serial_format(prefix: str, n: int) -> None:
    """Each serial is 12 chars, starts with prefix, followed by 8 digits.

    **Validates: Requirements 2.4**
    """
    gen = SerialNumberGenerator(prefix)
    serials = gen.generate(n)
    for serial in serials:
        assert len(serial) == 12, f"Expected 12 chars, got {len(serial)}: {serial!r}"
        assert serial[:4] == prefix, f"Expected prefix {prefix!r}, got {serial[:4]!r}"
        suffix = serial[4:]
        assert suffix.isdigit() and len(suffix) == 8, (
            f"Expected 8 digits after prefix, got {suffix!r}"
        )


# ---------------------------------------------------------------------------
# Property 4: Conversión de serial a formato hex SNMP (round-trip parcial)
# **Validates: Requirement 2.2**
# ---------------------------------------------------------------------------


@settings(max_examples=100)
@given(serial=valid_serial)
def test_hex_output_length(serial: str) -> None:
    """to_snmp_hex output is exactly 16 chars.

    **Validates: Requirement 2.2**
    """
    result = SerialNumberGenerator.to_snmp_hex(serial)
    assert len(result) == 16, f"Expected 16 hex chars, got {len(result)}: {result!r}"


@settings(max_examples=100)
@given(serial=valid_serial)
def test_hex_prefix_encoding(serial: str) -> None:
    """First 8 hex chars = hex encoding of first 4 ASCII chars.

    **Validates: Requirement 2.2**
    """
    result = SerialNumberGenerator.to_snmp_hex(serial)
    expected_hex_prefix = "".join(f"{ord(c):02x}" for c in serial[:4])
    assert result[:8] == expected_hex_prefix, (
        f"Hex prefix mismatch for serial {serial!r}: "
        f"expected {expected_hex_prefix!r}, got {result[:8]!r}"
    )


@settings(max_examples=100)
@given(serial=valid_serial)
def test_hex_suffix_preserved(serial: str) -> None:
    """Last 8 chars of hex output = last 8 chars of input serial.

    **Validates: Requirement 2.2**
    """
    result = SerialNumberGenerator.to_snmp_hex(serial)
    assert result[8:] == serial[4:], (
        f"Suffix mismatch for serial {serial!r}: "
        f"expected {serial[4:]!r}, got {result[8:]!r}"
    )
