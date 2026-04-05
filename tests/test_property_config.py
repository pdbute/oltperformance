# Feature: olt-provision-performance, Property 1: Construcción válida de configuración
"""
Propiedad 1: Construcción válida de configuración.

Para cualquier combinación de parámetros obligatorios válidos (modelo ∈ {"huawei", "zte"},
IP válida, comunidad no vacía) y cualquier subconjunto de parámetros opcionales
(incluyendo concurrency_level ≥ 1 y LoggingConfig con nivel válido), la construcción
de TestConfig debe producir un objeto con los valores proporcionados para los parámetros
explícitos y los valores por defecto correctos para los omitidos.

**Validates: Requirements 1.1, 1.2, 12.3, 12.4, 13.1**
"""

from hypothesis import given, settings
from hypothesis import strategies as st

from olt_perf_tester.config import LoggingConfig, TestConfig


# --- Strategies ---

olt_model = st.sampled_from(["huawei", "zte"])

valid_ip = st.tuples(
    st.integers(min_value=0, max_value=255),
    st.integers(min_value=0, max_value=255),
    st.integers(min_value=0, max_value=255),
    st.integers(min_value=0, max_value=255),
).map(lambda t: f"{t[0]}.{t[1]}.{t[2]}.{t[3]}")

snmp_community = st.text(
    min_size=1,
    max_size=50,
    alphabet=st.characters(whitelist_categories=("L", "N")),
)

concurrency_level = st.integers(min_value=1, max_value=32)

log_levels = st.sampled_from(["DEBUG", "INFO", "WARNING", "ERROR"])


# --- Tests ---


@settings(max_examples=100)
@given(
    model=olt_model,
    ip=valid_ip,
    community=snmp_community,
)
def test_mandatory_params_and_defaults(model: str, ip: str, community: str) -> None:
    """TestConfig with only mandatory params should validate and have correct defaults."""
    cfg = TestConfig(olt_model=model, olt_host=ip, snmp_community=community)
    cfg.validate()

    # Mandatory values match
    assert cfg.olt_model == model
    assert cfg.olt_host == ip
    assert cfg.snmp_community == community

    # Default concurrency
    assert cfg.concurrency_level == 1

    # Default logging config
    assert cfg.logging.log_level == "INFO"
    assert cfg.logging.log_file_path == "olt_perf_tester.log"
    assert cfg.logging.max_bytes == 10 * 1024 * 1024
    assert cfg.logging.backup_count == 5


@settings(max_examples=100)
@given(
    model=olt_model,
    ip=valid_ip,
    community=snmp_community,
    conc=concurrency_level,
)
def test_explicit_concurrency_preserved(
    model: str, ip: str, community: str, conc: int
) -> None:
    """Explicit concurrency_level is preserved and validates successfully."""
    cfg = TestConfig(
        olt_model=model,
        olt_host=ip,
        snmp_community=community,
        concurrency_level=conc,
    )
    cfg.validate()

    assert cfg.concurrency_level == conc


@settings(max_examples=100)
@given(
    model=olt_model,
    ip=valid_ip,
    community=snmp_community,
    level=log_levels,
)
def test_explicit_logging_config_preserved(
    model: str, ip: str, community: str, level: str
) -> None:
    """Explicit LoggingConfig values are preserved and config validates."""
    log_cfg = LoggingConfig(log_level=level)
    cfg = TestConfig(
        olt_model=model,
        olt_host=ip,
        snmp_community=community,
        logging=log_cfg,
    )
    cfg.validate()

    assert cfg.logging.log_level == level
    # Non-overridden logging defaults remain
    assert cfg.logging.log_file_path == "olt_perf_tester.log"
    assert cfg.logging.max_bytes == 10 * 1024 * 1024
    assert cfg.logging.backup_count == 5


@settings(max_examples=100)
@given(
    model=olt_model,
    ip=valid_ip,
    community=snmp_community,
    conc=concurrency_level,
    level=log_levels,
    log_path=st.text(min_size=1, max_size=30, alphabet=st.characters(whitelist_categories=("L", "N"))).map(
        lambda s: s + ".log"
    ),
    max_bytes=st.integers(min_value=1, max_value=100 * 1024 * 1024),
    backup_count=st.integers(min_value=0, max_value=20),
)
def test_all_optional_params_preserved(
    model: str,
    ip: str,
    community: str,
    conc: int,
    level: str,
    log_path: str,
    max_bytes: int,
    backup_count: int,
) -> None:
    """All optional params (concurrency + full LoggingConfig) are preserved."""
    log_cfg = LoggingConfig(
        log_level=level,
        log_file_path=log_path,
        max_bytes=max_bytes,
        backup_count=backup_count,
    )
    cfg = TestConfig(
        olt_model=model,
        olt_host=ip,
        snmp_community=community,
        concurrency_level=conc,
        logging=log_cfg,
    )
    cfg.validate()

    assert cfg.olt_model == model
    assert cfg.olt_host == ip
    assert cfg.snmp_community == community
    assert cfg.concurrency_level == conc
    assert cfg.logging.log_level == level
    assert cfg.logging.log_file_path == log_path
    assert cfg.logging.max_bytes == max_bytes
    assert cfg.logging.backup_count == backup_count


# Feature: olt-provision-performance, Property 2: Rechazo de entradas inválidas
"""
Propiedad 2: Rechazo de entradas inválidas.

Para cualquier cadena que no sea "huawei" ni "zte" como modelo de OLT, o cualquier cadena
que no sea una dirección IPv4 válida, o cualquier entero menor que 1 como concurrency_level,
la validación de configuración debe rechazar la entrada con un mensaje de error descriptivo.

**Validates: Requirements 1.4, 1.5, 13.8**
"""

import ipaddress
import re


def _is_valid_ipv4(s: str) -> bool:
    """Check if a string is a valid IPv4 address."""
    try:
        ipaddress.IPv4Address(s)
        return True
    except (ipaddress.AddressValueError, ValueError):
        return False


def _is_valid_hostname(s: str) -> bool:
    """Return True if *s* is a valid hostname (starts with letter, >=2 chars)."""
    import re
    return bool(re.match(r'^[a-zA-Z][a-zA-Z0-9\-]+(\.[a-zA-Z0-9][a-zA-Z0-9\-]*)*$', s))


# --- Strategies for invalid inputs ---

invalid_model = st.text(min_size=1, max_size=20).filter(
    lambda s: s.lower() not in ("huawei", "zte")
)

invalid_ip = st.text(min_size=1, max_size=50).filter(
    lambda s: not _is_valid_ipv4(s) and not _is_valid_hostname(s)
)

invalid_concurrency = st.integers(max_value=0)


# --- Property 2 Tests ---


@settings(max_examples=100)
@given(model=invalid_model)
def test_invalid_model_rejected(model: str) -> None:
    """Invalid OLT model must be rejected with a descriptive error message.

    **Validates: Requirements 1.4**
    """
    cfg = TestConfig(
        olt_model=model,
        olt_host="192.168.1.1",
        snmp_community="public",
    )
    try:
        cfg.validate()
        raise AssertionError(f"validate() should have raised ValueError for model={model!r}")
    except ValueError as exc:
        msg = str(exc)
        assert "modelo" in msg.lower() or "model" in msg.lower(), (
            f"Error message should mention model: {msg}"
        )


@settings(max_examples=100)
@given(ip=invalid_ip)
def test_invalid_ip_rejected(ip: str) -> None:
    """Invalid IPv4 address must be rejected with a descriptive error message.

    **Validates: Requirements 1.5**
    """
    cfg = TestConfig(
        olt_model="huawei",
        olt_host=ip,
        snmp_community="public",
    )
    try:
        cfg.validate()
        raise AssertionError(f"validate() should have raised ValueError for ip={ip!r}")
    except ValueError as exc:
        msg = str(exc)
        assert "ip" in msg.lower() or "dirección" in msg.lower() or "address" in msg.lower(), (
            f"Error message should mention IP/address: {msg}"
        )


@settings(max_examples=100)
@given(conc=invalid_concurrency)
def test_invalid_concurrency_rejected(conc: int) -> None:
    """Concurrency level < 1 must be rejected with a descriptive error message.

    **Validates: Requirements 13.8**
    """
    cfg = TestConfig(
        olt_model="zte",
        olt_host="10.0.0.1",
        snmp_community="public",
        concurrency_level=conc,
    )
    try:
        cfg.validate()
        raise AssertionError(f"validate() should have raised ValueError for concurrency={conc}")
    except ValueError as exc:
        msg = str(exc)
        assert "concurren" in msg.lower() or "mínimo" in msg.lower() or "minimum" in msg.lower(), (
            f"Error message should mention concurrency/minimum: {msg}"
        )


# Feature: migration-workflow-enhancements, Property 15: Validación extendida de configuración
"""
Propiedad 15: Validación extendida de configuración.

Para cualquier valor de `mode` que no sea "provision" ni "migration", la validación de
configuración debe rechazar la entrada con un mensaje de error descriptivo. Además, todas
las validaciones existentes (modelo OLT, IP, concurrency_level) deben seguir aplicándose.

**Validates: Requirements 8.5, 12.1**
"""


# --- Strategies for Property 15 ---

valid_mode = st.sampled_from(["provision", "migration"])

invalid_mode = st.text(min_size=1, max_size=30).filter(
    lambda s: s not in ("provision", "migration")
)


# --- Property 15 Tests ---


@settings(max_examples=100)
@given(
    model=olt_model,
    ip=valid_ip,
    community=snmp_community,
    mode=valid_mode,
)
def test_valid_modes_pass_validation(
    model: str, ip: str, community: str, mode: str
) -> None:
    """Valid modes ('provision', 'migration') must pass configuration validation.

    **Validates: Requirements 8.5, 12.1**
    """
    cfg = TestConfig(
        olt_model=model,
        olt_host=ip,
        snmp_community=community,
        mode=mode,
    )
    cfg.validate()
    assert cfg.mode == mode


@settings(max_examples=100)
@given(mode=invalid_mode)
def test_invalid_mode_rejected(mode: str) -> None:
    """Any mode not in {'provision', 'migration'} must be rejected with a descriptive error.

    **Validates: Requirements 8.5, 12.1**
    """
    cfg = TestConfig(
        olt_model="huawei",
        olt_host="192.168.1.1",
        snmp_community="public",
        mode=mode,
    )
    try:
        cfg.validate()
        raise AssertionError(
            f"validate() should have raised ValueError for mode={mode!r}"
        )
    except ValueError as exc:
        msg = str(exc)
        assert "mode" in msg.lower() or "modo" in msg.lower(), (
            f"Error message should mention mode: {msg}"
        )


@settings(max_examples=100)
@given(
    mode=valid_mode,
    model=invalid_model,
)
def test_invalid_model_still_rejected_with_valid_mode(
    mode: str, model: str
) -> None:
    """Existing OLT model validation must still apply regardless of mode.

    **Validates: Requirements 8.5, 12.1**
    """
    cfg = TestConfig(
        olt_model=model,
        olt_host="10.0.0.1",
        snmp_community="public",
        mode=mode,
    )
    try:
        cfg.validate()
        raise AssertionError(
            f"validate() should have raised ValueError for model={model!r}"
        )
    except ValueError as exc:
        msg = str(exc)
        assert "modelo" in msg.lower() or "model" in msg.lower(), (
            f"Error message should mention model: {msg}"
        )


@settings(max_examples=100)
@given(
    mode=valid_mode,
    ip=invalid_ip,
)
def test_invalid_ip_still_rejected_with_valid_mode(mode: str, ip: str) -> None:
    """Existing IP validation must still apply regardless of mode.

    **Validates: Requirements 8.5, 12.1**
    """
    cfg = TestConfig(
        olt_model="zte",
        olt_host=ip,
        snmp_community="public",
        mode=mode,
    )
    try:
        cfg.validate()
        raise AssertionError(
            f"validate() should have raised ValueError for ip={ip!r}"
        )
    except ValueError as exc:
        msg = str(exc)
        assert "ip" in msg.lower() or "dirección" in msg.lower() or "address" in msg.lower(), (
            f"Error message should mention IP/address: {msg}"
        )


@settings(max_examples=100)
@given(
    mode=valid_mode,
    conc=invalid_concurrency,
)
def test_invalid_concurrency_still_rejected_with_valid_mode(
    mode: str, conc: int
) -> None:
    """Existing concurrency validation must still apply regardless of mode.

    **Validates: Requirements 8.5, 12.1**
    """
    cfg = TestConfig(
        olt_model="huawei",
        olt_host="172.16.0.1",
        snmp_community="public",
        concurrency_level=conc,
        mode=mode,
    )
    try:
        cfg.validate()
        raise AssertionError(
            f"validate() should have raised ValueError for concurrency={conc}"
        )
    except ValueError as exc:
        msg = str(exc)
        assert "concurren" in msg.lower() or "mínimo" in msg.lower() or "minimum" in msg.lower(), (
            f"Error message should mention concurrency/minimum: {msg}"
        )
