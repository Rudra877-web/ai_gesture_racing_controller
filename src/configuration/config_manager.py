"""
config_manager.py

Handles loading, validating, merging, and persisting the application's JSON
configuration. Supports layering a user profile's overrides on top of the
base default configuration.
"""

from __future__ import annotations

import copy
import json
import threading
from pathlib import Path
from typing import Any, Dict

from src.core.constants import DEFAULT_CONFIG_PATH, CONFIG_DIR
from src.utilities.logger import get_logger

logger = get_logger(__name__)


class ConfigManager:
    """Thread-safe manager for reading and writing application settings."""

    def __init__(self, config_path: Path = DEFAULT_CONFIG_PATH) -> None:
        self._config_path = config_path
        self._lock = threading.RLock()
        self._config: Dict[str, Any] = {}
        self.load()

    # ------------------------------------------------------------------
    # Loading / saving
    # ------------------------------------------------------------------
    def load(self) -> Dict[str, Any]:
        with self._lock:
            try:
                with open(self._config_path, "r", encoding="utf-8") as f:
                    self._config = json.load(f)
                logger.info("Configuration loaded from %s", self._config_path)
            except FileNotFoundError:
                logger.warning(
                    "Config file not found at %s, using empty defaults", self._config_path
                )
                self._config = {}
            except json.JSONDecodeError as exc:
                logger.error("Malformed config JSON: %s", exc)
                self._config = {}
            return self._config

    def save(self, path: Path | None = None) -> None:
        target = path or self._config_path
        with self._lock:
            target.parent.mkdir(parents=True, exist_ok=True)
            with open(target, "w", encoding="utf-8") as f:
                json.dump(self._config, f, indent=2)
            logger.info("Configuration saved to %s", target)

    # ------------------------------------------------------------------
    # Access
    # ------------------------------------------------------------------
    def get(self, dotted_key: str, default: Any = None) -> Any:
        """Retrieve a value using dot notation, e.g. 'steering.sensitivity'."""
        with self._lock:
            node: Any = self._config
            for part in dotted_key.split("."):
                if isinstance(node, dict) and part in node:
                    node = node[part]
                else:
                    return default
            return node

    def set(self, dotted_key: str, value: Any) -> None:
        with self._lock:
            parts = dotted_key.split(".")
            node = self._config
            for part in parts[:-1]:
                node = node.setdefault(part, {})
            node[parts[-1]] = value

    def as_dict(self) -> Dict[str, Any]:
        with self._lock:
            return copy.deepcopy(self._config)

    def merge_overrides(self, overrides: Dict[str, Any]) -> None:
        """Deep-merge a dict of overrides (e.g. from a profile) into config."""
        with self._lock:
            self._config = _deep_merge(self._config, overrides)

    def reset_to_defaults(self) -> None:
        with self._lock:
            self.load()


def _deep_merge(base: Dict[str, Any], overrides: Dict[str, Any]) -> Dict[str, Any]:
    result = copy.deepcopy(base)
    for key, value in overrides.items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = copy.deepcopy(value)
    return result
