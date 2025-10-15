"""
Move classification based on Expected Points Lost (EPL).

Classifies chess moves using precise EPL calculation based on logistic function
for converting centipawn evaluations to win probabilities.
"""

from __future__ import annotations

import math
from enum import Enum
from typing import NamedTuple


class MoveClassification(Enum):
    """Move quality classification."""

    BEST = "best"  # Exact engine move (EPL = 0.00)
    BRILLIANT = "brilliant"  # Best move with tactical/strategic brilliance
    EXCELLENT = "excellent"  # EPL (0.00, 0.02]
    GOOD = "good"  # EPL (0.02, 0.05]
    INACCURACY = "inaccuracy"  # EPL (0.05, 0.10]
    MISTAKE = "mistake"  # EPL (0.10, 0.20]
    BLUNDER = "blunder"  # EPL (0.20, 1.00]
    MISSED = "missed"  # Tactical opportunity ignored
    THEORETICAL = "theoretical"  # Known opening theory
    FORCED = "forced"  # Only legal move


class MoveSymbol(Enum):
    """Chess annotation symbols."""

    NONE = ""
    GOOD = "!"
    BRILLIANT = "!!"
    DUBIOUS = "?!"
    MISTAKE = "?"
    BLUNDER = "??"
    INTERESTING = "!?"


# EPL (Expected Points Lost) thresholds
# Based on logistic function: win_prob = 1 / (1 + exp(-k * cp))
# where k ≈ 0.00368

EPL_K_CONSTANT = 0.00368  # Conversion constant from centipawns to win probability


class TacticalFeatures(NamedTuple):
    """Tactical features of a move for Brilliant detection."""

    is_sacrifice: bool = False  # Material sacrifice
    is_forcing: bool = False  # Check, capture, or threat
    is_quiet: bool = False  # Non-forcing but strong
    material_delta: int = 0  # Material change in centipawns
    eval_swing: int = 0  # Evaluation change in centipawns


def calculate_expected_score(centipawns: int, k: float = EPL_K_CONSTANT) -> float:
    """
    Calculate expected score (win probability) from centipawn evaluation.

    Uses logistic function: expected_score = 1 / (1 + exp(-k * cp))

    Args:
        centipawns: Evaluation in centipawns (positive = white advantage)
        k: Conversion constant (default ~0.00368)

    Returns:
        Expected score from 0.0 (black wins) to 1.0 (white wins)

    Examples:
        >>> calculate_expected_score(0)  # Equal position
        0.5
        >>> calculate_expected_score(100)  # 1 pawn advantage
        ~0.63
        >>> calculate_expected_score(300)  # 3 pawn advantage
        ~0.83
    """
    try:
        return 1.0 / (1.0 + math.exp(-k * centipawns))
    except OverflowError:
        # Handle extreme values
        return 1.0 if centipawns > 0 else 0.0


def calculate_epl(
    eval_before: int, eval_after: int, side_to_move_is_white: bool
) -> float:
    """
    Calculate Expected Points Lost (EPL) from a move.

    EPL = max(0, expected_score_before - expected_score_after)

    Args:
        eval_before: Evaluation before the move (centipawns)
        eval_after: Evaluation after the move (centipawns, from mover's perspective)
        side_to_move_is_white: Whether white made the move

    Returns:
        EPL value from 0.0 to 1.0

    Examples:
        >>> calculate_epl(50, 50, True)  # Best move
        0.0
        >>> calculate_epl(50, 30, True)  # Lost 20cp
        ~0.025
        >>> calculate_epl(50, -100, True)  # Lost 150cp
        ~0.19
    """
    # Convert evaluations to white's perspective
    if side_to_move_is_white:
        cp_before = eval_before
        cp_after = eval_after
    else:
        # Black to move: flip signs
        cp_before = -eval_before
        cp_after = -eval_after

    # Calculate expected scores
    expected_before = calculate_expected_score(cp_before)
    expected_after = calculate_expected_score(cp_after)

    # EPL is the loss in expected score (clamped to [0, 1])
    epl = max(0.0, expected_before - expected_after)
    return min(1.0, epl)


def detect_brilliant_move(
    epl: float,
    tactical_features: TacticalFeatures,
    alternative_moves: list[tuple[str, float]] | None = None,
) -> tuple[bool, str]:
    """
    Detect if a move is Brilliant (best move with special significance).

    Brilliant moves are:
    - Best or near-best move (EPL < 0.01)
    - Involve sacrifice, forcing sequence, or deep positional idea
    - Have significant evaluation impact or tactical depth

    Args:
        epl: Expected Points Lost
        tactical_features: Tactical characteristics of the move
        alternative_moves: List of (move, eval) alternatives for comparison

    Returns:
        Tuple of (is_brilliant, reason_string)
    """
    # Must be best or near-best move
    if epl > 0.01:
        return False, ""

    reasons = []

    # Check for sacrifice
    if tactical_features.is_sacrifice and tactical_features.material_delta < -100:
        if tactical_features.eval_swing >= 0:
            reasons.append("sacrificial attack")
        else:
            reasons.append("positional sacrifice")

    # Check for forcing sequence with evaluation improvement
    if tactical_features.is_forcing and tactical_features.eval_swing > 100:
        reasons.append("decisive tactical blow")

    # Check for quiet brilliancy (deep positional move)
    if tactical_features.is_quiet and tactical_features.eval_swing > 50:
        reasons.append("quiet positional masterpiece")

    # Check for large evaluation swing
    if tactical_features.eval_swing > 200:
        reasons.append("game-changing move")

    # Check for uniqueness (only move that maintains advantage)
    if alternative_moves and len(alternative_moves) >= 2:
        best_alt_epl = alternative_moves[1][1] if len(alternative_moves) > 1 else 1.0
        if best_alt_epl > 0.15:  # Other moves much worse
            reasons.append("only winning move")

    is_brilliant = len(reasons) > 0
    reason = " - " + ", ".join(reasons) if reasons else ""

    return is_brilliant, reason


def detect_missed_opportunity(
    played_move: str,
    played_epl: float,
    alternative_moves: list[tuple[str, float]],
    threshold: float = 0.15,
) -> tuple[bool, str, float]:
    """
    Detect if player missed a significantly better alternative move.

    Args:
        played_move: Move that was played (UCI)
        played_epl: EPL of the played move
        alternative_moves: List of (move_uci, epl) sorted by quality
        threshold: EPL difference threshold for "missed"

    Returns:
        Tuple of (is_missed, best_move_uci, best_move_epl)
    """
    if not alternative_moves or played_epl < threshold:
        return False, "", 0.0

    # Check if played move is in top 3
    top_moves = [move for move, _ in alternative_moves[:3]]

    if played_move not in top_moves:
        # Player missed a top-3 move
        best_move, best_epl = alternative_moves[0]
        epl_difference = played_epl - best_epl

        if epl_difference >= threshold:
            return True, best_move, best_epl

    return False, "", 0.0


def classify_move(
    epl: float,
    is_forced: bool = False,
    is_theoretical: bool = False,
    tactical_features: TacticalFeatures | None = None,
    alternative_moves: list[tuple[str, float]] | None = None,
) -> tuple[MoveClassification, MoveSymbol]:
    """
    Classify a chess move based on Expected Points Lost (EPL).

    Args:
        epl: Expected Points Lost (0.0 to 1.0)
        is_forced: Whether this was the only legal move
        is_theoretical: Whether move is from known opening theory
        tactical_features: Tactical characteristics for Brilliant detection
        alternative_moves: Alternative moves for comparison

    Returns:
        Tuple of (classification, symbol)

    EPL Ranges:
        - Best: 0.00 (exact engine move)
        - Brilliant: 0.00 (best move with special significance)
        - Excellent: (0.00, 0.02]
        - Good: (0.02, 0.05]
        - Inaccuracy: (0.05, 0.10]
        - Mistake: (0.10, 0.20]
        - Blunder: (0.20, 1.00]

    Examples:
        >>> classify_move(0.0)
        (MoveClassification.BEST, MoveSymbol.NONE)
        >>> classify_move(0.015)
        (MoveClassification.EXCELLENT, MoveSymbol.NONE)
        >>> classify_move(0.08)
        (MoveClassification.INACCURACY, MoveSymbol.DUBIOUS)
        >>> classify_move(0.35)
        (MoveClassification.BLUNDER, MoveSymbol.BLUNDER)
    """
    # Forced moves are not classified
    if is_forced:
        return MoveClassification.FORCED, MoveSymbol.NONE

    # Theoretical moves (opening book)
    if is_theoretical:
        return MoveClassification.THEORETICAL, MoveSymbol.NONE

    # Check for Brilliant move (best move with special features)
    if tactical_features:
        is_brilliant, _ = detect_brilliant_move(epl, tactical_features, alternative_moves)
        if is_brilliant:
            return MoveClassification.BRILLIANT, MoveSymbol.BRILLIANT

    # Classify based on EPL ranges
    if epl == 0.0:
        return MoveClassification.BEST, MoveSymbol.NONE
    elif epl <= 0.02:
        return MoveClassification.EXCELLENT, MoveSymbol.GOOD
    elif epl <= 0.05:
        return MoveClassification.GOOD, MoveSymbol.NONE
    elif epl <= 0.10:
        return MoveClassification.INACCURACY, MoveSymbol.DUBIOUS
    elif epl <= 0.20:
        return MoveClassification.MISTAKE, MoveSymbol.MISTAKE
    else:
        return MoveClassification.BLUNDER, MoveSymbol.BLUNDER


def calculate_accuracy(acpl: float) -> float:
    """
    Convert average centipawn loss to accuracy percentage.

    Uses an approximation of Chess.com's accuracy formula.

    Args:
        acpl: Average centipawn loss

    Returns:
        Accuracy percentage (0-100)

    Examples:
        >>> calculate_accuracy(0)
        100.0
        >>> calculate_accuracy(20)
        97.5
        >>> calculate_accuracy(100)
        87.5
    """
    if acpl < 0:
        acpl = 0

    if acpl < 10:
        return 100.0
    elif acpl > 200:
        # Very poor play - use more forgiving scaling
        return max(0.0, 100.0 - acpl / 5.0)
    else:
        # Standard scaling
        return max(0.0, 100.0 - acpl / 8.0)


def get_classification_color(classification: MoveClassification) -> str:
    """
    Get UI color for a move classification.

    Args:
        classification: Move classification

    Returns:
        Color name (Mantine/Tabler compatible)
    """
    color_map = {
        MoveClassification.BEST: "blue",
        MoveClassification.BRILLIANT: "violet",
        MoveClassification.EXCELLENT: "teal",
        MoveClassification.GOOD: "green",
        MoveClassification.INACCURACY: "yellow",
        MoveClassification.MISTAKE: "orange",
        MoveClassification.BLUNDER: "red",
        MoveClassification.MISSED: "pink",
        MoveClassification.THEORETICAL: "cyan",
        MoveClassification.FORCED: "gray",
    }
    return color_map.get(classification, "gray")


def get_classification_description(classification: MoveClassification) -> str:
    """
    Get human-readable description of move classification.

    Args:
        classification: Move classification

    Returns:
        Description string
    """
    descriptions = {
        MoveClassification.BEST: "The exact engine-recommended move (EPL = 0.00)",
        MoveClassification.BRILLIANT: "Best move with tactical or strategic brilliance (!!)",
        MoveClassification.EXCELLENT: "Nearly perfect move, very small loss (EPL ≤ 0.02)",
        MoveClassification.GOOD: "Solid move with minor deviation from best (EPL ≤ 0.05)",
        MoveClassification.INACCURACY: "Questionable move that reduces advantage (EPL ≤ 0.10)",
        MoveClassification.MISTAKE: "Clear error that worsens position significantly (EPL ≤ 0.20)",
        MoveClassification.BLUNDER: "Severe error that drastically changes evaluation (EPL > 0.20)",
        MoveClassification.MISSED: "Tactical opportunity missed",
        MoveClassification.THEORETICAL: "Move from known opening theory",
        MoveClassification.FORCED: "The only legal move available",
    }
    return descriptions.get(classification, "Unknown classification")


def calculate_move_statistics(
    classifications: list[MoveClassification],
    epls: list[float],
) -> dict[str, float | int]:
    """
    Calculate aggregate statistics for a series of moves.

    Args:
        classifications: List of move classifications
        epls: List of Expected Points Lost values

    Returns:
        Dictionary with statistics:
        - total_epl: Total Expected Points Lost
        - avg_epl: Average EPL per move
        - acpl: Average centipawn loss (approximated from EPL)
        - accuracy: Accuracy percentage
        - best_count, brilliant_count, excellent_count, good_count,
          inaccuracy_count, mistake_count, blunder_count, missed_count, theoretical_count
        - total_moves: Total number of moves (excluding forced)
    """
    # Filter out forced moves
    non_forced_indices = [
        i
        for i, cls in enumerate(classifications)
        if cls != MoveClassification.FORCED
    ]

    if not non_forced_indices:
        return {
            "total_epl": 0.0,
            "avg_epl": 0.0,
            "acpl": 0.0,
            "accuracy": 100.0,
            "best_count": 0,
            "brilliant_count": 0,
            "excellent_count": 0,
            "good_count": 0,
            "inaccuracy_count": 0,
            "mistake_count": 0,
            "blunder_count": 0,
            "missed_count": 0,
            "theoretical_count": 0,
            "total_moves": 0,
        }

    filtered_classifications = [classifications[i] for i in non_forced_indices]
    filtered_epls = [epls[i] for i in non_forced_indices]

    # Calculate total and average EPL
    total_epl = sum(filtered_epls)
    avg_epl = total_epl / len(filtered_epls)

    # Approximate ACPL from average EPL (reverse of EPL calculation)
    # This is an approximation: cp ≈ -ln((1/expected_score) - 1) / k
    # For simplicity, use linear approximation: avg_epl * 200 ≈ acpl
    acpl = avg_epl * 200.0  # Rough approximation

    # Calculate accuracy from EPL (more accurate than centipawn-based)
    # Accuracy = 100% - (total_epl / num_moves) * 100%
    accuracy = max(0.0, 100.0 - (avg_epl * 100.0))

    # Count classifications
    counts = {
        "best_count": filtered_classifications.count(MoveClassification.BEST),
        "brilliant_count": filtered_classifications.count(MoveClassification.BRILLIANT),
        "excellent_count": filtered_classifications.count(MoveClassification.EXCELLENT),
        "good_count": filtered_classifications.count(MoveClassification.GOOD),
        "inaccuracy_count": filtered_classifications.count(MoveClassification.INACCURACY),
        "mistake_count": filtered_classifications.count(MoveClassification.MISTAKE),
        "blunder_count": filtered_classifications.count(MoveClassification.BLUNDER),
        "missed_count": filtered_classifications.count(MoveClassification.MISSED),
        "theoretical_count": filtered_classifications.count(MoveClassification.THEORETICAL),
    }

    return {
        "total_epl": round(total_epl, 3),
        "avg_epl": round(avg_epl, 3),
        "acpl": round(acpl, 2),
        "accuracy": round(accuracy, 2),
        **counts,
        "total_moves": len(filtered_classifications),
    }
