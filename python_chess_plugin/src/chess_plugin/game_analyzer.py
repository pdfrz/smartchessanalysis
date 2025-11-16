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
    PositionType,
    TacticalFeatures,
    calculate_epl,
    calculate_hybrid_epl,
    calculate_move_statistics,
    classify_move,
    detect_brilliant_move,
    detect_missed_opportunity,
    detect_position_type,
)
from .opening_book import is_theoretical_move
from .tactical_patterns import TacticalPatternDetector
from .commentary_generator import CommentaryGenerator, GameCommentary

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

    # Move quality (EPL-based)
    epl: float  # Expected Points Lost (0.0 to 1.0)
    centipawn_loss: int  # For backward compatibility
    classification: MoveClassification
    symbol: MoveSymbol

    # Alternative moves (MultiPV)
    alternative_moves: list[tuple[str, str, float]] = field(default_factory=list)  # (uci, san, epl)

    # Tactical features
    is_brilliant: bool = False
    brilliant_reason: str = ""
    is_missed: bool = False
    missed_opportunity: str = ""
    is_sacrifice: bool = False
    is_forcing: bool = False
    is_quiet: bool = False
    material_delta: int = 0
    eval_swing: int = 0

    # Tactical patterns detected
    tactical_patterns: list[dict[str, str]] = field(default_factory=list)

    # Metadata
    analysis_depth: int = 0
    time_spent_ms: int = 0
    is_forced: bool = False
    is_theoretical: bool = False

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
            "epl": self.epl,
            "centipawn_loss": self.centipawn_loss,
            "classification": self.classification.value,
            "symbol": self.symbol.value,
            "alternative_moves": [
                {"uci": uci, "san": san, "epl": epl}
                for uci, san, epl in self.alternative_moves
            ],
            "is_brilliant": self.is_brilliant,
            "brilliant_reason": self.brilliant_reason,
            "is_missed": self.is_missed,
            "missed_opportunity": self.missed_opportunity,
            "tactical_features": {
                "is_sacrifice": self.is_sacrifice,
                "is_forcing": self.is_forcing,
                "is_quiet": self.is_quiet,
                "material_delta": self.material_delta,
                "eval_swing": self.eval_swing,
            },
            "tactical_patterns": self.tactical_patterns,
            "analysis_depth": self.analysis_depth,
            "time_spent_ms": self.time_spent_ms,
            "is_forced": self.is_forced,
            "is_theoretical": self.is_theoretical,
            "leela_eval": self.leela_eval.to_dict() if self.leela_eval else None,
            "wdl_before": list(self.wdl_before) if self.wdl_before else None,
            "wdl_after": list(self.wdl_after) if self.wdl_after else None,
        }


@dataclass
class PlayerStatistics:
    """Statistics for one player in a game."""

    total_epl: float
    avg_epl: float
    acpl: float
    accuracy: float
    best_count: int
    brilliant_count: int
    great_count: int  # NEW: Chess.com "Très bon" category
    excellent_count: int
    good_count: int
    inaccuracy_count: int
    mistake_count: int
    blunder_count: int
    missed_count: int
    theoretical_count: int
    total_moves: int

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary."""
        result = {
            "total_epl": self.total_epl,
            "avg_epl": self.avg_epl,
            "acpl": self.acpl,
            "accuracy": self.accuracy,
            "best": self.best_count,
            "brilliant": self.brilliant_count,
            "great": self.great_count,  # NEW: Chess.com "Très bon"
            "excellent": self.excellent_count,
            "good": self.good_count,
            "inaccuracies": self.inaccuracy_count,
            "mistakes": self.mistake_count,
            "blunders": self.blunder_count,
            "missed": self.missed_count,
            "theoretical": self.theoretical_count,
            "total_moves": self.total_moves,
        }
        # DEBUG: Log what we're about to serialize
        logger.debug(f"PlayerStatistics.to_dict() returning: {result}")
        return result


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

    # Combined engine synthesis
    engine_synthesis: str = ""

    # Game commentary
    key_moments: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        result = {
            "headers": self.headers,
            "result": self.result,
            "moves": [move.to_dict() for move in self.moves],
            "white_stats": self.white_stats.to_dict(),
            "black_stats": self.black_stats.to_dict(),
            "turning_points": self.turning_points,
            "critical_positions": self.critical_positions,
            "wdl_progression": [list(wdl) for wdl in self.wdl_progression],
            "strategic_summary": self.strategic_summary,
            "engine_synthesis": self.engine_synthesis,
            "key_moments": self.key_moments,
        }
        # DEBUG: Log serialized JSON structure (first move + stats only)
        logger.info(f"GameAnalysis.to_dict() - Returning {len(result['moves'])} moves")
        logger.info(f"  white_stats keys: {list(result['white_stats'].keys())}")
        logger.info(f"  black_stats keys: {list(result['black_stats'].keys())}")
        logger.info(f"  Sample white_stats values: accuracy={result['white_stats'].get('accuracy')}, best={result['white_stats'].get('best')}, blunders={result['white_stats'].get('blunders')}")
        logger.info(f"  Sample black_stats values: accuracy={result['black_stats'].get('accuracy')}, best={result['black_stats'].get('best')}, blunders={result['black_stats'].get('blunders')}")
        if result['moves']:
            logger.debug(f"  First move: {result['moves'][0]}")
        return result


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

    def _sanitize_pgn(self, pgn_string: str) -> str:
        """
        Sanitize PGN to ensure proper format for chess.pgn.read_game().

        Handles both standard multi-line PGN and Chess.com-style single-line format.
        Ensures there's a blank line between headers and movetext.

        Args:
            pgn_string: Raw PGN string

        Returns:
            Sanitized PGN string
        """
        # First, check if headers are on a single line (Chess.com format)
        # Example: "[Event "X"] [Site "Y"] [Date "Z"] 1. e4 e5..."
        import re

        # If PGN has headers on single line, split them
        if '[' in pgn_string and ']' in pgn_string:
            # Replace "] [" with "]\n[" to put each header on its own line
            pgn_string = re.sub(r'\]\s*\[', ']\n[', pgn_string)
            # Also handle case where movetext immediately follows last header
            # Pattern: "] 1." -> "]\n\n1."
            pgn_string = re.sub(r'\]\s+(\d+\.)', r']\n\n\1', pgn_string)

        lines = pgn_string.strip().split('\n')

        logger.info(f"_sanitize_pgn: Input has {len(lines)} lines after normalization")
        logger.info(f"_sanitize_pgn: First line: '{lines[0][:80] if lines else 'EMPTY'}'")
        logger.info(f"_sanitize_pgn: Last line: '{lines[-1][:80] if lines else 'EMPTY'}'")

        if not lines:
            return pgn_string

        # Check if this is movetext-only (no headers)
        first_line = lines[0].strip()
        if not first_line.startswith('['):
            # Movetext only - return as is
            logger.debug("PGN format: movetext only (no headers)")
            return pgn_string.strip()

        # Has headers - find where headers end
        header_lines = []
        movetext_start_idx = -1

        for i, line in enumerate(lines):
            stripped = line.strip()

            if stripped.startswith('['):
                # This is a header line
                header_lines.append(line)
            elif not stripped:
                # Empty line - potential separator
                continue
            else:
                # Non-header, non-empty line - this is movetext
                movetext_start_idx = i
                break

        if movetext_start_idx == -1:
            # All headers, no movetext
            logger.warning(f"PGN has headers but no movetext. Total lines: {len(lines)}, Headers found: {len(header_lines)}")
            logger.debug(f"Last 3 lines: {lines[-3:] if len(lines) >= 3 else lines}")
            return pgn_string

        # Get all movetext lines (from first movetext line to end)
        movetext_lines = lines[movetext_start_idx:]

        # Reconstruct: headers + blank line + movetext (preserving multi-line movetext)
        sanitized = '\n'.join(header_lines) + '\n\n' + '\n'.join(movetext_lines)

        logger.debug(f"PGN sanitized: {len(header_lines)} headers, movetext starts at line {movetext_start_idx}")
        return sanitized

    async def analyze_pgn(
        self,
        pgn_string: str,
        mode: str = "fast",
        include_leela: bool = True,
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
            logger.info(f"Parsing PGN, length: {len(pgn_string)} characters")
            logger.debug(f"PGN first 200 chars: {pgn_string[:200]}")

            # Sanitize PGN to ensure proper format
            sanitized_pgn = self._sanitize_pgn(pgn_string)
            logger.debug(f"Sanitized PGN first 200 chars: {sanitized_pgn[:200]}")

            pgn_io = io.StringIO(sanitized_pgn)
            game = chess.pgn.read_game(pgn_io)

            if game is None:
                raise GameAnalysisError("Invalid PGN: Could not parse game")

            logger.info(f"PGN parsed successfully")

        except Exception as e:
            logger.error(f"PGN parsing failed: {e}", exc_info=True)
            raise GameAnalysisError(f"PGN parsing error: {e}")

        # Extract game information
        headers = dict(game.headers)
        result = headers.get("Result", "*")

        # Extract move list
        board = game.board()
        moves = []

        logger.info("Extracting moves from mainline")
        # Extract moves from the actual game tree, not mainline_moves()
        # This ensures we only get moves that were actually played
        moves = []
        node = game
        while node.variations:
            next_node = node.variation(0)
            if next_node.move:
                moves.append(next_node.move)
            node = next_node

        # Log ALL extracted moves to see what we got
        logger.info(f"Extracted {len(moves)} moves from PGN game tree")
        if len(moves) > 0:
            logger.debug(f"First 5 moves: {[m.uci() for m in moves[:5]]}")
            logger.debug(f"Last 5 moves: {[m.uci() for m in moves[-5:]]}")

            # Calculate the last move number
            last_move_idx = len(moves) - 1
            last_move_number = (last_move_idx // 2) + 1
            last_move_player = "white" if last_move_idx % 2 == 0 else "black"
            logger.info(f"Last move: {last_move_number}. {moves[-1].uci()} ({last_move_player})")

        if not moves:
            # Provide detailed error message
            error_msg = "Game has no moves. "
            if headers:
                error_msg += f"PGN has {len(headers)} headers but no movetext. "
            error_msg += "Please check PGN format: headers must be followed by a blank line, then movetext."
            logger.error(error_msg)
            logger.debug(f"Parsed game object: {game}")
            logger.debug(f"Game mainline: {list(game.mainline())}")
            raise GameAnalysisError(error_msg)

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
        mode: str = "fast",
        include_leela: bool = True,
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
            # Check if the game has already ended
            if board.is_game_over():
                logger.info(f"Game ended after move {move_idx}. Stopping analysis.")
                logger.info(f"Game outcome: {board.outcome()}")
                break

            move_number = (move_idx // 2) + 1
            player = "white" if board.turn == chess.WHITE else "black"
            move_san = board.san(move)

            logger.info(f"=== Analyzing move {move_idx + 1}/{len(moves)}: {move_number}. {move_san} ({player}) ===")

            # Validate that the move is legal in the current position
            if move not in board.legal_moves:
                logger.warning(f"Move {move.uci()} is not legal in current position. Skipping remaining moves.")
                logger.debug(f"Legal moves: {[m.uci() for m in board.legal_moves]}")
                break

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

                logger.debug(f"Completed analysis for move {move_number} {player}: {move.uci()}")

                # Check if this move ended the game
                if board.is_game_over():
                    logger.info(f"Game ended after move {move_number} ({player}). Final position: {board.outcome()}")
                    break

            except Exception as e:
                logger.error(f"Failed to analyze move {move_number}: {e}", exc_info=True)
                # Continue with remaining moves
                board.push(move)

        logger.info(f"Move loop completed. Analyzed {len(move_analyses)} moves total.")
        logger.info("Starting post-analysis processing...")

        # Calculate statistics
        logger.info("Calculating player statistics...")
        white_moves = [m for m in move_analyses if m.player == "white"]
        black_moves = [m for m in move_analyses if m.player == "black"]
        logger.debug(f"White played {len(white_moves)} moves, Black played {len(black_moves)} moves")

        white_stats = self._calculate_player_stats(white_moves)
        logger.debug("White stats calculated")
        black_stats = self._calculate_player_stats(black_moves)
        logger.info("Player statistics calculated successfully")

        # Detect turning points
        logger.info(f"Detecting turning points from {len(move_analyses)} moves...")
        turning_points = self._detect_turning_points(move_analyses)
        logger.info(f"Found {len(turning_points)} turning points")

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
            logger.info("Generating WDL progression...")
            game_analysis.wdl_progression = [
                m.wdl_after for m in move_analyses if m.wdl_after is not None
            ]
            logger.info(f"WDL progression complete: {len(game_analysis.wdl_progression)} positions")

            logger.info("Generating strategic summary...")
            game_analysis.strategic_summary = self._generate_strategic_summary(
                game_analysis
            )
            logger.info("Strategic summary complete")

            # Generate combined engine synthesis
            logger.info("Generating engine synthesis...")
            try:
                game_analysis.engine_synthesis = self._generate_engine_synthesis(
                    game_analysis
                )
                logger.info("Engine synthesis complete")
            except Exception as e:
                logger.error(f"Failed to generate engine synthesis: {e}", exc_info=True)

            # Generate natural language commentary for key moments
            logger.info("Generating game commentary...")
            try:
                commentary_gen = CommentaryGenerator()
                commentaries = commentary_gen.generate_game_commentary(game_analysis.moves)
                game_analysis.key_moments = [
                    {
                        "move_number": c.move_number,
                        "player": c.player,
                        "move_san": c.move_san,
                        "type": c.commentary_type,
                        "commentary": c.commentary,
                        "importance": c.importance,
                    }
                    for c in commentaries
                ]
                logger.info(f"Generated {len(commentaries)} key moment commentaries")
            except Exception as e:
                logger.error(f"Failed to generate commentary: {e}", exc_info=True)
                game_analysis.key_moments = []
                game_analysis.engine_synthesis = "Engine synthesis generation failed. See logs for details."

        # === PRE-SERIALIZATION LOGGING ===
        # Log complete statistics before serialization to verify correctness
        logger.info(
            f"Game analysis complete: {len(move_analyses)} moves analyzed"
        )
        logger.info(
            f"White statistics: "
            f"accuracy={white_stats.accuracy:.2f}%, "
            f"ACPL={white_stats.acpl:.2f}, "
            f"total_EPL={white_stats.total_epl:.3f}, "
            f"avg_EPL={white_stats.avg_epl:.3f}, "
            f"moves={white_stats.total_moves}"
        )
        logger.info(
            f"  White move counts: "
            f"brilliant={white_stats.brilliant_count}, "
            f"great={white_stats.great_count}, "
            f"best={white_stats.best_count}, "
            f"excellent={white_stats.excellent_count}, "
            f"good={white_stats.good_count}, "
            f"theoretical={white_stats.theoretical_count}, "
            f"inaccuracies={white_stats.inaccuracy_count}, "
            f"mistakes={white_stats.mistake_count}, "
            f"missed={white_stats.missed_count}, "
            f"blunders={white_stats.blunder_count}"
        )
        logger.info(
            f"Black statistics: "
            f"accuracy={black_stats.accuracy:.2f}%, "
            f"ACPL={black_stats.acpl:.2f}, "
            f"total_EPL={black_stats.total_epl:.3f}, "
            f"avg_EPL={black_stats.avg_epl:.3f}, "
            f"moves={black_stats.total_moves}"
        )
        logger.info(
            f"  Black move counts: "
            f"brilliant={black_stats.brilliant_count}, "
            f"great={black_stats.great_count}, "
            f"best={black_stats.best_count}, "
            f"excellent={black_stats.excellent_count}, "
            f"good={black_stats.good_count}, "
            f"theoretical={black_stats.theoretical_count}, "
            f"inaccuracies={black_stats.inaccuracy_count}, "
            f"mistakes={black_stats.mistake_count}, "
            f"missed={black_stats.missed_count}, "
            f"blunders={black_stats.blunder_count}"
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
        """Analyze a single position and the move played with EPL-based classification."""
        import time

        logger.info(f"  _analyze_position called for move {move_number} ({player})")
        start_time = time.time()

        fen_before = board.fen()
        logger.info(f"  Position FEN: {fen_before}")
        side_to_move_is_white = board.turn == chess.WHITE

        # Check if move is forced (only legal move)
        legal_moves = list(board.legal_moves)
        is_forced = len(legal_moves) == 1
        logger.info(f"  Legal moves: {len(legal_moves)}")

        # Get engines
        logger.info(f"  Getting Stockfish engine...")
        stockfish = await self.engine_manager.get_engine(self.stockfish_name)
        logger.info(f"  Stockfish engine retrieved")

        # Set up analysis limits
        stockfish_limit = chess.engine.Limit(depth=depth)
        multipv = min(3, len(legal_moves))  # Don't request more PVs than legal moves

        # === CONCURRENT ENGINE ANALYSIS ===
        # Run Stockfish and Leela analyses in parallel for the position BEFORE the move
        if include_leela and self.leela_name:
            try:
                logger.debug(f"  Getting Leela engine...")
                leela = await self.engine_manager.get_engine(self.leela_name)
                logger.debug(f"  Leela engine retrieved successfully")

                # Leela works better with node limits than depth limits
                # Use nodes based on depth requested: ~10000 nodes per depth level
                leela_nodes = max(50000, depth * 10000)
                leela_limit = chess.engine.Limit(nodes=leela_nodes)

                # Analyze position BEFORE move with BOTH engines concurrently
                logger.info(f"  Running concurrent BEFORE analysis: Stockfish(depth={depth}) + Leela(nodes={leela_nodes})")
                logger.info(f"  Position FEN: {board.fen()}")

                before_analyses = await asyncio.gather(
                    stockfish.analyse(board, stockfish_limit, multipv=multipv, info=chess.engine.INFO_ALL),
                    leela.analyse(board, leela_limit, info=chess.engine.INFO_ALL),
                    return_exceptions=True
                )

                logger.info(f"  Concurrent BEFORE analysis completed")

                before_infos = before_analyses[0]
                leela_before_info = before_analyses[1]

                if isinstance(before_infos, Exception):
                    logger.error(f"Stockfish analysis failed: {before_infos}", exc_info=True)
                    raise before_infos
                if isinstance(leela_before_info, Exception):
                    logger.warning(f"Leela before analysis failed: {leela_before_info}", exc_info=True)
                    leela_before_info = None
            except Exception as e:
                logger.error(f"Error in concurrent engine setup: {e}", exc_info=True)
                # Fallback to Stockfish only
                before_infos = await stockfish.analyse(board, stockfish_limit, multipv=multipv, info=chess.engine.INFO_ALL)
                leela_before_info = None
        else:
            # Stockfish only
            before_infos = await stockfish.analyse(
                board, stockfish_limit, multipv=multipv, info=chess.engine.INFO_ALL
            )
            leela_before_info = None

        # Handle both single result and list of results
        if not isinstance(before_infos, list):
            before_infos = [before_infos]

        # Get best move evaluation (first PV line)
        best_info = before_infos[0]
        eval_before = Score.from_chess_score(
            best_info["score"], board.turn, wdl=best_info.get("wdl")
        )
        eval_before_cp = eval_before.value or 0

        # Get best move
        best_pv = best_info.get("pv", [])
        best_move_uci = best_pv[0].uci() if best_pv else None
        best_move_san = board.san(best_pv[0]) if best_pv else None

        # Detect if played move is in the alternatives
        played_move_uci = move.uci()
        is_best_move = played_move_uci == best_move_uci

        # Make the move temporarily to get eval after with BOTH engines concurrently
        board.push(move)
        fen_after = board.fen()

        # Check if the game ended with this move (checkmate, stalemate, etc.)
        game_ended = board.is_game_over()

        if game_ended:
            logger.info(f"  Game ended after this move: {board.outcome()}")
            # Don't analyze AFTER position for terminal positions
            after_info = None
            leela_after_info = None
            # Use mate score for eval_after
            if board.is_checkmate():
                # Checkmate - assign extreme score from the moving player's perspective
                eval_after = Score(mate=-1 if side_to_move_is_white else 1)
            else:
                # Stalemate or other draw
                eval_after = Score(cp=0)
            eval_after_cp = eval_after.value or 0
        elif include_leela and self.leela_name and leela_before_info is not None:
            # Run both engines concurrently for position AFTER move
            logger.info(f"  Running concurrent AFTER analysis: Stockfish + Leela")

            after_analyses = await asyncio.gather(
                stockfish.analyse(board, stockfish_limit, info=chess.engine.INFO_ALL),
                leela.analyse(board, leela_limit, info=chess.engine.INFO_ALL),
                return_exceptions=True
            )

            logger.info(f"  Concurrent AFTER analysis completed")

            after_info = after_analyses[0]
            leela_after_info = after_analyses[1]

            if isinstance(after_info, Exception):
                logger.error(f"Stockfish after analysis failed: {after_info}", exc_info=True)
                raise after_info
            if isinstance(leela_after_info, Exception):
                logger.warning(f"Leela after analysis failed: {leela_after_info}", exc_info=True)
                leela_after_info = None
        else:
            # Stockfish only
            after_info = await stockfish.analyse(
                board, stockfish_limit, info=chess.engine.INFO_ALL
            )
            leela_after_info = None

        # Only extract eval_after if we actually analyzed the AFTER position
        if not game_ended:
            eval_after = Score.from_chess_score(
                after_info["score"], board.turn, wdl=after_info.get("wdl")
            )
            # Score.from_chess_score always normalizes to white's perspective via score.white()
            # So eval_after.value is already in white's POV, no need to negate
            eval_after_cp = eval_after.value or 0

        # Undo the move
        board.pop()

        # Extract Leela WDL data BEFORE calculating EPL (needed for hybrid calculation)
        logger.debug(f"  Extracting Leela WDL data for move {move_number}...")
        wdl_before = None
        wdl_after = None

        if leela_before_info is not None:
            try:
                if "wdl" in leela_before_info:
                    wdl_obj = leela_before_info["wdl"]
                    wdl_before = (wdl_obj.wins, wdl_obj.draws, wdl_obj.losses)
                    logger.debug(f"  Leela WDL before: W={wdl_before[0]}, D={wdl_before[1]}, L={wdl_before[2]}")

                # Extract WDL AFTER move (if available)
                if leela_after_info is not None and "wdl" in leela_after_info:
                    wdl_obj_after = leela_after_info["wdl"]
                    wdl_after = (wdl_obj_after.wins, wdl_obj_after.draws, wdl_obj_after.losses)
                    logger.debug(f"  Leela WDL after: W={wdl_after[0]}, D={wdl_after[1]}, L={wdl_after[2]}")
            except Exception as e:
                logger.warning(f"Failed to extract Leela WDL for move {move_number}: {e}")
                wdl_before = None
                wdl_after = None

        # Calculate material count for position type detection (excluding kings)
        material_count = len(board.piece_map()) - 2  # Subtract 2 kings

        # Detect position type for hybrid EPL weighting
        position_type = detect_position_type(
            eval_before_cp,
            eval_after_cp,
            is_check=board.is_check(),
            is_capture=board.is_capture(move),
            material_count=material_count,
        )

        # Calculate EPL (Expected Points Lost) using hybrid approach
        # If Leela WDL data is available, use hybrid EPL combining both engines
        # Otherwise, fall back to Stockfish-only EPL
        epl = calculate_hybrid_epl(
            stockfish_eval_before=eval_before_cp,
            stockfish_eval_after=eval_after_cp,
            side_to_move_is_white=side_to_move_is_white,
            wdl_before=wdl_before,
            wdl_after=wdl_after,
            position_type=position_type,
        )

        # Log EPL calculation method
        if wdl_before and wdl_after:
            logger.debug(
                f"  Hybrid EPL used: position_type={position_type.value}, "
                f"epl={epl:.4f}"
            )
        else:
            logger.debug(f"  Stockfish-only EPL used: epl={epl:.4f}")

        # Calculate centipawn loss for backward compatibility
        cp_loss = self._calculate_cp_loss(eval_before, eval_after, player)

        # Detect tactical features
        is_check = board.is_check()
        is_capture = board.is_capture(move)

        # Calculate material delta (approximation based on evaluation change)
        eval_swing = abs(eval_after_cp - eval_before_cp)
        material_delta = eval_after_cp - eval_before_cp

        # Determine if move is sacrifice (material loss with eval improvement/maintenance)
        is_sacrifice = material_delta < -100 and eval_after_cp >= eval_before_cp - 50

        # Forcing move: check, capture, or creates threat
        is_forcing = is_check or is_capture

        # Quiet move: not forcing but strong
        is_quiet = not is_forcing and epl < 0.02

        tactical_features = TacticalFeatures(
            is_sacrifice=is_sacrifice,
            is_forcing=is_forcing,
            is_quiet=is_quiet,
            material_delta=material_delta,
            eval_swing=eval_swing,
        )

        # Build alternative moves list with EPL
        alternative_moves = []
        alternative_moves_for_detection = []  # (move_uci, epl)

        for idx, info in enumerate(before_infos):
            pv = info.get("pv", [])
            if not pv:
                continue

            alt_move = pv[0]
            alt_uci = alt_move.uci()
            alt_san = board.san(alt_move)

            # Calculate EPL for this alternative
            alt_score = Score.from_chess_score(info["score"], board.turn, wdl=info.get("wdl"))
            alt_eval_cp = alt_score.value or 0

            # EPL for alternative: difference from best move
            alt_epl = calculate_epl(eval_before_cp, alt_eval_cp, side_to_move_is_white)

            alternative_moves.append((alt_uci, alt_san, alt_epl))
            alternative_moves_for_detection.append((alt_uci, alt_epl))

        # Check if move is from opening theory
        is_theoretical_move_flag = is_theoretical_move(fen_before, fen_after)

        # Classify move with EPL and tactical features
        classification, symbol = classify_move(
            epl=epl,
            is_forced=is_forced,
            is_theoretical=is_theoretical_move_flag,
            tactical_features=tactical_features,
            alternative_moves=alternative_moves_for_detection,
        )

        # Detect Brilliant move
        is_brilliant = False
        brilliant_reason = ""
        if classification == MoveClassification.BRILLIANT:
            is_brilliant = True
            _, brilliant_reason = detect_brilliant_move(
                epl, tactical_features, alternative_moves_for_detection
            )

        # Detect Missed opportunity
        # IMPORTANT: Do NOT override THEORETICAL or FORCED move classifications
        # Theoretical moves should be classified as "theoretical" even if they're not
        # the objectively best move according to the engine
        is_missed = False
        missed_opportunity = ""
        if classification not in (MoveClassification.THEORETICAL, MoveClassification.FORCED):
            if not is_best_move and epl > 0.15:
                is_missed, missed_move_uci, missed_epl = detect_missed_opportunity(
                    played_move_uci, epl, alternative_moves_for_detection, threshold=0.15
                )
                if is_missed and best_move_san:
                    missed_opportunity = f"Missed {best_move_san} (EPL: {missed_epl:.3f})"
                    # Override classification to MISSED
                    classification = MoveClassification.MISSED
                    symbol = MoveSymbol.DUBIOUS

        # === MOVE-BY-MOVE LOGGING ===
        # Log move analysis details
        move_san = board.san(move)
        logger.info(
            f"Move {move_number}. {move_san} ({player}): "
            f"{classification.value} [{symbol.value if symbol.value else ''}], "
            f"EPL={epl:.4f}"
        )
        logger.info(
            f"  Evaluation: {eval_before_cp:+d}cp -> {eval_after_cp:+d}cp "
            f"(swing: {abs(eval_after_cp - eval_before_cp)}cp)"
        )

        # Log special move features
        if is_brilliant:
            logger.info(f"  !! BRILLIANT MOVE{brilliant_reason}")
        if is_missed:
            logger.info(f"  ?! MISSED OPPORTUNITY: {missed_opportunity}")

        # Log tactical features
        if tactical_features.is_sacrifice:
            logger.info(
                f"  Tactical: SACRIFICE (material delta: {tactical_features.material_delta}cp)"
            )
        if tactical_features.is_forcing:
            logger.info("  Tactical: FORCING move (check/capture)")
        if tactical_features.is_quiet and epl < 0.02:
            logger.info("  Tactical: QUIET but strong positional move")

        # Detect tactical patterns (with error handling)
        tactical_patterns_list = []
        try:
            logger.debug(f"  Detecting tactical patterns for move {move_number}...")
            pattern_detector = TacticalPatternDetector(board)
            detected_patterns = pattern_detector.detect_all_patterns(move)
            tactical_patterns_list = [
                {
                    "type": pattern.pattern_type.value,
                    "description": pattern.description,
                    "piece_square": pattern.piece_square,
                    "target_square": pattern.target_square,
                    "value": pattern.value,
                }
                for pattern in detected_patterns
            ]

            if tactical_patterns_list:
                logger.info(
                    f"  Tactical patterns detected: {len(tactical_patterns_list)} pattern(s)"
                )
                for pattern in tactical_patterns_list:
                    logger.debug(f"    - {pattern['description']} ({pattern['value']})")
            else:
                logger.debug("  No tactical patterns detected")
        except Exception as e:
            logger.error(f"  Failed to detect tactical patterns: {e}", exc_info=True)
            tactical_patterns_list = []  # Continue analysis without patterns

        # Log best move if different
        if best_move_san and best_move_san != move_san:
            logger.debug(f"  Best was: {best_move_san}")

        # Log EPL calculation details for debugging (at debug level)
        logger.debug(
            f"  EPL calculation: eval_before={eval_before_cp}cp, "
            f"eval_after={eval_after_cp}cp, "
            f"side_to_move_is_white={side_to_move_is_white}, "
            f"epl={epl:.4f}"
        )

        # Extract Leela evaluation (WDL already extracted above for EPL calculation)
        logger.debug(f"  Extracting Leela evaluation for move {move_number}...")
        leela_eval = None

        if leela_before_info is not None:
            try:
                # Extract Leela evaluation BEFORE move
                leela_eval = Score.from_chess_score(
                    leela_before_info["score"], board.turn, wdl=leela_before_info.get("wdl")
                )
            except Exception as e:
                logger.warning(f"Failed to extract Leela evaluation for move {move_number}: {e}")

        time_spent = int((time.time() - start_time) * 1000)

        logger.debug(f"Creating MoveAnalysis object for move {move_number} ({player})...")

        result = MoveAnalysis(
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
            epl=epl,
            centipawn_loss=cp_loss,
            classification=classification,
            symbol=symbol,
            alternative_moves=alternative_moves,
            is_brilliant=is_brilliant,
            brilliant_reason=brilliant_reason,
            is_missed=is_missed,
            missed_opportunity=missed_opportunity,
            is_sacrifice=is_sacrifice,
            is_forcing=is_forcing,
            is_quiet=is_quiet,
            material_delta=material_delta,
            eval_swing=eval_swing,
            tactical_patterns=tactical_patterns_list,
            analysis_depth=depth,
            time_spent_ms=time_spent,
            is_forced=is_forced,
            is_theoretical=is_theoretical_move_flag,
            leela_eval=leela_eval,
            wdl_before=wdl_before,
            wdl_after=wdl_after,
        )

        logger.debug(f"MoveAnalysis object created successfully for move {move_number} ({player}), returning...")
        return result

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
        """Calculate statistics for a player's moves using EPL."""
        if not moves:
            return PlayerStatistics(
                total_epl=0.0,
                avg_epl=0.0,
                acpl=0.0,
                accuracy=100.0,
                best_count=0,
                brilliant_count=0,
                great_count=0,
                excellent_count=0,
                good_count=0,
                inaccuracy_count=0,
                mistake_count=0,
                blunder_count=0,
                missed_count=0,
                theoretical_count=0,
                total_moves=0,
            )

        classifications = [m.classification for m in moves]
        epls = [m.epl for m in moves]

        stats_dict = calculate_move_statistics(classifications, epls)

        return PlayerStatistics(
            total_epl=stats_dict["total_epl"],
            avg_epl=stats_dict["avg_epl"],
            acpl=stats_dict["acpl"],
            accuracy=stats_dict["accuracy"],
            best_count=stats_dict["best_count"],
            brilliant_count=stats_dict["brilliant_count"],
            great_count=stats_dict["great_count"],
            excellent_count=stats_dict["excellent_count"],
            good_count=stats_dict["good_count"],
            inaccuracy_count=stats_dict["inaccuracy_count"],
            mistake_count=stats_dict["mistake_count"],
            blunder_count=stats_dict["blunder_count"],
            missed_count=stats_dict["missed_count"],
            theoretical_count=stats_dict["theoretical_count"],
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
            "fast": 15,      # Reduced from 18 - ~30-60s for full game
            "balanced": 18,  # Reduced from 22 - ~2-3min for full game
            "deep": 22,      # Reduced from 26 - ~5-8min for full game
            "strategic": 18, # Reduced from 20 - focuses on Leela depth
        }
        return depth_map.get(mode, 18)

    def _generate_strategic_summary(self, analysis: GameAnalysis) -> str:
        """
        Generate comprehensive strategic summary from game analysis.

        Includes:
        - Overall accuracy comparison
        - Game phase analysis (opening/middlegame/endgame)
        - Tactical highlights (blunders, brilliant moves, missed opportunities)
        - Critical turning points
        - Strategic trends (evaluation progression, WDL if available)
        """
        white_name = analysis.headers.get("White", "White")
        black_name = analysis.headers.get("Black", "Black")
        summary_parts = []

        # === OVERALL PERFORMANCE ===
        # Determine game outcome
        result = analysis.result
        white_won = result == "1-0"
        black_won = result == "0-1"
        draw = result == "1/2-1/2"

        accuracy_diff = abs(analysis.white_stats.accuracy - analysis.black_stats.accuracy)
        white_more_accurate = analysis.white_stats.accuracy > analysis.black_stats.accuracy

        # Performance summary with context of actual result
        if accuracy_diff > 10:
            if white_more_accurate:
                summary_parts.append(
                    f"{white_name} played significantly more accurately "
                    f"({analysis.white_stats.accuracy:.1f}% vs {analysis.black_stats.accuracy:.1f}%)"
                )
                if white_won:
                    summary_parts.append(" and converted the advantage into victory. ")
                elif black_won:
                    summary_parts.append(" but still lost the game, suggesting critical mistakes at key moments. ")
                elif draw:
                    summary_parts.append(" but the game ended in a draw. ")
                else:
                    summary_parts.append(". ")
            else:
                summary_parts.append(
                    f"{black_name} played significantly more accurately "
                    f"({analysis.black_stats.accuracy:.1f}% vs {analysis.white_stats.accuracy:.1f}%)"
                )
                if black_won:
                    summary_parts.append(" and converted the advantage into victory. ")
                elif white_won:
                    summary_parts.append(" but still lost the game, suggesting critical mistakes at key moments. ")
                elif draw:
                    summary_parts.append(" but the game ended in a draw. ")
                else:
                    summary_parts.append(". ")
        elif accuracy_diff > 5:
            better_player = white_name if white_more_accurate else black_name
            summary_parts.append(
                f"{better_player} had a slight accuracy edge "
                f"({white_name}: {analysis.white_stats.accuracy:.1f}%, "
                f"{black_name}: {analysis.black_stats.accuracy:.1f}%). "
            )
        else:
            summary_parts.append(
                f"Both players showed similar accuracy "
                f"({white_name}: {analysis.white_stats.accuracy:.1f}%, "
                f"{black_name}: {analysis.black_stats.accuracy:.1f}%). "
            )

        # === GAME PHASE ANALYSIS ===
        total_moves = len(analysis.moves)
        opening_end = min(12, total_moves // 3)
        endgame_start = max(opening_end + 1, int(total_moves * 0.7))

        opening_moves = [m for m in analysis.moves if m.move_number <= opening_end]
        middlegame_moves = [m for m in analysis.moves if opening_end < m.move_number <= endgame_start]
        endgame_moves = [m for m in analysis.moves if m.move_number > endgame_start]

        # Analyze opening quality
        if opening_moves:
            opening_blunders = sum(1 for m in opening_moves if m.classification.value == "blunder")
            if opening_blunders == 0:
                summary_parts.append("The opening was played solidly by both sides. ")
            else:
                summary_parts.append(f"The opening saw {opening_blunders} blunder(s), leading to an early advantage. ")

        # Analyze middlegame
        if middlegame_moves:
            mg_mistakes = sum(1 for m in middlegame_moves if m.classification.value in ["mistake", "blunder"])
            mg_brilliants = sum(1 for m in middlegame_moves if m.is_brilliant)
            if mg_brilliants > 0:
                summary_parts.append(f"The middlegame featured {mg_brilliants} brilliant move(s), showcasing tactical prowess. ")
            elif mg_mistakes > 3:
                summary_parts.append("The middlegame was tactically complex with several inaccuracies. ")

        # Analyze endgame
        if endgame_moves:
            eg_accuracy = sum(1 for m in endgame_moves if m.classification.value in ["best", "excellent", "good"]) / len(endgame_moves) * 100
            if eg_accuracy > 80:
                summary_parts.append("The endgame was handled with good technique. ")
            elif eg_accuracy < 50:
                summary_parts.append("The endgame saw several inaccuracies affecting the outcome. ")

        # === TACTICAL HIGHLIGHTS ===
        total_brilliants = analysis.white_stats.brilliant_count + analysis.black_stats.brilliant_count
        total_blunders = analysis.white_stats.blunder_count + analysis.black_stats.blunder_count
        total_missed = analysis.white_stats.missed_count + analysis.black_stats.missed_count

        if total_brilliants > 0:
            summary_parts.append(
                f"The game featured {total_brilliants} brilliant move(s), "
                f"demonstrating exceptional tactical or positional understanding. "
            )

        if total_blunders > 0:
            white_blunders = analysis.white_stats.blunder_count
            black_blunders = analysis.black_stats.blunder_count
            if white_blunders > black_blunders:
                summary_parts.append(
                    f"{white_name} committed {white_blunders} blunder(s) compared to "
                    f"{black_name}'s {black_blunders}, proving decisive. "
                )
            elif black_blunders > white_blunders:
                summary_parts.append(
                    f"{black_name} committed {black_blunders} blunder(s) compared to "
                    f"{white_name}'s {white_blunders}, proving decisive. "
                )
            else:
                summary_parts.append(f"Both sides committed {white_blunders} blunder(s) each. ")

        if total_missed > 2:
            summary_parts.append(
                f"Both players missed {total_missed} significant tactical opportunity/opportunities. "
            )

        # === TURNING POINTS ===
        if analysis.turning_points:
            tp_moves = ", ".join(str(analysis.moves[tp].move_number) for tp in analysis.turning_points[:3] if tp < len(analysis.moves))
            if tp_moves:
                summary_parts.append(
                    f"Critical turning points occurred at move(s) {tp_moves}, "
                    f"where the evaluation swung dramatically. "
                )

        # === STRATEGIC TRENDS (WDL if available) ===
        if analysis.wdl_progression and len(analysis.wdl_progression) > 5:
            # Analyze first and last WDL to see trend
            first_wdl = analysis.wdl_progression[0]
            last_wdl = analysis.wdl_progression[-1]
            # WDL format: (wins, draws, losses) from white's perspective
            if first_wdl[0] > 600 and last_wdl[2] > 600:
                summary_parts.append(
                    f"{white_name} had a winning position early but eventually lost. "
                )
            elif first_wdl[2] > 600 and last_wdl[0] > 600:
                summary_parts.append(
                    f"{white_name} recovered from a losing position to achieve victory. "
                )

        return "".join(summary_parts) if summary_parts else "Game was evenly played with balanced performance from both sides."

    def _generate_engine_synthesis(self, analysis: GameAnalysis) -> str:
        """
        Generate synthesis combining Stockfish tactical analysis with Leela strategic insights.

        This combines:
        - Stockfish: Tactical precision, concrete evaluation, forced sequences
        - Leela: Strategic understanding, positional trends, long-term compensation

        Returns:
            Human-readable synthesis of both engines' perspectives
        """
        logger.info("Starting engine synthesis generation...")
        synthesis_parts = []

        # Extract moves with Leela data
        logger.debug(f"Extracting moves with Leela data from {len(analysis.moves)} total moves...")
        moves_with_leela = [m for m in analysis.moves if m.leela_eval is not None]
        logger.info(f"Found {len(moves_with_leela)} moves with Leela data")

        if not moves_with_leela:
            logger.info("No Leela data found, returning Stockfish-only message")
            return "Analysis performed with Stockfish only. Enable Leela for strategic insights."

        synthesis_parts.append("=== ENGINE SYNTHESIS: STOCKFISH + LEELA ===\n\n")

        # === EVALUATION AGREEMENT/DISAGREEMENT ===
        logger.info("Analyzing engine agreement/disagreement...")
        synthesis_parts.append("**Tactical vs Strategic Evaluation:**\n")

        # Find positions where engines significantly disagree
        disagreements = []
        logger.debug(f"Checking {len(moves_with_leela)} moves for engine disagreements...")
        for idx, move in enumerate(moves_with_leela):
            if idx % 5 == 0:  # Log progress every 5 moves
                logger.debug(f"  Processed {idx}/{len(moves_with_leela)} moves for disagreements")

            sf_eval = move.eval_before.value or 0
            leela_eval = move.leela_eval.value or 0
            diff = abs(sf_eval - leela_eval)

            if diff > 100:  # More than 1 pawn difference
                disagreements.append((
                    move.move_number,
                    move.player,
                    move.move_san,
                    sf_eval,
                    leela_eval,
                    diff
                ))

        logger.info(f"Found {len(disagreements)} engine disagreements")

        if disagreements:
            synthesis_parts.append(
                f"Engines disagreed significantly on {len(disagreements)} position(s):\n"
            )
            for move_num, player, san, sf, leela, diff in disagreements[:5]:  # Top 5
                synthesis_parts.append(
                    f"  - Move {move_num}. {san} ({player}): "
                    f"Stockfish {sf:+d}cp vs Leela {leela:+d}cp (diff: {diff}cp)\n"
                )
                if diff > 200:
                    synthesis_parts.append(
                        f"    → Suggests tactical complications vs positional compensation\n"
                    )
        else:
            synthesis_parts.append("Engines showed good agreement throughout the game.\n")

        synthesis_parts.append("\n")

        # === WDL INSIGHTS (Leela-specific) ===
        logger.info("Analyzing WDL progression...")
        if analysis.wdl_progression and len(analysis.wdl_progression) > 3:
            logger.debug(f"WDL progression has {len(analysis.wdl_progression)} positions")
            synthesis_parts.append("**Win Probability Trends (Leela):**\n")

            start_wdl = analysis.wdl_progression[0]
            mid_wdl = analysis.wdl_progression[len(analysis.wdl_progression) // 2]
            end_wdl = analysis.wdl_progression[-1]

            # Analyze opening WDL
            if start_wdl[0] > 600:  # White winning
                synthesis_parts.append("  - Opening: White had winning chances (Leela)\n")
            elif start_wdl[2] > 600:  # Black winning
                synthesis_parts.append("  - Opening: Black had winning chances (Leela)\n")
            else:
                synthesis_parts.append("  - Opening: Balanced position (Leela)\n")

            # Analyze critical shifts
            win_prob_shift = end_wdl[0] - start_wdl[0]  # White's perspective
            if abs(win_prob_shift) > 300:
                direction = "improved" if win_prob_shift > 0 else "deteriorated"
                synthesis_parts.append(
                    f"  - White's winning chances {direction} dramatically "
                    f"({win_prob_shift:+d} permille shift)\n"
                )

            synthesis_parts.append("\n")
            logger.info("WDL progression analysis complete")
        else:
            logger.info("Insufficient WDL data for progression analysis")

        # === TACTICAL VS POSITIONAL PLAY ===
        logger.info("Analyzing tactical vs positional character...")
        synthesis_parts.append("**Tactical vs Positional Character:**\n")

        # Count forcing vs quiet moves
        logger.debug("Counting forcing and quiet moves...")
        forcing_moves = sum(1 for m in analysis.moves if m.is_forcing)
        quiet_moves = sum(1 for m in analysis.moves if m.is_quiet)
        total_moves = len(analysis.moves)
        logger.debug(f"Found {forcing_moves} forcing and {quiet_moves} quiet moves out of {total_moves} total")

        forcing_pct = (forcing_moves / total_moves * 100) if total_moves > 0 else 0
        quiet_pct = (quiet_moves / total_moves * 100) if total_moves > 0 else 0

        if forcing_pct > 50:
            synthesis_parts.append(
                f"  - Highly tactical game ({forcing_pct:.0f}% forcing moves) "
                f"- Stockfish's strength domain\n"
            )
        elif quiet_pct > 50:
            synthesis_parts.append(
                f"  - Positional/strategic game ({quiet_pct:.0f}% quiet moves) "
                f"- Leela's strength domain\n"
            )
        else:
            synthesis_parts.append(
                "  - Balanced mix of tactical and positional play\n"
            )

        # Count sacrifices (positional compensation)
        logger.debug("Counting sacrifices...")
        sacrifices = sum(1 for m in analysis.moves if m.is_sacrifice)
        logger.debug(f"Found {sacrifices} sacrifices")
        if sacrifices > 0:
            synthesis_parts.append(
                f"  - {sacrifices} sacrifice(s) detected - "
                f"Leela better evaluates long-term compensation\n"
            )

        synthesis_parts.append("\n")
        logger.info("Tactical vs positional character analysis complete")

        # === BRILLIANT MOVE INSIGHTS ===
        logger.info("Analyzing brilliant moves...")
        brilliant_moves = [m for m in analysis.moves if m.is_brilliant]
        logger.debug(f"Found {len(brilliant_moves)} brilliant moves")
        if brilliant_moves:
            synthesis_parts.append(f"**Brilliant Moves ({len(brilliant_moves)} found):**\n")
            for move in brilliant_moves:
                synthesis_parts.append(
                    f"  - Move {move.move_number}. {move.move_san} ({move.player}): "
                    f"{move.brilliant_reason}\n"
                )
                # Add Leela's perspective if available
                if move.leela_eval and move.wdl_before:
                    synthesis_parts.append(
                        f"    Leela WDL: W={move.wdl_before[0]}/1000, "
                        f"D={move.wdl_before[1]}/1000, L={move.wdl_before[2]}/1000\n"
                    )
            synthesis_parts.append("\n")
            logger.info("Brilliant move analysis complete")
        else:
            logger.info("No brilliant moves found")

        # === CRITICAL MISTAKES ===
        logger.info("Analyzing critical mistakes (blunders)...")
        blunders = [m for m in analysis.moves if m.classification.value == "blunder"]
        logger.debug(f"Found {len(blunders)} blunders")
        if blunders:
            synthesis_parts.append(f"**Critical Mistakes ({len(blunders)} blunders):**\n")
            for move in blunders[:3]:  # Top 3 blunders
                synthesis_parts.append(
                    f"  - Move {move.move_number}. {move.move_san} ({move.player}): "
                    f"EPL={move.epl:.3f}, Best was {move.best_move_san or 'unknown'}\n"
                )
                # Show evaluation swing from both engines
                sf_swing = abs((move.eval_after.value or 0) - (move.eval_before.value or 0))
                synthesis_parts.append(f"    Stockfish swing: {sf_swing}cp\n")

                if move.leela_eval and move.wdl_after and move.wdl_before:
                    win_prob_loss = move.wdl_before[0] - move.wdl_after[0]  # From white's POV
                    synthesis_parts.append(
                        f"    Leela win probability shift: {win_prob_loss:+d} permille\n"
                    )
            synthesis_parts.append("\n")
            logger.info("Blunder analysis complete")
        else:
            logger.info("No blunders found")

        # === FINAL VERDICT ===
        logger.info("Generating final verdict...")
        synthesis_parts.append("**Final Verdict:**\n")
        synthesis_parts.append(
            f"Stockfish (tactical): White ACPL={analysis.white_stats.acpl:.1f}, "
            f"Black ACPL={analysis.black_stats.acpl:.1f}\n"
        )

        if analysis.wdl_progression:
            final_wdl = analysis.wdl_progression[-1]
            synthesis_parts.append(
                f"Leela (strategic): Final position W/D/L = "
                f"{final_wdl[0]}/{final_wdl[1]}/{final_wdl[2]} (permille)\n"
            )

        synthesis_parts.append(
            "\nBoth engines provide complementary insights: Stockfish excels at tactical "
            "precision and concrete calculation, while Leela offers superior strategic "
            "understanding and long-term positional compensation evaluation."
        )

        logger.info("Engine synthesis generation complete - joining all parts...")
        result = "".join(synthesis_parts)
        logger.info(f"Final synthesis length: {len(result)} characters")
        return result
