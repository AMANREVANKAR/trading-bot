"""
Logging configuration for the trading bot.

Sets up a dual-handler logging pipeline:
    • Console handler at INFO level  — clean summaries for the user.
    • Rotating file handler at DEBUG — full details for post-mortem analysis.

Usage:
    from bot.logging_config import setup_logging
    setup_logging()
"""

import logging
import sys
from logging.handlers import RotatingFileHandler

from config import LOG_DIR, LOG_FILE, LOG_MAX_BYTES, LOG_BACKUP_COUNT

LOG_FORMAT: str = "[%(asctime)s] [%(levelname)-8s] [%(name)s] — %(message)s"
DATE_FORMAT: str = "%Y-%m-%d %H:%M:%S"


def setup_logging() -> None:
    """
    Initialize the application-wide logging configuration.

    Creates the log directory if it doesn't exist, then attaches two handlers
    to the root logger:

        1. **Console** (INFO) — human-friendly output to stderr.
        2. **File** (DEBUG) — verbose, rotating log for debugging.

    This function is idempotent; calling it multiple times will not duplicate
    handlers.
    """
    LOG_DIR.mkdir(parents=True, exist_ok=True)

    root_logger = logging.getLogger()

    # Guard against duplicate handler registration on repeated calls.
    if root_logger.handlers:
        return

    root_logger.setLevel(logging.DEBUG)

    formatter = logging.Formatter(LOG_FORMAT, datefmt=DATE_FORMAT)

    # --- Console handler (INFO) -------------------------------------------
    console_handler = logging.StreamHandler(sys.stderr)
    console_handler.setLevel(logging.INFO)
    console_handler.setFormatter(formatter)
    root_logger.addHandler(console_handler)

    # --- Rotating file handler (DEBUG) ------------------------------------
    file_handler = RotatingFileHandler(
        filename=str(LOG_FILE),
        maxBytes=LOG_MAX_BYTES,
        backupCount=LOG_BACKUP_COUNT,
        encoding="utf-8",
    )
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(formatter)
    root_logger.addHandler(file_handler)
