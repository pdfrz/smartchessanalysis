"""
Data models for chess analysis plugin.

These models match the En-Croissant Rust types to ensure seamless integration
via the JSON-RPC bridge.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any

import chess.engine


class ScoreType(Enum):
    """Type of score evaluation."""

    CENTIPAWN = "cp"
    MATE = "mate"


@dataclass
class Score:
    """
    Chess position evaluation score.

    Follows UCI convention:
    - Centipawn (cp): Positive values favor white, negative favor black
    - Mate: Positive = white mates in N moves, negative = black mates in N moves
    - WDL: Win/Draw/Loss probabilities (optional, from engines like Leela)
    """

    value: int | None = None  # Centipawns (positive = white advantage)
    mate: int | None = None  # Moves to mate (negative = getting mated)
    wdl: tuple[int, int, int] | None = None  # Win/Draw/Loss probabilities (0-1000 each)

    @classmethod
    def from_chess_score(cls, score: chess.engine.Score, turn: chess.Color, wdl: chess.engine.Wdl | None = None) -> Score:
        """
        Convert python-chess Score to our Score model.

        Args:
            score: python-chess Score object
            turn: Current player to move (used for perspective normalization)
            wdl: Win/Draw/Loss statistics (optional, from Leela)

        Returns:
            Score object with normalized values (white POV)
        """
        # Normalize to white's perspective
        white_score = score.white()

        # Extract WDL if provided
        wdl_tuple = None
        if wdl is not None:
            wdl_tuple = (wdl.wins, wdl.draws, wdl.losses)

        if white_score.is_mate():
            mate_in = white_score.mate()
            return cls(value=None, mate=mate_in, wdl=wdl_tuple)
        else:
            cp = white_score.score()
            return cls(value=cp, mate=None, wdl=wdl_tuple)

    def to_dict(self) -> dict[str, Any]:
        """Serialize to dictionary for JSON-RPC."""
        result: dict[str, Any] = {}

        if self.mate is not None:
            result["value"] = {"Mate": self.mate}
        elif self.value is not None:
            result["value"] = {"Cp": self.value}
        else:
            result["value"] = {"Cp": 0}

        if self.wdl is not None:
            result["wdl"] = list(self.wdl)
        else:
            result["wdl"] = None

        return result

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Score:
        """Deserialize from dictionary."""
        value_data = data.get("value", {})
        cp_value = None
        mate_value = None

        if isinstance(value_data, dict):
            if "Cp" in value_data:
                cp_value = value_data["Cp"]
            elif "Mate" in value_data:
                mate_value = value_data["Mate"]

        wdl_data = data.get("wdl")
        wdl = tuple(wdl_data) if wdl_data and len(wdl_data) == 3 else None

        return cls(value=cp_value, mate=mate_value, wdl=wdl)

    def __repr__(self) -> str:
        """Human-readable representation."""
        if self.mate is not None:
            if self.mate > 0:
                return f"M{self.mate}"  # White mates in N moves
            else:
                return f"M{self.mate}"  # Black mates in abs(N) moves
        elif self.value is not None:
            cp_display = self.value / 100.0  # Convert centipawns to pawns
            return f"{cp_display:+.2f}"
        else:
            return "0.00"


@dataclass
class AnalysisResult:
    """
    Analysis result from a chess engine.

    This matches En-Croissant's BestMoves Rust structure.
    """

    nodes: int = 0  # Nodes searched
    depth: int = 0  # Search depth reached
    score: Score = field(default_factory=Score)  # Evaluation score
    uci_moves: list[str] = field(default_factory=list)  # Principal variation in UCI format
    san_moves: list[str] = field(default_factory=list)  # Principal variation in SAN format
    multipv: int = 1  # MultiPV line number (1 = best move, 2 = second best, etc.)
    nps: int = 0  # Nodes per second
    seldepth: int = 0  # Selective depth (maximum depth reached in search)
    time: int = 0  # Time spent analyzing (milliseconds)
    info_history: list[Any] = field(default_factory=list)  # History of UCI info lines (for logging)

    # Extended fields for move classification
    epl: float | None = None  # Expected Points Lost
    is_best_move: bool = False  # Whether this is the engine's top move
    alternative_epl: float | None = None  # EPL of alternative moves for comparison

    def to_dict(self) -> dict[str, Any]:
        """Serialize to dictionary for JSON-RPC."""
        return {
            "nodes": self.nodes,
            "depth": self.depth,
            "score": self.score.to_dict(),
            "uciMoves": self.uci_moves,  # camelCase to match TypeScript
            "sanMoves": self.san_moves,
            "multipv": self.multipv,
            "nps": self.nps,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AnalysisResult:
        """Deserialize from dictionary."""
        return cls(
            nodes=data.get("nodes", 0),
            depth=data.get("depth", 0),
            score=Score.from_dict(data.get("score", {})),
            uci_moves=data.get("uciMoves", []),
            san_moves=data.get("sanMoves", []),
            multipv=data.get("multipv", 1),
            nps=data.get("nps", 0),
        )


@dataclass
class EngineConfig:
    """Configuration for a chess engine."""

    path: str  # Path to engine binary
    name: str = "Unknown Engine"
    options: dict[str, Any] = field(default_factory=dict)  # UCI options (Threads, Hash, etc.)

    def to_dict(self) -> dict[str, Any]:
        """Serialize to dictionary."""
        return {"path": self.path, "name": self.name, "options": self.options}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> EngineConfig:
        """Deserialize from dictionary."""
        return cls(
            path=data.get("path", ""),
            name=data.get("name", "Unknown Engine"),
            options=data.get("options", {}),
        )


@dataclass
class Position:
    """Chess position representation."""

    fen: str  # Forsyth-Edwards Notation
    moves: list[str] = field(default_factory=list)  # Move sequence from FEN position

    def to_dict(self) -> dict[str, Any]:
        """Serialize to dictionary."""
        return {"fen": self.fen, "moves": self.moves}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Position:
        """Deserialize from dictionary."""
        return cls(fen=data.get("fen", chess.STARTING_FEN), moves=data.get("moves", []))


class GoModeType(Enum):
    """Analysis mode type."""

    DEPTH = "Depth"
    TIME = "Time"
    NODES = "Nodes"
    INFINITE = "Infinite"
    PLAYERS_TIME = "PlayersTime"


@dataclass
class GoMode:
    """
    Engine 'go' command parameters.

    Determines how long or deep the engine analyzes.
    """

    mode_type: GoModeType
    value: int | None = None  # For Depth, Time, Nodes modes
    white_time: int | None = None  # For PlayersTime mode (milliseconds)
    black_time: int | None = None
    white_inc: int | None = None  # Increment (milliseconds)
    black_inc: int | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> GoMode:
        """Deserialize from dictionary matching Rust GoMode enum."""
        mode_type_str = data.get("t")

        if mode_type_str == "Depth":
            return cls(mode_type=GoModeType.DEPTH, value=data.get("c"))
        elif mode_type_str == "Time":
            return cls(mode_type=GoModeType.TIME, value=data.get("c"))
        elif mode_type_str == "Nodes":
            return cls(mode_type=GoModeType.NODES, value=data.get("c"))
        elif mode_type_str == "Infinite":
            return cls(mode_type=GoModeType.INFINITE)
        elif mode_type_str == "PlayersTime":
            content = data.get("c", {})
            return cls(
                mode_type=GoModeType.PLAYERS_TIME,
                white_time=content.get("white"),
                black_time=content.get("black"),
                white_inc=content.get("winc"),
                black_inc=content.get("binc"),
            )
        else:
            # Default to infinite
            return cls(mode_type=GoModeType.INFINITE)

    def to_limit(self) -> chess.engine.Limit:
        """Convert to python-chess Limit object."""
        if self.mode_type == GoModeType.DEPTH:
            return chess.engine.Limit(depth=self.value)
        elif self.mode_type == GoModeType.TIME:
            # Convert milliseconds to seconds
            return chess.engine.Limit(time=self.value / 1000.0 if self.value else 2.0)
        elif self.mode_type == GoModeType.NODES:
            return chess.engine.Limit(nodes=self.value)
        elif self.mode_type == GoModeType.PLAYERS_TIME:
            # Convert to seconds
            wtime = self.white_time / 1000.0 if self.white_time else 60.0
            btime = self.black_time / 1000.0 if self.black_time else 60.0
            winc = self.white_inc / 1000.0 if self.white_inc else 0.0
            binc = self.black_inc / 1000.0 if self.black_inc else 0.0
            return chess.engine.Limit(
                white_clock=wtime, black_clock=btime, white_inc=winc, black_inc=binc
            )
        else:  # INFINITE
            return chess.engine.Limit(time=None)
