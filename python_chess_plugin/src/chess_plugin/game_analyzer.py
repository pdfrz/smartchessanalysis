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
    TacticalFeatures,
    calculate_epl,
    calculate_move_statistics,
    classify_move,
    detect_brilliant_move,
    detect_missed_opportunity,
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
        return {
            "total_epl": self.total_epl,
            "avg_epl": self.avg_epl,
            "acpl": self.acpl,
            "accuracy": self.accuracy,
            "best": self.best_count,
            "brilliant": self.brilliant_count,
            "excellent": self.excellent_count,
            "good": self.good_count,
            "inaccuracies": self.inaccuracy_count,
            "mistakes": self.mistake_count,
            "blunders": self.blunder_count,
            "missed": self.missed_count,
            "theoretical": self.theoretical_count,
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
        mode: str = "balanced",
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
        # Use mainline_moves() which returns Move objects directly
        moves = list(game.mainline_moves())

        for i, move in enumerate(moves[:5]):  # Log first 5 moves for debugging
            logger.debug(f"Extracted move {i+1}: {move.uci()}")

        logger.info(f"Extracted {len(moves)} moves from PGN")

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
        mode: str = "balanced",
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
        """Analyze a single position and the move played with EPL-based classification."""
        import time

        start_time = time.time()

        fen_before = board.fen()
        side_to_move_is_white = board.turn == chess.WHITE

        # Check if move is forced (only legal move)
        legal_moves = list(board.legal_moves)
        is_forced = len(legal_moves) == 1

        # Get Stockfish engine
        stockfish = await self.engine_manager.get_engine(self.stockfish_name)

        # Analyze position before the move with MultiPV=3 for alternative moves
        limit = chess.engine.Limit(depth=depth)
        multipv = min(3, len(legal_moves))  # Don't request more PVs than legal moves

        # Get MultiPV analysis
        before_infos = await stockfish.analyse(
            board, limit, multipv=multipv, info=chess.engine.INFO_ALL
        )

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

        # Make the move temporarily to get eval after
        board.push(move)
        after_info = await stockfish.analyse(
            board, limit, info=chess.engine.INFO_ALL
        )
        eval_after = Score.from_chess_score(
            after_info["score"], board.turn, wdl=after_info.get("wdl")
        )
        eval_after_cp = -(eval_after.value or 0)  # Flip perspective
        fen_after = board.fen()

        # Undo the move
        board.pop()

        # Calculate EPL (Expected Points Lost)
        epl = calculate_epl(eval_before_cp, eval_after_cp, side_to_move_is_white)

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

        # Classify move with EPL and tactical features
        classification, symbol = classify_move(
            epl=epl,
            is_forced=is_forced,
            is_theoretical=False,  # TODO: Add opening book detection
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
        is_missed = False
        missed_opportunity = ""
        if not is_best_move and epl > 0.15:
            is_missed, missed_move_uci, missed_epl = detect_missed_opportunity(
                played_move_uci, epl, alternative_moves_for_detection, threshold=0.15
            )
            if is_missed and best_move_san:
                missed_opportunity = f"Missed {best_move_san} (EPL: {missed_epl:.3f})"

        # Get Leela analysis if requested
        leela_eval = None
        wdl_before = None
        wdl_after = None

        if include_leela and self.leela_name:
            try:
                leela = await self.engine_manager.get_engine(self.leela_name)
                # Use lower depth for Leela (neural network, slower)
                # Depth 10-13 is sufficient for positional eval
                leela_depth = max(10, depth - 8)
                leela_info = await leela.analyse(
                    board, chess.engine.Limit(depth=leela_depth), info=chess.engine.INFO_ALL
                )
                leela_eval = Score.from_chess_score(
                    leela_info["score"], board.turn, wdl=leela_info.get("wdl")
                )
                if "wdl" in leela_info:
                    wdl_obj = leela_info["wdl"]
                    wdl_before = (wdl_obj.wins, wdl_obj.draws, wdl_obj.losses)

                    # Get WDL after move
                    board.push(move)
                    leela_after_info = await leela.analyse(
                        board, chess.engine.Limit(depth=leela_depth), info=chess.engine.INFO_ALL
                    )
                    if "wdl" in leela_after_info:
                        wdl_obj_after = leela_after_info["wdl"]
                        wdl_after = (wdl_obj_after.wins, wdl_obj_after.draws, wdl_obj_after.losses)
                    board.pop()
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
            analysis_depth=depth,
            time_spent_ms=time_spent,
            is_forced=is_forced,
            is_theoretical=False,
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
        """Calculate statistics for a player's moves using EPL."""
        if not moves:
            return PlayerStatistics(
                total_epl=0.0,
                avg_epl=0.0,
                acpl=0.0,
                accuracy=100.0,
                best_count=0,
                brilliant_count=0,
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
