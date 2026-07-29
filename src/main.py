"""
main.py

Application entry point for the AI Gesture Racing Controller.
Run with:  python -m src.main
"""

from __future__ import annotations

import sys

from PyQt6.QtWidgets import QApplication

from src.core.constants import APP_NAME, ORGANIZATION_NAME
from src.utilities.logger import setup_logging, get_logger


def main() -> int:
    setup_logging(debug="--debug" in sys.argv)
    logger = get_logger(__name__)
    logger.info("Starting %s", APP_NAME)

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName(ORGANIZATION_NAME)

    # Imported here so any import-time errors are logged rather than raw
    # tracebacks printed before logging is configured.
    from src.ui.main_window import MainWindow

    window = MainWindow()
    window.show()

    exit_code = app.exec()
    logger.info("%s exited with code %d", APP_NAME, exit_code)
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
