"""
Chess engine lifecycle management.

This module handles initialization, configuration, and cleanup of UCI chess engines
using python-chess's async engine API.
"""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from typing import Any

import chess.engine

from .models import EngineConfig
from .gpu_detector import BackendInfo, Backend

logger = logging.getLogger(__name__)


class EngineError(Exception):
    """Base exception for engine-related errors."""

    pass


class EngineManager:
    """
    Manages multiple chess engines with proper lifecycle and resource management.

    Supports async context manager protocol for automatic cleanup.
    """

    def __init__(self, backend_info: BackendInfo | None = None) -> None:
        """
        Initialize engine manager with empty engine registry.

        Args:
            backend_info: GPU/backend information for optimization
        """
        self.engines: dict[str, chess.engine.SimpleEngine] = {}
        self.configs: dict[str, EngineConfig] = {}
        self.backend_info = backend_info
        self._lock = asyncio.Lock()

    async def __aenter__(self) -> EngineManager:
        """Async context manager entry (no-op, engines loaded on demand)."""
        return self

    async def __aexit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        """Async context manager exit - cleanup all engines."""
        await self.shutdown_all()

    async def load_engine(self, name: str, config: EngineConfig) -> None:
        """
        Load and configure a chess engine.

        Args:
            name: Friendly name for the engine (e.g., "stockfish", "leela")
            config: Engine configuration with path and UCI options

        Raises:
            EngineError: If engine fails to load or configure
        """
        async with self._lock:
            # Check if already loaded
            if name in self.engines:
                logger.info(f"Engine '{name}' already loaded, skipping")
                return

            engine_path = Path(config.path)
            original_path = engine_path

            # If path is relative, resolve it relative to the plugin directory
            if not engine_path.is_absolute():
                # Get the plugin directory (parent of src/chess_plugin)
                plugin_dir = Path(__file__).parent.parent.parent
                engine_path = plugin_dir / engine_path
                logger.debug(f"Resolved relative path '{original_path}' to '{engine_path}'")

            # Resolve the path to absolute form
            engine_path = engine_path.resolve()

            if not engine_path.exists():
                logger.error(f"Engine binary not found at: {engine_path}")
                logger.error(f"Original path from config: {original_path}")
                logger.error(f"Plugin directory: {Path(__file__).parent.parent.parent}")
                raise EngineError(f"Engine binary not found: {engine_path}")

            # Validate GPU requirements for Leela
            if "leela" in name.lower() or "lc0" in name.lower():
                self._validate_leela_backend(config)

            try:
                logger.info(f"Loading engine '{name}' from {engine_path}")

                # Start engine process
                _, engine = await chess.engine.popen_uci(str(engine_path))

                # Configure UCI options
                if config.options:
                    logger.debug(f"Configuring {name} with options: {config.options}")
                    await engine.configure(config.options)

                # Store engine and config
                self.engines[name] = engine
                self.configs[name] = config

                logger.info(f"Engine '{name}' loaded successfully")

            except FileNotFoundError:
                raise EngineError(f"Engine executable not found: {engine_path}")
            except chess.engine.EngineTerminatedError as e:
                raise EngineError(f"Engine '{name}' terminated unexpectedly: {e}")
            except Exception as e:
                raise EngineError(f"Failed to load engine '{name}': {e}")

    async def get_engine(self, name: str) -> chess.engine.SimpleEngine:
        """
        Get a loaded engine by name.

        Args:
            name: Engine name

        Returns:
            Engine instance

        Raises:
            EngineError: If engine not loaded
        """
        if name not in self.engines:
            raise EngineError(f"Engine '{name}' not loaded")

        engine = self.engines[name]

        # Health check - ping the engine
        try:
            await asyncio.wait_for(engine.ping(), timeout=5.0)
        except asyncio.TimeoutError:
            logger.warning(f"Engine '{name}' ping timeout, attempting restart")
            await self.restart_engine(name)
            engine = self.engines[name]
        except chess.engine.EngineTerminatedError:
            logger.warning(f"Engine '{name}' terminated, attempting restart")
            await self.restart_engine(name)
            engine = self.engines[name]

        return engine

    async def restart_engine(self, name: str) -> None:
        """
        Restart a crashed or unresponsive engine.

        Args:
            name: Engine name

        Raises:
            EngineError: If engine cannot be restarted
        """
        logger.info(f"Restarting engine '{name}'")

        # Save config before shutdown
        config = self.configs.get(name)
        if not config:
            raise EngineError(f"Cannot restart engine '{name}': no config found")

        # Shutdown old instance
        await self.shutdown_engine(name)

        # Reload with same config
        await self.load_engine(name, config)

    async def shutdown_engine(self, name: str) -> None:
        """
        Shutdown and remove a specific engine.

        Args:
            name: Engine name
        """
        async with self._lock:
            if name in self.engines:
                logger.info(f"Shutting down engine '{name}'")
                engine = self.engines[name]

                try:
                    await asyncio.wait_for(engine.quit(), timeout=5.0)
                except asyncio.TimeoutError:
                    logger.warning(f"Engine '{name}' quit timeout, terminating process")
                    # Force terminate the process if quit() times out
                    try:
                        await engine.transport.close()
                    except Exception as term_err:
                        logger.error(f"Error terminating engine '{name}': {term_err}")
                except Exception as e:
                    logger.error(f"Error shutting down engine '{name}': {e}")

                del self.engines[name]
                if name in self.configs:
                    del self.configs[name]

    async def shutdown_all(self) -> None:
        """Shutdown all loaded engines."""
        logger.info("Shutting down all engines")

        # Create list of engine names to avoid dict size change during iteration
        engine_names = list(self.engines.keys())

        for name in engine_names:
            await self.shutdown_engine(name)

        logger.info("All engines shut down")

    def is_loaded(self, name: str) -> bool:
        """
        Check if an engine is loaded.

        Args:
            name: Engine name

        Returns:
            True if engine is loaded
        """
        return name in self.engines

    def get_loaded_engines(self) -> list[str]:
        """
        Get list of loaded engine names.

        Returns:
            List of engine names
        """
        return list(self.engines.keys())

    def _validate_leela_backend(self, config: EngineConfig) -> None:
        """
        Validate Leela backend configuration.

        Args:
            config: Engine configuration

        Raises:
            EngineError: If GPU backend is required but not available
        """
        backend = config.options.get("Backend", "").lower()

        # Check if CUDA/cuDNN backend is requested
        if backend in ["cuda", "cudnn"]:
            if not self.backend_info or not self.backend_info.available:
                logger.warning(
                    f"CUDA backend requested but not available. "
                    f"Detected backend: {self.backend_info.backend.value if self.backend_info else 'unknown'}"
                )
                # Don't raise error - let engine try and fail gracefully
                # This allows fallback to CPU backend
            elif self.backend_info.backend not in [Backend.CUDA, Backend.CUDNN]:
                logger.warning(
                    f"CUDA backend requested but detected backend is: {self.backend_info.backend.value}"
                )

    async def _log_engine_info(self, name: str, engine: chess.engine.SimpleEngine) -> None:
        """
        Log engine information and capabilities.

        Args:
            name: Engine name
            engine: Engine instance
        """
        try:
            # Get engine ID
            engine_id = engine.id
            logger.info(f"Engine '{name}' - {engine_id.get('name', 'Unknown')} {engine_id.get('author', '')}")

            # Log supported features
            if hasattr(engine, 'options'):
                logger.debug(f"Engine '{name}' UCI options: {list(engine.options.keys())}")

        except Exception as e:
            logger.debug(f"Could not retrieve engine info for '{name}': {e}")
