"""
Comprehensive Leela Chess Zero Analysis Logger.

This module provides detailed, step-by-step logging of Leela's analysis,
capturing the full capabilities of Leela including:
- Deep positional understanding
- Win-Draw-Loss (WDL) probabilities
- Multi-PV lines with policy network scores
- Strategic insights and long-term planning
- Time control and node count statistics
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, TextIO

import chess
import chess.engine

logger = logging.getLogger(__name__)


@dataclass
class LeelaNodeInfo:
    """Information from a single Leela search node/PV line."""

    pv_number: int  # MultiPV index (1-based)
    pv_moves: list[str]  # UCI moves in principal variation
    pv_san: list[str]  # SAN notation of PV
    score_cp: int | None  # Centipawn evaluation
    score_mate: int | None  # Mate in N moves
    wdl: tuple[int, int, int] | None  # Win-Draw-Loss probabilities (per mille)
    policy: float | None  # Policy network probability for first move
    depth: int  # Search depth
    seldepth: int  # Selective depth
    nodes: int  # Nodes searched
    nps: int  # Nodes per second
    time_ms: int  # Time spent in milliseconds
    tbhits: int  # Tablebase hits
    hashfull: int  # Hash table utilization (per mille)


@dataclass
class LeelaPositionAnalysis:
    """Complete Leela analysis for a single position."""

    fen: str
    move_number: int
    side_to_move: str  # "white" or "black"
    timestamp: datetime

    # Analysis results
    lines: list[LeelaNodeInfo]  # All MultiPV lines

    # Best line details
    best_move_uci: str | None
    best_move_san: str | None
    best_eval_cp: int | None
    best_wdl: tuple[int, int, int] | None

    # Search statistics
    total_nodes: int
    total_time_ms: int
    average_nps: int
    max_depth: int

    # Strategic assessment
    position_type: str  # "tactical", "positional", "endgame", "opening"
    complexity: str  # "low", "medium", "high"
    is_critical: bool  # Sharp position requiring accurate play

    # Additional insights
    comments: list[str] = field(default_factory=list)


class LeelaAnalysisLogger:
    """
    Comprehensive logger for Leela Chess Zero analysis.

    Logs detailed analysis step-by-step to a text file, capturing:
    - Complete search information (nodes, depth, time)
    - WDL probabilities and policy network scores
    - Multi-PV lines with evaluations
    - Strategic position assessments
    - Long-term planning insights
    """

    def __init__(
        self,
        log_file: Path | str,
        engine: chess.engine.SimpleEngine,
        multipv: int = 3,
        append: bool = False,
    ) -> None:
        """
        Initialize Leela analysis logger.

        Args:
            log_file: Path to output log file
            engine: Leela engine instance
            multipv: Number of principal variations to analyze
            append: If True, append to existing log; if False, overwrite
        """
        self.log_file = Path(log_file)
        self.engine = engine
        self.multipv = multipv
        self.append = append

        # Create parent directory if needed
        self.log_file.parent.mkdir(parents=True, exist_ok=True)

        # Analysis history
        self.positions: list[LeelaPositionAnalysis] = []

        logger.info(f"LeelaAnalysisLogger initialized: {self.log_file}")

    async def analyze_position(
        self,
        board: chess.Board,
        move_number: int,
        limit: chess.engine.Limit,
        include_comments: bool = True,
    ) -> LeelaPositionAnalysis:
        """
        Analyze a single position with Leela and log the results.

        Args:
            board: Chess position to analyze
            move_number: Move number in the game
            limit: Search limit (time, nodes, or depth)
            include_comments: Generate strategic comments

        Returns:
            LeelaPositionAnalysis with complete analysis data
        """
        import time

        start_time = time.time()
        fen = board.fen()
        side_to_move = "white" if board.turn == chess.WHITE else "black"

        logger.info(f"Analyzing position {move_number} ({side_to_move} to move)")

        # Get MultiPV analysis
        infos = await self.engine.analyse(
            board,
            limit,
            multipv=self.multipv,
            info=chess.engine.INFO_ALL
        )

        # Handle both single and list results
        if not isinstance(infos, list):
            infos = [infos]

        # Extract node information for each PV line
        lines = []
        for idx, info in enumerate(infos):
            pv = info.get("pv", [])
            if not pv:
                continue

            # Convert PV to SAN notation
            pv_san = []
            temp_board = board.copy()
            for move in pv:
                pv_san.append(temp_board.san(move))
                temp_board.push(move)

            # Extract score
            score = info.get("score")
            score_cp = None
            score_mate = None
            if score:
                if score.is_mate():
                    score_mate = score.relative.mate()
                else:
                    score_cp = score.relative.score()

            # Extract WDL
            wdl = None
            if "wdl" in info:
                wdl_obj = info["wdl"]
                wdl = (wdl_obj.wins, wdl_obj.draws, wdl_obj.losses)

            # Create node info
            node_info = LeelaNodeInfo(
                pv_number=idx + 1,
                pv_moves=[m.uci() for m in pv],
                pv_san=pv_san,
                score_cp=score_cp,
                score_mate=score_mate,
                wdl=wdl,
                policy=None,  # Leela doesn't directly expose policy via UCI
                depth=info.get("depth", 0),
                seldepth=info.get("seldepth", 0),
                nodes=info.get("nodes", 0),
                nps=info.get("nps", 0),
                time_ms=info.get("time", 0),
                tbhits=info.get("tbhits", 0),
                hashfull=info.get("hashfull", 0),
            )
            lines.append(node_info)

        # Extract best line
        best_line = lines[0] if lines else None
        best_move_uci = best_line.pv_moves[0] if best_line and best_line.pv_moves else None
        best_move_san = best_line.pv_san[0] if best_line and best_line.pv_san else None
        best_eval_cp = best_line.score_cp if best_line else None
        best_wdl = best_line.wdl if best_line else None

        # Calculate statistics
        total_nodes = sum(line.nodes for line in lines)
        total_time_ms = int((time.time() - start_time) * 1000)
        average_nps = total_nodes // (total_time_ms / 1000) if total_time_ms > 0 else 0
        max_depth = max((line.depth for line in lines), default=0)

        # Assess position type and complexity
        position_type = self._assess_position_type(board)
        complexity = self._assess_complexity(board, lines)
        is_critical = self._is_critical_position(board, lines)

        # Generate strategic comments
        comments = []
        if include_comments:
            comments = self._generate_comments(board, lines, position_type, complexity)

        # Create position analysis
        analysis = LeelaPositionAnalysis(
            fen=fen,
            move_number=move_number,
            side_to_move=side_to_move,
            timestamp=datetime.now(),
            lines=lines,
            best_move_uci=best_move_uci,
            best_move_san=best_move_san,
            best_eval_cp=best_eval_cp,
            best_wdl=best_wdl,
            total_nodes=total_nodes,
            total_time_ms=total_time_ms,
            average_nps=average_nps,
            max_depth=max_depth,
            position_type=position_type,
            complexity=complexity,
            is_critical=is_critical,
            comments=comments,
        )

        self.positions.append(analysis)

        # Write to log immediately
        self._append_to_log(analysis)

        logger.info(
            f"Position {move_number} analyzed: {len(lines)} lines, "
            f"{total_nodes} nodes, {max_depth} depth"
        )

        return analysis

    def _assess_position_type(self, board: chess.Board) -> str:
        """Assess the type of position (opening, middlegame, endgame, etc.)."""
        piece_count = len(board.piece_map())

        # Endgame: <= 12 pieces
        if piece_count <= 12:
            return "endgame"

        # Opening: < 15 moves played
        if board.fullmove_number <= 15:
            return "opening"

        # Check for tactical indicators
        if board.is_check():
            return "tactical"

        # Default to positional
        return "positional"

    def _assess_complexity(
        self, board: chess.Board, lines: list[LeelaNodeInfo]
    ) -> str:
        """Assess position complexity based on search characteristics."""
        if not lines:
            return "low"

        # Count legal moves
        legal_moves = list(board.legal_moves)
        move_count = len(legal_moves)

        # Check eval spread between top lines
        if len(lines) >= 2:
            top_eval = lines[0].score_cp or 0
            second_eval = lines[1].score_cp or 0
            eval_spread = abs(top_eval - second_eval)

            if eval_spread > 200:
                return "high"  # Large eval differences = complex
            elif eval_spread > 100:
                return "medium"

        # Many legal moves = complex
        if move_count > 35:
            return "high"
        elif move_count > 25:
            return "medium"

        return "low"

    def _is_critical_position(
        self, board: chess.Board, lines: list[LeelaNodeInfo]
    ) -> bool:
        """Determine if position is critical (sharp, requires precise play)."""
        if not lines:
            return False

        # Check for forcing moves
        if board.is_check():
            return True

        # Check WDL for decisive tendencies
        best_wdl = lines[0].wdl
        if best_wdl:
            wins, draws, losses = best_wdl
            # Highly decisive position (W or L > 700 per mille)
            if wins > 700 or losses > 700:
                return True

        # Check for large eval swings between alternatives
        if len(lines) >= 2:
            eval1 = lines[0].score_cp or 0
            eval2 = lines[1].score_cp or 0
            if abs(eval1 - eval2) > 300:
                return True

        return False

    def _generate_comments(
        self,
        board: chess.Board,
        lines: list[LeelaNodeInfo],
        position_type: str,
        complexity: str,
    ) -> list[str]:
        """Generate strategic comments based on analysis."""
        comments = []

        if not lines:
            return ["No analysis lines available."]

        best_line = lines[0]
        best_wdl = best_line.wdl

        # WDL-based comments
        if best_wdl:
            wins, draws, losses = best_wdl
            win_pct = wins / 10.0
            draw_pct = draws / 10.0
            loss_pct = losses / 10.0

            if win_pct > 80:
                comments.append(f"Winning position: {win_pct:.1f}% win probability")
            elif win_pct > 60:
                comments.append(f"Advantageous position: {win_pct:.1f}% win probability")
            elif loss_pct > 80:
                comments.append(f"Losing position: {loss_pct:.1f}% loss probability")
            elif loss_pct > 60:
                comments.append(f"Difficult position: {loss_pct:.1f}% loss probability")
            elif draw_pct > 50:
                comments.append(f"Drawish position: {draw_pct:.1f}% draw probability")

        # Position type comments
        if position_type == "endgame":
            comments.append("Endgame: Precision and technique are crucial")
        elif position_type == "tactical":
            comments.append("Tactical position: Calculate forcing sequences carefully")

        # Complexity comments
        if complexity == "high":
            comments.append("Highly complex position with many candidate moves")

        # Best move comment
        if best_line.pv_san and len(best_line.pv_san) > 0:
            best_move = best_line.pv_san[0]
            pv_preview = " ".join(best_line.pv_san[:5])
            comments.append(f"Best continuation: {pv_preview}")

        # Alternative moves comment
        if len(lines) > 1:
            alt_moves = ", ".join(line.pv_san[0] for line in lines[1:3] if line.pv_san)
            if alt_moves:
                comments.append(f"Alternatives: {alt_moves}")

        return comments

    def _append_to_log(self, analysis: LeelaPositionAnalysis) -> None:
        """Append analysis to the log file in real-time."""
        mode = "a" if self.append or self.positions else "w"

        with open(self.log_file, mode, encoding="utf-8") as f:
            # Write separator for new position
            if len(self.positions) > 1:
                f.write("\n" + "=" * 80 + "\n\n")

            # Header
            f.write(f"Position #{analysis.move_number} - {analysis.side_to_move.upper()} to move\n")
            f.write(f"Timestamp: {analysis.timestamp.strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write(f"FEN: {analysis.fen}\n")
            f.write(f"Type: {analysis.position_type.capitalize()} | ")
            f.write(f"Complexity: {analysis.complexity.capitalize()} | ")
            f.write(f"Critical: {'Yes' if analysis.is_critical else 'No'}\n")
            f.write("\n")

            # Search statistics
            f.write("SEARCH STATISTICS\n")
            f.write("-" * 40 + "\n")
            f.write(f"Total Nodes:    {analysis.total_nodes:>12,}\n")
            f.write(f"Search Time:    {analysis.total_time_ms:>12,} ms\n")
            f.write(f"Nodes/Second:   {analysis.average_nps:>12,}\n")
            f.write(f"Max Depth:      {analysis.max_depth:>12}\n")
            f.write("\n")

            # Best move and evaluation
            f.write("BEST MOVE\n")
            f.write("-" * 40 + "\n")
            f.write(f"Move: {analysis.best_move_san or 'N/A'} ({analysis.best_move_uci or 'N/A'})\n")

            if analysis.best_eval_cp is not None:
                eval_str = f"{analysis.best_eval_cp / 100:+.2f}"
                f.write(f"Evaluation: {eval_str}\n")

            if analysis.best_wdl:
                wins, draws, losses = analysis.best_wdl
                f.write(f"Win-Draw-Loss: {wins/10:.1f}% - {draws/10:.1f}% - {losses/10:.1f}%\n")
            f.write("\n")

            # All principal variations
            f.write(f"PRINCIPAL VARIATIONS (Top {len(analysis.lines)})\n")
            f.write("-" * 40 + "\n")

            for line in analysis.lines:
                pv_str = " ".join(line.pv_san[:8])  # First 8 moves of PV
                if len(line.pv_san) > 8:
                    pv_str += "..."

                # Evaluation string
                if line.score_mate is not None:
                    eval_str = f"M{line.score_mate:+d}"
                elif line.score_cp is not None:
                    eval_str = f"{line.score_cp / 100:+.2f}"
                else:
                    eval_str = "0.00"

                # WDL string
                wdl_str = ""
                if line.wdl:
                    w, d, l = line.wdl
                    wdl_str = f" [W:{w/10:.1f}% D:{d/10:.1f}% L:{l/10:.1f}%]"

                f.write(f"{line.pv_number}. {eval_str}{wdl_str}\n")
                f.write(f"   {pv_str}\n")
                f.write(f"   Depth: {line.depth}/{line.seldepth} | ")
                f.write(f"Nodes: {line.nodes:,} | ")
                f.write(f"NPS: {line.nps:,}\n")
                f.write("\n")

            # Strategic comments
            if analysis.comments:
                f.write("STRATEGIC INSIGHTS\n")
                f.write("-" * 40 + "\n")
                for comment in analysis.comments:
                    f.write(f"• {comment}\n")
                f.write("\n")

    def write_summary(self) -> None:
        """Write a summary of all analyzed positions to the log."""
        if not self.positions:
            logger.warning("No positions analyzed, skipping summary")
            return

        with open(self.log_file, "a", encoding="utf-8") as f:
            f.write("\n\n")
            f.write("=" * 80 + "\n")
            f.write(" " * 30 + "ANALYSIS SUMMARY\n")
            f.write("=" * 80 + "\n\n")

            # Overall statistics
            total_nodes = sum(p.total_nodes for p in self.positions)
            total_time = sum(p.total_time_ms for p in self.positions)
            avg_depth = sum(p.max_depth for p in self.positions) / len(self.positions)

            f.write(f"Positions Analyzed: {len(self.positions)}\n")
            f.write(f"Total Nodes:        {total_nodes:,}\n")
            f.write(f"Total Time:         {total_time / 1000:.2f} seconds\n")
            f.write(f"Average Depth:      {avg_depth:.1f}\n")
            f.write("\n")

            # Position types breakdown
            type_counts = {}
            for pos in self.positions:
                type_counts[pos.position_type] = type_counts.get(pos.position_type, 0) + 1

            f.write("Position Types:\n")
            for pos_type, count in type_counts.items():
                f.write(f"  {pos_type.capitalize()}: {count}\n")
            f.write("\n")

            # Critical positions
            critical_positions = [p.move_number for p in self.positions if p.is_critical]
            if critical_positions:
                f.write(f"Critical Positions: {', '.join(map(str, critical_positions))}\n")
                f.write("\n")

            f.write(f"Analysis completed: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")

        logger.info(f"Summary written to {self.log_file}")

    def get_analysis_history(self) -> list[LeelaPositionAnalysis]:
        """Get the complete analysis history."""
        return self.positions.copy()
