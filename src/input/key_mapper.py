"""
key_mapper.py

Translates high-level DrivingAction / GestureType values into concrete
keyboard key names, based on the user's configured mapping. Kept separate
from the controllers so mappings can be edited live from the Settings UI
without touching input-simulation code.
"""

from __future__ import annotations

from typing import Dict, Optional

from src.core.constants import DrivingAction, GestureType
from src.utilities.logger import get_logger

logger = get_logger(__name__)


class KeyMapper:
    """Resolves configured action -> key and gesture -> action mappings."""

    def __init__(
        self,
        keyboard_mapping: Dict[str, str],
        gesture_mapping: Dict[str, str],
    ) -> None:
        self._keyboard_mapping = dict(keyboard_mapping)
        self._gesture_mapping = dict(gesture_mapping)

    def key_for_action(self, action: DrivingAction) -> Optional[str]:
        return self._keyboard_mapping.get(action.value)

    def action_for_gesture(self, gesture: GestureType) -> Optional[DrivingAction]:
        mapped = self._gesture_mapping.get(gesture.value)
        if mapped is None or mapped == "neutral":
            return None
        try:
            return DrivingAction(mapped)
        except ValueError:
            logger.warning("Gesture '%s' mapped to unknown action '%s'", gesture.value, mapped)
            return None

    def set_action_key(self, action: DrivingAction, key: str) -> None:
        self._keyboard_mapping[action.value] = key
        logger.info("Remapped action '%s' -> key '%s'", action.value, key)

    def set_gesture_action(self, gesture: GestureType, action: Optional[DrivingAction]) -> None:
        self._gesture_mapping[gesture.value] = action.value if action else "neutral"
        logger.info("Remapped gesture '%s' -> action '%s'", gesture.value, action)

    def keyboard_mapping(self) -> Dict[str, str]:
        return dict(self._keyboard_mapping)

    def gesture_mapping(self) -> Dict[str, str]:
        return dict(self._gesture_mapping)
