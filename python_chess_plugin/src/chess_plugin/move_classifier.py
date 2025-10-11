"""
Move classification based on centipawn loss.

Classifies chess moves as excellent, good, inaccuracy, mistake, or blunder
based on the centipawn loss compared to the best engine move.
"""

from __future__ import annotations

from enum import Enum
from typing import NamedTuple


class MoveClassification(Enum):
    """Move quality classification."""

    EXCELLENT = "excellent"
    GOOD = "good"
    INACCURACY = "inaccuracy"
    MISTAKE = "mistake"
    BLUNDER = "blunder"
    FORCED = "forced"  # Only legal move


class MoveSymbol(Enum):
    """Chess annotation symbols."""

    NONE = ""
    DUBIOUS = "?!"
    MISTAKE = "?"
    BLUNDER = "??"
    INTERESTING = "!?"
    GOOD = "!"
    BRILLIANT = "!!"


class ClassificationThresholds(NamedTuple):
    """Thresholds for move classification."""

    inaccuracy: int
    mistake: int
    blunder: int


# Standard thresholds (Lichess-style)
STANDARD_THRESHOLDS = ClassificationThresholds(
    inaccuracy=50, mistake=100, blunder=300
)

# Lenient thresholds for complex positions
COMPLEX_THRESHOLDS = ClassificationThresholds(
    inaccuracy=75, mistake=150, blunder=400
)

# Strict thresholds for simple positions
SIMPLE_THRESHOLDS = ClassificationThresholds(
    inaccuracy=40, mistake=80, blunder=250
)


def classify_move(
    cp_loss: int,
    is_forced: bool = False,
    position_complexity: str = "normal",
) -> tuple[MoveClassification, MoveSymbol]:
    """
    Classify a chess move based on centipawn loss.

    Args:
        cp_loss: Centipawn loss (positive = worse position)
        is_forced: Whether this was the only legal move
        position_complexity: "simple", "normal", or "complex"

    Returns:
        Tuple of (classification, symbol)

    Examples:
        >>> classify_move(5)
        (MoveClassification.EXCELLENT, MoveSymbol.NONE)
        >>> classify_move(75)
        (MoveClassification.INACCURACY, MoveSymbol.DUBIOUS)
        >>> classify_move(350)
        (MoveClassification.BLUNDER, MoveSymbol.BLUNDER)
    """
    # Forced moves are not classified
    if is_forced:
        return MoveClassification.FORCED, MoveSymbol.NONE

    # Select thresholds based on position complexity
    if position_complexity == "complex":
        thresholds = COMPLEX_THRESHOLDS
    elif position_complexity == "simple":
        thresholds = SIMPLE_THRESHOLDS
    else:
        thresholds = STANDARD_THRESHOLDS

    # Classify based on centipawn loss
    if cp_loss < 10:
        return MoveClassification.EXCELLENT, MoveSymbol.NONE
    elif cp_loss < thresholds.inaccuracy:
        return MoveClassification.GOOD, MoveSymbol.NONE
    elif cp_loss < thresholds.mistake:
        return MoveClassification.INACCURACY, MoveSymbol.DUBIOUS
    elif cp_loss < thresholds.blunder:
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
        MoveClassification.EXCELLENT: "teal",
        MoveClassification.GOOD: "green",
        MoveClassification.INACCURACY: "yellow",
        MoveClassification.MISTAKE: "orange",
        MoveClassification.BLUNDER: "red",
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
        MoveClassification.EXCELLENT: "Matches or nearly matches the best move",
        MoveClassification.GOOD: "A solid move with minor deviation from best",
        MoveClassification.INACCURACY: "A questionable move that loses some advantage",
        MoveClassification.MISTAKE: "A clear error that significantly worsens the position",
        MoveClassification.BLUNDER: "A severe error that drastically changes the evaluation",
        MoveClassification.FORCED: "The only legal move available",
    }
    return descriptions.get(classification, "Unknown classification")


def calculate_move_statistics(
    classifications: list[MoveClassification],
    cp_losses: list[int],
) -> dict[str, float | int]:
    """
    Calculate aggregate statistics for a series of moves.

    Args:
        classifications: List of move classifications
        cp_losses: List of centipawn losses

    Returns:
        Dictionary with statistics:
        - acpl: Average centipawn loss
        - accuracy: Accuracy percentage
        - excellent_count, good_count, inaccuracy_count, mistake_count, blunder_count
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
            "acpl": 0.0,
            "accuracy": 100.0,
            "excellent_count": 0,
            "good_count": 0,
            "inaccuracy_count": 0,
            "mistake_count": 0,
            "blunder_count": 0,
            "total_moves": 0,
        }

    filtered_classifications = [classifications[i] for i in non_forced_indices]
    filtered_cp_losses = [cp_losses[i] for i in non_forced_indices]

    # Calculate ACPL
    acpl = sum(filtered_cp_losses) / len(filtered_cp_losses)

    # Calculate accuracy
    accuracy = calculate_accuracy(acpl)

    # Count classifications
    counts = {
        "excellent_count": filtered_classifications.count(
            MoveClassification.EXCELLENT
        ),
        "good_count": filtered_classifications.count(MoveClassification.GOOD),
        "inaccuracy_count": filtered_classifications.count(
            MoveClassification.INACCURACY
        ),
        "mistake_count": filtered_classifications.count(MoveClassification.MISTAKE),
        "blunder_count": filtered_classifications.count(MoveClassification.BLUNDER),
    }

    return {
        "acpl": round(acpl, 2),
        "accuracy": round(accuracy, 2),
        **counts,
        "total_moves": len(filtered_classifications),
    }
