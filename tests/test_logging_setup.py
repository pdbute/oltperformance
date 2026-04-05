"""Tests for olt_perf_tester.logging_setup module."""

from __future__ import annotations

import logging
import os
import re
import tempfile

from logging.handlers import RotatingFileHandler

from olt_perf_tester.config import LoggingConfig
from olt_perf_tester.logging_setup import get_trace_logger, setup_logging


class TestSetupLogging:
    """Tests for setup_logging function."""

    def _make_config(self, **kwargs) -> LoggingConfig:
        tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".log")
        tmp.close()
        defaults = {"log_file_path": tmp.name}
        defaults.update(kwargs)
        return LoggingConfig(**defaults)

    def teardown_method(self):
        # Clean up the olt_perf_tester logger handlers after each test
        logger = logging.getLogger("olt_perf_tester")
        for h in logger.handlers[:]:
            h.close()
            logger.removeHandler(h)

    def test_returns_logger_named_olt_perf_tester(self):
        config = self._make_config()
        logger = setup_logging(config)
        assert logger.name == "olt_perf_tester"

    def test_has_two_handlers(self):
        config = self._make_config()
        logger = setup_logging(config)
        assert len(logger.handlers) == 2

    def test_has_stream_handler(self):
        config = self._make_config()
        logger = setup_logging(config)
        stream_handlers = [h for h in logger.handlers if isinstance(h, logging.StreamHandler) and not isinstance(h, RotatingFileHandler)]
        assert len(stream_handlers) == 1

    def test_has_rotating_file_handler(self):
        config = self._make_config()
        logger = setup_logging(config)
        file_handlers = [h for h in logger.handlers if isinstance(h, RotatingFileHandler)]
        assert len(file_handlers) == 1

    def test_rotating_file_handler_max_bytes(self):
        config = self._make_config(max_bytes=5 * 1024 * 1024)
        logger = setup_logging(config)
        fh = [h for h in logger.handlers if isinstance(h, RotatingFileHandler)][0]
        assert fh.maxBytes == 5 * 1024 * 1024

    def test_rotating_file_handler_backup_count(self):
        config = self._make_config(backup_count=3)
        logger = setup_logging(config)
        fh = [h for h in logger.handlers if isinstance(h, RotatingFileHandler)][0]
        assert fh.backupCount == 3

    def test_default_max_bytes_10mb(self):
        config = self._make_config()
        logger = setup_logging(config)
        fh = [h for h in logger.handlers if isinstance(h, RotatingFileHandler)][0]
        assert fh.maxBytes == 10 * 1024 * 1024

    def test_default_backup_count_5(self):
        config = self._make_config()
        logger = setup_logging(config)
        fh = [h for h in logger.handlers if isinstance(h, RotatingFileHandler)][0]
        assert fh.backupCount == 5

    def test_log_level_set_correctly(self):
        config = self._make_config(log_level="DEBUG")
        logger = setup_logging(config)
        assert logger.level == logging.DEBUG

    def test_log_level_warning(self):
        config = self._make_config(log_level="WARNING")
        logger = setup_logging(config)
        assert logger.level == logging.WARNING

    def test_reconfiguration_clears_old_handlers(self):
        config = self._make_config()
        logger = setup_logging(config)
        assert len(logger.handlers) == 2
        # Reconfigure
        logger = setup_logging(config)
        assert len(logger.handlers) == 2

    def test_structured_format_output(self):
        config = self._make_config(log_level="INFO")
        logger = setup_logging(config)
        # Capture output from the file handler
        fh = [h for h in logger.handlers if isinstance(h, RotatingFileHandler)][0]
        logger.info("Test message")
        fh.flush()
        with open(config.log_file_path) as f:
            line = f.readline().strip()
        # Pattern: ISO_8601 | module | LEVEL | message
        pattern = r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z \| olt_perf_tester \| INFO \| Test message$"
        assert re.match(pattern, line), f"Line did not match expected format: {line}"

    def test_writes_to_file(self):
        config = self._make_config(log_level="INFO")
        logger = setup_logging(config)
        logger.info("file write test")
        for h in logger.handlers:
            h.flush()
        with open(config.log_file_path) as f:
            content = f.read()
        assert "file write test" in content


class TestGetTraceLogger:
    """Tests for get_trace_logger function."""

    def _make_logger(self) -> logging.Logger:
        tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".log")
        tmp.close()
        config = LoggingConfig(log_file_path=tmp.name)
        return setup_logging(config)

    def teardown_method(self):
        logger = logging.getLogger("olt_perf_tester")
        for h in logger.handlers[:]:
            h.close()
            logger.removeHandler(h)

    def test_returns_logger_adapter(self):
        base = self._make_logger()
        adapter = get_trace_logger("abc123", base)
        assert isinstance(adapter, logging.LoggerAdapter)

    def test_prepends_trace_id_to_message(self):
        base = self._make_logger()
        adapter = get_trace_logger("trace-xyz", base)
        # Get the file handler to read output
        fh = [h for h in base.handlers if isinstance(h, RotatingFileHandler)][0]
        adapter.info("hello world")
        fh.flush()
        log_file = fh.baseFilename
        with open(log_file) as f:
            line = f.readline().strip()
        assert "[trace_id=trace-xyz] hello world" in line

    def test_different_trace_ids(self):
        base = self._make_logger()
        adapter1 = get_trace_logger("id-1", base)
        adapter2 = get_trace_logger("id-2", base)
        fh = [h for h in base.handlers if isinstance(h, RotatingFileHandler)][0]
        adapter1.info("msg1")
        adapter2.info("msg2")
        fh.flush()
        log_file = fh.baseFilename
        with open(log_file) as f:
            lines = f.readlines()
        assert "[trace_id=id-1] msg1" in lines[0]
        assert "[trace_id=id-2] msg2" in lines[1]
