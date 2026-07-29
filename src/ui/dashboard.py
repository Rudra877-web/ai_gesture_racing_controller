"""
dashboard.py

The main real-time "cockpit" view: live camera feed with landmark overlay,
plus telemetry cards for FPS, steering angle, speed %, detected gesture,
active keys, tracking confidence, calibration status, game mode, and
overall performance.
"""

from __future__ import annotations

import cv2
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QImage, QPixmap
from PyQt6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from src.core.constants import AppState, Colors, GameMode
from src.core.app import FrameTelemetry


class MetricCard(QFrame):
    """Small reusable widget displaying a single labeled telemetry metric."""

    def __init__(self, label: str, initial_value: str = "--") -> None:
        super().__init__()
        self.setObjectName("panel")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 10)

        self._value_label = QLabel(initial_value)
        self._value_label.setObjectName("metricValue")

        self._title_label = QLabel(label.upper())
        self._title_label.setObjectName("metricLabel")

        layout.addWidget(self._value_label)
        layout.addWidget(self._title_label)

    def set_value(self, value: str) -> None:
        self._value_label.setText(value)


class VideoPanel(QFrame):
    """Displays the annotated webcam feed."""

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("panel")
        layout = QVBoxLayout(self)
        self._label = QLabel("Waiting for camera…")
        self._label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._label.setMinimumSize(640, 360)
        self._label.setStyleSheet(f"color: {Colors.TEXT_SECONDARY}; font-size: 15px;")
        layout.addWidget(self._label)

    def update_frame(self, bgr_frame) -> None:
        rgb = cv2.cvtColor(bgr_frame, cv2.COLOR_BGR2RGB)
        h, w, ch = rgb.shape
        image = QImage(rgb.data, w, h, ch * w, QImage.Format.Format_RGB888)
        pixmap = QPixmap.fromImage(image).scaled(
            self._label.width(),
            self._label.height(),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        self._label.setPixmap(pixmap)


class SteeringWheelIndicator(QFrame):
    """Simple visual gauge showing the current steering angle."""

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("panel")
        self._angle = 0.0
        layout = QVBoxLayout(self)
        self._label = QLabel("STEERING: 0.0°")
        self._label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._label.setObjectName("metricValue")
        layout.addWidget(self._label)

    def set_angle(self, angle: float) -> None:
        self._angle = angle
        direction = "LEFT" if angle < -1 else "RIGHT" if angle > 1 else "CENTER"
        self._label.setText(f"STEERING: {angle:+.1f}°  ({direction})")


class Dashboard(QWidget):
    """Primary cockpit screen combining video feed and live telemetry."""

    def __init__(self) -> None:
        super().__init__()
        root = QHBoxLayout(self)

        self.video_panel = VideoPanel()
        root.addWidget(self.video_panel, stretch=3)

        sidebar = QVBoxLayout()

        self.steering_indicator = SteeringWheelIndicator()
        sidebar.addWidget(self.steering_indicator)

        grid_frame = QFrame()
        grid = QGridLayout(grid_frame)
        self.fps_card = MetricCard("FPS")
        self.speed_card = MetricCard("Speed %")
        self.gesture_card = MetricCard("Gesture")
        self.confidence_card = MetricCard("Tracking Confidence")
        self.keys_card = MetricCard("Active Keys")
        self.mode_card = MetricCard("Game Mode")
        self.calibration_card = MetricCard("Calibration")
        self.state_card = MetricCard("Status")

        cards = [
            self.fps_card, self.speed_card,
            self.gesture_card, self.confidence_card,
            self.keys_card, self.mode_card,
            self.calibration_card, self.state_card,
        ]
        for i, card in enumerate(cards):
            grid.addWidget(card, i // 2, i % 2)

        sidebar.addWidget(grid_frame)

        controls = QHBoxLayout()
        self.start_button = QPushButton("Start")
        self.start_button.setObjectName("primaryButton")
        self.pause_button = QPushButton("Pause")
        self.stop_button = QPushButton("Stop")
        self.stop_button.setObjectName("dangerButton")
        controls.addWidget(self.start_button)
        controls.addWidget(self.pause_button)
        controls.addWidget(self.stop_button)
        sidebar.addLayout(controls)

        sidebar.addStretch()
        root.addLayout(sidebar, stretch=2)

        self.mode_card.set_value(GameMode.BROWSER.value.capitalize())
        self.calibration_card.set_value("Not calibrated")
        self.state_card.set_value(AppState.IDLE.name.title())

    def update_telemetry(self, telemetry: FrameTelemetry) -> None:
        self.video_panel.update_frame(telemetry.frame)
        self.steering_indicator.set_angle(telemetry.steering_angle)
        self.fps_card.set_value(f"{telemetry.fps:.1f}")
        self.speed_card.set_value(f"{telemetry.speed_percent:.0f}%")
        self.gesture_card.set_value(telemetry.gesture_label.replace("_", " ").title())
        self.confidence_card.set_value(f"{telemetry.tracking_confidence * 100:.0f}%")
        keys_display = ", ".join(sorted(telemetry.active_keys)).upper() or "None"
        self.keys_card.set_value(keys_display)
        self.state_card.set_value(telemetry.state.name.title())

    def set_calibration_status(self, status: str) -> None:
        self.calibration_card.set_value(status)

    def set_game_mode_display(self, mode: GameMode) -> None:
        self.mode_card.set_value(mode.value.capitalize())
