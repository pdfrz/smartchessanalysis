"""
Configuration loading and validation for chess plugin.

Handles loading engine configurations and analysis profiles.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from .models import EngineConfig

logger = logging.getLogger(__name__)


class ConfigError(Exception):
    """Configuration loading or validation error."""

    pass


class Config:
    """Plugin configuration manager."""

    def __init__(self, config_path: Path | None = None) -> None:
        """
        Initialize configuration.

        Args:
            config_path: Path to configuration file (JSON)
        """
        self.config_path = config_path
        self.engines: dict[str, EngineConfig] = {}
        self.analysis_profiles: dict[str, dict[str, Any]] = {}
        self.settings: dict[str, Any] = {}

        if config_path and config_path.exists():
            self.load_from_file(config_path)

    def load_from_file(self, config_path: Path) -> None:
        """
        Load configuration from JSON file.

        Args:
            config_path: Path to JSON configuration file

        Raises:
            ConfigError: If file cannot be loaded or is invalid
        """
        try:
            with open(config_path, "r", encoding="utf-8") as f:
                data = json.load(f)

            self._parse_config(data)
            logger.info(f"Loaded configuration from {config_path}")

        except FileNotFoundError:
            raise ConfigError(f"Configuration file not found: {config_path}")
        except json.JSONDecodeError as e:
            raise ConfigError(f"Invalid JSON in configuration file: {e}")
        except Exception as e:
            raise ConfigError(f"Failed to load configuration: {e}")

    def _parse_config(self, data: dict[str, Any]) -> None:
        """Parse configuration dictionary."""
        # Load engines
        engines_data = data.get("engines", {})
        for name, engine_data in engines_data.items():
            try:
                self.engines[name] = EngineConfig.from_dict(engine_data)
            except Exception as e:
                logger.warning(f"Failed to load engine '{name}': {e}")

        # Load analysis profiles
        self.analysis_profiles = data.get("analysis_profiles", {})

        # Load general settings
        self.settings = data.get("settings", {})

    def get_engine_config(self, name: str) -> EngineConfig | None:
        """
        Get engine configuration by name.

        Args:
            name: Engine name

        Returns:
            EngineConfig or None if not found
        """
        return self.engines.get(name)

    def get_analysis_profile(self, name: str) -> dict[str, Any] | None:
        """
        Get analysis profile by name.

        Args:
            name: Profile name (e.g., "fast", "balanced", "deep")

        Returns:
            Profile dictionary or None if not found
        """
        return self.analysis_profiles.get(name)

    def get_setting(self, key: str, default: Any = None) -> Any:
        """
        Get a setting value.

        Args:
            key: Setting key
            default: Default value if key not found

        Returns:
            Setting value or default
        """
        return self.settings.get(key, default)

    @classmethod
    def create_default_config(cls, output_path: Path) -> None:
        """
        Create a default configuration file.

        Args:
            output_path: Path to write configuration file
        """
        default_config = {
            "engines": {
                "stockfish": {
                    "path": "stockfish.exe",
                    "name": "Stockfish",
                    "options": {"Threads": 4, "Hash": 128, "MultiPV": 1},
                },
                "leela": {
                    "path": "lc0.exe",
                    "name": "Leela Chess Zero",
                    "options": {"Threads": 2, "Backend": "cuda", "NNCacheSize": "2000000"},
                },
            },
            "analysis_profiles": {
                "fast": {"depth": 15, "time": 1000, "multipv": 1},
                "balanced": {"depth": 20, "time": 5000, "multipv": 2},
                "deep": {"depth": 30, "time": 30000, "multipv": 3},
            },
            "settings": {"log_level": "INFO", "enable_tablebase": False},
        }

        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(default_config, f, indent=2)

        logger.info(f"Created default configuration at {output_path}")
