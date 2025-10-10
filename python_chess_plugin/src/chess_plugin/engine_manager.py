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

logger = logging.getLogger(__name__)


class EngineError(Exception):
    """Base exception for engine-related errors."""

    pass


class EngineManager:
    """
    Manages multiple chess engines with proper lifecycle and resource management.

    Supports async context manager protocol for automatic cleanup.
    """

    def __init__(self) -> None:
        """Initialize engine manager with empty engine registry."""
        self.engines: dict[str, chess.engine.SimpleEngine] = {}
        self.configs: dict[str, EngineConfig] = {}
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

            if not engine_path.exists():
                raise EngineError(f"Engine binary not found: {engine_path}")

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
                    logger.warning(f"Engine '{name}' quit timeout, killing process")
                    await engine.close()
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
