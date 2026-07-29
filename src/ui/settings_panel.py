"""
settings_panel.py

Full Settings tab: camera, resolution, FPS limit, sensitivity/dead zone,
gesture and keyboard mapping tables, theme/language, audio, and profile
management. Emits a `settings_changed` signal so the main window can push
updates into the live engine without restarting the app.
"""

from __future__ import annotations

from typing import Dict

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)
from PyQt6.QtCore import Qt

from src.configuration.config_manager import ConfigManager
from src.configuration.profile_manager import ProfileManager
from src.core.constants import DrivingAction, GestureType
from src.vision.camera_manager import CameraManager


class SettingsPanel(QWidget):
    settings_changed = pyqtSignal()
    profile_selected = pyqtSignal(str)

    def __init__(self, config: ConfigManager, profile_manager: ProfileManager) -> None:
        super().__init__()
        self.config = config
        self.profile_manager = profile_manager

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        container = QWidget()
        scroll.setWidget(container)

        outer = QVBoxLayout(self)
        outer.addWidget(scroll)

        layout = QVBoxLayout(container)
        layout.addWidget(self._build_camera_group())
        layout.addWidget(self._build_steering_group())
        layout.addWidget(self._build_profile_group())
        layout.addWidget(self._build_mapping_group())
        layout.addWidget(self._build_general_group())
        layout.addStretch()

    # ------------------------------------------------------------------
    def _build_camera_group(self) -> QGroupBox:
        box = QGroupBox("Camera")
        form = QFormLayout(box)

        self.camera_combo = QComboBox()
        self.camera_combo.addItem("Detecting cameras…")
        self.refresh_cameras_btn = QPushButton("Refresh Camera List")
        self.refresh_cameras_btn.clicked.connect(self._refresh_cameras)

        self.resolution_combo = QComboBox()
        self.resolution_combo.addItems(["1280x720", "1920x1080", "854x480", "640x480"])

        self.fps_spin = QSpinBox()
        self.fps_spin.setRange(15, 144)
        self.fps_spin.setValue(self.config.get("camera.fps_limit", 60))

        form.addRow("Device:", self.camera_combo)
        form.addRow("", self.refresh_cameras_btn)
        form.addRow("Resolution:", self.resolution_combo)
        form.addRow("FPS Limit:", self.fps_spin)

        self.fps_spin.valueChanged.connect(self._on_change)
        self.resolution_combo.currentTextChanged.connect(self._on_change)
        return box

    def _refresh_cameras(self) -> None:
        self.camera_combo.clear()
        cameras = CameraManager.detect_available_cameras()
        if not cameras:
            self.camera_combo.addItem("No cameras found")
            return
        for cam in cameras:
            status = "OK" if cam.working else "Unresponsive"
            self.camera_combo.addItem(f"Camera {cam.index} ({status})", userData=cam.index)

    # ------------------------------------------------------------------
    def _build_steering_group(self) -> QGroupBox:
        box = QGroupBox("Steering")
        form = QFormLayout(box)

        self.sensitivity_slider = self._make_slider(0.2, 3.0, self.config.get("steering.sensitivity", 1.0))
        self.dead_zone_slider = self._make_slider(0, 20, self.config.get("steering.dead_zone_degrees", 6))
        self.smoothing_slider = self._make_slider(0.05, 0.9, self.config.get("steering.smoothing_factor", 0.35))
        self.assist_checkbox = QCheckBox("Enable Steering Assist")
        self.assist_checkbox.setChecked(self.config.get("steering.steering_assist", True))

        form.addRow("Sensitivity:", self.sensitivity_slider)
        form.addRow("Dead Zone (deg):", self.dead_zone_slider)
        form.addRow("Smoothing:", self.smoothing_slider)
        form.addRow("", self.assist_checkbox)

        self.assist_checkbox.stateChanged.connect(self._on_change)
        return box

    def _make_slider(self, min_v: float, max_v: float, value: float) -> QSlider:
        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setMinimum(0)
        slider.setMaximum(1000)
        span = max_v - min_v
        slider.setValue(int(((value - min_v) / span) * 1000) if span else 0)
        slider.setProperty("min_v", min_v)
        slider.setProperty("max_v", max_v)
        slider.valueChanged.connect(self._on_change)
        return slider

    @staticmethod
    def _slider_value(slider: QSlider) -> float:
        min_v = slider.property("min_v")
        max_v = slider.property("max_v")
        return min_v + (slider.value() / 1000) * (max_v - min_v)

    # ------------------------------------------------------------------
    def _build_profile_group(self) -> QGroupBox:
        box = QGroupBox("Profiles")
        layout = QVBoxLayout(box)

        self.profile_combo = QComboBox()
        self.profile_combo.addItems(self.profile_manager.list_profiles())
        active = self.config.get("active_profile", "racing")
        idx = self.profile_combo.findText(active)
        if idx >= 0:
            self.profile_combo.setCurrentIndex(idx)

        row = QHBoxLayout()
        apply_btn = QPushButton("Apply Profile")
        apply_btn.clicked.connect(lambda: self.profile_selected.emit(self.profile_combo.currentText()))

        self.new_profile_name = QLineEdit()
        self.new_profile_name.setPlaceholderText("New profile name…")
        save_btn = QPushButton("Save Current as Profile")
        save_btn.clicked.connect(self._save_new_profile)

        layout.addWidget(self.profile_combo)
        row.addWidget(apply_btn)
        layout.addLayout(row)
        layout.addWidget(self.new_profile_name)
        layout.addWidget(save_btn)
        return box

    def _save_new_profile(self) -> None:
        name = self.new_profile_name.text().strip()
        if not name:
            return
        self.profile_manager.create_profile_from_current(name, description="User-created profile")
        self.profile_combo.addItem(name)
        self.new_profile_name.clear()

    # ------------------------------------------------------------------
    def _build_mapping_group(self) -> QGroupBox:
        box = QGroupBox("Gesture → Action Mapping")
        layout = QVBoxLayout(box)

        self.mapping_table = QTableWidget(len(GestureType) - 1, 2)
        self.mapping_table.setHorizontalHeaderLabels(["Gesture", "Action"])

        gesture_mapping: Dict[str, str] = self.config.get("gesture_mapping", {})
        actions = ["neutral"] + [a.value for a in DrivingAction]

        row = 0
        for gesture in GestureType:
            if gesture == GestureType.NONE:
                continue
            self.mapping_table.setItem(row, 0, QTableWidgetItem(gesture.value.replace("_", " ").title()))
            combo = QComboBox()
            combo.addItems(actions)
            current = gesture_mapping.get(gesture.value, "neutral")
            if current in actions:
                combo.setCurrentText(current)
            combo.currentTextChanged.connect(self._on_change)
            self.mapping_table.setCellWidget(row, 1, combo)
            row += 1

        self.mapping_table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.mapping_table)
        return box

    def get_gesture_mapping(self) -> Dict[str, str]:
        mapping = {}
        for row in range(self.mapping_table.rowCount()):
            label_item = self.mapping_table.item(row, 0)
            combo = self.mapping_table.cellWidget(row, 1)
            if label_item is None or combo is None:
                continue
            key = label_item.text().lower().replace(" ", "_")
            mapping[key] = combo.currentText()
        return mapping

    # ------------------------------------------------------------------
    def _build_general_group(self) -> QGroupBox:
        box = QGroupBox("General")
        form = QFormLayout(box)

        self.theme_combo = QComboBox()
        self.theme_combo.addItems(["dark_futuristic", "high_contrast"])
        self.theme_combo.setCurrentText(self.config.get("theme", "dark_futuristic"))

        self.language_combo = QComboBox()
        self.language_combo.addItems(["en", "es", "fr", "de", "pt", "hi"])
        self.language_combo.setCurrentText(self.config.get("language", "en"))

        self.audio_checkbox = QCheckBox("Enable Audio Feedback")
        self.audio_checkbox.setChecked(self.config.get("audio.enabled", True))

        self.volume_slider = self._make_slider(0.0, 1.0, self.config.get("audio.volume", 0.6))

        self.debug_checkbox = QCheckBox("Debug Mode (verbose logging)")
        self.debug_checkbox.setChecked(self.config.get("debug_mode", False))

        form.addRow("Theme:", self.theme_combo)
        form.addRow("Language:", self.language_combo)
        form.addRow("", self.audio_checkbox)
        form.addRow("Volume:", self.volume_slider)
        form.addRow("", self.debug_checkbox)
        return box

    # ------------------------------------------------------------------
    def _on_change(self, *_args) -> None:
        self.settings_changed.emit()

    def apply_to_config(self) -> None:
        """Write the current UI state back into the ConfigManager."""
        self.config.set("camera.fps_limit", self.fps_spin.value())
        res_text = self.resolution_combo.currentText()
        try:
            w, h = (int(v) for v in res_text.split("x"))
            self.config.set("camera.resolution", [w, h])
        except ValueError:
            pass

        self.config.set("steering.sensitivity", round(self._slider_value(self.sensitivity_slider), 2))
        self.config.set("steering.dead_zone_degrees", round(self._slider_value(self.dead_zone_slider), 1))
        self.config.set("steering.smoothing_factor", round(self._slider_value(self.smoothing_slider), 2))
        self.config.set("steering.steering_assist", self.assist_checkbox.isChecked())

        self.config.set("gesture_mapping", self.get_gesture_mapping())

        self.config.set("theme", self.theme_combo.currentText())
        self.config.set("language", self.language_combo.currentText())
        self.config.set("audio.enabled", self.audio_checkbox.isChecked())
        self.config.set("audio.volume", round(self._slider_value(self.volume_slider), 2))
        self.config.set("debug_mode", self.debug_checkbox.isChecked())
