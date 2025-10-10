"""
Concurrent chess position analysis with multiple engines.

This module coordinates analysis from Stockfish and Leela Chess Zero,
running them concurrently for optimal performance.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import chess
import chess.engine

from .engine_manager import EngineManager
from .models import AnalysisResult, GoMode, Position, Score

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

    def __init__(self, engine_manager: EngineManager) -> None:
        """
        Initialize analyzer.

        Args:
            engine_manager: Engine manager instance
        """
        self.engine_manager = engine_manager

    async def analyze_position(
        self,
        position: Position,
        go_mode: GoMode,
        multipv: int = 1,
        engine_names: list[str] | None = None,
    ) -> dict[str, list[AnalysisResult]]:
        """
        Analyze a chess position with multiple engines concurrently.

        Args:
            position: Chess position (FEN + moves)
            go_mode: Analysis time/depth limits
            multipv: Number of principal variations to return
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

        # Run analysis with MultiPV
        try:
            # Use analyse() for multi-PV analysis
            info_dict = await engine.analyse(board, limit, multipv=multipv, info=chess.engine.INFO_ALL)

            # Convert to our AnalysisResult format
            results = []

            # info_dict is a list when multipv > 1
            if isinstance(info_dict, list):
                for idx, info in enumerate(info_dict, start=1):
                    result = self._convert_info_to_result(info, board, idx)
                    results.append(result)
            else:
                # Single result
                result = self._convert_info_to_result(info_dict, board, 1)
                results.append(result)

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
        # Extract score
        score_obj = info.get("score")
        if score_obj:
            score = Score.from_chess_score(score_obj, board.turn)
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
