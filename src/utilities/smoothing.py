"""
smoothing.py

Signal-smoothing helpers used to stabilize noisy landmark coordinates and
steering angles coming from the hand-tracking pipeline. An exponential
moving average (EMA) filter is used because it is cheap to compute and adds
minimal latency compared to heavier filters (e.g. Kalman), which matters for
a real-time gameplay control loop.
"""

from __future__ import annotations

from collections import deque
from typing import Deque, Optional


class ExponentialMovingAverage:
    """Simple, low-latency exponential smoothing filter for scalar values."""

    def __init__(self, alpha: float = 0.35) -> None:
        """
        Args:
            alpha: Smoothing factor in (0, 1]. Higher values track the raw
                signal more closely (less smoothing, less latency); lower
                values produce smoother but laggier output.
        """
        self.alpha = min(max(alpha, 0.01), 1.0)
        self._value: Optional[float] = None

    def update(self, new_value: float) -> float:
        if self._value is None:
            self._value = new_value
        else:
            self._value = self.alpha * new_value + (1 - self.alpha) * self._value
        return self._value

    def reset(self) -> None:
        self._value = None

    @property
    def value(self) -> Optional[float]:
        return self._value


class MovingAverage:
    """Simple windowed moving-average filter, useful for jitter reduction."""

    def __init__(self, window_size: int = 5) -> None:
        self.window_size = max(1, window_size)
        self._buffer: Deque[float] = deque(maxlen=self.window_size)

    def update(self, new_value: float) -> float:
        self._buffer.append(new_value)
        return sum(self._buffer) / len(self._buffer)

    def reset(self) -> None:
        self._buffer.clear()


def apply_dead_zone(value: float, dead_zone: float) -> float:
    """Zero out small values within a dead zone to prevent input drift."""
    if abs(value) <= dead_zone:
        return 0.0
    sign = 1.0 if value > 0 else -1.0
    return sign * (abs(value) - dead_zone)


def clamp(value: float, min_value: float, max_value: float) -> float:
    return max(min_value, min(max_value, value))
