"""
browser_controller.py

Input controller optimized for browser-based racing games (Slow Roads,
Smash Karts, PolyTrack, Drift Hunters, etc.).

BACKEND: pynput (primary), PyAutoGUI (automatic fallback)
----------------------------------------------------------
PyAutoGUI's Windows keyDown()/keyUp() calls are a thin wrapper around a
single low-level keybd_event/SendInput call per invocation. Combined with
the old "press once on transition" logic in InputController, this produced
exactly the reported bug: a held gesture sent one synthetic keydown and
nothing else, so Notepad showed a single 'w' and Slow Roads never saw a
sustained "held" key.

`pynput` talks to the same underlying Windows input APIs but has more
consistent, well-tested behavior for held keys across both native apps and
Chrome/canvas-based games, so it is now the default backend. If `pynput`
can't be imported for any reason (missing dependency, unsupported
platform), this module automatically falls back to PyAutoGUI so the app
still runs - just call `BrowserController().backend_name` to see which one
is active.

Note: the actual "keep resending keydown while the gesture is active"
behavior lives in InputController.apply_key_set(), not here - this class
only needs to implement single press/release calls correctly.
"""

from __future__ import annotations

from typing import Optional

from src.controllers.input_controller import InputController
from src.utilities.logger import get_logger

logger = get_logger(__name__)

_PYNPUT_AVAILABLE = False
try:
    from pynput.keyboard import Controller as _PynputController
    from pynput.keyboard import Key as _PynputKey

    _PYNPUT_AVAILABLE = True
except Exception as exc:  # pragma: no cover - platform/env dependent
    logger.warning(
        "pynput unavailable (%s); falling back to PyAutoGUI for browser "
        "input. Install 'pynput' for more reliable key holding in browser "
        "games.",
        exc,
    )

if not _PYNPUT_AVAILABLE:
    import pyautogui

    # Safety: disable PyAutoGUI's fail-safe corner-abort during gameplay
    # would be dangerous; keep it enabled so the user can always abort by
    # moving the mouse to a screen corner.
    pyautogui.FAILSAFE = True
    pyautogui.PAUSE = 0.0  # we manage our own timing for low latency


# Maps our internal lowercase key names (as used throughout
# config/default_config.json and the Settings UI) to pynput's special Key
# enum member names. Any name not found here is treated as a single
# printable character (e.g. "w", "a", "s", "d", "h").
_SPECIAL_KEY_MAP = {
    "space": "space",
    "shift": "shift",
    "ctrl": "ctrl",
    "control": "ctrl",
    "alt": "alt",
    "tab": "tab",
    "escape": "esc",
    "esc": "esc",
    "enter": "enter",
    "return": "enter",
    "backspace": "backspace",
    "capslock": "caps_lock",
    "up": "up",
    "down": "down",
    "left": "left",
    "right": "right",
    "delete": "delete",
    "home": "home",
    "end": "end",
    "pageup": "page_up",
    "pagedown": "page_down",
}


class BrowserController(InputController):
    """Simulates keyboard input for browser-based games."""

    def __init__(self, require_focus_check: bool = True) -> None:
        super().__init__()
        self._require_focus_check = require_focus_check
        self.backend_name = "pynput" if _PYNPUT_AVAILABLE else "pyautogui"
        if _PYNPUT_AVAILABLE:
            self._pynput_controller = _PynputController()
        logger.info("BrowserController initialized using '%s' backend", self.backend_name)

    # ------------------------------------------------------------------
    # Key name resolution (pynput backend only)
    # ------------------------------------------------------------------
    def _resolve_pynput_key(self, key: str):
        name = key.lower()
        special = _SPECIAL_KEY_MAP.get(name)
        if special is not None:
            return getattr(_PynputKey, special)
        if len(name) == 1:
            return name
        # Unknown multi-character name with no special mapping - best
        # effort: try it as a pynput Key enum member (e.g. "f1"), else fall
        # back to sending just the first character rather than crashing.
        if hasattr(_PynputKey, name):
            return getattr(_PynputKey, name)
        logger.warning(
            "Unrecognized key name '%s' for pynput backend; sending '%s' instead",
            key,
            name[0],
        )
        return name[0]

    # ------------------------------------------------------------------
    # InputController interface
    # ------------------------------------------------------------------
    def _press(self, key: str) -> None:
        if self.backend_name == "pynput":
            self._pynput_controller.press(self._resolve_pynput_key(key))
        else:
            pyautogui.keyDown(key)
        logger.debug("[%s] keyDown('%s')", self.backend_name, key)

    def _release(self, key: str) -> None:
        if self.backend_name == "pynput":
            self._pynput_controller.release(self._resolve_pynput_key(key))
        else:
            pyautogui.keyUp(key)
        logger.debug("[%s] keyUp('%s')", self.backend_name, key)

    def is_browser_focused(self, expected_title_fragment: Optional[str] = None) -> bool:
        """Best-effort check that a browser window currently has focus.

        This is intentionally conservative: if the active window title
        cannot be determined (platform limitation / missing dependency),
        we assume focus is fine rather than blocking input entirely.
        """
        try:
            import pygetwindow as gw  # optional dependency, browser mode only

            active = gw.getActiveWindow()
            if active is None:
                return True
            title = (active.title or "").lower()
            browser_hints = ["chrome", "firefox", "edge", "safari", "brave", "opera"]
            focused_on_browser = any(hint in title for hint in browser_hints)
            if expected_title_fragment:
                focused_on_browser = focused_on_browser and expected_title_fragment.lower() in title
            return focused_on_browser
        except ImportError:
            logger.debug("pygetwindow not installed; skipping window focus check")
            return True
        except Exception:
            logger.exception("Window focus check failed; allowing input by default")
            return True
