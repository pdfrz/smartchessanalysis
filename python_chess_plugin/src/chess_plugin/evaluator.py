"""
Chess position evaluation aggregation and consensus.

This module combines evaluations from multiple engines to produce
consensus scores and detect interesting positions where engines disagree.
"""

from __future__ import annotations

import logging
from typing import Any

from .models import AnalysisResult, Score

logger = logging.getLogger(__name__)


class EvaluationAggregator:
    """
    Aggregates evaluations from multiple engines.

    Provides consensus evaluation, disagreement detection, and
    human-readable position classification.
    """

    # Evaluation classification thresholds (in centipawns)
    THRESHOLD_EQUAL = 50
    THRESHOLD_SLIGHT = 150
    THRESHOLD_ADVANTAGE = 300
    THRESHOLD_WINNING = 600

    # Disagreement threshold
    DISAGREEMENT_THRESHOLD = 100  # Engines disagree if difference > 1 pawn

    def __init__(self, weights: dict[str, float] | None = None) -> None:
        """
        Initialize aggregator.

        Args:
            weights: Engine weights for consensus (e.g., {"stockfish": 0.6, "leela": 0.4})
                    If None, uses equal weights
        """
        self.weights = weights or {}

    def consensus_evaluation(
        self, results: dict[str, list[AnalysisResult]]
    ) -> tuple[Score, bool, dict[str, Any]]:
        """
        Calculate consensus evaluation from multiple engines.

        Args:
            results: Dictionary mapping engine name to analysis results

        Returns:
            Tuple of (consensus_score, disagreement_detected, metadata)
        """
        if not results:
            return Score(), False, {}

        # Extract best moves from each engine
        engine_scores: dict[str, Score] = {}
        for engine_name, analysis_list in results.items():
            if analysis_list:
                # Take first result (best line)
                engine_scores[engine_name] = analysis_list[0].score

        if not engine_scores:
            return Score(), False, {}

        # Check for mate scores (they take precedence)
        mate_scores = {name: score for name, score in engine_scores.items() if score.mate is not None}

        if mate_scores:
            # If any engine sees mate, use the shortest mate
            best_mate_engine = min(mate_scores.keys(), key=lambda e: abs(mate_scores[e].mate or 999))
            consensus = mate_scores[best_mate_engine]
            disagreement = len(mate_scores) != len(engine_scores)  # Some engines don't see mate
            metadata = {"type": "mate", "source": best_mate_engine}
            return consensus, disagreement, metadata

        # All engines have centipawn evaluations
        cp_scores = {name: score.value or 0 for name, score in engine_scores.items()}

        # Calculate weighted average
        if self.weights:
            # Use custom weights
            total_weight = 0.0
            weighted_sum = 0.0

            for engine_name, cp in cp_scores.items():
                weight = self.weights.get(engine_name, 0.0)
                weighted_sum += cp * weight
                total_weight += weight

            if total_weight > 0:
                consensus_cp = int(weighted_sum / total_weight)
            else:
                # Fallback to simple average
                consensus_cp = int(sum(cp_scores.values()) / len(cp_scores))
        else:
            # Simple average
            consensus_cp = int(sum(cp_scores.values()) / len(cp_scores))

        consensus = Score(value=consensus_cp)

        # Detect disagreement
        if len(cp_scores) >= 2:
            values = list(cp_scores.values())
            max_diff = max(values) - min(values)
            disagreement = max_diff > self.DISAGREEMENT_THRESHOLD
        else:
            disagreement = False

        metadata = {
            "type": "centipawn",
            "engine_scores": {name: cp for name, cp in cp_scores.items()},
            "classification": self.classify_evaluation(consensus_cp),
        }

        return consensus, disagreement, metadata

    def classify_evaluation(self, centipawns: int) -> str:
        """
        Classify position evaluation into human-readable categories.

        Args:
            centipawns: Evaluation in centipawns

        Returns:
            Classification string
        """
        abs_cp = abs(centipawns)

        if abs_cp <= self.THRESHOLD_EQUAL:
            return "equal"
        elif abs_cp <= self.THRESHOLD_SLIGHT:
            side = "white" if centipawns > 0 else "black"
            return f"slight_advantage_{side}"
        elif abs_cp <= self.THRESHOLD_ADVANTAGE:
            side = "white" if centipawns > 0 else "black"
            return f"advantage_{side}"
        elif abs_cp <= self.THRESHOLD_WINNING:
            side = "white" if centipawns > 0 else "black"
            return f"winning_{side}"
        else:
            side = "white" if centipawns > 0 else "black"
            return f"decisive_{side}"

    def describe_evaluation(self, score: Score) -> str:
        """
        Generate human-readable description of evaluation.

        Args:
            score: Score object

        Returns:
            Human-readable string
        """
        if score.mate is not None:
            if score.mate > 0:
                return f"White mates in {score.mate}"
            else:
                return f"Black mates in {abs(score.mate)}"
        elif score.value is not None:
            cp = score.value
            classification = self.classify_evaluation(cp)

            if "equal" in classification:
                return "Position is equal"
            elif "slight_advantage_white" in classification:
                return f"White is slightly better (+{cp/100:.2f})"
            elif "slight_advantage_black" in classification:
                return f"Black is slightly better ({cp/100:.2f})"
            elif "advantage_white" in classification:
                return f"White has an advantage (+{cp/100:.2f})"
            elif "advantage_black" in classification:
                return f"Black has an advantage ({cp/100:.2f})"
            elif "winning_white" in classification:
                return f"White is winning (+{cp/100:.2f})"
            elif "winning_black" in classification:
                return f"Black is winning ({cp/100:.2f})"
            elif "decisive_white" in classification:
                return f"White is completely winning (+{cp/100:.2f})"
            elif "decisive_black" in classification:
                return f"Black is completely winning ({cp/100:.2f})"
            else:
                return f"Evaluation: {cp/100:+.2f}"
        else:
            return "No evaluation available"

    def compare_moves(
        self, results: dict[str, list[AnalysisResult]]
    ) -> tuple[bool, dict[str, str]]:
        """
        Compare best moves from different engines.

        Args:
            results: Dictionary mapping engine name to analysis results

        Returns:
            Tuple of (agreement, engine_best_moves)
            - agreement: True if all engines agree on best move
            - engine_best_moves: Dictionary mapping engine to best move (UCI)
        """
        engine_best_moves: dict[str, str] = {}

        for engine_name, analysis_list in results.items():
            if analysis_list and analysis_list[0].uci_moves:
                best_move = analysis_list[0].uci_moves[0]
                engine_best_moves[engine_name] = best_move

        if not engine_best_moves:
            return False, {}

        # Check if all moves are the same
        unique_moves = set(engine_best_moves.values())
        agreement = len(unique_moves) == 1

        return agreement, engine_best_moves

    def find_interesting_alternatives(
        self, results: dict[str, list[AnalysisResult]], max_alternatives: int = 3
    ) -> list[dict[str, Any]]:
        """
        Find interesting alternative moves from MultiPV results.

        Args:
            results: Dictionary mapping engine name to analysis results
            max_alternatives: Maximum number of alternatives to return

        Returns:
            List of alternative move dictionaries with metadata
        """
        alternatives: list[dict[str, Any]] = []

        # Collect all unique moves from all engines
        move_evaluations: dict[str, list[tuple[str, Score]]] = {}  # move_uci -> [(engine, score)]

        for engine_name, analysis_list in results.items():
            for analysis in analysis_list:
                if analysis.uci_moves:
                    move_uci = analysis.uci_moves[0]
                    if move_uci not in move_evaluations:
                        move_evaluations[move_uci] = []
                    move_evaluations[move_uci].append((engine_name, analysis.score))

        # Rank moves by average evaluation
        move_rankings: list[tuple[str, float]] = []

        for move_uci, engine_scores in move_evaluations.items():
            # Calculate average centipawn score
            cp_values = []
            for _, score in engine_scores:
                if score.value is not None:
                    cp_values.append(score.value)
                elif score.mate is not None:
                    # Convert mate to very high/low centipawn value
                    cp_values.append(10000 if score.mate > 0 else -10000)

            if cp_values:
                avg_cp = sum(cp_values) / len(cp_values)
                move_rankings.append((move_uci, avg_cp))

        # Sort by evaluation (descending for white, adjust based on actual side to move)
        move_rankings.sort(key=lambda x: x[1], reverse=True)

        # Take top alternatives (excluding the best move)
        for move_uci, avg_eval in move_rankings[1 : max_alternatives + 1]:
            engine_evals = move_evaluations[move_uci]
            alternatives.append(
                {
                    "move": move_uci,
                    "avg_evaluation": avg_eval,
                    "engine_evaluations": {name: score.to_dict() for name, score in engine_evals},
                }
            )

        return alternatives
