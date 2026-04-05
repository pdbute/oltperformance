"""Configuración de logging dual (consola + archivo) con rotación automática."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler

from olt_perf_tester.config import LoggingConfig


class _StructuredFormatter(logging.Formatter):
    """Formatter que produce: {ISO_8601_timestamp} | {module_name} | {log_level} | {message}."""

    def format(self, record: logging.LogRecord) -> str:
        timestamp = datetime.fromtimestamp(record.created, tz=timezone.utc).strftime(
            "%Y-%m-%dT%H:%M:%S.%f"
        )[:-3] + "Z"
        module = record.name
        level = record.levelname
        message = record.getMessage()
        return f"{timestamp} | {module} | {level} | {message}"


def setup_logging(config: LoggingConfig) -> logging.Logger:
    """Configura logging dual (consola + archivo) con rotación.

    - Crea un StreamHandler para consola y un RotatingFileHandler para archivo.
    - Aplica el formato estructurado: ISO 8601 timestamp | módulo | nivel | mensaje.
    - Configura rotación automática según max_bytes y backup_count.
    - Retorna el logger raíz configurado.
    """
    logger = logging.getLogger("olt_perf_tester")

    # Clear existing handlers to support reconfiguration
    if logger.handlers:
        logger.handlers.clear()

    logger.setLevel(getattr(logging, config.log_level.upper(), logging.INFO))

    formatter = _StructuredFormatter()

    # Console handler
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    # Rotating file handler
    file_handler = RotatingFileHandler(
        config.log_file_path,
        maxBytes=config.max_bytes,
        backupCount=config.backup_count,
    )
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    return logger


class _TraceLoggerAdapter(logging.LoggerAdapter):
    """LoggerAdapter que prepone [trace_id=...] a cada mensaje."""

    def process(
        self, msg: str, kwargs: dict
    ) -> tuple[str, dict]:
        trace_id = self.extra.get("trace_id", "")
        return f"[trace_id={trace_id}] {msg}", kwargs


def get_trace_logger(
    trace_id: str, base_logger: logging.Logger
) -> logging.LoggerAdapter:
    """Retorna un LoggerAdapter que prepone [trace_id={trace_id}] a cada mensaje."""
    return _TraceLoggerAdapter(base_logger, {"trace_id": trace_id})
