"""
Multi-engine comparison logger for chess analysis.

Logs side-by-side analysis from multiple engines (e.g., Stockfish vs Leela)
and generates comparison reports with disagreement analysis.
"""

from __future__ import annotations

import gzip
import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from .models import AnalysisResult, Score

logger = logging.getLogger(__name__)


class EngineComparison:
    """Comparison data for a single position analyzed by multiple engines."""

    def __init__(self, fen: str, move_number: int = 0) -> None:
        """
        Initialize engine comparison.

        Args:
            fen: FEN string of the position
            move_number: Move number in the game
        """
        self.fen = fen
        self.move_number = move_number
        self.engine_results: dict[str, list[AnalysisResult]] = {}
        self.timestamp = datetime.utcnow().isoformat() + "Z"

    def add_engine_result(self, engine_name: str, results: list[AnalysisResult]) -> None:
        """
        Add analysis results from an engine.

        Args:
            engine_name: Name of the engine
            results: List of analysis results (multi-PV)
        """
        self.engine_results[engine_name] = results

    def calculate_disagreement(self) -> dict[str, Any]:
        """
        Calculate disagreement metrics between engines.

        Returns:
            Dictionary with disagreement analysis
        """
        if len(self.engine_results) < 2:
            return {"has_disagreement": False, "reason": "Not enough engines"}

        engines = list(self.engine_results.keys())
        engine1, engine2 = engines[0], engines[1]

        results1 = self.engine_results[engine1]
        results2 = self.engine_results[engine2]

        if not results1 or not results2:
            return {"has_disagreement": False, "reason": "Missing results"}

        # Get best moves from each engine
        best1 = results1[0]
        best2 = results2[0]

        # Compare evaluations
        eval_delta_cp = self._calculate_eval_delta(best1.score, best2.score)

        # Compare best moves
        move_agreement = self._check_move_agreement(best1, best2)

        # Determine disagreement significance
        significant_eval_diff = abs(eval_delta_cp) > 50  # >0.5 pawns
        significant_disagreement = significant_eval_diff or not move_agreement

        return {
            "has_disagreement": significant_disagreement,
            "engines": {engine1: best1.to_dict(), engine2: best2.to_dict()},
            "eval_delta_cp": eval_delta_cp,
            "move_agreement": move_agreement,
            "significance": self._classify_disagreement(eval_delta_cp, move_agreement),
            "best_moves": {
                engine1: best1.uci_moves[0] if best1.uci_moves else None,
                engine2: best2.uci_moves[0] if best2.uci_moves else None,
            },
        }

    def _calculate_eval_delta(self, score1: Score, score2: Score) -> int:
        """
        Calculate evaluation delta in centipawns.

        Args:
            score1: Score from first engine
            score2: Score from second engine

        Returns:
            Absolute difference in centipawns
        """
        # Convert scores to centipawns (approximate for mate scores)
        cp1 = self._score_to_cp(score1)
        cp2 = self._score_to_cp(score2)

        return cp1 - cp2

    def _score_to_cp(self, score: Score) -> int:
        """Convert score to centipawns (approximate)."""
        if score.mate is not None:
            # Approximate mate scores
            if score.mate > 0:
                return 10000 - score.mate * 100  # White mates
            else:
                return -10000 - score.mate * 100  # Black mates
        elif score.value is not None:
            return score.value
        else:
            return 0

    def _check_move_agreement(self, result1: AnalysisResult, result2: AnalysisResult) -> bool:
        """Check if two results agree on the best move."""
        if not result1.uci_moves or not result2.uci_moves:
            return False

        return result1.uci_moves[0] == result2.uci_moves[0]

    def _classify_disagreement(self, eval_delta_cp: int, move_agreement: bool) -> str:
        """Classify the significance of disagreement."""
        abs_delta = abs(eval_delta_cp)

        if move_agreement and abs_delta < 25:
            return "agreement"
        elif move_agreement and abs_delta < 50:
            return "mild_disagreement"
        elif not move_agreement and abs_delta < 50:
            return "medium_disagreement"
        elif abs_delta >= 50 and abs_delta < 100:
            return "significant_disagreement"
        else:
            return "major_disagreement"

    def to_dict(self) -> dict[str, Any]:
        """Serialize comparison to dictionary."""
        return {
            "fen": self.fen,
            "move_number": self.move_number,
            "timestamp": self.timestamp,
            "engines": {
                name: [result.to_dict() for result in results]
                for name, results in self.engine_results.items()
            },
            "comparison": self.calculate_disagreement(),
        }


class ComparisonSession:
    """
    Manages a comparison session between multiple engines.

    Tracks all positions analyzed and generates comparison reports.
    """

    def __init__(
        self,
        session_id: str | None = None,
        log_directory: Path | str = "logs/comparisons",
        compression: bool = False,
    ) -> None:
        """
        Initialize comparison session.

        Args:
            session_id: Unique session identifier
            log_directory: Directory for comparison logs
            compression: Whether to compress log files
        """
        self.session_id = session_id or str(uuid4())
        self.log_directory = Path(log_directory)
        self.compression = compression
        self.timestamp = datetime.utcnow().isoformat() + "Z"

        # Comparisons by position
        self.comparisons: list[EngineComparison] = []

        # Ensure directory exists
        self.log_directory.mkdir(parents=True, exist_ok=True)

    def add_comparison(
        self, fen: str, engine_results: dict[str, list[AnalysisResult]], move_number: int = 0
    ) -> EngineComparison:
        """
        Add a position comparison.

        Args:
            fen: FEN string
            engine_results: Dictionary mapping engine names to analysis results
            move_number: Move number

        Returns:
            Created EngineComparison
        """
        comparison = EngineComparison(fen, move_number)

        for engine_name, results in engine_results.items():
            comparison.add_engine_result(engine_name, results)

        self.comparisons.append(comparison)
        return comparison

    def generate_report(self) -> dict[str, Any]:
        """
        Generate comprehensive comparison report.

        Returns:
            Report dictionary with statistics and analysis
        """
        if not self.comparisons:
            return {"error": "No comparisons available"}

        # Calculate aggregate statistics
        total_positions = len(self.comparisons)
        disagreements = [c for c in self.comparisons if c.calculate_disagreement()["has_disagreement"]]
        num_disagreements = len(disagreements)

        agreement_rate = 1.0 - (num_disagreements / total_positions) if total_positions > 0 else 0.0

        # Classify disagreements by significance
        significance_counts = {"agreement": 0, "mild_disagreement": 0, "medium_disagreement": 0,
                               "significant_disagreement": 0, "major_disagreement": 0}

        for comparison in self.comparisons:
            disagreement = comparison.calculate_disagreement()
            significance = disagreement.get("significance", "agreement")
            significance_counts[significance] = significance_counts.get(significance, 0) + 1

        return {
            "session_id": self.session_id,
            "timestamp": self.timestamp,
            "total_positions": total_positions,
            "agreement_rate": agreement_rate,
            "disagreements": num_disagreements,
            "significance_breakdown": significance_counts,
            "positions": [c.to_dict() for c in self.comparisons],
        }

    def save(self) -> Path:
        """
        Save comparison session to file.

        Returns:
            Path to saved log file
        """
        report = self.generate_report()

        # Generate filename
        filename = f"comparison_{self.session_id}_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.json"
        if self.compression:
            filename += ".gz"

        log_path = self.log_directory / filename

        # Write to file
        json_str = json.dumps(report, indent=2)

        if self.compression:
            with gzip.open(log_path, "wt", encoding="utf-8") as f:
                f.write(json_str)
        else:
            with open(log_path, "w", encoding="utf-8") as f:
                f.write(json_str)

        logger.info(f"Saved comparison report to: {log_path}")
        return log_path

    def get_disagreement_positions(self, significance: str | None = None) -> list[EngineComparison]:
        """
        Get positions where engines disagree.

        Args:
            significance: Filter by significance level (optional)

        Returns:
            List of comparisons with disagreements
        """
        disagreements = []

        for comparison in self.comparisons:
            disagreement_data = comparison.calculate_disagreement()
            if disagreement_data["has_disagreement"]:
                if significance is None or disagreement_data.get("significance") == significance:
                    disagreements.append(comparison)

        return disagreements

    def get_summary(self) -> dict[str, Any]:
        """Get session summary."""
        report = self.generate_report()
        return {
            "session_id": self.session_id,
            "timestamp": self.timestamp,
            "total_positions": report["total_positions"],
            "agreement_rate": report["agreement_rate"],
            "disagreements": report["disagreements"],
        }
