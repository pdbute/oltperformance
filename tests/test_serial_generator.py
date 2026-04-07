"""Unit tests for SerialNumberGenerator."""

import pytest

from olt_perf_tester.serial_generator import SerialNumberGenerator


class TestSerialNumberGeneratorInit:
    """Tests for SerialNumberGenerator constructor."""

    def test_default_prefix(self) -> None:
        gen = SerialNumberGenerator()
        serials = gen.generate(1)
        assert serials[0].startswith("TEST")

    def test_custom_prefix(self) -> None:
        gen = SerialNumberGenerator("HWTC")
        serials = gen.generate(1)
        assert serials[0].startswith("HWTC")

    def test_prefix_must_be_4_chars(self) -> None:
        with pytest.raises(ValueError, match="4 caracteres"):
            SerialNumberGenerator("AB")

    def test_prefix_too_long_rejected(self) -> None:
        with pytest.raises(ValueError, match="4 caracteres"):
            SerialNumberGenerator("ABCDE")

    def test_empty_prefix_rejected(self) -> None:
        with pytest.raises(ValueError, match="4 caracteres"):
            SerialNumberGenerator("")


class TestGenerate:
    """Tests for the generate method."""

    def test_generates_correct_count(self) -> None:
        gen = SerialNumberGenerator()
        assert len(gen.generate(5)) == 5

    def test_serial_length_is_12(self) -> None:
        gen = SerialNumberGenerator()
        for s in gen.generate(10):
            assert len(s) == 12

    def test_serial_format_prefix_plus_digits(self) -> None:
        gen = SerialNumberGenerator("ABCD")
        serials = gen.generate(3)
        assert serials == ["ABCD00000000", "ABCD00000001", "ABCD00000002"]

    def test_sequential_counter(self) -> None:
        gen = SerialNumberGenerator()
        s1 = gen.generate(2)
        s2 = gen.generate(2)
        assert s1 == ["TEST00000000", "TEST00000001"]
        assert s2 == ["TEST00000002", "TEST00000003"]

    def test_uniqueness_across_calls(self) -> None:
        gen = SerialNumberGenerator()
        all_serials = gen.generate(50) + gen.generate(50)
        assert len(set(all_serials)) == 100

    def test_count_less_than_1_rejected(self) -> None:
        gen = SerialNumberGenerator()
        with pytest.raises(ValueError, match="count"):
            gen.generate(0)

    def test_negative_count_rejected(self) -> None:
        gen = SerialNumberGenerator()
        with pytest.raises(ValueError, match="count"):
            gen.generate(-5)


class TestToSnmpHex:
    """Tests for the to_snmp_hex static method."""

    def test_output_length_is_8_bytes(self) -> None:
        result = SerialNumberGenerator.to_snmp_hex("TEST00000000")
        assert len(result) == 8

    def test_prefix_bytes_encoding(self) -> None:
        result = SerialNumberGenerator.to_snmp_hex("TEST00000000")
        # T=0x54, E=0x45, S=0x53, T=0x54
        assert result[:4] == b"TEST"

    def test_suffix_hex_to_bytes(self) -> None:
        result = SerialNumberGenerator.to_snmp_hex("TEST00000001")
        assert result[4:] == bytes.fromhex("00000001")

    def test_full_conversion_example(self) -> None:
        result = SerialNumberGenerator.to_snmp_hex("HWTC12345678")
        # H=0x48, W=0x57, T=0x54, C=0x43
        assert result[:4] == b"HWTC"
        assert result[4:] == bytes.fromhex("12345678")
        assert result == b"HWTC" + bytes.fromhex("12345678")

    def test_different_serials_produce_different_hex(self) -> None:
        h1 = SerialNumberGenerator.to_snmp_hex("TEST00000000")
        h2 = SerialNumberGenerator.to_snmp_hex("TEST00000001")
        assert h1 != h2

    def test_invalid_length_rejected(self) -> None:
        with pytest.raises(ValueError, match="12 caracteres"):
            SerialNumberGenerator.to_snmp_hex("SHORT")

    def test_too_long_rejected(self) -> None:
        with pytest.raises(ValueError, match="12 caracteres"):
            SerialNumberGenerator.to_snmp_hex("TOOLONGSERIAL123")

    def test_return_type_is_bytes(self) -> None:
        result = SerialNumberGenerator.to_snmp_hex("TEST00000000")
        assert isinstance(result, bytes)
