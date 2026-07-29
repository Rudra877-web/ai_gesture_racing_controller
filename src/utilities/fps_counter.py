"""
fps_counter.py

Lightweight rolling FPS counter and frame-time limiter used by the webcam
engine to report performance and keep processing at a target frame rate.
"""

from __future__ import annotations

import time
from collections import deque


class FPSCounter:
    """Computes a smoothed frames-per-second value using a rolling window."""

    def __init__(self, window_size: int = 30) -> None:
        self._timestamps: deque[float] = deque(maxlen=window_size)

    def tick(self) -> float:
        """Register a new frame and return the current smoothed FPS."""
        now = time.perf_counter()
        self._timestamps.append(now)
        if len(self._timestamps) < 2:
            return 0.0
        elapsed = self._timestamps[-1] - self._timestamps[0]
        if elapsed <= 0:
            return 0.0
        return (len(self._timestamps) - 1) / elapsed

    def reset(self) -> None:
        self._timestamps.clear()


class FrameRateLimiter:
    """Sleeps just enough to cap a loop at a target FPS, minimizing CPU use."""

    def __init__(self, target_fps: int = 60) -> None:
        self.set_target(target_fps)
        self._last_time = time.perf_counter()

    def set_target(self, target_fps: int) -> None:
        self.target_fps = max(1, target_fps)
        self._frame_duration = 1.0 / self.target_fps

    def wait(self) -> None:
        now = time.perf_counter()
        elapsed = now - self._last_time
        remaining = self._frame_duration - elapsed
        if remaining > 0:
            time.sleep(remaining)
        self._last_time = time.perf_counter()
