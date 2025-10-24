"""
Opening book detection for theoretical move classification.

Loads ECO opening books from TSV files and checks if a position matches
known opening theory.
"""

from __future__ import annotations

import csv
import io
import logging
from pathlib import Path
from typing import Dict, List, Set

import chess
import chess.pgn

logger = logging.getLogger(__name__)


class OpeningBook:
    """Opening book for detecting theoretical moves."""

    def __init__(self):
        """Initialize empty opening book."""
        self.openings: List[Dict[str, str]] = []
        self.position_cache: Set[str] = set()  # FENs of known theoretical positions
        self._loaded = False

    def load_from_directory(self, directory_path: str | Path) -> None:
        """
        Load all TSV opening files from directory.

        Args:
            directory_path: Path to directory containing opening TSV files
        """
        directory = Path(directory_path)
        if not directory.exists():
            logger.warning(f"Opening book directory not found: {directory}")
            return

        tsv_files = list(directory.glob("*.tsv"))
        if not tsv_files:
            logger.warning(f"No TSV files found in: {directory}")
            return

        logger.info(f"Loading opening book from {len(tsv_files)} files...")

        for tsv_file in tsv_files:
            try:
                self._load_tsv_file(tsv_file)
            except Exception as e:
                logger.error(f"Error loading {tsv_file}: {e}")

        logger.info(f"Loaded {len(self.openings)} openings, {len(self.position_cache)} unique positions")
        self._loaded = True

    def _load_tsv_file(self, file_path: Path) -> None:
        """Load openings from a single TSV file."""
        with open(file_path, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f, delimiter='\t')

            for row in reader:
                eco = row.get('eco', '')
                name = row.get('name', '')
                pgn = row.get('pgn', '')

                if not pgn:
                    continue

                # Parse PGN to extract positions
                try:
                    game = chess.pgn.read_game(io.StringIO(pgn))
                    if game is None:
                        continue

                    board = game.board()
                    # Add starting position
                    self.position_cache.add(self._normalize_fen(board.fen()))

                    # Traverse moves and add all positions
                    for move in game.mainline_moves():
                        board.push(move)
                        self.position_cache.add(self._normalize_fen(board.fen()))

                    # Store opening metadata
                    self.openings.append({
                        'eco': eco,
                        'name': name,
                        'pgn': pgn,
                        'move_count': board.fullmove_number
                    })

                except Exception as e:
                    logger.debug(f"Error parsing PGN for {name}: {e}")
                    continue

    def _normalize_fen(self, fen: str) -> str:
        """
        Normalize FEN for position matching.

        Remove halfmove clock and fullmove number for comparison,
        as these don't affect whether a position is theoretical.
        """
        parts = fen.split()
        # Keep only position, turn, castling, en passant
        return ' '.join(parts[:4]) if len(parts) >= 4 else fen

    def is_theoretical_position(self, fen: str) -> bool:
        """
        Check if a position is from known opening theory.

        Args:
            fen: FEN string of the position

        Returns:
            True if position is in opening book
        """
        if not self._loaded:
            return False

        normalized_fen = self._normalize_fen(fen)
        return normalized_fen in self.position_cache

    def get_opening_name(self, move_sequence: List[str]) -> str | None:
        """
        Get opening name for a move sequence (future enhancement).

        Args:
            move_sequence: List of moves in UCI or SAN format

        Returns:
            Opening name if found, None otherwise
        """
        # TODO: Implement opening name detection from move sequence
        return None


# Global opening book instance
_global_opening_book: OpeningBook | None = None


def get_opening_book() -> OpeningBook:
    """
    Get global opening book instance (lazy loading).

    Returns:
        Shared OpeningBook instance
    """
    global _global_opening_book

    if _global_opening_book is None:
        _global_opening_book = OpeningBook()

        # Try to load from default location (relative to this file)
        try:
            current_file = Path(__file__)
            # Navigate to src-tauri/data from python_chess_plugin/src/chess_plugin/
            # Path: python_chess_plugin/src/chess_plugin/opening_book.py
            # Target: smartchessanalysis/src-tauri/data/
            project_root = current_file.parent.parent.parent.parent
            opening_data_dir = project_root / "src-tauri" / "data"

            if opening_data_dir.exists():
                _global_opening_book.load_from_directory(opening_data_dir)
            else:
                logger.warning(f"Opening book directory not found: {opening_data_dir}")
        except Exception as e:
            logger.error(f"Failed to load opening book: {e}")

    return _global_opening_book


def is_theoretical_move(fen_before: str, fen_after: str) -> bool:
    """
    Check if a move is from known opening theory.

    Args:
        fen_before: FEN before the move
        fen_after: FEN after the move

    Returns:
        True if both positions are in opening book
    """
    opening_book = get_opening_book()

    # Both the position before AND after the move should be in the book
    # to consider it a theoretical move
    return (
        opening_book.is_theoretical_position(fen_before) and
        opening_book.is_theoretical_position(fen_after)
    )
