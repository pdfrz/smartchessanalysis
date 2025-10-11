"""
Comprehensive analysis logging system for chess engines.

Logs move-by-move analysis with full UCI info line capture,
supporting multiple output formats and real-time streaming.
"""

from __future__ import annotations

import gzip
import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

import chess

from .uci_parser import UCIInfoLine

logger = logging.getLogger(__name__)


class AnalysisSession:
    """
    Manages a single analysis session with comprehensive logging.

    Each session represents a complete analysis run (e.g., analyzing a full game
    or a specific position), and creates structured log files with all analysis data.
    """

    def __init__(
        self,
        session_id: str | None = None,
        log_directory: Path | str = "logs/sessions",
        engine_name: str = "unknown",
        engine_version: str = "unknown",
        backend: str = "unknown",
        compression: bool = False,
    ) -> None:
        """
        Initialize analysis session.

        Args:
            session_id: Unique session identifier (auto-generated if None)
            log_directory: Directory to store log files
            engine_name: Name of the chess engine
            engine_version: Version of the engine
            backend: Backend type (cuda, cpu, etc.)
            compression: Whether to compress log files with gzip
        """
        self.session_id = session_id or str(uuid4())
        self.log_directory = Path(log_directory)
        self.engine_name = engine_name
        self.engine_version = engine_version
        self.backend = backend
        self.compression = compression

        # Session metadata
        self.timestamp = datetime.utcnow().isoformat() + "Z"
        self.positions: list[dict[str, Any]] = []

        # Ensure log directory exists
        self.log_directory.mkdir(parents=True, exist_ok=True)

        # Log file path
        filename = f"session_{self.session_id}_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.json"
        if self.compression:
            filename += ".gz"
        self.log_file_path = self.log_directory / filename

        logger.info(f"Created analysis session: {self.session_id}")

    def log_position(
        self,
        fen: str,
        move_number: int,
        move_san: str | None = None,
        move_uci: str | None = None,
    ) -> PositionLogger:
        """
        Start logging a new position.

        Args:
            fen: FEN string of the position
            move_number: Move number in the game
            move_san: Move in SAN notation (optional)
            move_uci: Move in UCI notation (optional)

        Returns:
            PositionLogger for this position
        """
        position_data = {
            "fen": fen,
            "move_number": move_number,
            "move_san": move_san,
            "move_uci": move_uci,
            "info_lines": [],
            "final_analysis": None,
        }

        self.positions.append(position_data)

        return PositionLogger(position_data)

    def save(self) -> Path:
        """
        Save session to log file.

        Returns:
            Path to the saved log file
        """
        session_data = {
            "session_id": self.session_id,
            "timestamp": self.timestamp,
            "engine": {
                "name": self.engine_name,
                "version": self.engine_version,
                "backend": self.backend,
            },
            "positions": self.positions,
            "metadata": {
                "total_positions": len(self.positions),
                "completed": datetime.utcnow().isoformat() + "Z",
            },
        }

        # Write to file
        json_str = json.dumps(session_data, indent=2)

        if self.compression:
            with gzip.open(self.log_file_path, "wt", encoding="utf-8") as f:
                f.write(json_str)
        else:
            with open(self.log_file_path, "w", encoding="utf-8") as f:
                f.write(json_str)

        logger.info(f"Saved analysis session to: {self.log_file_path}")
        return self.log_file_path

    def get_summary(self) -> dict[str, Any]:
        """
        Get summary of the session.

        Returns:
            Dictionary with session summary
        """
        return {
            "session_id": self.session_id,
            "timestamp": self.timestamp,
            "engine": {
                "name": self.engine_name,
                "version": self.engine_version,
                "backend": self.backend,
            },
            "total_positions": len(self.positions),
            "log_file": str(self.log_file_path),
        }


class PositionLogger:
    """
    Logs analysis data for a single position.

    Captures UCI info lines as they arrive during analysis.
    """

    def __init__(self, position_data: dict[str, Any]) -> None:
        """
        Initialize position logger.

        Args:
            position_data: Position data dictionary (will be modified in-place)
        """
        self.position_data = position_data
        self.info_line_count = 0

    def log_info_line(self, info_line: UCIInfoLine) -> None:
        """
        Log a UCI info line.

        Args:
            info_line: Parsed UCI info line
        """
        self.position_data["info_lines"].append(info_line.to_dict())
        self.info_line_count += 1

    def set_final_analysis(self, analysis_result: dict[str, Any]) -> None:
        """
        Set the final analysis result for this position.

        Args:
            analysis_result: Final analysis result dictionary
        """
        self.position_data["final_analysis"] = analysis_result

    def get_info_line_count(self) -> int:
        """Get number of info lines logged."""
        return self.info_line_count


class StreamingLogger:
    """
    Real-time streaming logger for analysis updates.

    Emits analysis data as it arrives for real-time UI updates.
    """

    def __init__(self) -> None:
        """Initialize streaming logger."""
        self.callbacks: list[callable] = []

    def register_callback(self, callback: callable) -> None:
        """
        Register a callback for analysis updates.

        Args:
            callback: Function to call with analysis updates
        """
        self.callbacks.append(callback)

    def unregister_callback(self, callback: callable) -> None:
        """
        Unregister a callback.

        Args:
            callback: Callback to remove
        """
        if callback in self.callbacks:
            self.callbacks.remove(callback)

    async def emit_update(self, engine_name: str, info_line: UCIInfoLine) -> None:
        """
        Emit an analysis update to all registered callbacks.

        Args:
            engine_name: Name of the engine
            info_line: UCI info line
        """
        update_data = {
            "engine": engine_name,
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "info": info_line.to_dict(),
        }

        for callback in self.callbacks:
            try:
                if asyncio.iscoroutinefunction(callback):
                    await callback(update_data)
                else:
                    callback(update_data)
            except Exception as e:
                logger.error(f"Error in streaming callback: {e}")


class MultiEngineLogger:
    """
    Logs analysis from multiple engines for comparison.

    Manages separate sessions for each engine but coordinates their logging.
    """

    def __init__(self, log_directory: Path | str = "logs/sessions") -> None:
        """
        Initialize multi-engine logger.

        Args:
            log_directory: Directory to store log files
        """
        self.log_directory = Path(log_directory)
        self.sessions: dict[str, AnalysisSession] = {}
        self.group_id = str(uuid4())

    def create_session(
        self,
        engine_name: str,
        engine_version: str = "unknown",
        backend: str = "unknown",
        compression: bool = False,
    ) -> AnalysisSession:
        """
        Create a session for an engine.

        Args:
            engine_name: Name of the engine
            engine_version: Version of the engine
            backend: Backend type
            compression: Whether to compress logs

        Returns:
            Created AnalysisSession
        """
        session = AnalysisSession(
            session_id=f"{self.group_id}_{engine_name}",
            log_directory=self.log_directory,
            engine_name=engine_name,
            engine_version=engine_version,
            backend=backend,
            compression=compression,
        )

        self.sessions[engine_name] = session
        return session

    def save_all(self) -> dict[str, Path]:
        """
        Save all engine sessions.

        Returns:
            Dictionary mapping engine names to log file paths
        """
        saved_files = {}
        for engine_name, session in self.sessions.items():
            log_path = session.save()
            saved_files[engine_name] = log_path

        return saved_files

    def get_summary(self) -> dict[str, Any]:
        """
        Get summary of all sessions.

        Returns:
            Dictionary with multi-engine summary
        """
        return {
            "group_id": self.group_id,
            "engines": {name: session.get_summary() for name, session in self.sessions.items()},
        }


# Async support
try:
    import asyncio
except ImportError:
    logger.warning("asyncio not available, streaming features limited")
    asyncio = None  # type: ignore
