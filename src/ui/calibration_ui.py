"""
calibration_ui.py

PyQt6 wizard screens driving the CalibrationWizard through its seven
stages: Camera Test, Lighting Test, Hand Detection Test, Distance
Calibration, Sensitivity Calibration, Gesture Calibration, and Save
Settings. Uses a QTimer to poll the camera/tracker at ~30fps while each
stage is active, without blocking the Qt event loop.
"""

from __future__ import annotations

from typing import Optional

import cv2
from PyQt6.QtCore import QTimer, pyqtSignal
from PyQt6.QtGui import QImage, QPixmap
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from src.calibration.calibration_wizard import CalibrationWizard
from src.core.constants import CalibrationStage, Colors, GestureType
from src.utilities.logger import get_logger

logger = get_logger(__name__)

STAGE_ORDER = [
    CalibrationStage.CAMERA_TEST,
    CalibrationStage.LIGHTING_TEST,
    CalibrationStage.HAND_DETECTION_TEST,
    CalibrationStage.DISTANCE_CALIBRATION,
    CalibrationStage.SENSITIVITY_CALIBRATION,
    CalibrationStage.GESTURE_CALIBRATION,
    CalibrationStage.SAVE_SETTINGS,
]

STAGE_TITLES = {
    CalibrationStage.CAMERA_TEST: "Camera Test",
    CalibrationStage.LIGHTING_TEST: "Lighting Test",
    CalibrationStage.HAND_DETECTION_TEST: "Hand Detection Test",
    CalibrationStage.DISTANCE_CALIBRATION: "Distance Calibration",
    CalibrationStage.SENSITIVITY_CALIBRATION: "Sensitivity Calibration",
    CalibrationStage.GESTURE_CALIBRATION: "Gesture Calibration",
    CalibrationStage.SAVE_SETTINGS: "Save Settings",
}

STAGE_INSTRUCTIONS = {
    CalibrationStage.CAMERA_TEST: "Checking that your webcam is accessible…",
    CalibrationStage.LIGHTING_TEST: "Hold still — measuring lighting conditions.",
    CalibrationStage.HAND_DETECTION_TEST: "Show both hands to the camera clearly.",
    CalibrationStage.DISTANCE_CALIBRATION: "Sit at your normal playing distance with both hands raised.",
    CalibrationStage.SENSITIVITY_CALIBRATION: "Slowly turn your virtual wheel fully left, then fully right.",
    CalibrationStage.GESTURE_CALIBRATION: "Perform each gesture when prompted: Thumb Up, Fist, Victory, Pinch.",
    CalibrationStage.SAVE_SETTINGS: "Calibration complete. Review and save your settings.",
}

GESTURE_CALIBRATION_TARGETS = [
    GestureType.THUMB_UP,
    GestureType.CLOSED_FIST,
    GestureType.VICTORY,
    GestureType.PINCH,
    GestureType.OK_SIGN,
    GestureType.ROCK_GESTURE,
]


class CalibrationWizardWidget(QWidget):
    """Guides the user through the full calibration flow inside the app."""

    calibration_finished = pyqtSignal(dict)  # emits config overrides

    def __init__(self, wizard: CalibrationWizard) -> None:
        super().__init__()
        self.wizard = wizard
        self._stage_index = 0
        self._gesture_target_index = 0
        self._frames_in_stage = 0

        layout = QVBoxLayout(self)

        self.title_label = QLabel()
        self.title_label.setStyleSheet(f"font-size: 20px; font-weight: 700; color: {Colors.ACCENT_CYAN};")
        self.instruction_label = QLabel()
        self.instruction_label.setWordWrap(True)

        self.video_label = QLabel()
        self.video_label.setMinimumSize(480, 270)
        self.video_label.setStyleSheet(f"background-color: {Colors.PANEL}; border-radius: 8px;")

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, len(STAGE_ORDER))

        self.status_label = QLabel("")
        self.status_label.setStyleSheet(f"color: {Colors.TEXT_SECONDARY};")

        nav_row = QHBoxLayout()
        self.back_button = QPushButton("Back")
        self.next_button = QPushButton("Next")
        self.next_button.setObjectName("primaryButton")
        self.skip_button = QPushButton("Skip Wizard")
        nav_row.addWidget(self.back_button)
        nav_row.addWidget(self.skip_button)
        nav_row.addStretch()
        nav_row.addWidget(self.next_button)

        layout.addWidget(self.title_label)
        layout.addWidget(self.instruction_label)
        layout.addWidget(self.video_label)
        layout.addWidget(self.progress_bar)
        layout.addWidget(self.status_label)
        layout.addLayout(nav_row)

        self.back_button.clicked.connect(self._go_back)
        self.next_button.clicked.connect(self._go_next)
        self.skip_button.clicked.connect(self._skip)

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)

        self._enter_stage(0)

    # ------------------------------------------------------------------
    def _current_stage(self) -> CalibrationStage:
        return STAGE_ORDER[self._stage_index]

    def _enter_stage(self, index: int) -> None:
        self._stage_index = max(0, min(index, len(STAGE_ORDER) - 1))
        stage = self._current_stage()
        self._frames_in_stage = 0
        self._gesture_target_index = 0

        self.title_label.setText(f"Step {self._stage_index + 1}/{len(STAGE_ORDER)}: {STAGE_TITLES[stage]}")
        self.instruction_label.setText(STAGE_INSTRUCTIONS[stage])
        self.progress_bar.setValue(self._stage_index)
        self.back_button.setEnabled(self._stage_index > 0)
        self.next_button.setText(
            "Finish" if stage == CalibrationStage.SAVE_SETTINGS else "Next"
        )

        if stage == CalibrationStage.CAMERA_TEST:
            ok = self.wizard.test_camera()
            self.status_label.setText("Camera responding correctly." if ok else "No camera detected.")
        elif stage == CalibrationStage.HAND_DETECTION_TEST:
            self.wizard._detection_frames = 0
            self.wizard._detected_frames = 0

        self._timer.start(33)  # ~30 fps polling

    def _tick(self) -> None:
        frame = self.wizard.camera_manager.read_frame()
        if frame is None:
            self.status_label.setText("Waiting for camera frame…")
            return

        stage = self._current_stage()
        tracking_result = self.wizard.hand_tracker.process(frame)
        annotated = self.wizard.hand_tracker.draw_landmarks(frame, tracking_result)
        self._display_frame(annotated)
        self._frames_in_stage += 1

        if stage == CalibrationStage.LIGHTING_TEST:
            score = self.wizard.test_lighting(frame)
            self.status_label.setText(f"Lighting score: {score:.0f}/100")

        elif stage == CalibrationStage.HAND_DETECTION_TEST:
            self.wizard.record_detection_frame(tracking_result)
            self.status_label.setText(
                f"Detected hands in {self.wizard._detected_frames}/{self.wizard._detection_frames} frames"
            )

        elif stage == CalibrationStage.DISTANCE_CALIBRATION:
            self.wizard.record_distance_sample(tracking_result)
            self.status_label.setText(f"Samples collected: {len(self.wizard._hand_span_samples)}")

        elif stage == CalibrationStage.SENSITIVITY_CALIBRATION:
            from src.core.constants import HandLabel
            import math
            left = tracking_result.hands.get(HandLabel.LEFT)
            right = tracking_result.hands.get(HandLabel.RIGHT)
            if left is not None and right is not None:
                dx = right.landmarks[0][0] - left.landmarks[0][0]
                dy = -(right.landmarks[0][1] - left.landmarks[0][1])
                angle = math.degrees(math.atan2(dy, dx))
                self.wizard.record_sensitivity_sample(angle)
                self.status_label.setText(f"Current wheel angle: {angle:+.1f}°")

        elif stage == CalibrationStage.GESTURE_CALIBRATION:
            self._handle_gesture_stage(tracking_result)

    def _handle_gesture_stage(self, tracking_result) -> None:
        if self._gesture_target_index >= len(GESTURE_CALIBRATION_TARGETS):
            self.status_label.setText("All gestures sampled. Click Next to continue.")
            return

        target = GESTURE_CALIBRATION_TARGETS[self._gesture_target_index]
        self.status_label.setText(f"Perform: {target.value.replace('_', ' ').title()}")

        for hand in tracking_result.hands.values():
            result = self.wizard.gesture_recognizer.recognize(hand)
            if result.gesture == target and result.confidence > 0.7:
                self.wizard.record_gesture_sample(target.value)
                self._gesture_target_index += 1
                break

    def _display_frame(self, bgr_frame) -> None:
        rgb = cv2.cvtColor(bgr_frame, cv2.COLOR_BGR2RGB)
        h, w, ch = rgb.shape
        image = QImage(rgb.data, w, h, ch * w, QImage.Format.Format_RGB888)
        pixmap = QPixmap.fromImage(image).scaled(
            self.video_label.width(), self.video_label.height()
        )
        self.video_label.setPixmap(pixmap)

    # ------------------------------------------------------------------
    def _go_next(self) -> None:
        stage = self._current_stage()

        if stage == CalibrationStage.HAND_DETECTION_TEST:
            self.wizard.finalize_detection_test()
        elif stage == CalibrationStage.DISTANCE_CALIBRATION:
            self.wizard.finalize_distance_calibration()
        elif stage == CalibrationStage.SENSITIVITY_CALIBRATION:
            self.wizard.finalize_sensitivity_calibration()
        elif stage == CalibrationStage.SAVE_SETTINGS:
            self._timer.stop()
            overrides = self.wizard.build_config_overrides()
            self.calibration_finished.emit(overrides)
            return

        self._enter_stage(self._stage_index + 1)

    def _go_back(self) -> None:
        self._enter_stage(self._stage_index - 1)

    def _skip(self) -> None:
        self._timer.stop()
        self.calibration_finished.emit({})
