"""
input_controller.py

Defines the abstract InputController interface implemented by
BrowserController and DesktopController, plus a shared "active key set"
reconciliation helper that presses newly-required keys, keeps already-held
keys "alive", and releases keys that are no longer needed each frame.
Centralizing this logic avoids key duplication bugs and guarantees keys are
always released cleanly (e.g. on pause, error, or app shutdown) so the game
never gets a "stuck key".

ROOT CAUSE OF THE "SINGLE KEYPRESS INSTEAD OF HOLD" BUG
--------------------------------------------------------
The previous version of ``apply_key_set`` only called ``_press()`` on the
exact frame a key transitioned from "not desired" to "desired", and never
touched it again until it was released:

    to_press = desired_keys - self._active_keys   # only the NEW keys
    ...
    for key in to_press:
        self._press(key)                          # fired exactly once

That is a correct model for a *real* keyboard's electrical state (the key
switch is simply "down" for the whole hold), but synthetic keyboard events
on Windows do not behave that way. A physically held key generates a
stream of repeated WM_KEYDOWN/WM_CHAR events from the keyboard driver's
auto-repeat timer; a single injected keyDown (via PyAutoGUI, pydirectinput,
or pynput) does not - Windows does not auto-repeat synthetic input. The
result was exactly the reported symptom: Notepad showed one 'w', and some
browser games that key off repeated keydown activity (or that occasionally
miss/coalesce a single synthetic event) never saw the key as continuously
held.

The fix: for as long as a key remains in the desired set, ``apply_key_set``
now re-issues ``_press()`` at a fixed interval (``REPEAT_INTERVAL_SECONDS``)
every frame it's called, without ever calling ``_release()`` in between.
This reproduces the effect of a real auto-repeating held key (continuous
character output in text fields, continuous "held" state in games) while
still guaranteeing the key is released the instant it leaves the desired
set.
"""

from __future__ import annotations

import time
from abc import ABC, abstractmethod
from typing import Dict, Set

from src.utilities.logger import get_logger

logger = get_logger(__name__)

# How often (seconds) an already-held key is re-pressed to simulate OS-level
# key-repeat. ~30 Hz mirrors typical Windows default repeat rate and is fast
# enough that Notepad shows a continuous stream of characters, while being
# far below the per-call overhead threshold where flooding becomes wasteful.
REPEAT_INTERVAL_SECONDS = 0.033


class InputController(ABC):
    """Abstract interface for simulating keyboard input into a game."""

    def __init__(self) -> None:
        self._active_keys: Set[str] = set()
        self._last_press_time: Dict[str, float] = {}

    @abstractmethod
    def _press(self, key: str) -> None:
        ...

    @abstractmethod
    def _release(self, key: str) -> None:
        ...

    def apply_key_set(self, desired_keys: Set[str]) -> None:
        """Reconcile currently-held keys with the desired set for this frame.

        Called once per processed camera frame with the full set of keys
        that *should* be held right now (``desired_keys``). Keys no longer
        desired are released immediately; keys that are (still) desired are
        pressed - either for the first time, or re-pressed on a fixed
        interval to keep the OS/game/text-field treating the key as held.
        """
        desired_keys = {k for k in desired_keys if k}

        if desired_keys or self._active_keys:
            logger.debug(
                "apply_key_set: desired=%s active=%s", desired_keys, self._active_keys
            )

        to_release = self._active_keys - desired_keys
        for key in to_release:
            try:
                self._release(key)
                logger.debug("keyUp event dispatched for '%s'", key)
            except Exception:
                logger.exception("Failed to release key '%s'", key)
            self._last_press_time.pop(key, None)

        now = time.monotonic()
        for key in desired_keys:
            is_new_press = key not in self._active_keys
            last_pressed = self._last_press_time.get(key, 0.0)
            if is_new_press or (now - last_pressed) >= REPEAT_INTERVAL_SECONDS:
                try:
                    self._press(key)
                    logger.debug(
                        "keyDown event dispatched for '%s'%s",
                        key,
                        "" if is_new_press else " (repeat, key still held)",
                    )
                except Exception:
                    logger.exception("Failed to press key '%s'", key)
                self._last_press_time[key] = now

        self._active_keys = desired_keys

    def tap(self, key: str, duration: float = 0.05) -> None:
        """Press and quickly release a key (used for horn, menu, etc.)."""
        try:
            self._press(key)
            logger.debug("keyDown event dispatched for '%s' (tap)", key)
            time.sleep(duration)
            self._release(key)
            logger.debug("keyUp event dispatched for '%s' (tap)", key)
        except Exception:
            logger.exception("Failed to tap key '%s'", key)

    def release_all(self) -> None:
        """Release every currently-held key. Always call this on shutdown."""
        for key in list(self._active_keys):
            try:
                self._release(key)
                logger.debug("keyUp event dispatched for '%s' (release_all)", key)
            except Exception:
                logger.exception("Failed to release key '%s' during release_all", key)
        self._active_keys.clear()
        self._last_press_time.clear()
        logger.info("All keys released")

    @property
    def active_keys(self) -> Set[str]:
        return set(self._active_keys)
