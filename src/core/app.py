"""
app.py

The GestureRacingEngine ties together the camera, hand tracker, steering
calculator, gesture recognizer, key mapper, and input controller into a
single real-time processing pipeline. It runs on a dedicated thread so the
PyQt6 UI stays responsive, and emits Qt signals with per-frame telemetry
that the dashboard subscribes to.
"""

from __future__ import annotations

import threading
import time
from typing import Optional, Set

from PyQt6.QtCore import QObject, pyqtSignal

from src.core.constants import AppState, DrivingAction, GameMode, HandLabel
from src.ai.gesture_recognizer import GestureRecognizer
from src.ai.steering_calculator import SteeringCalculator
from src.configuration.config_manager import ConfigManager
from src.controllers.browser_controller import BrowserController
from src.controllers.desktop_controller import DesktopController
from src.controllers.input_controller import InputController
from src.input.key_mapper import KeyMapper
from src.utilities.fps_counter import FPSCounter, FrameRateLimiter
from src.utilities.logger import get_logger
from src.vision.camera_manager import CameraError, CameraManager
from src.vision.hand_tracker import HandTracker

logger = get_logger(__name__)


class FrameTelemetry:
    """Plain data bag describing one processed frame, sent to the UI."""

    __slots__ = (
        "frame",
        "fps",
        "steering_angle",
        "speed_percent",
        "gesture_label",
        "active_keys",
        "tracking_confidence",
        "state",
        "hands_detected",
    )

    def __init__(self, **kwargs) -> None:
        for key, value in kwargs.items():
            setattr(self, key, value)


class GestureRacingEngine(QObject):
    """Owns and drives the full gesture-to-input processing pipeline."""

    frame_ready = pyqtSignal(object)     # emits FrameTelemetry
    error_occurred = pyqtSignal(str)
    state_changed = pyqtSignal(object)   # emits AppState

    def __init__(self, config_manager: ConfigManager) -> None:
        super().__init__()
        self.config = config_manager
        self.state = AppState.IDLE

        self.camera_manager = CameraManager(
            device_index=self.config.get("camera.device_index", 0),
            resolution=tuple(self.config.get("camera.resolution", [1280, 720])),
        )
        self.hand_tracker = HandTracker(
            max_num_hands=self.config.get("tracking.max_num_hands", 2),
            min_detection_confidence=self.config.get("tracking.min_detection_confidence", 0.7),
            min_tracking_confidence=self.config.get("tracking.min_tracking_confidence", 0.6),
            model_complexity=self.config.get("tracking.model_complexity", 1),
        )
        self.steering_calculator = SteeringCalculator(
            sensitivity=self.config.get("steering.sensitivity", 1.0),
            dead_zone_degrees=self.config.get("steering.dead_zone_degrees", 6),
            max_angle_degrees=self.config.get("steering.max_angle_degrees", 45),
            smoothing_factor=self.config.get("steering.smoothing_factor", 0.35),
            steering_assist=self.config.get("steering.steering_assist", True),
        )
        self.gesture_recognizer = GestureRecognizer()
        self.key_mapper = KeyMapper(
            keyboard_mapping=self.config.get("keyboard_mapping", {}),
            gesture_mapping=self.config.get("gesture_mapping", {}),
        )

        self.input_controller: InputController = self._build_input_controller()
        self._fps_counter = FPSCounter()
        self._frame_limiter = FrameRateLimiter(self.config.get("camera.fps_limit", 60))

        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._pause_event = threading.Event()

    # ------------------------------------------------------------------
    # Setup
    # ------------------------------------------------------------------
    def _build_input_controller(self) -> InputController:
        mode = GameMode(self.config.get("game_mode", "browser"))
        if mode == GameMode.DESKTOP:
            return DesktopController()
        return BrowserController()

    def set_game_mode(self, mode: GameMode) -> None:
        self.config.set("game_mode", mode.value)
        self.input_controller.release_all()
        self.input_controller = self._build_input_controller()
        logger.info("Game mode switched to '%s'", mode.value)

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------
    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            logger.warning("Engine already running")
            return

        try:
            self.camera_manager.open()
        except CameraError as exc:
            logger.error("Failed to start engine: %s", exc)
            self.error_occurred.emit(str(exc))
            self._set_state(AppState.ERROR)
            return

        self._stop_event.clear()
        self._pause_event.clear()
        self._thread = threading.Thread(target=self._run_loop, name="GestureEngineThread", daemon=True)
        self._thread.start()
        self._set_state(AppState.RUNNING)
        logger.info("Gesture racing engine started")

    def pause(self) -> None:
        self._pause_event.set()
        self.input_controller.release_all()
        self._set_state(AppState.PAUSED)

    def resume(self) -> None:
        self._pause_event.clear()
        self._set_state(AppState.RUNNING)

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=2.0)
        self.input_controller.release_all()
        self.camera_manager.release()
        self._set_state(AppState.IDLE)
        logger.info("Gesture racing engine stopped")

    def _set_state(self, state: AppState) -> None:
        self.state = state
        self.state_changed.emit(state)

    # ------------------------------------------------------------------
    # Main processing loop (runs on background thread)
    # ------------------------------------------------------------------
    def _run_loop(self) -> None:
        consecutive_failures = 0
        while not self._stop_event.is_set():
            if self._pause_event.is_set():
                time.sleep(0.05)
                continue

            frame = self.camera_manager.read_frame()
            if frame is None:
                consecutive_failures += 1
                if consecutive_failures > 30:
                    self.error_occurred.emit("Camera appears to be disconnected.")
                    self._set_state(AppState.ERROR)
                    break
                time.sleep(0.05)
                continue
            consecutive_failures = 0

            telemetry = self._process_frame(frame)
            self.frame_ready.emit(telemetry)
            self._frame_limiter.wait()

    def _process_frame(self, frame) -> FrameTelemetry:
        tracking_result = self.hand_tracker.process(frame)
        annotated_frame = self.hand_tracker.draw_landmarks(frame, tracking_result)

        steering = self.steering_calculator.compute(tracking_result.hands)
        gestures = self.gesture_recognizer.recognize_all(tracking_result.hands)

        desired_keys: Set[str] = set()

        # --- Steering -> left/right keys -----------------------------
        if steering.normalized > 0.15:
            key = self.key_mapper.key_for_action(DrivingAction.STEER_RIGHT)
            if key:
                desired_keys.add(key)
        elif steering.normalized < -0.15:
            key = self.key_mapper.key_for_action(DrivingAction.STEER_LEFT)
            if key:
                desired_keys.add(key)

        # --- Both hands present & roughly forward -> accelerate -------
        speed_percent = 0.0
        if steering.hands_present:
            speed_percent = max(0.0, 100.0 - abs(steering.normalized) * 40.0)
            key = self.key_mapper.key_for_action(DrivingAction.ACCELERATE)
            if key:
                desired_keys.add(key)

        # --- Gestures -> mapped actions --------------------------------
        primary_gesture_label = "none"
        best_confidence = 0.0
        for label, gesture_result in gestures.items():
            logger.debug(
                "Gesture detected: hand=%s gesture=%s confidence=%.2f",
                label.value,
                gesture_result.gesture.value,
                gesture_result.confidence,
            )
            if gesture_result.confidence > best_confidence:
                best_confidence = gesture_result.confidence
                primary_gesture_label = gesture_result.gesture.value

            action = self.key_mapper.action_for_gesture(gesture_result.gesture)
            if action is None:
                continue
            key = self.key_mapper.key_for_action(action)
            if key:
                desired_keys.add(key)

        logger.debug("desired_keys for this frame: %s", desired_keys)
        self.input_controller.apply_key_set(desired_keys)
        logger.debug("active_keys after apply_key_set: %s", self.input_controller.active_keys)

        fps = self._fps_counter.tick()
        avg_confidence = (
            sum(h.confidence for h in tracking_result.hands.values()) / len(tracking_result.hands)
            if tracking_result.hands
            else 0.0
        )

        return FrameTelemetry(
            frame=annotated_frame,
            fps=fps,
            steering_angle=steering.angle_degrees,
            speed_percent=speed_percent,
            gesture_label=primary_gesture_label,
            active_keys=self.input_controller.active_keys,
            tracking_confidence=avg_confidence,
            state=self.state,
            hands_detected=len(tracking_result.hands),
        )

    def apply_live_config(self) -> None:
        """Push current config values into the running components."""
        self.steering_calculator.update_settings(
            sensitivity=self.config.get("steering.sensitivity"),
            dead_zone_degrees=self.config.get("steering.dead_zone_degrees"),
            max_angle_degrees=self.config.get("steering.max_angle_degrees"),
            smoothing_factor=self.config.get("steering.smoothing_factor"),
            steering_assist=self.config.get("steering.steering_assist"),
        )
        self._frame_limiter.set_target(self.config.get("camera.fps_limit", 60))
        self.key_mapper = KeyMapper(
            keyboard_mapping=self.config.get("keyboard_mapping", {}),
            gesture_mapping=self.config.get("gesture_mapping", {}),
        )
        logger.info("Live configuration applied to engine")

    def shutdown(self) -> None:
        self.stop()
        self.hand_tracker.close()
