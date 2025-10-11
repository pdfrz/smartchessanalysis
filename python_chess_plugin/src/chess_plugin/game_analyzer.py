"""
Complete chess game analysis with dual-engine approach.

Analyzes full games move-by-move using Stockfish for tactical accuracy
and Leela Chess Zero for strategic/positional understanding.
"""

from __future__ import annotations

import asyncio
import io
import logging
from dataclasses import dataclass, field
from typing import Any

import chess
import chess.pgn

from .engine_manager import EngineManager
from .models import AnalysisResult, GoMode, Position, Score
from .move_classifier import (
    MoveClassification,
    MoveSymbol,
    calculate_move_statistics,
    classify_move,
)

logger = logging.getLogger(__name__)


class GameAnalysisError(Exception):
    """Error during game analysis."""

    pass


@dataclass
class MoveAnalysis:
    """Analysis of a single move in a game."""

    move_number: int
    player: str  # "white" or "black"
    move_san: str
    move_uci: str
    fen_before: str
    fen_after: str

    # Engine evaluation
    eval_before: Score
    eval_after: Score
    best_move_uci: str | None
    best_move_san: str | None

    # Move quality
    centipawn_loss: int
    classification: MoveClassification
    symbol: MoveSymbol

    # Metadata
    analysis_depth: int
    time_spent_ms: int
    is_forced: bool = False

    # Leela strategic data (optional)
    leela_eval: Score | None = None
    wdl_before: tuple[int, int, int] | None = None
    wdl_after: tuple[int, int, int] | None = None

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        return {
            "move_number": self.move_number,
            "player": self.player,
            "move_san": self.move_san,
            "move_uci": self.move_uci,
            "fen_before": self.fen_before,
            "fen_after": self.fen_after,
            "eval_before": self.eval_before.to_dict(),
            "eval_after": self.eval_after.to_dict(),
            "best_move_uci": self.best_move_uci,
            "best_move_san": self.best_move_san,
            "centipawn_loss": self.centipawn_loss,
            "classification": self.classification.value,
            "symbol": self.symbol.value,
            "analysis_depth": self.analysis_depth,
            "time_spent_ms": self.time_spent_ms,
            "is_forced": self.is_forced,
            "leela_eval": self.leela_eval.to_dict() if self.leela_eval else None,
            "wdl_before": list(self.wdl_before) if self.wdl_before else None,
            "wdl_after": list(self.wdl_after) if self.wdl_after else None,
        }


@dataclass
class PlayerStatistics:
    """Statistics for one player in a game."""

    acpl: float
    accuracy: float
    excellent_count: int
    good_count: int
    inaccuracy_count: int
    mistake_count: int
    blunder_count: int
    total_moves: int

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary."""
        return {
            "acpl": self.acpl,
            "accuracy": self.accuracy,
            "excellent": self.excellent_count,
            "good": self.good_count,
            "inaccuracies": self.inaccuracy_count,
            "mistakes": self.mistake_count,
            "blunders": self.blunder_count,
            "total_moves": self.total_moves,
        }


@dataclass
class GameAnalysis:
    """Complete analysis of a chess game."""

    # Game metadata
    headers: dict[str, str]
    result: str

    # Move-by-move analysis
    moves: list[MoveAnalysis]

    # Player statistics
    white_stats: PlayerStatistics
    black_stats: PlayerStatistics

    # Game insights
    turning_points: list[int] = field(default_factory=list)
    critical_positions: list[int] = field(default_factory=list)

    # Strategic data (Leela)
    wdl_progression: list[tuple[int, int, int]] = field(default_factory=list)
    strategic_summary: str = ""

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        return {
            "headers": self.headers,
            "result": self.result,
            "moves": [move.to_dict() for move in self.moves],
            "white_stats": self.white_stats.to_dict(),
            "black_stats": self.black_stats.to_dict(),
            "turning_points": self.turning_points,
            "critical_positions": self.critical_positions,
            "wdl_progression": [list(wdl) for wdl in self.wdl_progression],
            "strategic_summary": self.strategic_summary,
        }


class GameAnalyzer:
    """
    Analyzes complete chess games move-by-move.

    Uses Stockfish for tactical move evaluation and Leela (optionally)
    for strategic insights.
    """

    def __init__(
        self,
        engine_manager: EngineManager,
        stockfish_name: str = "stockfish",
        leela_name: str | None = None,
    ) -> None:
        """
        Initialize game analyzer.

        Args:
            engine_manager: Engine manager with loaded engines
            stockfish_name: Name of Stockfish engine
            leela_name: Name of Leela engine (optional)
        """
        self.engine_manager = engine_manager
        self.stockfish_name = stockfish_name
        self.leela_name = leela_name

    async def analyze_pgn(
        self,
        pgn_string: str,
        mode: str = "balanced",
        include_leela: bool = False,
    ) -> GameAnalysis:
        """
        Analyze a complete game from PGN format.

        Args:
            pgn_string: Game in PGN format
            mode: Analysis mode ("fast", "balanced", "deep")
            include_leela: Include Leela strategic analysis

        Returns:
            GameAnalysis object with complete analysis

        Raises:
            GameAnalysisError: If PGN is invalid or analysis fails
        """
        # Parse PGN
        try:
            pgn_io = io.StringIO(pgn_string)
            game = chess.pgn.read_game(pgn_io)

            if game is None:
                raise GameAnalysisError("Invalid PGN: Could not parse game")

        except Exception as e:
            raise GameAnalysisError(f"PGN parsing error: {e}")

        # Extract game information
        headers = dict(game.headers)
        result = headers.get("Result", "*")

        # Extract move list
        board = game.board()
        moves = []

        for node in game.mainline():
            move = node.move
            moves.append(move)

        if not moves:
            raise GameAnalysisError("Game has no moves")

        # Analyze game
        return await self.analyze_game(
            moves=moves,
            headers=headers,
            result=result,
            starting_fen=board.fen(),
            mode=mode,
            include_leela=include_leela,
        )

    async def analyze_game(
        self,
        moves: list[chess.Move],
        headers: dict[str, str] | None = None,
        result: str = "*",
        starting_fen: str = chess.STARTING_FEN,
        mode: str = "balanced",
        include_leela: bool = False,
    ) -> GameAnalysis:
        """
        Analyze a game from a list of moves.

        Args:
            moves: List of chess.Move objects
            headers: PGN headers (optional)
            result: Game result (1-0, 0-1, 1/2-1/2, *)
            starting_fen: Starting position FEN
            mode: Analysis mode ("fast", "balanced", "deep")
            include_leela: Include Leela strategic analysis

        Returns:
            GameAnalysis object
        """
        if not moves:
            raise GameAnalysisError("No moves to analyze")

        # Get analysis depth based on mode
        depth = self._get_depth_for_mode(mode)

        logger.info(
            f"Starting game analysis: {len(moves)} moves, depth={depth}, mode={mode}"
        )

        # Initialize board
        board = chess.Board(starting_fen)

        # Analyze each position
        move_analyses = []

        for move_idx, move in enumerate(moves):
            move_number = (move_idx // 2) + 1
            player = "white" if board.turn == chess.WHITE else "black"

            try:
                # Analyze the position before the move
                analysis = await self._analyze_position(
                    board=board,
                    move=move,
                    move_number=move_number,
                    player=player,
                    depth=depth,
                    include_leela=include_leela,
                )

                move_analyses.append(analysis)

                # Make the move
                board.push(move)

                logger.debug(f"Analyzed move {move_number} {player}: {move.uci()}")

            except Exception as e:
                logger.error(f"Failed to analyze move {move_number}: {e}")
                # Continue with remaining moves
                board.push(move)

        # Calculate statistics
        white_moves = [m for m in move_analyses if m.player == "white"]
        black_moves = [m for m in move_analyses if m.player == "black"]

        white_stats = self._calculate_player_stats(white_moves)
        black_stats = self._calculate_player_stats(black_moves)

        # Detect turning points
        turning_points = self._detect_turning_points(move_analyses)

        # Create game analysis
        game_analysis = GameAnalysis(
            headers=headers or {},
            result=result,
            moves=move_analyses,
            white_stats=white_stats,
            black_stats=black_stats,
            turning_points=turning_points,
        )

        # Add strategic analysis if Leela was used
        if include_leela:
            game_analysis.wdl_progression = [
                m.wdl_after for m in move_analyses if m.wdl_after is not None
            ]
            game_analysis.strategic_summary = self._generate_strategic_summary(
                game_analysis
            )

        logger.info(
            f"Game analysis complete: White ACPL={white_stats.acpl}, Black ACPL={black_stats.acpl}"
        )

        return game_analysis

    async def _analyze_position(
        self,
        board: chess.Board,
        move: chess.Move,
        move_number: int,
        player: str,
        depth: int,
        include_leela: bool,
    ) -> MoveAnalysis:
        """Analyze a single position and the move played."""
        import time

        start_time = time.time()

        fen_before = board.fen()

        # Check if move is forced (only legal move)
        legal_moves = list(board.legal_moves)
        is_forced = len(legal_moves) == 1

        # Get Stockfish engine
        stockfish = await self.engine_manager.get_engine(self.stockfish_name)

        # Analyze position before the move
        limit = chess.engine.Limit(depth=depth)
        before_info = await stockfish.analyse(
            board, limit, info=chess.engine.INFO_ALL
        )

        eval_before = Score.from_chess_score(
            before_info["score"], board.turn, wdl=before_info.get("wdl")
        )

        # Get best move
        best_pv = before_info.get("pv", [])
        best_move_uci = best_pv[0].uci() if best_pv else None
        best_move_san = board.san(best_pv[0]) if best_pv else None

        # Make the move temporarily to get eval after
        board.push(move)
        after_info = await stockfish.analyse(
            board, limit, info=chess.engine.INFO_ALL
        )
        eval_after = Score.from_chess_score(
            after_info["score"], board.turn, wdl=after_info.get("wdl")
        )
        fen_after = board.fen()

        # Undo the move
        board.pop()

        # Calculate centipawn loss
        cp_loss = self._calculate_cp_loss(eval_before, eval_after, player)

        # Classify move
        classification, symbol = classify_move(cp_loss, is_forced=is_forced)

        # Get Leela analysis if requested
        leela_eval = None
        wdl_before = None
        wdl_after = None

        if include_leela and self.leela_name:
            try:
                leela = await self.engine_manager.get_engine(self.leela_name)
                leela_info = await leela.analyse(
                    board, chess.engine.Limit(depth=depth - 5), info=chess.engine.INFO_ALL
                )
                leela_eval = Score.from_chess_score(
                    leela_info["score"], board.turn, wdl=leela_info.get("wdl")
                )
                if "wdl" in leela_info:
                    wdl_obj = leela_info["wdl"]
                    wdl_before = (wdl_obj.wins, wdl_obj.draws, wdl_obj.losses)
            except Exception as e:
                logger.warning(f"Leela analysis failed for move {move_number}: {e}")

        time_spent = int((time.time() - start_time) * 1000)

        return MoveAnalysis(
            move_number=move_number,
            player=player,
            move_san=board.san(move),
            move_uci=move.uci(),
            fen_before=fen_before,
            fen_after=fen_after,
            eval_before=eval_before,
            eval_after=eval_after,
            best_move_uci=best_move_uci,
            best_move_san=best_move_san,
            centipawn_loss=cp_loss,
            classification=classification,
            symbol=symbol,
            analysis_depth=depth,
            time_spent_ms=time_spent,
            is_forced=is_forced,
            leela_eval=leela_eval,
            wdl_before=wdl_before,
            wdl_after=wdl_after,
        )

    def _calculate_cp_loss(
        self, eval_before: Score, eval_after: Score, player: str
    ) -> int:
        """
        Calculate centipawn loss from a move.

        Args:
            eval_before: Evaluation before the move
            eval_after: Evaluation after the move (from opponent's POV)
            player: "white" or "black"

        Returns:
            Centipawn loss (positive = worse)
        """
        # Handle mate scores specially
        if eval_before.mate is not None:
            # Already in a mate sequence
            if eval_after.mate is not None:
                # Still mate, compare mate distances
                mate_before = eval_before.mate
                mate_after = -eval_after.mate  # Flip perspective

                if player == "white":
                    # Positive mate = white mates, negative = black mates
                    if mate_before > 0 and mate_after > 0:
                        # Extended mate = bad
                        return max(0, (mate_after - mate_before) * 100)
                    elif mate_before > 0 and mate_after <= 0:
                        # Lost mate advantage = huge loss
                        return 1000
                    else:
                        return 0
                else:
                    # Black's perspective (invert)
                    if mate_before < 0 and mate_after < 0:
                        return max(0, (abs(mate_after) - abs(mate_before)) * 100)
                    elif mate_before < 0 and mate_after >= 0:
                        return 1000
                    else:
                        return 0
            else:
                # Lost mate advantage
                return 1000

        # Convert eval_after from opponent's perspective
        cp_before = eval_before.value or 0
        cp_after = -(eval_after.value or 0)  # Flip sign

        # Adjust for player
        if player == "white":
            cp_loss = cp_before - cp_after
        else:
            # Black: negative is good
            cp_loss = -cp_before - (-cp_after)

        return max(0, cp_loss)

    def _calculate_player_stats(
        self, moves: list[MoveAnalysis]
    ) -> PlayerStatistics:
        """Calculate statistics for a player's moves."""
        if not moves:
            return PlayerStatistics(
                acpl=0.0,
                accuracy=100.0,
                excellent_count=0,
                good_count=0,
                inaccuracy_count=0,
                mistake_count=0,
                blunder_count=0,
                total_moves=0,
            )

        classifications = [m.classification for m in moves]
        cp_losses = [m.centipawn_loss for m in moves]

        stats_dict = calculate_move_statistics(classifications, cp_losses)

        return PlayerStatistics(
            acpl=stats_dict["acpl"],
            accuracy=stats_dict["accuracy"],
            excellent_count=stats_dict["excellent_count"],
            good_count=stats_dict["good_count"],
            inaccuracy_count=stats_dict["inaccuracy_count"],
            mistake_count=stats_dict["mistake_count"],
            blunder_count=stats_dict["blunder_count"],
            total_moves=stats_dict["total_moves"],
        )

    def _detect_turning_points(
        self, moves: list[MoveAnalysis], threshold: int = 300
    ) -> list[int]:
        """
        Detect turning points where evaluation changed dramatically.

        Args:
            moves: List of move analyses
            threshold: Centipawn threshold for turning point

        Returns:
            List of move indices where turning points occurred
        """
        turning_points = []

        for i in range(1, len(moves)):
            prev_eval = self._eval_to_cp(moves[i - 1].eval_after, moves[i - 1].player)
            curr_eval = self._eval_to_cp(moves[i].eval_before, moves[i].player)

            eval_swing = abs(curr_eval - prev_eval)

            if eval_swing >= threshold:
                turning_points.append(i)

        return turning_points

    def _eval_to_cp(self, score: Score, player: str) -> int:
        """Convert Score to centipawns from player's perspective."""
        if score.mate is not None:
            # Mate scores: +/-10000 with mate distance
            mate_value = 10000 - abs(score.mate) * 100
            if score.mate > 0:
                return mate_value if player == "white" else -mate_value
            else:
                return -mate_value if player == "white" else mate_value
        else:
            cp = score.value or 0
            return cp if player == "white" else -cp

    def _get_depth_for_mode(self, mode: str) -> int:
        """Get analysis depth based on mode."""
        depth_map = {
            "fast": 18,
            "balanced": 22,
            "deep": 26,
            "strategic": 20,
        }
        return depth_map.get(mode, 22)

    def _generate_strategic_summary(self, analysis: GameAnalysis) -> str:
        """Generate strategic summary from game analysis."""
        # Simple summary for now
        white_name = analysis.headers.get("White", "White")
        black_name = analysis.headers.get("Black", "Black")

        summary_parts = []

        # Overall performance
        if analysis.white_stats.accuracy > analysis.black_stats.accuracy:
            summary_parts.append(
                f"{white_name} played more accurately ({analysis.white_stats.accuracy:.1f}% vs {analysis.black_stats.accuracy:.1f}%)."
            )
        elif analysis.black_stats.accuracy > analysis.white_stats.accuracy:
            summary_parts.append(
                f"{black_name} played more accurately ({analysis.black_stats.accuracy:.1f}% vs {analysis.white_stats.accuracy:.1f}%)."
            )
        else:
            summary_parts.append("Both players showed similar accuracy.")

        # Blunders
        if analysis.white_stats.blunder_count > 0:
            summary_parts.append(
                f"{white_name} committed {analysis.white_stats.blunder_count} blunder(s)."
            )
        if analysis.black_stats.blunder_count > 0:
            summary_parts.append(
                f"{black_name} committed {analysis.black_stats.blunder_count} blunder(s)."
            )

        # Turning points
        if analysis.turning_points:
            summary_parts.append(
                f"Critical turning points occurred at move(s): {', '.join(str(m) for m in analysis.turning_points[:3])}."
            )

        return " ".join(summary_parts) if summary_parts else "Game was evenly played."
