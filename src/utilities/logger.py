"""
logger.py

Application-wide logging configuration. Produces rotating log files on disk
and (optionally) verbose console output when debug mode is enabled.
"""

from __future__ import annotations

import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

from src.core.constants import LOG_DIR, APP_NAME

_LOG_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)-24s | %(message)s"
_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"

_configured = False


def setup_logging(debug: bool = False, log_filename: str = "app.log") -> None:
    """Configure the root logger once for the whole application.

    Args:
        debug: When True, sets console output to DEBUG level and enables
            more verbose diagnostic messages.
        log_filename: Name of the rotating log file created under LOG_DIR.
    """
    global _configured
    if _configured:
        return

    LOG_DIR.mkdir(parents=True, exist_ok=True)
    log_path = Path(LOG_DIR) / log_filename

    root_logger = logging.getLogger()
    root_logger.setLevel(logging.DEBUG)

    formatter = logging.Formatter(_LOG_FORMAT, datefmt=_DATE_FORMAT)

    file_handler = RotatingFileHandler(
        log_path, maxBytes=2_000_000, backupCount=5, encoding="utf-8"
    )
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(formatter)

    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(logging.DEBUG if debug else logging.INFO)
    console_handler.setFormatter(formatter)

    root_logger.handlers.clear()
    root_logger.addHandler(file_handler)
    root_logger.addHandler(console_handler)

    _configured = True
    logging.getLogger(__name__).info("%s logging initialized (debug=%s)", APP_NAME, debug)


def get_logger(name: str) -> logging.Logger:
    """Return a module-scoped logger, configuring logging if necessary."""
    if not _configured:
        setup_logging()
    return logging.getLogger(name)
