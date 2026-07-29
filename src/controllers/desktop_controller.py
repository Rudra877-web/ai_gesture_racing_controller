"""
desktop_controller.py

Input controller optimized for native Windows desktop games (e.g. Need For
Speed, GTA V keyboard mode) using PyDirectInput, which simulates DirectInput
scan codes rather than standard Windows messages. This is required because
many native games ignore synthetic input sent via the normal Windows API
(which PyAutoGUI uses) but do respond to DirectInput-level events.
"""

from __future__ import annotations

import sys

from src.controllers.input_controller import InputController
from src.utilities.logger import get_logger

logger = get_logger(__name__)


class DesktopController(InputController):
    """Simulates DirectInput keyboard events for native Windows games."""

    def __init__(self) -> None:
        super().__init__()
        self._backend = None
        if sys.platform.startswith("win"):
            try:
                import pydirectinput

                pydirectinput.FAILSAFE = True
                pydirectinput.PAUSE = 0.0
                self._backend = pydirectinput
            except ImportError:
                logger.warning(
                    "pydirectinput not available; desktop mode will fall back to no-op input."
                )
        else:
            logger.warning(
                "DesktopController (PyDirectInput) is only supported on Windows. "
                "Falling back to no-op input on this platform."
            )

    def _press(self, key: str) -> None:
        if self._backend is not None:
            self._backend.keyDown(key)
        logger.debug("Key down (desktop): %s", key)

    def _release(self, key: str) -> None:
        if self._backend is not None:
            self._backend.keyUp(key)
        logger.debug("Key up (desktop): %s", key)

    @property
    def backend_available(self) -> bool:
        return self._backend is not None
