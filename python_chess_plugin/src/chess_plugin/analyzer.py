"""
Concurrent chess position analysis with multiple engines.

This module coordinates analysis from Stockfish and Leela Chess Zero,
running them concurrently for optimal performance.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Callable

import chess
import chess.engine

from .engine_manager import EngineManager
from .models import AnalysisResult, GoMode, Position, Score
from .uci_parser import parse_uci_info_line, UCIInfoLine
from .analysis_logger import AnalysisSession, PositionLogger, StreamingLogger

logger = logging.getLogger(__name__)


class AnalysisError(Exception):
    """Base exception for analysis errors."""

    pass


class ConcurrentAnalyzer:
    """
    Coordinates concurrent analysis from multiple chess engines.

    Supports both Stockfish (alpha-beta) and Leela Chess Zero (neural network)
    engines analyzing the same position simultaneously.
    """

    def __init__(
        self,
        engine_manager: EngineManager,
        enable_logging: bool = False,
        log_directory: str = "logs/sessions",
    ) -> None:
        """
        Initialize analyzer.

        Args:
            engine_manager: Engine manager instance
            enable_logging: Whether to enable move-by-move logging
            log_directory: Directory for analysis logs
        """
        self.engine_manager = engine_manager
        self.enable_logging = enable_logging
        self.log_directory = log_directory
        self.streaming_logger = StreamingLogger()
        self.current_sessions: dict[str, AnalysisSession] = {}

    async def analyze_position(
        self,
        position: Position,
        go_mode: GoMode,
        multipv: int = 3,
        engine_names: list[str] | None = None,
    ) -> dict[str, list[AnalysisResult]]:
        """
        Analyze a chess position with multiple engines concurrently.

        Args:
            position: Chess position (FEN + moves)
            go_mode: Analysis time/depth limits
            multipv: Number of principal variations to return (default: 3 for move classification)
            engine_names: List of engine names to use (default: all loaded engines)

        Returns:
            Dictionary mapping engine name to list of analysis results

        Raises:
            AnalysisError: If analysis fails
        """
        # Parse position to chess.Board
        try:
            board = self._position_to_board(position)
        except Exception as e:
            raise AnalysisError(f"Invalid position: {e}")

        # Determine which engines to use
        if engine_names is None:
            engine_names = self.engine_manager.get_loaded_engines()

        if not engine_names:
            raise AnalysisError("No engines loaded")

        # Convert GoMode to python-chess Limit
        limit = go_mode.to_limit()

        # Run analysis tasks concurrently
        logger.info(f"Analyzing position with {len(engine_names)} engines (multipv={multipv})")

        tasks = []
        for engine_name in engine_names:
            task = self._analyze_with_engine(engine_name, board, limit, multipv)
            tasks.append((engine_name, task))

        # Gather results (allow partial failures)
        results: dict[str, list[AnalysisResult]] = {}

        for engine_name, task in tasks:
            try:
                engine_results = await task
                results[engine_name] = engine_results
                logger.debug(f"Engine '{engine_name}' completed analysis")
            except Exception as e:
                logger.error(f"Engine '{engine_name}' analysis failed: {e}")
                # Continue with other engines (graceful degradation)
                results[engine_name] = []

        # Ensure at least one engine succeeded
        if all(len(r) == 0 for r in results.values()):
            raise AnalysisError("All engines failed to analyze position")

        return results

    async def _analyze_with_engine(
        self,
        engine_name: str,
        board: chess.Board,
        limit: chess.engine.Limit,
        multipv: int,
    ) -> list[AnalysisResult]:
        """
        Analyze position with a single engine.

        Args:
            engine_name: Name of engine to use
            board: Chess board position
            limit: Analysis time/depth limit
            multipv: Number of principal variations

        Returns:
            List of analysis results (one per PV line)
        """
        engine = await self.engine_manager.get_engine(engine_name)

        # Create position logger if logging enabled
        position_logger = None
        if self.enable_logging and engine_name in self.current_sessions:
            session = self.current_sessions[engine_name]
            position_logger = session.log_position(
                fen=board.fen(),
                move_number=board.fullmove_number,
            )

        # Storage for info lines
        info_lines: list[UCIInfoLine] = []

        # Run analysis with MultiPV
        try:
            # Use simple analyse() method (streaming logging disabled for now to avoid async issues)
            final_info = await engine.analyse(board, limit, multipv=multipv, info=chess.engine.INFO_ALL)

            # Convert to our AnalysisResult format
            results = []

            # info is a list when multipv > 1
            if isinstance(final_info, list):
                for idx, info in enumerate(final_info, start=1):
                    result = self._convert_info_to_result(info, board, idx)
                    result.info_history = info_lines  # Attach full history
                    results.append(result)
            else:
                # Single result
                result = self._convert_info_to_result(final_info, board, 1)
                result.info_history = info_lines
                results.append(result)

            # Set final analysis in logger
            if position_logger and results:
                position_logger.set_final_analysis(results[0].to_dict())

            return results

        except chess.engine.EngineTerminatedError as e:
            logger.error(f"Engine '{engine_name}' terminated during analysis: {e}")
            raise AnalysisError(f"Engine '{engine_name}' crashed")
        except asyncio.CancelledError:
            logger.info(f"Analysis cancelled for engine '{engine_name}'")
            raise
        except Exception as e:
            logger.error(f"Engine '{engine_name}' analysis error: {e}")
            raise AnalysisError(f"Engine '{engine_name}' error: {e}")

    def _convert_info_to_result(
        self, info: dict[str, Any], board: chess.Board, multipv: int
    ) -> AnalysisResult:
        """
        Convert python-chess info dict to AnalysisResult.

        Args:
            info: Info dictionary from engine.analyse()
            board: Current board position
            multipv: MultiPV line number

        Returns:
            AnalysisResult object
        """
        # Extract score and WDL
        score_obj = info.get("score")
        wdl_obj = info.get("wdl")

        if score_obj:
            score = Score.from_chess_score(score_obj, board.turn, wdl=wdl_obj)
        else:
            score = Score()

        # Extract principal variation
        pv = info.get("pv", [])
        uci_moves = [move.uci() for move in pv]
        san_moves = self._convert_pv_to_san(board, pv)

        # Extract other info
        nodes = info.get("nodes", 0)
        depth = info.get("depth", 0)
        nps = info.get("nps", 0)
        seldepth = info.get("seldepth", 0)
        time_ms = int(info.get("time", 0) * 1000)  # Convert seconds to milliseconds

        return AnalysisResult(
            nodes=nodes,
            depth=depth,
            score=score,
            uci_moves=uci_moves,
            san_moves=san_moves,
            multipv=multipv,
            nps=nps,
            seldepth=seldepth,
            time=time_ms,
        )

    def _convert_pv_to_san(self, board: chess.Board, pv: list[chess.Move]) -> list[str]:
        """
        Convert principal variation from UCI moves to SAN notation.

        Args:
            board: Starting board position
            pv: List of moves in the principal variation

        Returns:
            List of moves in SAN notation
        """
        # Create copy of board to play moves
        temp_board = board.copy()
        san_moves = []

        for move in pv:
            # Convert move to SAN before playing it
            try:
                san = temp_board.san(move)
                san_moves.append(san)
                temp_board.push(move)
            except Exception as e:
                logger.warning(f"Failed to convert move {move} to SAN: {e}")
                # Fall back to UCI notation
                san_moves.append(move.uci())
                break

        return san_moves

    def _position_to_board(self, position: Position) -> chess.Board:
        """
        Convert Position model to chess.Board.

        Args:
            position: Position with FEN and moves

        Returns:
            chess.Board object

        Raises:
            ValueError: If position is invalid
        """
        # Parse FEN
        board = chess.Board(position.fen)

        # Apply moves
        for move_uci in position.moves:
            try:
                move = chess.Move.from_uci(move_uci)
                if move not in board.legal_moves:
                    raise ValueError(f"Illegal move: {move_uci}")
                board.push(move)
            except Exception as e:
                raise ValueError(f"Invalid move '{move_uci}': {e}")

        return board

    async def stop_analysis(self) -> None:
        """
        Stop all ongoing analysis.

        Note: Currently a no-op as python-chess doesn't provide
        a direct stop mechanism. Analysis tasks should be cancelled
        via asyncio.Task.cancel().
        """
        logger.info("Analysis stop requested")
        # In practice, the caller should cancel the analysis task
        pass

    def create_analysis_session(
        self, engine_name: str, engine_version: str = "unknown", backend: str = "unknown"
    ) -> AnalysisSession:
        """
        Create a new analysis session for an engine.

        Args:
            engine_name: Name of the engine
            engine_version: Version of the engine
            backend: Backend type (cuda, cpu, etc.)

        Returns:
            Created AnalysisSession
        """
        session = AnalysisSession(
            log_directory=self.log_directory,
            engine_name=engine_name,
            engine_version=engine_version,
            backend=backend,
            compression=False,
        )

        self.current_sessions[engine_name] = session
        logger.info(f"Created analysis session for {engine_name}")

        return session

    def save_sessions(self) -> dict[str, Any]:
        """
        Save all active analysis sessions.

        Returns:
            Dictionary mapping engine names to log file paths
        """
        saved_files = {}

        for engine_name, session in self.current_sessions.items():
            try:
                log_path = session.save()
                saved_files[engine_name] = str(log_path)
                logger.info(f"Saved session for {engine_name}: {log_path}")
            except Exception as e:
                logger.error(f"Failed to save session for {engine_name}: {e}")

        # Clear sessions after saving
        self.current_sessions.clear()

        return saved_files

    def register_streaming_callback(self, callback: Callable) -> None:
        """
        Register a callback for real-time analysis updates.

        Args:
            callback: Function to call with analysis updates
        """
        self.streaming_logger.register_callback(callback)

    def unregister_streaming_callback(self, callback: Callable) -> None:
        """
        Unregister a streaming callback.

        Args:
            callback: Callback to remove
        """
        self.streaming_logger.unregister_callback(callback)
