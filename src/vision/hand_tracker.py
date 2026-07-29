"""
hand_tracker.py

Wraps the MediaPipe Hand Landmarker (Tasks API) to detect up to two hands
and all 21 landmarks per hand. Provides stable, structured landmark data to
the rest of the pipeline (steering calculator, gesture recognizer) and
gracefully handles temporary hand loss between frames.

NOTE ON MEDIAPIPE VERSION:
MediaPipe >= 0.10.x removed the legacy ``mp.solutions`` API (it is not
available at all on Python 3.13 builds). Hand tracking is now implemented
on top of the modern MediaPipe Tasks API (``mediapipe.tasks.python.vision``),
which uses a downloadable ``.task`` model bundle instead of the old
``mp.solutions.hands.Hands`` class.
"""

from __future__ import annotations

import time
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
import mediapipe as mp
from mediapipe.tasks.python import BaseOptions
from mediapipe.tasks.python import vision as mp_vision

from src.core.constants import ASSETS_DIR, HandLabel
from src.utilities.logger import get_logger

logger = get_logger(__name__)

# How long (seconds) we tolerate a hand disappearing before treating it as
# genuinely lost, rather than a single dropped frame.
HAND_LOSS_GRACE_PERIOD = 0.5

# Location the HandLandmarker model bundle is cached to on first run.
MODEL_DIR = ASSETS_DIR / "models"
MODEL_PATH = MODEL_DIR / "hand_landmarker.task"

# Official Google-hosted MediaPipe HandLandmarker model bundle (float16).
MODEL_DOWNLOAD_URL = (
    "https://storage.googleapis.com/mediapipe-models/hand_landmarker/"
    "hand_landmarker/float16/1/hand_landmarker.task"
)

# The Tasks API no longer exposes ``HAND_CONNECTIONS`` the way the old
# ``mp.solutions.hands`` module did, so the skeleton topology (which pairs
# of the 21 landmarks should be connected by a line when drawing) is
# reproduced here. This is the standard MediaPipe hand topology and has not
# changed between API versions.
HAND_CONNECTIONS: List[tuple] = [
    (0, 1), (1, 2), (2, 3), (3, 4),          # thumb
    (0, 5), (5, 6), (6, 7), (7, 8),          # index
    (5, 9), (9, 10), (10, 11), (11, 12),     # middle
    (9, 13), (13, 14), (14, 15), (15, 16),   # ring
    (13, 17), (17, 18), (18, 19), (19, 20),  # pinky
    (0, 17),                                 # palm base
]


@dataclass
class HandResult:
    label: HandLabel
    landmarks: np.ndarray  # shape (21, 3) - normalized x, y, z
    confidence: float
    timestamp: float = field(default_factory=time.perf_counter)


@dataclass
class TrackingResult:
    hands: Dict[HandLabel, HandResult]
    frame_had_detection: bool


def _ensure_model_downloaded(model_path: Path = MODEL_PATH) -> Path:
    """Make sure the HandLandmarker `.task` model bundle exists locally.

    The new MediaPipe Tasks API does not ship the hand-tracking model
    inside the pip package; it must be downloaded once and pointed to via
    ``BaseOptions(model_asset_path=...)``. We cache it under the project's
    assets directory so subsequent launches start instantly offline.
    """
    model_path.parent.mkdir(parents=True, exist_ok=True)

    if model_path.exists() and model_path.stat().st_size > 0:
        return model_path

    logger.info("HandLandmarker model not found locally, downloading it...")
    try:
        tmp_path = model_path.with_suffix(".task.download")
        urllib.request.urlretrieve(MODEL_DOWNLOAD_URL, tmp_path)
        tmp_path.replace(model_path)
        logger.info("HandLandmarker model downloaded to %s", model_path)
    except Exception as exc:  # noqa: BLE001 - surfaced to the caller
        raise RuntimeError(
            "Failed to download the required MediaPipe HandLandmarker model "
            f"from {MODEL_DOWNLOAD_URL}. Check your internet connection, or "
            f"manually download the file and place it at {model_path}."
        ) from exc

    return model_path


class HandTracker:
    """Real-time two-hand landmark tracker built on the MediaPipe Tasks API."""

    def __init__(
        self,
        max_num_hands: int = 2,
        min_detection_confidence: float = 0.7,
        min_tracking_confidence: float = 0.6,
        model_complexity: int = 1,
    ) -> None:
        # `model_complexity` is kept as a constructor argument for backward
        # compatibility with callers/config files, but the Tasks API's
        # HandLandmarker model bundle does not expose a complexity switch,
        # so it is accepted and intentionally unused.
        del model_complexity

        model_path = _ensure_model_downloaded()

        base_options = BaseOptions(model_asset_path=str(model_path))
        options = mp_vision.HandLandmarkerOptions(
            base_options=base_options,
            running_mode=mp_vision.RunningMode.VIDEO,
            num_hands=max_num_hands,
            min_hand_detection_confidence=min_detection_confidence,
            min_hand_presence_confidence=min_detection_confidence,
            min_tracking_confidence=min_tracking_confidence,
        )
        self._landmarker = mp_vision.HandLandmarker.create_from_options(options)

        # VIDEO running mode requires strictly increasing timestamps (ms)
        # across calls; we track our own monotonic counter for this.
        self._start_time = time.perf_counter()
        self._last_timestamp_ms = -1

        # Remember the last known-good result per hand to smooth over
        # single-frame dropouts (e.g. motion blur, brief occlusion).
        self._last_seen: Dict[HandLabel, HandResult] = {}

    def _next_timestamp_ms(self) -> int:
        timestamp_ms = int((time.perf_counter() - self._start_time) * 1000)
        if timestamp_ms <= self._last_timestamp_ms:
            timestamp_ms = self._last_timestamp_ms + 1
        self._last_timestamp_ms = timestamp_ms
        return timestamp_ms

    def process(self, bgr_frame: np.ndarray) -> TrackingResult:
        """Run detection on a single BGR frame and return structured results."""
        import cv2  # local import keeps module import cheap if unused

        rgb_frame = cv2.cvtColor(bgr_frame, cv2.COLOR_BGR2RGB)
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb_frame)

        timestamp_ms = self._next_timestamp_ms()
        results = self._landmarker.detect_for_video(mp_image, timestamp_ms)

        hands: Dict[HandLabel, HandResult] = {}
        had_detection = False

        if results.hand_landmarks and results.handedness:
            had_detection = True
            for hand_landmarks, handedness in zip(
                results.hand_landmarks, results.handedness
            ):
                category = handedness[0]
                label_str = category.category_name  # "Left" / "Right"
                confidence = category.score
                try:
                    label = HandLabel(label_str)
                except ValueError:
                    continue

                coords = np.array(
                    [[lm.x, lm.y, lm.z] for lm in hand_landmarks],
                    dtype=np.float32,
                )
                hand_result = HandResult(label=label, landmarks=coords, confidence=confidence)
                hands[label] = hand_result
                self._last_seen[label] = hand_result

        # Apply grace period: if a hand briefly disappeared, reuse its last
        # known position for a short window rather than snapping controls
        # to neutral, which would feel jittery to the player.
        now = time.perf_counter()
        for label, last in list(self._last_seen.items()):
            if label not in hands and (now - last.timestamp) < HAND_LOSS_GRACE_PERIOD:
                hands[label] = last
            elif label not in hands:
                del self._last_seen[label]

        return TrackingResult(hands=hands, frame_had_detection=had_detection)

    def draw_landmarks(self, bgr_frame: np.ndarray, tracking_result: TrackingResult) -> np.ndarray:
        """Draw landmark overlays onto a copy of the frame for the dashboard."""
        import cv2

        annotated = bgr_frame.copy()
        h, w, _ = annotated.shape

        for hand in tracking_result.hands.values():
            points = [(int(x * w), int(y * h)) for x, y, _ in hand.landmarks]
            for start_idx, end_idx in HAND_CONNECTIONS:
                cv2.line(annotated, points[start_idx], points[end_idx], (0, 229, 255), 2)
            for point in points:
                cv2.circle(annotated, point, 3, (56, 255, 156), -1)
        return annotated

    def close(self) -> None:
        self._landmarker.close()
        logger.info("HandTracker closed")
