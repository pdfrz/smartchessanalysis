"""
UCI info line parser for chess engines.

Parses UCI "info" messages from chess engines like Stockfish and Leela Chess Zero,
extracting all relevant analysis data including depth, score, nodes, principal variation, etc.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

import chess


@dataclass
class UCIInfoLine:
    """
    Parsed UCI info line from engine output.

    Represents a single "info" message from a UCI chess engine.
    """

    # Search information
    depth: int | None = None  # Search depth in plies
    seldepth: int | None = None  # Selective search depth
    nodes: int | None = None  # Nodes searched
    nps: int | None = None  # Nodes per second
    time_ms: int | None = None  # Time spent in milliseconds
    multipv: int | None = None  # MultiPV line number (1 = best, 2 = second best, etc.)

    # Evaluation
    score_cp: int | None = None  # Score in centipawns (positive = white advantage)
    score_mate: int | None = None  # Mate in N moves (positive = white mates)
    score_lowerbound: bool = False  # Score is at least this value
    score_upperbound: bool = False  # Score is at most this value

    # Principal variation
    pv: list[str] = field(default_factory=list)  # Principal variation in UCI format

    # Leela-specific fields
    wdl_win: int | None = None  # Win probability (0-1000)
    wdl_draw: int | None = None  # Draw probability (0-1000)
    wdl_loss: int | None = None  # Loss probability (0-1000)

    # Additional info
    hashfull: int | None = None  # Hash table utilization (0-1000)
    tbhits: int | None = None  # Tablebase hits
    currmove: str | None = None  # Current move being searched
    currmovenumber: int | None = None  # Current move number
    string: str | None = None  # Human-readable message from engine

    # Raw line for debugging
    raw_line: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize to dictionary for JSON export."""
        result: dict[str, Any] = {}

        # Include all non-None fields
        if self.depth is not None:
            result["depth"] = self.depth
        if self.seldepth is not None:
            result["seldepth"] = self.seldepth
        if self.nodes is not None:
            result["nodes"] = self.nodes
        if self.nps is not None:
            result["nps"] = self.nps
        if self.time_ms is not None:
            result["time_ms"] = self.time_ms
        if self.multipv is not None:
            result["multipv"] = self.multipv

        # Score
        if self.score_mate is not None:
            result["score"] = {"mate": self.score_mate}
            if self.score_lowerbound:
                result["score"]["lowerbound"] = True
            if self.score_upperbound:
                result["score"]["upperbound"] = True
        elif self.score_cp is not None:
            result["score"] = {"cp": self.score_cp}
            if self.score_lowerbound:
                result["score"]["lowerbound"] = True
            if self.score_upperbound:
                result["score"]["upperbound"] = True

        # Principal variation
        if self.pv:
            result["pv"] = self.pv

        # WDL (Leela)
        if self.wdl_win is not None:
            result["wdl"] = {
                "win": self.wdl_win,
                "draw": self.wdl_draw,
                "loss": self.wdl_loss,
            }

        # Additional fields
        if self.hashfull is not None:
            result["hashfull"] = self.hashfull
        if self.tbhits is not None:
            result["tbhits"] = self.tbhits
        if self.currmove is not None:
            result["currmove"] = self.currmove
        if self.currmovenumber is not None:
            result["currmovenumber"] = self.currmovenumber
        if self.string is not None:
            result["string"] = self.string

        return result

    def has_score(self) -> bool:
        """Check if this info line contains a score."""
        return self.score_cp is not None or self.score_mate is not None

    def get_score_display(self) -> str:
        """Get human-readable score display."""
        if self.score_mate is not None:
            if self.score_mate > 0:
                return f"M{self.score_mate}"
            else:
                return f"M{self.score_mate}"
        elif self.score_cp is not None:
            pawns = self.score_cp / 100.0
            return f"{pawns:+.2f}"
        else:
            return "N/A"


def parse_uci_info_line(line: str | dict[str, Any]) -> UCIInfoLine:
    """
    Parse a UCI info line from engine output.

    Args:
        line: Raw UCI info line string or python-chess info dict

    Returns:
        Parsed UCIInfoLine object

    Example UCI info line:
        "info depth 20 seldepth 28 multipv 1 score cp 25 nodes 1000000 nps 500000
         time 2000 pv e2e4 e7e5 g1f3"
    """
    info = UCIInfoLine()

    # Handle python-chess info dict
    if isinstance(line, dict):
        return _parse_from_dict(line)

    # Handle raw string
    if not line.startswith("info"):
        return info

    info.raw_line = line

    # Extract depth
    if match := re.search(r"\bdepth (\d+)", line):
        info.depth = int(match.group(1))

    # Extract seldepth
    if match := re.search(r"\bseldepth (\d+)", line):
        info.seldepth = int(match.group(1))

    # Extract nodes
    if match := re.search(r"\bnodes (\d+)", line):
        info.nodes = int(match.group(1))

    # Extract nps
    if match := re.search(r"\bnps (\d+)", line):
        info.nps = int(match.group(1))

    # Extract time (in milliseconds)
    if match := re.search(r"\btime (\d+)", line):
        info.time_ms = int(match.group(1))

    # Extract multipv
    if match := re.search(r"\bmultipv (\d+)", line):
        info.multipv = int(match.group(1))

    # Extract score
    if match := re.search(r"\bscore cp (-?\d+)", line):
        info.score_cp = int(match.group(1))
        # Check for bounds
        info.score_lowerbound = "lowerbound" in line
        info.score_upperbound = "upperbound" in line
    elif match := re.search(r"\bscore mate (-?\d+)", line):
        info.score_mate = int(match.group(1))
        info.score_lowerbound = "lowerbound" in line
        info.score_upperbound = "upperbound" in line

    # Extract principal variation
    if match := re.search(r"\bpv (.+?)(?:\s+(?:string|currmove|hashfull|tbhits)\s|$)", line):
        pv_str = match.group(1).strip()
        info.pv = pv_str.split() if pv_str else []

    # Extract WDL (Leela-specific)
    if match := re.search(r"\bwdl (\d+) (\d+) (\d+)", line):
        info.wdl_win = int(match.group(1))
        info.wdl_draw = int(match.group(2))
        info.wdl_loss = int(match.group(3))

    # Extract hashfull
    if match := re.search(r"\bhashfull (\d+)", line):
        info.hashfull = int(match.group(1))

    # Extract tbhits
    if match := re.search(r"\btbhits (\d+)", line):
        info.tbhits = int(match.group(1))

    # Extract currmove
    if match := re.search(r"\bcurrmove ([a-h][1-8][a-h][1-8][qrbn]?)", line):
        info.currmove = match.group(1)

    # Extract currmovenumber
    if match := re.search(r"\bcurrmovenumber (\d+)", line):
        info.currmovenumber = int(match.group(1))

    # Extract string message
    if match := re.search(r"\bstring (.+)$", line):
        info.string = match.group(1).strip()

    return info


def _parse_from_dict(info_dict: dict[str, Any]) -> UCIInfoLine:
    """
    Parse UCI info from python-chess info dictionary.

    Args:
        info_dict: Info dictionary from python-chess engine.analyse()

    Returns:
        Parsed UCIInfoLine object
    """
    info = UCIInfoLine()

    # Extract basic fields
    info.depth = info_dict.get("depth")
    info.seldepth = info_dict.get("seldepth")
    info.nodes = info_dict.get("nodes")
    info.nps = info_dict.get("nps")
    info.multipv = info_dict.get("multipv")

    # Convert time from seconds to milliseconds
    if "time" in info_dict:
        info.time_ms = int(info_dict["time"] * 1000)

    # Extract score
    if "score" in info_dict:
        score_obj = info_dict["score"]
        if isinstance(score_obj, chess.engine.Cp):
            info.score_cp = score_obj.score()
            info.score_lowerbound = score_obj.is_lower_bound()
            info.score_upperbound = score_obj.is_upper_bound()
        elif isinstance(score_obj, chess.engine.Mate):
            info.score_mate = score_obj.mate()
            info.score_lowerbound = score_obj.is_lower_bound()
            info.score_upperbound = score_obj.is_upper_bound()
        elif isinstance(score_obj, chess.engine.Score):
            # Generic Score object - check if mate or cp
            if hasattr(score_obj, "mate") and score_obj.mate() is not None:
                info.score_mate = score_obj.mate()
            elif hasattr(score_obj, "score") and score_obj.score() is not None:
                info.score_cp = score_obj.score()

    # Extract principal variation
    if "pv" in info_dict:
        pv_moves = info_dict["pv"]
        if isinstance(pv_moves, list):
            info.pv = [move.uci() if hasattr(move, "uci") else str(move) for move in pv_moves]

    # Extract WDL (if present)
    if "wdl" in info_dict:
        wdl = info_dict["wdl"]
        if isinstance(wdl, chess.engine.Wdl):
            # python-chess WDL is in range [0, 1000]
            info.wdl_win = wdl.wins
            info.wdl_draw = wdl.draws
            info.wdl_loss = wdl.losses

    # Extract additional fields
    info.hashfull = info_dict.get("hashfull")
    info.tbhits = info_dict.get("tbhits")

    if "currmove" in info_dict:
        currmove = info_dict["currmove"]
        info.currmove = currmove.uci() if hasattr(currmove, "uci") else str(currmove)

    info.currmovenumber = info_dict.get("currmovenumber")
    info.string = info_dict.get("string")

    return info


def format_pv_san(pv_uci: list[str], board: chess.Board) -> list[str]:
    """
    Convert principal variation from UCI to SAN notation.

    Args:
        pv_uci: List of moves in UCI format
        board: Starting board position

    Returns:
        List of moves in SAN format
    """
    san_moves = []
    temp_board = board.copy()

    for move_uci in pv_uci:
        try:
            move = chess.Move.from_uci(move_uci)
            if move in temp_board.legal_moves:
                san = temp_board.san(move)
                san_moves.append(san)
                temp_board.push(move)
            else:
                # Invalid move, stop here
                break
        except Exception:
            # Failed to parse move, stop here
            break

    return san_moves
