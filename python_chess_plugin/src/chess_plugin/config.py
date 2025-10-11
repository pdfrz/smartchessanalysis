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
from .gpu_detector import GPUDetector, BackendInfo

logger = logging.getLogger(__name__)


class ConfigError(Exception):
    """Configuration loading or validation error."""

    pass


class Config:
    """Plugin configuration manager."""

    def __init__(self, config_path: Path | None = None, auto_detect_gpu: bool = True) -> None:
        """
        Initialize configuration.

        Args:
            config_path: Path to configuration file (JSON)
            auto_detect_gpu: Whether to auto-detect GPU capabilities
        """
        self.config_path = config_path
        self.engines: dict[str, EngineConfig] = {}
        self.analysis_profiles: dict[str, dict[str, Any]] = {}
        self.settings: dict[str, Any] = {}
        self.logging_config: dict[str, Any] = {}
        self.gpu_config: dict[str, Any] = {}

        # GPU detection
        self.gpu_detector: GPUDetector | None = None
        self.detected_backend: BackendInfo | None = None

        if auto_detect_gpu:
            self.gpu_detector = GPUDetector()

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
        # Load GPU configuration
        self.gpu_config = data.get("gpu", {})

        # Load logging configuration
        self.logging_config = data.get("logging", {})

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

    def detect_gpu_and_optimize(self, lc0_path: Path | str | None = None) -> BackendInfo | None:
        """
        Detect GPU capabilities and optimize engine configuration.

        Args:
            lc0_path: Path to lc0 executable for backend detection

        Returns:
            Detected backend info or None
        """
        if not self.gpu_detector:
            logger.warning("GPU detection disabled")
            return None

        # Detect GPU and backends
        backend_info = self.gpu_detector.detect_all(lc0_path)
        self.detected_backend = backend_info

        logger.info(f"Detected backend: {backend_info.backend.value} (available={backend_info.available})")

        if backend_info.gpu_info:
            logger.info(f"GPU: {backend_info.gpu_info.name} ({backend_info.gpu_info.memory_mb} MB)")

        # Auto-optimize Leela configuration if enabled
        if self.gpu_config.get("auto_optimize", True) and backend_info.available:
            self._optimize_leela_config(backend_info)

        return backend_info

    def _optimize_leela_config(self, backend_info: BackendInfo) -> None:
        """
        Optimize Leela configuration based on detected backend.

        Args:
            backend_info: Detected backend information
        """
        # Get recommended options
        recommended_options = self.gpu_detector.get_recommended_options(backend_info)

        # Update Leela config if it exists
        if "leela" in self.engines:
            leela_config = self.engines["leela"]

            # Merge recommended options (don't overwrite explicit user settings)
            for key, value in recommended_options.items():
                if key not in leela_config.options:
                    leela_config.options[key] = value
                    logger.info(f"Auto-configured Leela option: {key}={value}")

            logger.info("Optimized Leela configuration for detected backend")

    def get_logging_config(self, key: str, default: Any = None) -> Any:
        """
        Get logging configuration value.

        Args:
            key: Config key
            default: Default value

        Returns:
            Configuration value
        """
        return self.logging_config.get(key, default)

    def is_logging_enabled(self) -> bool:
        """Check if move-by-move logging is enabled."""
        return self.logging_config.get("enable_move_logging", False)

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
                    "path": "stockfish-windows-x86-64-avx2/stockfish/stockfish-windows-x86-64-avx2.exe",
                    "name": "Stockfish 17",
                    "options": {"Threads": 6, "Hash": 2048, "MultiPV": 1},
                },
                "leela": {
                    "path": "lc0-v0.32.0-windows-cpu-dnnl/lc0.exe",
                    "name": "Leela Chess Zero",
                    "options": {
                        "Backend": "AUTO_DETECT",
                        "Threads": "2",
                        "NNCacheSize": "2000000",
                        "WeightsFile": "lc0-v0.32.0-windows-cpu-dnnl/791556.pb.gz",
                    },
                },
            },
            "analysis_profiles": {
                "fast": {"depth": 15, "time": 1000, "multipv": 1},
                "balanced": {"depth": 20, "time": 5000, "multipv": 2},
                "deep": {"depth": 30, "time": 30000, "multipv": 3},
            },
            "gpu": {
                "auto_detect": True,
                "auto_optimize": True,
                "preferred_backend": "cudnn",
                "fallback_to_cpu": True,
                "gpu_id": 0,
            },
            "logging": {
                "enable_move_logging": True,
                "log_directory": "logs/sessions",
                "format": "json",
                "compression": False,
                "rotation_size_mb": 100,
                "capture_info_lines": True,
                "real_time_streaming": False,
            },
            "settings": {"log_level": "INFO", "enable_tablebase": False},
        }

        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(default_config, f, indent=2)

        logger.info(f"Created default configuration at {output_path}")
