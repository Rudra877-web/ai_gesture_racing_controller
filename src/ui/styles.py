"""
styles.py

Centralized Qt Style Sheet (QSS) for the dark futuristic theme used across
the whole application. Keeping styling in one place ensures visual
consistency between the dashboard, settings panel, and calibration wizard.
"""

from src.core.constants import Colors

MAIN_STYLESHEET = f"""
QWidget {{
    background-color: {Colors.BACKGROUND};
    color: {Colors.TEXT_PRIMARY};
    font-family: 'Segoe UI', 'Inter', sans-serif;
    font-size: 13px;
}}

QMainWindow {{
    background-color: {Colors.BACKGROUND};
}}

QFrame#panel, QGroupBox {{
    background-color: {Colors.PANEL};
    border: 1px solid {Colors.BORDER};
    border-radius: 10px;
}}

QGroupBox {{
    margin-top: 14px;
    padding: 12px;
    font-weight: 600;
    color: {Colors.ACCENT_CYAN};
}}

QGroupBox::title {{
    subcontrol-origin: margin;
    left: 10px;
    padding: 0 6px;
}}

QLabel#metricValue {{
    color: {Colors.ACCENT_CYAN};
    font-size: 20px;
    font-weight: 700;
}}

QLabel#metricLabel {{
    color: {Colors.TEXT_SECONDARY};
    font-size: 11px;
    text-transform: uppercase;
    letter-spacing: 1px;
}}

QPushButton {{
    background-color: {Colors.PANEL_ALT};
    color: {Colors.TEXT_PRIMARY};
    border: 1px solid {Colors.BORDER};
    border-radius: 8px;
    padding: 8px 16px;
    font-weight: 600;
}}

QPushButton:hover {{
    border: 1px solid {Colors.ACCENT_CYAN};
    color: {Colors.ACCENT_CYAN};
}}

QPushButton:pressed {{
    background-color: {Colors.ACCENT_CYAN};
    color: {Colors.BACKGROUND};
}}

QPushButton#dangerButton {{
    border: 1px solid {Colors.DANGER};
    color: {Colors.DANGER};
}}

QPushButton#dangerButton:hover {{
    background-color: {Colors.DANGER};
    color: {Colors.BACKGROUND};
}}

QPushButton#primaryButton {{
    background-color: {Colors.ACCENT_CYAN};
    color: {Colors.BACKGROUND};
    border: none;
}}

QPushButton#primaryButton:hover {{
    background-color: {Colors.ACCENT_GREEN};
}}

QTabWidget::pane {{
    border: 1px solid {Colors.BORDER};
    border-radius: 8px;
    top: -1px;
}}

QTabBar::tab {{
    background: {Colors.PANEL};
    color: {Colors.TEXT_SECONDARY};
    padding: 10px 18px;
    border-top-left-radius: 8px;
    border-top-right-radius: 8px;
    margin-right: 2px;
}}

QTabBar::tab:selected {{
    background: {Colors.PANEL_ALT};
    color: {Colors.ACCENT_CYAN};
    font-weight: 600;
}}

QSlider::groove:horizontal {{
    height: 4px;
    background: {Colors.BORDER};
    border-radius: 2px;
}}

QSlider::handle:horizontal {{
    background: {Colors.ACCENT_CYAN};
    width: 16px;
    height: 16px;
    margin: -6px 0;
    border-radius: 8px;
}}

QComboBox, QSpinBox, QDoubleSpinBox, QLineEdit {{
    background-color: {Colors.PANEL_ALT};
    border: 1px solid {Colors.BORDER};
    border-radius: 6px;
    padding: 6px 8px;
}}

QComboBox:hover, QSpinBox:hover, QDoubleSpinBox:hover, QLineEdit:hover {{
    border: 1px solid {Colors.ACCENT_CYAN};
}}

QProgressBar {{
    background-color: {Colors.PANEL_ALT};
    border: 1px solid {Colors.BORDER};
    border-radius: 6px;
    text-align: center;
    color: {Colors.TEXT_PRIMARY};
}}

QProgressBar::chunk {{
    background-color: {Colors.ACCENT_CYAN};
    border-radius: 6px;
}}

QListWidget {{
    background-color: {Colors.PANEL_ALT};
    border: 1px solid {Colors.BORDER};
    border-radius: 6px;
}}

QCheckBox::indicator {{
    width: 16px;
    height: 16px;
    border-radius: 4px;
    border: 1px solid {Colors.BORDER};
    background: {Colors.PANEL_ALT};
}}

QCheckBox::indicator:checked {{
    background: {Colors.ACCENT_CYAN};
    border: 1px solid {Colors.ACCENT_CYAN};
}}

QStatusBar {{
    background-color: {Colors.PANEL};
    color: {Colors.TEXT_SECONDARY};
    border-top: 1px solid {Colors.BORDER};
}}
"""
