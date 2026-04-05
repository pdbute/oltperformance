# Feature: olt-provision-performance, Properties 17 & 18: Logging
"""
Propiedad 17: Formato estructurado de mensajes de log.

Para cualquier mensaje de log generado con cualquier módulo, nivel y texto, el formato
de salida debe contener exactamente cuatro componentes en orden: timestamp ISO 8601 válido,
nombre del módulo, nivel de log (DEBUG|INFO|WARNING|ERROR) y mensaje descriptivo,
separados por el delimitador configurado.

**Validates: Requirement 12.2**

Propiedad 18: Filtrado de mensajes por nivel de log.

Para cualquier nivel mínimo configurado L ∈ {DEBUG, INFO, WARNING, ERROR} y cualquier
mensaje emitido a nivel M, el mensaje debe aparecer en la salida si y solo si la severidad
de M es mayor o igual a la severidad de L.

**Validates: Requirements 12.1, 12.3**
"""

from __future__ import annotations

import logging
import re
import tempfile

from hypothesis import given, settings
from hypothesis import strategies as st

from olt_perf_tester.config import LoggingConfig
from olt_perf_tester.logging_setup import setup_logging


# --- Strategies ---

log_levels = st.sampled_from(["DEBUG", "INFO", "WARNING", "ERROR"])

module_names = st.text(
    min_size=1,
    max_size=30,
    alphabet=st.characters(whitelist_categories=("L", "N"), whitelist_characters="_.-"),
).filter(lambda s: s[0].isalpha())

log_messages = st.text(
    min_size=1,
    max_size=100,
    alphabet=st.characters(
        whitelist_categories=("L", "N"),
        whitelist_characters=".,;:!?()-_=+@#$%&/ ",
    ),
).map(lambda s: s.strip()).filter(lambda s: len(s) > 0)

# ISO 8601 timestamp pattern: YYYY-MM-DDTHH:MM:SS.mmmZ
ISO_8601_PATTERN = r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z"

STRUCTURED_LINE_PATTERN = re.compile(
    rf"^({ISO_8601_PATTERN}) \| (.+?) \| (DEBUG|INFO|WARNING|ERROR) \| (.+)$"
)

SEVERITY = {"DEBUG": 0, "INFO": 1, "WARNING": 2, "ERROR": 3}


def _cleanup_logger() -> None:
    """Remove all handlers from the olt_perf_tester logger."""
    logger = logging.getLogger("olt_perf_tester")
    for h in logger.handlers[:]:
        h.close()
        logger.removeHandler(h)


# --- Property 17: Structured log message format ---


@settings(max_examples=100)
@given(
    level=log_levels,
    message=log_messages,
)
def test_structured_log_format(level: str, message: str) -> None:
    """Every log message must have exactly 4 components: ISO 8601 timestamp,
    module name, log level, and descriptive message, separated by ' | '.

    **Validates: Requirement 12.2**
    """
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".log")
    tmp.close()

    try:
        _cleanup_logger()
        config = LoggingConfig(log_level="DEBUG", log_file_path=tmp.name)
        logger = setup_logging(config)

        # Emit at the requested level
        log_fn = getattr(logger, level.lower())
        log_fn(message)

        # Flush file handler
        for h in logger.handlers:
            h.flush()

        with open(tmp.name) as f:
            line = f.readline().strip()

        assert line, f"Expected a log line for level={level}, message={message!r}"

        match = STRUCTURED_LINE_PATTERN.match(line)
        assert match is not None, (
            f"Log line does not match structured format: {line!r}"
        )

        ts, module, lvl, msg = match.groups()
        assert lvl == level
        assert message in msg
    finally:
        _cleanup_logger()


# --- Property 18: Log level filtering ---


@settings(max_examples=100)
@given(
    min_level=log_levels,
    emit_level=log_levels,
)
def test_log_level_filtering(min_level: str, emit_level: str) -> None:
    """A message emitted at level M appears in the output if and only if
    severity(M) >= severity(min_level).

    **Validates: Requirements 12.1, 12.3**
    """
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".log")
    tmp.close()

    try:
        _cleanup_logger()
        config = LoggingConfig(log_level=min_level, log_file_path=tmp.name)
        logger = setup_logging(config)

        test_msg = f"filter_test_{min_level}_{emit_level}"
        log_fn = getattr(logger, emit_level.lower())
        log_fn(test_msg)

        for h in logger.handlers:
            h.flush()

        with open(tmp.name) as f:
            content = f.read()

        should_appear = SEVERITY[emit_level] >= SEVERITY[min_level]

        if should_appear:
            assert test_msg in content, (
                f"Message at {emit_level} should appear when min_level={min_level}"
            )
        else:
            assert test_msg not in content, (
                f"Message at {emit_level} should NOT appear when min_level={min_level}"
            )
    finally:
        _cleanup_logger()
