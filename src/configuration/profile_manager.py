"""
profile_manager.py

Manages user profiles (e.g. Racing, Arcade, Simulation, or custom profiles).
Each profile is a JSON file under config/profiles/ containing overrides that
are merged on top of the base configuration.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

from src.core.constants import PROFILES_DIR
from src.configuration.config_manager import ConfigManager
from src.utilities.logger import get_logger

logger = get_logger(__name__)


class ProfileManager:
    """Discovers, loads, saves, and applies user profiles."""

    def __init__(self, config_manager: ConfigManager, profiles_dir: Path = PROFILES_DIR) -> None:
        self._config_manager = config_manager
        self._profiles_dir = profiles_dir
        self._profiles_dir.mkdir(parents=True, exist_ok=True)

    def list_profiles(self) -> List[str]:
        """Return the list of available profile names (without extension)."""
        return sorted(p.stem for p in self._profiles_dir.glob("*.json"))

    def load_profile(self, name: str) -> Dict[str, Any]:
        path = self._profiles_dir / f"{name}.json"
        if not path.exists():
            raise FileNotFoundError(f"Profile '{name}' not found at {path}")
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        logger.info("Loaded profile '%s'", name)
        return data

    def apply_profile(self, name: str) -> None:
        """Merge the given profile's overrides into the active configuration."""
        profile = self.load_profile(name)
        overrides = {k: v for k, v in profile.items() if k not in ("name", "description")}
        self._config_manager.merge_overrides(overrides)
        self._config_manager.set("active_profile", name)
        logger.info("Applied profile '%s'", name)

    def save_profile(self, name: str, data: Dict[str, Any]) -> None:
        path = self._profiles_dir / f"{name}.json"
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        logger.info("Saved profile '%s' to %s", name, path)

    def delete_profile(self, name: str) -> None:
        path = self._profiles_dir / f"{name}.json"
        if path.exists():
            path.unlink()
            logger.info("Deleted profile '%s'", name)

    def create_profile_from_current(self, name: str, description: str = "") -> None:
        """Snapshot the current live configuration into a new named profile."""
        current = self._config_manager.as_dict()
        profile_data = {
            "name": name,
            "description": description,
            "steering": current.get("steering", {}),
            "gesture_mapping": current.get("gesture_mapping", {}),
        }
        self.save_profile(name, profile_data)
