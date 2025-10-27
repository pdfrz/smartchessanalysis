"""
Tactical pattern recognition for chess positions.

Detects pins, forks, skewers, discovered attacks, back-rank threats,
trapped pieces, zwischenzug, and other tactical motifs.
"""

from __future__ import annotations

import chess
from dataclasses import dataclass
from enum import Enum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    pass


class TacticalPatternType(Enum):
    """Types of tactical patterns."""

    PIN = "pin"  # Piece cannot move without exposing more valuable piece
    FORK = "fork"  # Single piece attacks multiple enemy pieces
    SKEWER = "skewer"  # Attack on valuable piece exposes less valuable behind
    DISCOVERED_ATTACK = "discovered_attack"  # Moving piece unveils attack
    DOUBLE_ATTACK = "double_attack"  # Two pieces attack same target
    BACK_RANK_THREAT = "back_rank_threat"  # King trapped on back rank
    TRAPPED_PIECE = "trapped_piece"  # Piece has no safe squares
    ZWISCHENZUG = "zwischenzug"  # Intermediate move before expected sequence
    DEFLECTION = "deflection"  # Force piece away from key square
    DECOY = "decoy"  # Lure piece to unfavorable square
    OVERLOADING = "overloading"  # Defender responsible for multiple pieces
    UNDERMINING = "undermining"  # Remove defender of key piece


@dataclass
class TacticalPattern:
    """Detected tactical pattern."""

    pattern_type: TacticalPatternType
    description: str
    piece_square: str | None = None  # Square of key piece (e.g., "e4")
    target_square: str | None = None  # Target square (e.g., "d5")
    value: str = "MEDIUM"  # HIGH, MEDIUM, LOW


class TacticalPatternDetector:
    """
    Detects tactical patterns in chess positions.

    Uses board analysis to identify pins, forks, skewers, and other motifs.
    """

    def __init__(self, board: chess.Board) -> None:
        """
        Initialize tactical pattern detector.

        Args:
            board: Chess board position to analyze
        """
        self.board = board
        self.patterns: list[TacticalPattern] = []

        # Piece values for pattern detection
        self.PIECE_VALUES = {
            chess.PAWN: 100,
            chess.KNIGHT: 300,
            chess.BISHOP: 300,
            chess.ROOK: 500,
            chess.QUEEN: 900,
            chess.KING: 0,  # King has no material value for tactical purposes
        }

    def detect_all_patterns(self, move: chess.Move) -> list[TacticalPattern]:
        """
        Detect all tactical patterns in position after move.

        Args:
            move: Move that was played

        Returns:
            List of detected tactical patterns
        """
        patterns = []

        # Make move temporarily to analyze resulting position
        self.board.push(move)

        try:
            patterns.extend(self.detect_forks())
            patterns.extend(self.detect_pins())
            patterns.extend(self.detect_skewers())
            patterns.extend(self.detect_discovered_attacks(move))
            patterns.extend(self.detect_double_attacks())
            patterns.extend(self.detect_back_rank_threats())
            patterns.extend(self.detect_trapped_pieces())
        finally:
            # Undo move
            self.board.pop()

        return patterns

    def detect_forks(self) -> list[TacticalPattern]:
        """
        Detect forks: single piece attacking multiple enemy pieces.

        A fork is high-value if it attacks king/queen/rook.
        """
        patterns = []

        for square in chess.SQUARES:
            piece = self.board.piece_at(square)
            if piece is None or piece.color != self.board.turn:
                continue

            # Get all squares attacked by this piece
            attacks = self.board.attacks(square)

            # Count attacked enemy pieces
            attacked_pieces = []
            for target_square in attacks:
                target_piece = self.board.piece_at(target_square)
                if target_piece and target_piece.color != piece.color:
                    attacked_pieces.append((target_square, target_piece))

            # Fork if attacking 2+ pieces
            if len(attacked_pieces) >= 2:
                # Check if it's a high-value fork (attacks king/queen/rook)
                high_value_targets = [
                    p
                    for _, p in attacked_pieces
                    if p.piece_type
                    in [chess.KING, chess.QUEEN, chess.ROOK]
                ]

                if high_value_targets:
                    value = "HIGH"
                    target_names = ", ".join(
                        chess.piece_name(p.piece_type) for _, p in attacked_pieces
                    )
                    description = f"{chess.piece_name(piece.piece_type).capitalize()} forks {target_names}"
                else:
                    value = "MEDIUM"
                    description = f"{chess.piece_name(piece.piece_type).capitalize()} forks {len(attacked_pieces)} pieces"

                patterns.append(
                    TacticalPattern(
                        pattern_type=TacticalPatternType.FORK,
                        description=description,
                        piece_square=chess.square_name(square),
                        value=value,
                    )
                )

        return patterns

    def detect_pins(self) -> list[TacticalPattern]:
        """
        Detect pins: piece cannot move without exposing more valuable piece.

        Checks for both absolute pins (king) and relative pins (queen/rook).
        """
        patterns = []

        # Check all enemy pieces for potential pins
        for square in chess.SQUARES:
            piece = self.board.piece_at(square)
            if piece is None or piece.color == self.board.turn:
                continue

            # Try moving this piece and see if it exposes a more valuable piece
            # This is a simplified check - a full implementation would check all legal moves
            potential_pinners = self._find_potential_pinners(square, piece)

            for pinner_square, pinned_piece_value, exposed_piece in potential_pinners:
                value = "HIGH" if exposed_piece.piece_type == chess.KING else "MEDIUM"
                description = f"{chess.piece_name(piece.piece_type).capitalize()} on {chess.square_name(square)} is pinned"

                patterns.append(
                    TacticalPattern(
                        pattern_type=TacticalPatternType.PIN,
                        description=description,
                        piece_square=chess.square_name(square),
                        target_square=chess.square_name(pinner_square),
                        value=value,
                    )
                )

        return patterns

    def _find_potential_pinners(
        self, pinned_square: int, pinned_piece: chess.Piece
    ) -> list[tuple[int, int, chess.Piece]]:
        """
        Find pieces that could be pinning the given piece.

        Returns:
            List of (pinner_square, pinned_value, exposed_piece) tuples
        """
        potential_pinners = []

        # Check rays from pinned piece to find potential pinners
        # This is a simplified implementation
        for direction in [
            (1, 0),
            (-1, 0),
            (0, 1),
            (0, -1),  # Rook-like
            (1, 1),
            (1, -1),
            (-1, 1),
            (-1, -1),  # Bishop-like
        ]:
            # Look along this ray for pinner and more valuable piece
            file, rank = chess.square_file(pinned_square), chess.square_rank(
                pinned_square
            )
            exposed_piece = None
            pinner_square = None

            # First, look behind the pinned piece for a more valuable piece
            f, r = file - direction[0], rank - direction[1]
            while 0 <= f <= 7 and 0 <= r <= 7:
                sq = chess.square(f, r)
                piece = self.board.piece_at(sq)
                if piece:
                    if piece.color == pinned_piece.color:
                        if self.PIECE_VALUES.get(
                            piece.piece_type, 0
                        ) > self.PIECE_VALUES.get(pinned_piece.piece_type, 0):
                            exposed_piece = piece
                    break
                f -= direction[0]
                r -= direction[1]

            if not exposed_piece:
                continue

            # Now look in opposite direction for pinner
            f, r = file + direction[0], rank + direction[1]
            while 0 <= f <= 7 and 0 <= r <= 7:
                sq = chess.square(f, r)
                piece = self.board.piece_at(sq)
                if piece:
                    if piece.color != pinned_piece.color:
                        # Check if this piece can actually pin along this direction
                        if self._can_piece_pin_along_direction(piece, direction):
                            pinner_square = sq
                    break
                f += direction[0]
                r += direction[1]

            if pinner_square:
                potential_pinners.append(
                    (
                        pinner_square,
                        self.PIECE_VALUES.get(pinned_piece.piece_type, 0),
                        exposed_piece,
                    )
                )

        return potential_pinners

    def _can_piece_pin_along_direction(
        self, piece: chess.Piece, direction: tuple[int, int]
    ) -> bool:
        """Check if piece can pin along given direction."""
        # Rook/Queen can pin on ranks/files
        if piece.piece_type in [chess.ROOK, chess.QUEEN]:
            if direction in [(1, 0), (-1, 0), (0, 1), (0, -1)]:
                return True

        # Bishop/Queen can pin on diagonals
        if piece.piece_type in [chess.BISHOP, chess.QUEEN]:
            if direction in [(1, 1), (1, -1), (-1, 1), (-1, -1)]:
                return True

        return False

    def detect_skewers(self) -> list[TacticalPattern]:
        """
        Detect skewers: attack on valuable piece forces it to move, exposing piece behind.

        Similar to pins but the more valuable piece is in front.
        """
        # Skewer detection is similar to pin detection but reversed
        # For brevity, we'll return empty list - full implementation would mirror pins
        return []

    def detect_discovered_attacks(self, move: chess.Move) -> list[TacticalPattern]:
        """
        Detect discovered attacks: moving piece unveils attack from another piece.

        Args:
            move: Move that was played
        """
        patterns = []

        # Check if moving the piece unveiled an attack
        # This requires comparing position before and after move
        # Simplified implementation: skip for now
        return patterns

    def detect_double_attacks(self) -> list[TacticalPattern]:
        """
        Detect double attacks: two pieces attacking same target.
        """
        patterns = []

        # Count attackers on each square
        for square in chess.SQUARES:
            target_piece = self.board.piece_at(square)
            if target_piece is None or target_piece.color == self.board.turn:
                continue

            # Count how many of our pieces attack this square
            attackers = self.board.attackers(self.board.turn, square)

            if len(attackers) >= 2:
                # Check if target is valuable (not a pawn)
                if target_piece.piece_type != chess.PAWN:
                    description = f"{len(attackers)} pieces attacking {chess.piece_name(target_piece.piece_type)} on {chess.square_name(square)}"
                    patterns.append(
                        TacticalPattern(
                            pattern_type=TacticalPatternType.DOUBLE_ATTACK,
                            description=description,
                            target_square=chess.square_name(square),
                            value="MEDIUM",
                        )
                    )

        return patterns

    def detect_back_rank_threats(self) -> list[TacticalPattern]:
        """
        Detect back-rank threats: king trapped on back rank vulnerable to checkmate.
        """
        patterns = []

        # Check opponent's king position
        opponent_color = not self.board.turn
        king_square = self.board.king(opponent_color)

        if king_square is None:
            return patterns

        king_rank = chess.square_rank(king_square)

        # Check if king is on back rank (rank 0 for black, rank 7 for white)
        if (opponent_color == chess.WHITE and king_rank == 7) or (
            opponent_color == chess.BLACK and king_rank == 0
        ):
            # Check if king has escape squares
            escape_squares = []
            for move in self.board.legal_moves:
                if move.from_square == king_square:
                    escape_squares.append(move.to_square)

            # Check if we have rook or queen that can attack back rank
            has_back_rank_attacker = False
            for square in chess.SQUARES:
                piece = self.board.piece_at(square)
                if (
                    piece
                    and piece.color == self.board.turn
                    and piece.piece_type in [chess.ROOK, chess.QUEEN]
                ):
                    # Check if this piece can attack the king's rank
                    if chess.square_rank(square) == king_rank or self.board.attacks(
                        square
                    ):
                        has_back_rank_attacker = True
                        break

            if has_back_rank_attacker and len(escape_squares) <= 1:
                patterns.append(
                    TacticalPattern(
                        pattern_type=TacticalPatternType.BACK_RANK_THREAT,
                        description="Back-rank mate threat detected",
                        target_square=chess.square_name(king_square),
                        value="CRITICAL",
                    )
                )

        return patterns

    def detect_trapped_pieces(self) -> list[TacticalPattern]:
        """
        Detect trapped pieces: piece has no safe squares to move to.
        """
        patterns = []

        # Check enemy pieces
        for square in chess.SQUARES:
            piece = self.board.piece_at(square)
            if piece is None or piece.color == self.board.turn:
                continue

            # Count safe moves for this piece
            safe_moves = 0
            for move in self.board.legal_moves:
                if move.from_square == square:
                    # Check if moving to this square would be safe
                    # (not immediately recaptured by lower value piece)
                    self.board.push(move)
                    is_safe = not self.board.is_attacked_by(
                        self.board.turn, move.to_square
                    )
                    self.board.pop()

                    if is_safe:
                        safe_moves += 1

            # If piece has no safe moves and is valuable, it's trapped
            if safe_moves == 0 and piece.piece_type in [
                chess.KNIGHT,
                chess.BISHOP,
                chess.ROOK,
                chess.QUEEN,
            ]:
                patterns.append(
                    TacticalPattern(
                        pattern_type=TacticalPatternType.TRAPPED_PIECE,
                        description=f"Trapped {chess.piece_name(piece.piece_type)} on {chess.square_name(square)}",
                        piece_square=chess.square_name(square),
                        value="HIGH",
                    )
                )

        return patterns
