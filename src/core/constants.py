"""
constants.py

Centralized constant values used throughout the AI Gesture Racing Controller.
Keeping these in a single module avoids "magic numbers/strings" scattered
across the codebase and makes tuning the application much easier.
"""

from enum import Enum, auto
from pathlib import Path

# --------------------------------------------------------------------------
# Filesystem locations
# --------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parents[2]
CONFIG_DIR = PROJECT_ROOT / "config"
PROFILES_DIR = CONFIG_DIR / "profiles"
DEFAULT_CONFIG_PATH = CONFIG_DIR / "default_config.json"
LOG_DIR = PROJECT_ROOT / "logs"
ASSETS_DIR = PROJECT_ROOT / "assets"

# --------------------------------------------------------------------------
# Application metadata
# --------------------------------------------------------------------------
APP_NAME = "AI Gesture Racing Controller"
APP_VERSION = "1.0.0"
ORGANIZATION_NAME = "GestureDrive Studios"

# --------------------------------------------------------------------------
# Hand landmark indices (MediaPipe Hands - 21 landmarks per hand)
# --------------------------------------------------------------------------
WRIST = 0
THUMB_CMC, THUMB_MCP, THUMB_IP, THUMB_TIP = 1, 2, 3, 4
INDEX_MCP, INDEX_PIP, INDEX_DIP, INDEX_TIP = 5, 6, 7, 8
MIDDLE_MCP, MIDDLE_PIP, MIDDLE_DIP, MIDDLE_TIP = 9, 10, 11, 12
RING_MCP, RING_PIP, RING_DIP, RING_TIP = 13, 14, 15, 16
PINKY_MCP, PINKY_PIP, PINKY_DIP, PINKY_TIP = 17, 18, 19, 20

FINGER_TIPS = [THUMB_TIP, INDEX_TIP, MIDDLE_TIP, RING_TIP, PINKY_TIP]
FINGER_PIPS = [THUMB_IP, INDEX_PIP, MIDDLE_PIP, RING_PIP, PINKY_PIP]


class HandLabel(str, Enum):
    LEFT = "Left"
    RIGHT = "Right"


class GameMode(str, Enum):
    BROWSER = "browser"
    DESKTOP = "desktop"


class GestureType(str, Enum):
    NONE = "none"
    THUMB_UP = "thumb_up"
    THUMB_DOWN = "thumb_down"
    OPEN_PALM = "open_palm"
    CLOSED_FIST = "closed_fist"
    VICTORY = "victory"
    PINCH = "pinch"
    OK_SIGN = "ok_sign"
    ROCK_GESTURE = "rock_gesture"
    CUSTOM = "custom"


class DrivingAction(str, Enum):
    ACCELERATE = "accelerate"
    BRAKE = "brake"
    REVERSE = "reverse"
    STEER_LEFT = "steer_left"
    STEER_RIGHT = "steer_right"
    NITRO = "nitro"
    HORN = "horn"
    HANDBRAKE = "handbrake"
    PAUSE = "pause"
    MENU = "menu"
    NEUTRAL = "neutral"


class CalibrationStage(Enum):
    CAMERA_TEST = auto()
    LIGHTING_TEST = auto()
    HAND_DETECTION_TEST = auto()
    DISTANCE_CALIBRATION = auto()
    SENSITIVITY_CALIBRATION = auto()
    GESTURE_CALIBRATION = auto()
    SAVE_SETTINGS = auto()
    COMPLETE = auto()


class AppState(Enum):
    IDLE = auto()
    CALIBRATING = auto()
    RUNNING = auto()
    PAUSED = auto()
    ERROR = auto()


# --------------------------------------------------------------------------
# UI Color Palette (Dark futuristic theme)
# --------------------------------------------------------------------------
class Colors:
    BACKGROUND = "#0b0f19"
    PANEL = "#131926"
    PANEL_ALT = "#1b2333"
    ACCENT_CYAN = "#00e5ff"
    ACCENT_MAGENTA = "#ff2e88"
    ACCENT_GREEN = "#38ff9c"
    ACCENT_AMBER = "#ffb020"
    TEXT_PRIMARY = "#e7ecf5"
    TEXT_SECONDARY = "#8a93a6"
    BORDER = "#232b3d"
    DANGER = "#ff4d4f"


SUPPORTED_GAMES = [
    "Slow Roads",
    "Smash Karts",
    "PolyTrack",
    "Madalin Stunt Cars",
    "Drift Hunters",
    "Need For Speed (Keyboard)",
    "GTA V (Keyboard)",
    "Other keyboard-controlled racing game",
]
