"""
steering_calculator.py

Converts the positions of the left and right hands into a virtual steering
wheel angle, analogous to holding a real steering wheel. The angle is
computed from the vector between the two wrists (or palm centers) relative
to horizontal, then smoothed, dead-zoned, clamped, and optionally boosted
by a steering-assist curve.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, Optional

import numpy as np

from src.core.constants import HandLabel
from src.utilities.smoothing import ExponentialMovingAverage, apply_dead_zone, clamp
from src.vision.hand_tracker import HandResult


@dataclass
class SteeringOutput:
    angle_degrees: float          # smoothed, dead-zoned, clamped angle
    raw_angle_degrees: float      # unprocessed angle before filtering
    normalized: float             # -1.0 (full left) .. 1.0 (full right)
    hands_present: bool


class SteeringCalculator:
    """Computes a virtual steering-wheel angle from two-hand landmark data."""

    def __init__(
        self,
        sensitivity: float = 1.0,
        dead_zone_degrees: float = 6.0,
        max_angle_degrees: float = 45.0,
        smoothing_factor: float = 0.35,
        steering_assist: bool = True,
    ) -> None:
        self.sensitivity = sensitivity
        self.dead_zone_degrees = dead_zone_degrees
        self.max_angle_degrees = max_angle_degrees
        self.steering_assist = steering_assist
        self._filter = ExponentialMovingAverage(alpha=smoothing_factor)

    def update_settings(
        self,
        sensitivity: Optional[float] = None,
        dead_zone_degrees: Optional[float] = None,
        max_angle_degrees: Optional[float] = None,
        smoothing_factor: Optional[float] = None,
        steering_assist: Optional[bool] = None,
    ) -> None:
        if sensitivity is not None:
            self.sensitivity = sensitivity
        if dead_zone_degrees is not None:
            self.dead_zone_degrees = dead_zone_degrees
        if max_angle_degrees is not None:
            self.max_angle_degrees = max_angle_degrees
        if smoothing_factor is not None:
            self._filter.alpha = min(max(smoothing_factor, 0.01), 1.0)
        if steering_assist is not None:
            self.steering_assist = steering_assist

    def compute(self, hands: Dict[HandLabel, HandResult]) -> SteeringOutput:
        left = hands.get(HandLabel.LEFT)
        right = hands.get(HandLabel.RIGHT)

        if left is None or right is None:
            # Not enough data to form a virtual wheel this frame; hold the
            # last smoothed value rather than snapping to zero, so a brief
            # tracking dropout doesn't jerk the car straight.
            last_value = self._filter.value or 0.0
            return SteeringOutput(
                angle_degrees=last_value,
                raw_angle_degrees=0.0,
                normalized=self._to_normalized(last_value),
                hands_present=False,
            )

        left_wrist = left.landmarks[0][:2]   # (x, y) normalized
        right_wrist = right.landmarks[0][:2]

        # Vector from left hand to right hand; image y-axis grows downward,
        # so we invert dy to get a conventional "clockwise = positive" feel.
        dx = right_wrist[0] - left_wrist[0]
        dy = -(right_wrist[1] - left_wrist[1])

        raw_angle_rad = math.atan2(dy, dx)
        raw_angle_deg = math.degrees(raw_angle_rad)

        # A perfectly level "steering wheel" produces angle 0; tilt the
        # right hand down (clockwise turn) to steer right, etc.
        smoothed = self._filter.update(raw_angle_deg)

        adjusted = smoothed * self.sensitivity
        adjusted = apply_dead_zone(adjusted, self.dead_zone_degrees)

        if self.steering_assist:
            adjusted = self._apply_assist_curve(adjusted)

        adjusted = clamp(adjusted, -self.max_angle_degrees, self.max_angle_degrees)

        return SteeringOutput(
            angle_degrees=adjusted,
            raw_angle_degrees=raw_angle_deg,
            normalized=self._to_normalized(adjusted),
            hands_present=True,
        )

    def _apply_assist_curve(self, angle: float) -> float:
        """Ease-in curve: gentle near center, more responsive near the edges.

        This makes fine steering corrections easier while still allowing
        full-lock turns without requiring extreme hand rotation.
        """
        sign = 1.0 if angle >= 0 else -1.0
        magnitude = abs(angle) / self.max_angle_degrees
        eased = magnitude ** 1.6
        return sign * eased * self.max_angle_degrees

    def _to_normalized(self, angle: float) -> float:
        if self.max_angle_degrees == 0:
            return 0.0
        return clamp(angle / self.max_angle_degrees, -1.0, 1.0)

    def reset(self) -> None:
        self._filter.reset()
