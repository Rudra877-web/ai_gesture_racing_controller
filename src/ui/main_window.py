"""
main_window.py

Top-level QMainWindow that hosts the calibration wizard (first run), and
the main tabbed interface (Dashboard / Settings / Supported Games) once
calibration is complete. Wires UI actions to the GestureRacingEngine and
handles top-level error dialogs.
"""

from __future__ import annotations

from PyQt6.QtWidgets import (
    QLabel,
    QListWidget,
    QMainWindow,
    QMessageBox,
    QStackedWidget,
    QStatusBar,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from src.ai.gesture_recognizer import GestureRecognizer
from src.calibration.calibration_wizard import CalibrationWizard
from src.configuration.config_manager import ConfigManager
from src.configuration.profile_manager import ProfileManager
from src.core.app import GestureRacingEngine
from src.core.constants import APP_NAME, APP_VERSION, AppState, GameMode, SUPPORTED_GAMES
from src.ui.calibration_ui import CalibrationWizardWidget
from src.ui.dashboard import Dashboard
from src.ui.settings_panel import SettingsPanel
from src.ui.styles import MAIN_STYLESHEET
from src.utilities.logger import get_logger
from src.vision.camera_manager import CameraManager
from src.vision.hand_tracker import HandTracker

logger = get_logger(__name__)


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} v{APP_VERSION}")
        self.resize(1280, 800)
        self.setStyleSheet(MAIN_STYLESHEET)

        self.config = ConfigManager()
        self.profile_manager = ProfileManager(self.config)
        self.engine = GestureRacingEngine(self.config)

        self._stack = QStackedWidget()
        self.setCentralWidget(self._stack)

        self._status_bar = QStatusBar()
        self.setStatusBar(self._status_bar)
        self._status_bar.showMessage("Ready")

        self._build_calibration_screen()
        self._build_main_interface()

        self._stack.setCurrentWidget(self.calibration_widget)

        self.engine.frame_ready.connect(self.dashboard.update_telemetry)
        self.engine.error_occurred.connect(self._on_engine_error)
        self.engine.state_changed.connect(self._on_state_changed)

    # ------------------------------------------------------------------
    def _build_calibration_screen(self) -> None:
        camera_manager = CameraManager(
            device_index=self.config.get("camera.device_index", 0),
            resolution=tuple(self.config.get("camera.resolution", [1280, 720])),
        )
        try:
            camera_manager.open()
        except Exception:
            logger.exception("Could not open camera for calibration wizard")

        hand_tracker = HandTracker()
        gesture_recognizer = GestureRecognizer()
        wizard = CalibrationWizard(camera_manager, hand_tracker, gesture_recognizer)

        self.calibration_widget = CalibrationWizardWidget(wizard)
        self.calibration_widget.calibration_finished.connect(self._on_calibration_finished)
        self._calibration_camera = camera_manager

        self._stack.addWidget(self.calibration_widget)

    def _on_calibration_finished(self, overrides: dict) -> None:
        if overrides:
            self.config.merge_overrides(overrides)
            self.config.save()
        self._calibration_camera.release()
        self.dashboard.set_calibration_status("Calibrated")
        self._stack.setCurrentWidget(self.main_tabs)
        logger.info("Calibration complete, entering main interface")

    # ------------------------------------------------------------------
    def _build_main_interface(self) -> None:
        self.main_tabs = QTabWidget()

        self.dashboard = Dashboard()
        self.dashboard.start_button.clicked.connect(self._on_start)
        self.dashboard.pause_button.clicked.connect(self._on_pause)
        self.dashboard.stop_button.clicked.connect(self._on_stop)

        self.settings_panel = SettingsPanel(self.config, self.profile_manager)
        self.settings_panel.settings_changed.connect(self._on_settings_changed)
        self.settings_panel.profile_selected.connect(self._on_profile_selected)

        games_widget = self._build_games_widget()

        self.main_tabs.addTab(self.dashboard, "Dashboard")
        self.main_tabs.addTab(self.settings_panel, "Settings")
        self.main_tabs.addTab(games_widget, "Supported Games")

        self._stack.addWidget(self.main_tabs)

    def _build_games_widget(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.addWidget(QLabel("Supported Keyboard-Controlled Racing Games"))
        game_list = QListWidget()
        game_list.addItems(SUPPORTED_GAMES)
        layout.addWidget(game_list)
        return widget

    # ------------------------------------------------------------------
    # Engine controls
    # ------------------------------------------------------------------
    def _on_start(self) -> None:
        self.engine.apply_live_config()
        self.engine.start()

    def _on_pause(self) -> None:
        if self.engine.state == AppState.RUNNING:
            self.engine.pause()
            self.dashboard.pause_button.setText("Resume")
        elif self.engine.state == AppState.PAUSED:
            self.engine.resume()
            self.dashboard.pause_button.setText("Pause")

    def _on_stop(self) -> None:
        self.engine.stop()
        self.dashboard.pause_button.setText("Pause")

    def _on_settings_changed(self) -> None:
        self.settings_panel.apply_to_config()
        self.config.save()
        self.engine.apply_live_config()
        mode = GameMode(self.config.get("game_mode", "browser"))
        self.dashboard.set_game_mode_display(mode)
        self._status_bar.showMessage("Settings applied", 3000)

    def _on_profile_selected(self, name: str) -> None:
        if not name:
            return
        try:
            self.profile_manager.apply_profile(name)
            self.config.save()
            self.engine.apply_live_config()
            self._status_bar.showMessage(f"Profile '{name}' applied", 3000)
        except FileNotFoundError:
            QMessageBox.warning(self, "Profile Not Found", f"Profile '{name}' could not be loaded.")

    def _on_engine_error(self, message: str) -> None:
        self._status_bar.showMessage(f"Error: {message}", 8000)
        QMessageBox.critical(self, "Engine Error", message)

    def _on_state_changed(self, state: AppState) -> None:
        self._status_bar.showMessage(f"Engine state: {state.name.title()}")

    # ------------------------------------------------------------------
    def closeEvent(self, event) -> None:
        logger.info("Shutting down application")
        self.engine.shutdown()
        event.accept()
