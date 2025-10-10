"""Unit tests for evaluation aggregator."""

from __future__ import annotations

import pytest

from chess_plugin.evaluator import EvaluationAggregator
from chess_plugin.models import AnalysisResult, Score


class TestEvaluationAggregator:
    """Tests for EvaluationAggregator."""

    def test_consensus_evaluation_single_engine(self):
        """Test consensus with single engine."""
        aggregator = EvaluationAggregator()

        results = {"stockfish": [AnalysisResult(score=Score(value=50))]}

        consensus, disagreement, metadata = aggregator.consensus_evaluation(results)

        assert consensus.value == 50
        assert disagreement is False
        assert metadata["type"] == "centipawn"

    def test_consensus_evaluation_two_engines_agreement(self):
        """Test consensus with two engines in agreement."""
        aggregator = EvaluationAggregator()

        results = {
            "stockfish": [AnalysisResult(score=Score(value=50))],
            "leela": [AnalysisResult(score=Score(value=60))],
        }

        consensus, disagreement, metadata = aggregator.consensus_evaluation(results)

        # Should be average: (50 + 60) / 2 = 55
        assert consensus.value == 55
        assert disagreement is False  # Difference is only 10cp

    def test_consensus_evaluation_two_engines_disagreement(self):
        """Test consensus with two engines disagreeing."""
        aggregator = EvaluationAggregator()

        results = {
            "stockfish": [AnalysisResult(score=Score(value=50))],
            "leela": [AnalysisResult(score=Score(value=200))],
        }

        consensus, disagreement, metadata = aggregator.consensus_evaluation(results)

        assert consensus.value == 125  # Average
        assert disagreement is True  # Difference > 100cp

    def test_consensus_evaluation_with_weights(self):
        """Test consensus with custom engine weights."""
        # 60% Stockfish, 40% Leela
        aggregator = EvaluationAggregator(weights={"stockfish": 0.6, "leela": 0.4})

        results = {
            "stockfish": [AnalysisResult(score=Score(value=100))],
            "leela": [AnalysisResult(score=Score(value=200))],
        }

        consensus, disagreement, metadata = aggregator.consensus_evaluation(results)

        # Weighted average: 100 * 0.6 + 200 * 0.4 = 60 + 80 = 140
        assert consensus.value == 140

    def test_consensus_evaluation_mate_score(self):
        """Test consensus when engines see mate."""
        aggregator = EvaluationAggregator()

        results = {
            "stockfish": [AnalysisResult(score=Score(mate=3))],
            "leela": [AnalysisResult(score=Score(mate=5))],
        }

        consensus, disagreement, metadata = aggregator.consensus_evaluation(results)

        # Should choose shortest mate
        assert consensus.mate == 3
        assert metadata["type"] == "mate"

    def test_classify_evaluation_equal(self):
        """Test evaluation classification: equal."""
        aggregator = EvaluationAggregator()

        classification = aggregator.classify_evaluation(30)
        assert classification == "equal"

    def test_classify_evaluation_slight_advantage_white(self):
        """Test evaluation classification: slight advantage white."""
        aggregator = EvaluationAggregator()

        classification = aggregator.classify_evaluation(100)
        assert "slight_advantage_white" in classification

    def test_classify_evaluation_advantage_black(self):
        """Test evaluation classification: advantage black."""
        aggregator = EvaluationAggregator()

        classification = aggregator.classify_evaluation(-200)
        assert "advantage_black" in classification

    def test_classify_evaluation_winning_white(self):
        """Test evaluation classification: winning white."""
        aggregator = EvaluationAggregator()

        classification = aggregator.classify_evaluation(500)
        assert "winning_white" in classification

    def test_classify_evaluation_decisive_black(self):
        """Test evaluation classification: decisive black."""
        aggregator = EvaluationAggregator()

        classification = aggregator.classify_evaluation(-700)
        assert "decisive_black" in classification

    def test_describe_evaluation_cp(self):
        """Test human-readable evaluation description."""
        aggregator = EvaluationAggregator()

        description = aggregator.describe_evaluation(Score(value=50))
        assert "equal" in description.lower()

        description = aggregator.describe_evaluation(Score(value=200))
        assert "advantage" in description.lower()

    def test_describe_evaluation_mate(self):
        """Test human-readable mate description."""
        aggregator = EvaluationAggregator()

        description = aggregator.describe_evaluation(Score(mate=3))
        assert "White mates in 3" == description

        description = aggregator.describe_evaluation(Score(mate=-5))
        assert "Black mates in 5" == description

    def test_compare_moves_agreement(self):
        """Test move comparison when engines agree."""
        aggregator = EvaluationAggregator()

        results = {
            "stockfish": [AnalysisResult(uci_moves=["e2e4"])],
            "leela": [AnalysisResult(uci_moves=["e2e4"])],
        }

        agreement, moves = aggregator.compare_moves(results)

        assert agreement is True
        assert moves["stockfish"] == "e2e4"
        assert moves["leela"] == "e2e4"

    def test_compare_moves_disagreement(self):
        """Test move comparison when engines disagree."""
        aggregator = EvaluationAggregator()

        results = {
            "stockfish": [AnalysisResult(uci_moves=["e2e4"])],
            "leela": [AnalysisResult(uci_moves=["d2d4"])],
        }

        agreement, moves = aggregator.compare_moves(results)

        assert agreement is False
        assert moves["stockfish"] == "e2e4"
        assert moves["leela"] == "d2d4"

    def test_find_interesting_alternatives(self):
        """Test finding alternative moves from MultiPV."""
        aggregator = EvaluationAggregator()

        results = {
            "stockfish": [
                AnalysisResult(uci_moves=["e2e4"], score=Score(value=25)),
                AnalysisResult(uci_moves=["d2d4"], score=Score(value=20)),
                AnalysisResult(uci_moves=["g1f3"], score=Score(value=15)),
            ]
        }

        alternatives = aggregator.find_interesting_alternatives(results, max_alternatives=2)

        assert len(alternatives) == 2
        assert alternatives[0]["move"] == "d2d4"
        assert alternatives[1]["move"] == "g1f3"
