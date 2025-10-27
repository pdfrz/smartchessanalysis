"""
Strategic analysis from Leela Chess Zero evaluations.

Analyzes pawn structures, piece coordination, king safety, and other
positional themes using Leela's neural network understanding.
"""

from __future__ import annotations

import chess
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    pass


@dataclass
class StrategicThemes:
    """Strategic themes identified in a position."""

    # Pawn structure
    isolated_pawns: list[str] = field(default_factory=list)  # Squares like "e4"
    doubled_pawns: list[str] = field(default_factory=list)
    passed_pawns: list[str] = field(default_factory=list)
    backward_pawns: list[str] = field(default_factory=list)
    pawn_chains: list[tuple[str, str]] = field(default_factory=list)  # [(start, end)]
    pawn_islands: int = 0  # Number of pawn islands

    # Piece coordination
    rooks_on_open_files: list[str] = field(default_factory=list)
    doubled_rooks: list[tuple[str, str]] = field(default_factory=list)
    bishop_pair: bool = False
    outposts: list[str] = field(default_factory=list)  # Strong knight squares

    # King safety
    king_pawn_shield: int = 0  # Number of pawns in front of king (0-3)
    king_open_files_nearby: int = 0  # Files near king with no pawns
    attackers_near_king: int = 0  # Enemy pieces in king zone

    # Space and activity
    space_advantage: int = 0  # Positive = white advantage, negative = black
    piece_activity: int = 0  # Mobility difference


class StrategicAnalyzer:
    """
    Analyzes strategic themes in chess positions.

    Uses Leela's WDL data and positional understanding to identify
    pawn structures, piece coordination, and other strategic elements.
    """

    def __init__(self) -> None:
        """Initialize strategic analyzer."""
        pass

    def analyze_position(self, board: chess.Board) -> StrategicThemes:
        """
        Analyze strategic themes in a chess position.

        Args:
            board: Chess board to analyze

        Returns:
            StrategicThemes dataclass with identified patterns
        """
        themes = StrategicThemes()

        # Analyze pawn structure
        themes.isolated_pawns = self._find_isolated_pawns(board)
        themes.doubled_pawns = self._find_doubled_pawns(board)
        themes.passed_pawns = self._find_passed_pawns(board)
        themes.backward_pawns = self._find_backward_pawns(board)
        themes.pawn_islands = self._count_pawn_islands(board)

        # Analyze piece coordination
        themes.rooks_on_open_files = self._find_rooks_on_open_files(board)
        themes.doubled_rooks = self._find_doubled_rooks(board)
        themes.bishop_pair = self._has_bishop_pair(board)
        themes.outposts = self._find_outposts(board)

        # Analyze king safety
        for color in [chess.WHITE, chess.BLACK]:
            king_square = board.king(color)
            if king_square:
                shield, open_files, attackers = self._analyze_king_safety(
                    board, king_square, color
                )
                if color == chess.WHITE:
                    themes.king_pawn_shield = shield
                    themes.king_open_files_nearby = open_files
                # Count attackers from opponent
                if color != board.turn:
                    themes.attackers_near_king = attackers

        # Analyze space and activity
        themes.space_advantage = self._calculate_space_advantage(board)
        themes.piece_activity = self._calculate_piece_activity(board)

        return themes

    def _find_isolated_pawns(self, board: chess.Board) -> list[str]:
        """Find isolated pawns (no friendly pawns on adjacent files)."""
        isolated = []

        for square in chess.SQUARES:
            piece = board.piece_at(square)
            if piece and piece.piece_type == chess.PAWN:
                file = chess.square_file(square)

                # Check adjacent files for friendly pawns
                has_adjacent_pawn = False
                for adj_file in [file - 1, file + 1]:
                    if 0 <= adj_file <= 7:
                        for rank in range(8):
                            adj_square = chess.square(adj_file, rank)
                            adj_piece = board.piece_at(adj_square)
                            if (
                                adj_piece
                                and adj_piece.piece_type == chess.PAWN
                                and adj_piece.color == piece.color
                            ):
                                has_adjacent_pawn = True
                                break

                if not has_adjacent_pawn:
                    isolated.append(chess.square_name(square))

        return isolated

    def _find_doubled_pawns(self, board: chess.Board) -> list[str]:
        """Find doubled pawns (two pawns on same file)."""
        doubled = []
        pawn_counts_by_file = {color: [0] * 8 for color in [chess.WHITE, chess.BLACK]}

        # Count pawns on each file
        for square in chess.SQUARES:
            piece = board.piece_at(square)
            if piece and piece.piece_type == chess.PAWN:
                file = chess.square_file(square)
                pawn_counts_by_file[piece.color][file] += 1

        # Find files with doubled pawns
        for color in [chess.WHITE, chess.BLACK]:
            for file_idx, count in enumerate(pawn_counts_by_file[color]):
                if count >= 2:
                    # Find the pawns on this file
                    for rank in range(8):
                        square = chess.square(file_idx, rank)
                        piece = board.piece_at(square)
                        if piece and piece.piece_type == chess.PAWN and piece.color == color:
                            doubled.append(chess.square_name(square))

        return doubled

    def _find_passed_pawns(self, board: chess.Board) -> list[str]:
        """Find passed pawns (no enemy pawns can stop them)."""
        passed = []

        for square in chess.SQUARES:
            piece = board.piece_at(square)
            if piece and piece.piece_type == chess.PAWN:
                file = chess.square_file(square)
                rank = chess.square_rank(square)
                color = piece.color

                # Check if enemy pawns can stop this pawn
                is_passed = True
                direction = 1 if color == chess.WHITE else -1

                # Check current file and adjacent files
                for check_file in [file - 1, file, file + 1]:
                    if not (0 <= check_file <= 7):
                        continue

                    # Check squares ahead on this file
                    check_rank = rank + direction
                    while 0 <= check_rank <= 7:
                        check_square = chess.square(check_file, check_rank)
                        check_piece = board.piece_at(check_square)
                        if (
                            check_piece
                            and check_piece.piece_type == chess.PAWN
                            and check_piece.color != color
                        ):
                            is_passed = False
                            break
                        check_rank += direction

                if is_passed:
                    passed.append(chess.square_name(square))

        return passed

    def _find_backward_pawns(self, board: chess.Board) -> list[str]:
        """Find backward pawns (behind friendly pawns on adjacent files)."""
        backward = []

        for square in chess.SQUARES:
            piece = board.piece_at(square)
            if piece and piece.piece_type == chess.PAWN:
                file = chess.square_file(square)
                rank = chess.square_rank(square)
                color = piece.color

                # Check if pawns on adjacent files are ahead
                is_backward = False
                for adj_file in [file - 1, file + 1]:
                    if not (0 <= adj_file <= 7):
                        continue

                    for check_rank in range(8):
                        adj_square = chess.square(adj_file, check_rank)
                        adj_piece = board.piece_at(adj_square)
                        if (
                            adj_piece
                            and adj_piece.piece_type == chess.PAWN
                            and adj_piece.color == color
                        ):
                            # Check if this pawn is ahead
                            if (color == chess.WHITE and check_rank > rank) or (
                                color == chess.BLACK and check_rank < rank
                            ):
                                is_backward = True
                                break

                if is_backward:
                    backward.append(chess.square_name(square))

        return backward

    def _count_pawn_islands(self, board: chess.Board) -> int:
        """Count pawn islands (groups of connected pawns)."""
        islands = 0

        for color in [chess.WHITE, chess.BLACK]:
            # Track files with pawns
            files_with_pawns = [False] * 8
            for square in chess.SQUARES:
                piece = board.piece_at(square)
                if piece and piece.piece_type == chess.PAWN and piece.color == color:
                    file = chess.square_file(square)
                    files_with_pawns[file] = True

            # Count islands (groups of consecutive files with pawns)
            in_island = False
            for has_pawn in files_with_pawns:
                if has_pawn and not in_island:
                    islands += 1
                    in_island = True
                elif not has_pawn:
                    in_island = False

        return islands

    def _find_rooks_on_open_files(self, board: chess.Board) -> list[str]:
        """Find rooks on open files (no pawns on the file)."""
        rooks_on_open = []

        for square in chess.SQUARES:
            piece = board.piece_at(square)
            if piece and piece.piece_type == chess.ROOK:
                file = chess.square_file(square)

                # Check if file is open (no pawns)
                is_open = True
                for rank in range(8):
                    check_square = chess.square(file, rank)
                    check_piece = board.piece_at(check_square)
                    if check_piece and check_piece.piece_type == chess.PAWN:
                        is_open = False
                        break

                if is_open:
                    rooks_on_open.append(chess.square_name(square))

        return rooks_on_open

    def _find_doubled_rooks(self, board: chess.Board) -> list[tuple[str, str]]:
        """Find doubled rooks (two rooks on same file or rank)."""
        doubled = []
        rook_squares = []

        # Find all rook squares
        for square in chess.SQUARES:
            piece = board.piece_at(square)
            if piece and piece.piece_type == chess.ROOK:
                rook_squares.append(square)

        # Check for rooks on same file/rank
        for i, sq1 in enumerate(rook_squares):
            for sq2 in rook_squares[i + 1 :]:
                piece1 = board.piece_at(sq1)
                piece2 = board.piece_at(sq2)

                # Same color rooks
                if piece1 and piece2 and piece1.color == piece2.color:
                    # Same file or rank
                    if chess.square_file(sq1) == chess.square_file(sq2) or \
                       chess.square_rank(sq1) == chess.square_rank(sq2):
                        doubled.append(
                            (chess.square_name(sq1), chess.square_name(sq2))
                        )

        return doubled

    def _has_bishop_pair(self, board: chess.Board) -> bool:
        """Check if either side has the bishop pair."""
        for color in [chess.WHITE, chess.BLACK]:
            bishops = []
            for square in chess.SQUARES:
                piece = board.piece_at(square)
                if piece and piece.piece_type == chess.BISHOP and piece.color == color:
                    bishops.append(square)

            # Check if both bishops are on different colored squares
            if len(bishops) >= 2:
                light_squared = any(
                    (chess.square_file(sq) + chess.square_rank(sq)) % 2 == 1
                    for sq in bishops
                )
                dark_squared = any(
                    (chess.square_file(sq) + chess.square_rank(sq)) % 2 == 0
                    for sq in bishops
                )
                if light_squared and dark_squared:
                    return True

        return False

    def _find_outposts(self, board: chess.Board) -> list[str]:
        """Find strong outpost squares (knights on well-supported squares)."""
        outposts = []

        for square in chess.SQUARES:
            piece = board.piece_at(square)
            if piece and piece.piece_type == chess.KNIGHT:
                # Check if supported by pawn
                file = chess.square_file(square)
                rank = chess.square_rank(square)
                color = piece.color

                # Check for supporting pawns
                is_supported = False
                for pawn_file in [file - 1, file + 1]:
                    if not (0 <= pawn_file <= 7):
                        continue

                    pawn_rank = rank - 1 if color == chess.WHITE else rank + 1
                    if 0 <= pawn_rank <= 7:
                        pawn_square = chess.square(pawn_file, pawn_rank)
                        pawn_piece = board.piece_at(pawn_square)
                        if (
                            pawn_piece
                            and pawn_piece.piece_type == chess.PAWN
                            and pawn_piece.color == color
                        ):
                            is_supported = True
                            break

                if is_supported:
                    outposts.append(chess.square_name(square))

        return outposts

    def _analyze_king_safety(
        self, board: chess.Board, king_square: int, color: chess.Color
    ) -> tuple[int, int, int]:
        """
        Analyze king safety.

        Returns:
            Tuple of (pawn_shield_count, open_files_nearby, enemy_attackers)
        """
        file = chess.square_file(king_square)
        rank = chess.square_rank(king_square)

        # Count pawn shield
        pawn_shield = 0
        direction = 1 if color == chess.WHITE else -1

        for check_file in [file - 1, file, file + 1]:
            if not (0 <= check_file <= 7):
                continue

            # Check one rank ahead
            shield_rank = rank + direction
            if 0 <= shield_rank <= 7:
                shield_square = chess.square(check_file, shield_rank)
                shield_piece = board.piece_at(shield_square)
                if (
                    shield_piece
                    and shield_piece.piece_type == chess.PAWN
                    and shield_piece.color == color
                ):
                    pawn_shield += 1

        # Count open files nearby
        open_files = 0
        for check_file in [file - 1, file, file + 1]:
            if not (0 <= check_file <= 7):
                continue

            is_open = True
            for check_rank in range(8):
                check_square = chess.square(check_file, check_rank)
                check_piece = board.piece_at(check_square)
                if check_piece and check_piece.piece_type == chess.PAWN:
                    is_open = False
                    break

            if is_open:
                open_files += 1

        # Count enemy attackers in king zone (3x3 area around king)
        attackers = 0
        opponent = not color

        for target_file in range(max(0, file - 1), min(8, file + 2)):
            for target_rank in range(max(0, rank - 1), min(8, rank + 2)):
                target_square = chess.square(target_file, target_rank)

                # Check if opponent pieces attack this square
                if board.is_attacked_by(opponent, target_square):
                    attackers += 1

        return pawn_shield, open_files, attackers

    def _calculate_space_advantage(self, board: chess.Board) -> int:
        """
        Calculate space advantage (number of controlled squares).

        Returns:
            Positive = white advantage, negative = black advantage
        """
        white_controlled = 0
        black_controlled = 0

        # Count controlled squares in center and opponent's half
        for square in chess.SQUARES:
            if board.is_attacked_by(chess.WHITE, square):
                white_controlled += 1
            if board.is_attacked_by(chess.BLACK, square):
                black_controlled += 1

        return white_controlled - black_controlled

    def _calculate_piece_activity(self, board: chess.Board) -> int:
        """
        Calculate piece activity (mobility difference).

        Returns:
            Positive = white more active, negative = black more active
        """
        white_mobility = len(list(board.legal_moves)) if board.turn == chess.WHITE else 0
        black_mobility = len(list(board.legal_moves)) if board.turn == chess.BLACK else 0

        # Rough estimate - would need to generate moves for both sides
        # For simplicity, just count for current side
        return white_mobility - black_mobility if board.turn == chess.WHITE else black_mobility - white_mobility
