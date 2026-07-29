"""
gesture_recognizer.py

Rule-based static-gesture classifier operating on MediaPipe hand landmarks.
Recognizes: Thumb Up, Thumb Down, Open Palm, Closed Fist, Victory Sign,
Pinch, OK Sign, and Rock Gesture. Designed to be extended with custom
gestures via a simple geometric-rule interface, and includes temporal
debouncing so a single noisy frame can't flicker the recognized gesture.
"""

from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass
from typing import Deque, Dict, Optional

import numpy as np

from src.core.constants import (
    GestureType,
    HandLabel,
    THUMB_TIP,
    THUMB_IP,
    THUMB_MCP,
    INDEX_TIP,
    INDEX_PIP,
    INDEX_MCP,
    MIDDLE_TIP,
    MIDDLE_PIP,
    MIDDLE_MCP,
    RING_TIP,
    RING_PIP,
    RING_MCP,
    PINKY_TIP,
    PINKY_PIP,
    PINKY_MCP,
    WRIST,
)
from src.vision.hand_tracker import HandResult

PINCH_DISTANCE_THRESHOLD = 0.055
DEBOUNCE_FRAMES = 4


@dataclass
class GestureResult:
    gesture: GestureType
    confidence: float
    hand: Optional[HandLabel] = None


def _distance(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.linalg.norm(a[:2] - b[:2]))


def _is_finger_extended(landmarks: np.ndarray, tip: int, pip: int, mcp: int) -> bool:
    """A finger is considered extended if the tip is further from the wrist
    than the pip joint, using distance rather than pure y-comparison so the
    check works regardless of hand rotation."""
    wrist = landmarks[WRIST][:2]
    tip_dist = np.linalg.norm(landmarks[tip][:2] - wrist)
    pip_dist = np.linalg.norm(landmarks[pip][:2] - wrist)
    return tip_dist > pip_dist * 1.05


def _is_thumb_extended(landmarks: np.ndarray, label: HandLabel) -> bool:
    tip = landmarks[THUMB_TIP][:2]
    mcp = landmarks[THUMB_MCP][:2]
    index_mcp = landmarks[INDEX_MCP][:2]
    # Thumb is "extended" (out to the side) if it is farther from the index
    # MCP than the thumb MCP is - i.e. it has splayed away from the palm.
    return np.linalg.norm(tip - index_mcp) > np.linalg.norm(mcp - index_mcp) * 1.15


class GestureRecognizer:
    """Classifies static hand gestures with temporal debouncing."""

    def __init__(self, debounce_frames: int = DEBOUNCE_FRAMES) -> None:
        self._history: Dict[HandLabel, Deque[GestureType]] = {
            HandLabel.LEFT: deque(maxlen=debounce_frames),
            HandLabel.RIGHT: deque(maxlen=debounce_frames),
        }

    def recognize(self, hand: HandResult) -> GestureResult:
        raw_gesture = self._classify_raw(hand)
        history = self._history[hand.label]
        history.append(raw_gesture)

        stable_gesture = self._most_common(history)
        confidence = history.count(stable_gesture) / len(history)

        return GestureResult(gesture=stable_gesture, confidence=confidence, hand=hand.label)

    def recognize_all(self, hands: Dict[HandLabel, HandResult]) -> Dict[HandLabel, GestureResult]:
        return {label: self.recognize(hand) for label, hand in hands.items()}

    # ------------------------------------------------------------------
    # Internal classification rules
    # ------------------------------------------------------------------
    def _classify_raw(self, hand: HandResult) -> GestureType:
        lm = hand.landmarks
        label = hand.label

        thumb_up = _is_finger_extended(lm, THUMB_TIP, THUMB_IP, THUMB_MCP) or _is_thumb_extended(lm, label)
        index_up = _is_finger_extended(lm, INDEX_TIP, INDEX_PIP, INDEX_MCP)
        middle_up = _is_finger_extended(lm, MIDDLE_TIP, MIDDLE_PIP, MIDDLE_MCP)
        ring_up = _is_finger_extended(lm, RING_TIP, RING_PIP, RING_MCP)
        pinky_up = _is_finger_extended(lm, PINKY_TIP, PINKY_PIP, PINKY_MCP)

        extended_count = sum([index_up, middle_up, ring_up, pinky_up])

        # Pinch: thumb tip very close to index tip.
        pinch_dist = _distance(lm[THUMB_TIP], lm[INDEX_TIP])
        if pinch_dist < PINCH_DISTANCE_THRESHOLD and not middle_up and not ring_up:
            return GestureType.PINCH

        # OK sign: thumb+index form a circle (similar to pinch) while the
        # other three fingers are extended and spread.
        if pinch_dist < PINCH_DISTANCE_THRESHOLD * 1.3 and middle_up and ring_up and pinky_up:
            return GestureType.OK_SIGN

        # Closed fist: no fingers extended, thumb tucked.
        if extended_count == 0 and not thumb_up:
            return GestureType.CLOSED_FIST

        # Open palm: all five extended.
        if extended_count == 4 and thumb_up:
            return GestureType.OPEN_PALM

        # Victory / peace sign: index + middle extended, ring + pinky down.
        if index_up and middle_up and not ring_up and not pinky_up:
            return GestureType.VICTORY

        # Rock gesture (devil horns): index + pinky extended, middle+ring down.
        if index_up and pinky_up and not middle_up and not ring_up:
            return GestureType.ROCK_GESTURE

        # Thumb up / down: only thumb extended, decided by vertical position
        # of the thumb tip relative to the wrist.
        if thumb_up and extended_count == 0:
            wrist_y = lm[WRIST][1]
            thumb_y = lm[THUMB_TIP][1]
            return GestureType.THUMB_UP if thumb_y < wrist_y else GestureType.THUMB_DOWN

        return GestureType.NONE

    @staticmethod
    def _most_common(history: Deque[GestureType]) -> GestureType:
        if not history:
            return GestureType.NONE
        counts: Dict[GestureType, int] = {}
        for g in history:
            counts[g] = counts.get(g, 0) + 1
        return max(counts.items(), key=lambda kv: kv[1])[0]

    def reset(self) -> None:
        for hist in self._history.values():
            hist.clear()
