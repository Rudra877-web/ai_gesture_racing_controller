"""
camera_manager.py

Handles webcam discovery, opening, configuration (resolution/FPS), and
frame capture. Designed to fail gracefully and report actionable errors
(camera disconnected, permission denied, unsupported resolution, etc.)
rather than crashing the application.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass
from typing import List, Optional, Tuple

import cv2
import numpy as np

from src.utilities.logger import get_logger

logger = get_logger(__name__)

MAX_CAMERA_PROBE_INDEX = 6


class CameraError(Exception):
    """Raised for any unrecoverable camera failure."""


@dataclass
class CameraInfo:
    index: int
    working: bool
    resolution: Tuple[int, int]


class CameraManager:
    """Thread-safe wrapper around cv2.VideoCapture with auto-detection."""

    def __init__(self, device_index: int = 0, resolution: Tuple[int, int] = (1280, 720)) -> None:
        self._device_index = device_index
        self._resolution = resolution
        self._capture: Optional[cv2.VideoCapture] = None
        self._lock = threading.Lock()
        self._is_open = False

    # ------------------------------------------------------------------
    # Discovery
    # ------------------------------------------------------------------
    @staticmethod
    def detect_available_cameras(max_index: int = MAX_CAMERA_PROBE_INDEX) -> List[CameraInfo]:
        """Probe camera indices 0..max_index and report which ones respond."""
        available: List[CameraInfo] = []
        for idx in range(max_index):
            cap = cv2.VideoCapture(idx)
            if cap is not None and cap.isOpened():
                ok, frame = cap.read()
                width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
                height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
                available.append(CameraInfo(index=idx, working=ok, resolution=(width, height)))
            cap.release()
        logger.info("Camera detection found %d device(s)", len(available))
        return available

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------
    def open(self, device_index: Optional[int] = None) -> None:
        with self._lock:
            self._device_index = device_index if device_index is not None else self._device_index
            self._capture = cv2.VideoCapture(self._device_index)

            if not self._capture.isOpened():
                self._is_open = False
                raise CameraError(
                    f"Unable to open camera at index {self._device_index}. "
                    "It may be disconnected, in use by another application, "
                    "or access may have been denied by the OS."
                )

            width, height = self._resolution
            self._capture.set(cv2.CAP_PROP_FRAME_WIDTH, width)
            self._capture.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
            self._is_open = True
            logger.info(
                "Camera %d opened at requested resolution %sx%s",
                self._device_index, width, height,
            )

    def set_resolution(self, width: int, height: int) -> None:
        with self._lock:
            self._resolution = (width, height)
            if self._capture is not None and self._is_open:
                self._capture.set(cv2.CAP_PROP_FRAME_WIDTH, width)
                self._capture.set(cv2.CAP_PROP_FRAME_HEIGHT, height)

    def read_frame(self) -> Optional[np.ndarray]:
        """Read a single BGR frame. Returns None if the read failed."""
        with self._lock:
            if self._capture is None or not self._is_open:
                return None
            ok, frame = self._capture.read()
            if not ok or frame is None:
                logger.warning("Camera frame read failed (device may be disconnected).")
                return None
            return frame

    def get_actual_resolution(self) -> Tuple[int, int]:
        with self._lock:
            if self._capture is None:
                return self._resolution
            width = int(self._capture.get(cv2.CAP_PROP_FRAME_WIDTH))
            height = int(self._capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
            return width, height

    def is_open(self) -> bool:
        return self._is_open

    def release(self) -> None:
        with self._lock:
            if self._capture is not None:
                self._capture.release()
            self._is_open = False
            logger.info("Camera released")

    def __enter__(self) -> "CameraManager":
        self.open()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.release()
