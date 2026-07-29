"""
calibration_wizard.py

Drives the multi-stage first-run calibration flow:
    1. Camera Test
    2. Lighting Test
    3. Hand Detection Test
    4. Distance Calibration
    5. Sensitivity Calibration
    6. Gesture Calibration
    7. Save Settings

This module contains the calibration *logic* (frame analysis, threshold
computation) and is UI-agnostic; src/ui/calibration_ui.py drives it from
the PyQt6 wizard screens.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional

import numpy as np

from src.core.constants import CalibrationStage, HandLabel
from src.ai.gesture_recognizer import GestureRecognizer
from src.vision.camera_manager import CameraManager
from src.vision.hand_tracker import HandTracker, TrackingResult
from src.utilities.logger import get_logger

logger = get_logger(__name__)

MIN_ACCEPTABLE_BRIGHTNESS = 60.0   # mean pixel intensity (0-255)
MAX_ACCEPTABLE_BRIGHTNESS = 220.0


@dataclass
class CalibrationResult:
    lighting_score: float = 0.0
    lighting_ok: bool = False
    detection_rate: float = 0.0
    detection_ok: bool = False
    optimal_distance_ratio: Optional[float] = None
    recommended_sensitivity: float = 1.0
    recommended_dead_zone: float = 6.0
    gesture_samples: Dict[str, int] = field(default_factory=dict)
    stage: CalibrationStage = CalibrationStage.CAMERA_TEST


class CalibrationWizard:
    """Coordinates each calibration stage and accumulates measured results."""

    def __init__(
        self,
        camera_manager: CameraManager,
        hand_tracker: HandTracker,
        gesture_recognizer: GestureRecognizer,
    ) -> None:
        self.camera_manager = camera_manager
        self.hand_tracker = hand_tracker
        self.gesture_recognizer = gesture_recognizer
        self.result = CalibrationResult()

        self._detection_frames = 0
        self._detected_frames = 0
        self._steering_angle_samples: List[float] = []
        self._hand_span_samples: List[float] = []

    # ------------------------------------------------------------------
    # Stage 1: Camera Test
    # ------------------------------------------------------------------
    def test_camera(self) -> bool:
        frame = self.camera_manager.read_frame()
        success = frame is not None
        logger.info("Camera test: %s", "PASS" if success else "FAIL")
        return success

    # ------------------------------------------------------------------
    # Stage 2: Lighting Test
    # ------------------------------------------------------------------
    def test_lighting(self, frame: np.ndarray) -> float:
        """Return a 0-100 lighting quality score based on mean brightness."""
        import cv2

        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        mean_brightness = float(np.mean(gray))

        if mean_brightness < MIN_ACCEPTABLE_BRIGHTNESS:
            score = (mean_brightness / MIN_ACCEPTABLE_BRIGHTNESS) * 50
        elif mean_brightness > MAX_ACCEPTABLE_BRIGHTNESS:
            score = max(0.0, 100 - (mean_brightness - MAX_ACCEPTABLE_BRIGHTNESS))
        else:
            score = 100.0

        self.result.lighting_score = round(score, 1)
        self.result.lighting_ok = score >= 50.0
        logger.info("Lighting test score: %.1f (brightness=%.1f)", score, mean_brightness)
        return score

    # ------------------------------------------------------------------
    # Stage 3: Hand Detection Test
    # ------------------------------------------------------------------
    def record_detection_frame(self, tracking_result: TrackingResult) -> None:
        self._detection_frames += 1
        if len(tracking_result.hands) == 2:
            self._detected_frames += 1

    def finalize_detection_test(self) -> float:
        rate = (
            self._detected_frames / self._detection_frames
            if self._detection_frames > 0
            else 0.0
        )
        self.result.detection_rate = round(rate * 100, 1)
        self.result.detection_ok = rate >= 0.6
        logger.info("Hand detection test: %.1f%% frames with both hands", rate * 100)
        return rate

    # ------------------------------------------------------------------
    # Stage 4: Distance Calibration
    # ------------------------------------------------------------------
    def record_distance_sample(self, tracking_result: TrackingResult) -> None:
        left = tracking_result.hands.get(HandLabel.LEFT)
        right = tracking_result.hands.get(HandLabel.RIGHT)
        if left is not None and right is not None:
            span = float(np.linalg.norm(left.landmarks[0][:2] - right.landmarks[0][:2]))
            self._hand_span_samples.append(span)

    def finalize_distance_calibration(self) -> Optional[float]:
        if not self._hand_span_samples:
            return None
        optimal = float(np.median(self._hand_span_samples))
        self.result.optimal_distance_ratio = round(optimal, 4)
        logger.info("Optimal hand span (normalized): %.4f", optimal)
        return optimal

    # ------------------------------------------------------------------
    # Stage 5: Sensitivity Calibration
    # ------------------------------------------------------------------
    def record_sensitivity_sample(self, angle_degrees: float) -> None:
        self._steering_angle_samples.append(angle_degrees)

    def finalize_sensitivity_calibration(self) -> Dict[str, float]:
        if not self._steering_angle_samples:
            self.result.recommended_sensitivity = 1.0
            self.result.recommended_dead_zone = 6.0
        else:
            max_observed = max(abs(a) for a in self._steering_angle_samples)
            # Scale so the user's observed maximum comfortable rotation maps
            # to a full 45-degree virtual lock.
            self.result.recommended_sensitivity = round(45.0 / max(max_observed, 1e-3), 2)
            noise_floor = float(np.std(self._steering_angle_samples[:10])) if len(
                self._steering_angle_samples
            ) >= 10 else 3.0
            self.result.recommended_dead_zone = round(max(3.0, min(noise_floor * 2, 12.0)), 1)

        logger.info(
            "Sensitivity calibration -> sensitivity=%.2f dead_zone=%.1f",
            self.result.recommended_sensitivity,
            self.result.recommended_dead_zone,
        )
        return {
            "sensitivity": self.result.recommended_sensitivity,
            "dead_zone_degrees": self.result.recommended_dead_zone,
        }

    # ------------------------------------------------------------------
    # Stage 6: Gesture Calibration
    # ------------------------------------------------------------------
    def record_gesture_sample(self, gesture_name: str) -> None:
        self.result.gesture_samples[gesture_name] = (
            self.result.gesture_samples.get(gesture_name, 0) + 1
        )

    # ------------------------------------------------------------------
    # Stage 7: Save
    # ------------------------------------------------------------------
    def build_config_overrides(self) -> Dict[str, Dict[str, float]]:
        return {
            "steering": {
                "sensitivity": self.result.recommended_sensitivity,
                "dead_zone_degrees": self.result.recommended_dead_zone,
            }
        }

    def reset(self) -> None:
        self.result = CalibrationResult()
        self._detection_frames = 0
        self._detected_frames = 0
        self._steering_angle_samples.clear()
        self._hand_span_samples.clear()
