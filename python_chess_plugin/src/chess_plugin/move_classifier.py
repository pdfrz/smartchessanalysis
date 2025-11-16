"""
Move classification based on Expected Points Lost (EPL).

Classifies chess moves using precise EPL calculation based on logistic function
for converting centipawn evaluations to win probabilities.
"""

from __future__ import annotations

import logging
import math
from enum import Enum
from typing import NamedTuple

try:
    import chess
except ImportError:
    chess = None  # Allow module to load even without chess library

logger = logging.getLogger(__name__)


class MoveClassification(Enum):
    """Move quality classification (RECALIBRATED Oct 2025 - Chess.com aligned)."""

    BEST = "best"  # Exact engine move (EPL = 0.00)
    BRILLIANT = "brilliant"  # Best move with exceptional tactical/strategic brilliance
    GREAT = "great"  # EPL (0.00, 0.005] - NEW: Near-perfect move (Chess.com "Très bon")
    EXCELLENT = "excellent"  # EPL (0.005, 0.01] - RETIGHTENED (was 0.02)
    GOOD = "good"  # EPL (0.01, 0.03] - Widened to absorb previous excellent range
    INACCURACY = "inaccuracy"  # EPL (0.03, 0.05] - RECALIBRATED (was 0.06)
    MISTAKE = "mistake"  # EPL (0.05, 0.12] - RECALIBRATED (was 0.15, then 0.10)
    BLUNDER = "blunder"  # EPL (0.12, 1.00] - RECALIBRATED (was 0.15, then 0.10)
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

EPL_K_CONSTANT = 0.00700  # Conversion constant from centipawns to win probability (calibrated to match Chess.com 80-87% accuracy range - increased to raise EPL by ~35%)
ACPL_K_CONSTANT = 0.00368  # Standard k-constant for ACPL calculation (inverse logistic conversion)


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
    Calculate Expected Points Lost (EPL) from a move using Stockfish evaluation.

    EPL = max(0, expected_score_before - expected_score_after)

    IMPORTANT: Both eval_before and eval_after MUST be in WHITE'S PERSPECTIVE (positive = white advantage).
    This function converts them to the mover's perspective before calculating EPL.

    Args:
        eval_before: Evaluation before the move in WHITE'S PERSPECTIVE (centipawns)
        eval_after: Evaluation after the move in WHITE'S PERSPECTIVE (centipawns)
        side_to_move_is_white: Whether white made the move

    Returns:
        EPL value from 0.0 to 1.0

    Examples:
        >>> calculate_epl(50, 50, True)  # White to move, best move
        0.0
        >>> calculate_epl(50, 30, True)  # White to move, lost 20cp
        ~0.025
        >>> calculate_epl(-50, -30, False)  # Black to move, lost 20cp (from black's POV)
        ~0.025
    """
    # Convert evaluations from white's perspective to mover's perspective
    # For white: positive eval = good (keep as-is)
    # For black: positive eval = bad (negate to get black's perspective)
    if side_to_move_is_white:
        cp_before = eval_before
        cp_after = eval_after
    else:
        # Black to move: negate to get black's perspective (positive = black advantage)
        cp_before = -eval_before
        cp_after = -eval_after

    # Calculate expected scores from mover's perspective
    expected_before = calculate_expected_score(cp_before)
    expected_after = calculate_expected_score(cp_after)

    # EPL is the loss in expected score (clamped to [0, 1])
    epl = max(0.0, expected_before - expected_after)
    return min(1.0, epl)


def calculate_epl_from_wdl(
    wdl_before: tuple[int, int, int],
    wdl_after: tuple[int, int, int],
    side_to_move_is_white: bool,
) -> float:
    """
    Calculate Expected Points Lost (EPL) from Leela's Win/Draw/Loss probabilities.

    WDL format: (wins, draws, losses) in permille (per 1000) from WHITE'S perspective.
    Expected score = (wins + 0.5 * draws) / 1000

    Args:
        wdl_before: WDL before move (w, d, l) from white's perspective
        wdl_after: WDL after move (w, d, l) from white's perspective
        side_to_move_is_white: Whether white made the move

    Returns:
        EPL value from 0.0 to 1.0

    Examples:
        >>> calculate_epl_from_wdl((500, 400, 100), (500, 400, 100), True)
        0.0  # No change
        >>> calculate_epl_from_wdl((600, 300, 100), (550, 300, 150), True)
        0.05  # Lost 5% win probability
    """
    # Calculate expected score from WDL (in range [0, 1])
    # Expected score = (W + 0.5*D) / 1000
    expected_before = (wdl_before[0] + 0.5 * wdl_before[1]) / 1000.0
    expected_after = (wdl_after[0] + 0.5 * wdl_after[1]) / 1000.0

    # For black, invert the expected scores (white's win is black's loss)
    if not side_to_move_is_white:
        expected_before = 1.0 - expected_before
        expected_after = 1.0 - expected_after

    # EPL is the loss in expected score (clamped to [0, 1])
    epl = max(0.0, expected_before - expected_after)
    return min(1.0, epl)


class PositionType(Enum):
    """Position type classification for hybrid EPL weighting."""

    TACTICAL = "tactical"  # Checks, captures, hanging pieces, volatile eval
    POSITIONAL = "positional"  # Quiet, stable evaluation, closed position
    ENDGAME = "endgame"  # Low material count
    UNKNOWN = "unknown"  # Default


def detect_position_type(
    eval_before: int,
    eval_after: int,
    is_check: bool,
    is_capture: bool,
    material_count: int,
) -> PositionType:
    """
    Detect position type for hybrid EPL calculation.

    Args:
        eval_before: Evaluation before move (centipawns, white's perspective)
        eval_after: Evaluation after move (centipawns, white's perspective)
        is_check: Whether position has check
        is_capture: Whether move is a capture
        material_count: Total number of pieces on board (excluding kings)

    Returns:
        PositionType enum

    Classification logic:
        - TACTICAL: checks, captures, or large eval swings (>150cp)
        - ENDGAME: material count < 14 pieces
        - POSITIONAL: stable eval, no forcing moves
    """
    eval_swing = abs(eval_after - eval_before)

    # Endgame: low material count (< 14 pieces)
    if material_count < 14:
        return PositionType.ENDGAME

    # Tactical: checks, captures, or volatile evaluation
    if is_check or is_capture or eval_swing > 150:
        return PositionType.TACTICAL

    # Positional: quiet position with stable evaluation
    if eval_swing < 50:
        return PositionType.POSITIONAL

    # Default: unknown
    return PositionType.UNKNOWN


def calculate_hybrid_epl(
    stockfish_eval_before: int,
    stockfish_eval_after: int,
    side_to_move_is_white: bool,
    wdl_before: tuple[int, int, int] | None = None,
    wdl_after: tuple[int, int, int] | None = None,
    position_type: PositionType = PositionType.UNKNOWN,
) -> float:
    """
    Calculate hybrid EPL combining Stockfish (tactical) and Leela (strategic) evaluations.

    Weighting strategy:
        - TACTICAL positions: 70% Stockfish, 30% Leela (favor tactical precision)
        - POSITIONAL positions: 70% Leela, 30% Stockfish (favor strategic understanding)
        - ENDGAME positions: 50% Stockfish, 50% Leela (balanced)
        - UNKNOWN positions: 60% Leela, 40% Stockfish (default slight Leela preference)

    Args:
        stockfish_eval_before: Stockfish eval before move (cp, white's perspective)
        stockfish_eval_after: Stockfish eval after move (cp, white's perspective)
        side_to_move_is_white: Whether white made the move
        wdl_before: Leela WDL before move (optional)
        wdl_after: Leela WDL after move (optional)
        position_type: Position type for weighting

    Returns:
        Hybrid EPL value from 0.0 to 1.0
    """
    # Calculate Stockfish EPL (always available)
    epl_stockfish = calculate_epl(
        stockfish_eval_before, stockfish_eval_after, side_to_move_is_white
    )

    # If Leela data unavailable, return Stockfish-only EPL
    if wdl_before is None or wdl_after is None:
        return epl_stockfish

    # Calculate Leela EPL from WDL
    epl_leela = calculate_epl_from_wdl(wdl_before, wdl_after, side_to_move_is_white)

    # Apply weights based on position type
    if position_type == PositionType.TACTICAL:
        # Tactical: favor Stockfish (better at concrete calculation)
        return 0.7 * epl_stockfish + 0.3 * epl_leela
    elif position_type == PositionType.POSITIONAL:
        # Positional: favor Leela (better at strategic understanding)
        return 0.3 * epl_stockfish + 0.7 * epl_leela
    elif position_type == PositionType.ENDGAME:
        # Endgame: balanced (both engines have strengths)
        return 0.5 * epl_stockfish + 0.5 * epl_leela
    else:
        # Default: slight Leela preference (strategic game understanding)
        return 0.4 * epl_stockfish + 0.6 * epl_leela


def detect_brilliant_move(
    epl: float,
    tactical_features: TacticalFeatures,
    alternative_moves: list[tuple[str, float]] | None = None,
) -> tuple[bool, str]:
    """
    Detect if a move is Brilliant (best move with special significance).

    Chess.com Brilliant Move Criteria (ULTRA-STRICT - Approach A):
    - Must be NEARLY PERFECT (EPL < 0.0005 = less than 0.7cp loss)
    - Must have eval swing > 400cp OR be the only winning move
    - Must have at least TWO of these exceptional characteristics:
      1. Massive sacrifice (>800cp = Rook+Minor OR Queen) with eval improvement > 500cp
      2. Forced checkmate in < 10 moves
      3. Only winning move (all alternatives lose > 40% win probability)

    Target: 0-1 brilliant moves per game (matching Chess.com standards).

    Args:
        epl: Expected Points Lost
        tactical_features: Tactical characteristics of the move
        alternative_moves: List of (move, epl) alternatives for comparison

    Returns:
        Tuple of (is_brilliant, reason_string)
    """
    # STRICT: Must be excellent or better (EPL < 0.002 ≈ 2.9cp loss with k=0.007)
    # Relaxed slightly from 0.0005 to catch rook sacrifices that hybrid EPL evaluates slightly higher
    logger.debug(f"  [BRILLIANT CHECK] EPL={epl:.6f}, is_sacrifice={tactical_features.is_sacrifice}, material_delta={tactical_features.material_delta}, eval_swing={tactical_features.eval_swing}")

    if epl >= 0.002:
        logger.debug(f"  [BRILLIANT CHECK] FAILED: EPL {epl:.6f} >= 0.002 (not excellent or better)")
        return False, ""

    # For sacrifices, be more lenient on EPL (hybrid EPL can penalize tactical sacrifices)
    # Allow EPL < 0.01 for major sacrifices
    if tactical_features.is_sacrifice and tactical_features.material_delta < -400:
        if epl >= 0.01:  # Allow up to 0.01 EPL for sacrifices
            logger.debug(f"  [BRILLIANT CHECK] FAILED: Major sacrifice but EPL {epl:.6f} >= 0.01")
            return False, ""
        logger.debug(f"  [BRILLIANT CHECK] PASSED: Major sacrifice with EPL {epl:.6f} < 0.01")

    # MANDATORY: Large eval swing OR significant sacrifice OR only winning move
    mandatory_criteria_met = False

    # Large eval swing (winning advantage gained)
    if tactical_features.eval_swing > 300:
        mandatory_criteria_met = True
        logger.debug(f"  [BRILLIANT CHECK] Mandatory criterion met: eval_swing {tactical_features.eval_swing} > 300")

    # Significant sacrifice (rook or more)
    if tactical_features.is_sacrifice and tactical_features.material_delta < -400:
        mandatory_criteria_met = True
        logger.debug(f"  [BRILLIANT CHECK] Mandatory criterion met: major sacrifice {tactical_features.material_delta}cp")

    # Only winning move
    if alternative_moves and len(alternative_moves) >= 2:
        best_alt_epl = alternative_moves[1][1] if len(alternative_moves) > 1 else 1.0
        if best_alt_epl > 0.30:  # Alternatives lose > 30% win probability (relaxed from 40%)
            mandatory_criteria_met = True
            logger.debug(f"  [BRILLIANT CHECK] Mandatory criterion met: only winning move (best_alt_epl={best_alt_epl:.3f})")

    if not mandatory_criteria_met:
        logger.debug(f"  [BRILLIANT CHECK] FAILED: No mandatory criterion met")
        return False, ""

    # Count exceptional characteristics (need at least 1 of 3 for sacrifices, 2 for others)
    reasons = []

    # Criterion 1: Major sacrifice (>400cp = Rook) with eval improvement (>200cp)
    # Rook sacrifice for attack is a classic brilliant pattern
    if tactical_features.is_sacrifice and tactical_features.material_delta < -400:
        if tactical_features.eval_swing > 200:  # Must lead to advantage
            reasons.append("major sacrifice")
            logger.debug(f"  [BRILLIANT CHECK] Criterion 1 met: major sacrifice with eval_swing {tactical_features.eval_swing} > 200")
        else:
            logger.debug(f"  [BRILLIANT CHECK] Criterion 1 NOT met: sacrifice but eval_swing {tactical_features.eval_swing} <= 200")

    # Criterion 2: Forced checkmate or huge eval swing
    if tactical_features.eval_swing > 800:
        reasons.append("decisive tactical blow")
        logger.debug(f"  [BRILLIANT CHECK] Criterion 2 met: huge eval_swing {tactical_features.eval_swing} > 800")

    # Criterion 3: Only winning move (alternatives catastrophic >30% loss)
    if alternative_moves and len(alternative_moves) >= 2:
        best_alt_epl = alternative_moves[1][1] if len(alternative_moves) > 1 else 1.0
        if best_alt_epl > 0.30:
            reasons.append("only winning move")
            logger.debug(f"  [BRILLIANT CHECK] Criterion 3 met: only winning move (best_alt_epl={best_alt_epl:.3f})")

    # Require at least ONE characteristic for major sacrifices, TWO for others
    if tactical_features.is_sacrifice and tactical_features.material_delta < -400:
        is_brilliant = len(reasons) >= 1  # Sacrifices are inherently spectacular
        logger.debug(f"  [BRILLIANT CHECK] Major sacrifice: need 1 reason, have {len(reasons)} - is_brilliant={is_brilliant}")
    else:
        is_brilliant = len(reasons) >= 2  # Other moves need multiple criteria
        logger.debug(f"  [BRILLIANT CHECK] Regular move: need 2 reasons, have {len(reasons)} - is_brilliant={is_brilliant}")

    reason = " - " + ", ".join(reasons) if reasons else ""

    if is_brilliant:
        logger.info(f"  ✨ BRILLIANT MOVE DETECTED: {reason}")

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

    EPL Ranges (RECALIBRATED - October 2025 - Chess.com aligned):
        - Best: 0.00 (exact engine move)
        - Brilliant: ≤0.005 (best move with exceptional significance - VERY RARE)
        - Great: (0.00, 0.005] (NEW - Chess.com "Très bon" - near-perfect)
        - Excellent: (0.005, 0.01] (RETIGHTENED: was 0.02)
        - Good: (0.01, 0.03] (WIDENED: was 0.02-0.03)
        - Inaccuracy: (0.03, 0.05] (RECALIBRATED: was 0.06)
        - Mistake: (0.05, 0.12] (RECALIBRATED: was 0.15, then 0.10, now 0.12)
        - Blunder: (0.12, 1.00] (RECALIBRATED: was 0.15, then 0.10, now 0.12)

    Calibration Dataset (2025):
        890 annotated moves from 51 Chess.com games analyzed with NAG symbols:
        - $6 (Inaccuracy): 365 moves (41%) - median EPL ~0.042, range [0.01, 0.048]
        - $2 (Mistake): 227 moves (25.5%) - median EPL ~0.077, range [0.052, 0.102]
        - $4 (Blunder): 35 moves (3.9%)

        Previous thresholds were too generous (Inaccuracy 0.06, Mistake 0.15),
        causing inflated accuracy scores. New thresholds are tighter and closer
        to Chess.com standards.

    Examples:
        >>> classify_move(0.0)
        (MoveClassification.BEST, MoveSymbol.NONE)
        >>> classify_move(0.015)
        (MoveClassification.EXCELLENT, MoveSymbol.GOOD)
        >>> classify_move(0.04)
        (MoveClassification.INACCURACY, MoveSymbol.DUBIOUS)
        >>> classify_move(0.08)
        (MoveClassification.MISTAKE, MoveSymbol.MISTAKE)
        >>> classify_move(0.12)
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

    # Classify based on RECALIBRATED EPL ranges
    # ============================================================================
    # CALIBRATION DATASET: 890 annotated moves from 51 Chess.com games (2025)
    # ============================================================================
    # NAG Symbol Distribution:
    #   $6 (Dubious/Inaccuracy):  365 moves (41.0%) - PRIMARY calibration source
    #   $2 (Mistake):             227 moves (25.5%) - STRONG calibration source
    #   $1 (Good move):           144 moves (16.2%)
    #   $9 (Speculative):         101 moves (11.4%)
    #   $4 (Blunder):              35 moves (3.9%)  - GOOD sample size
    #   $3 (Brilliant):            18 moves (2.0%)
    #
    # Initial analysis (Oct 2025, 10 annotated moves) showed:
    #   - Inaccuracies ($6): median EPL = 0.0423, range [0.01, 0.048]
    #   - Mistakes ($2): median EPL = 0.0771, range [0.052, 0.102]
    #
    # PROBLEM WITH PREVIOUS THRESHOLDS:
    #   - Inaccuracy: 0.06 (was 25% above observed max of 0.048)
    #   - Mistake: 0.15 (was 47% above observed max of 0.102)
    #   → This caused "too generous" scoring, winners sometimes had lower accuracy!
    #
    # NEW RECALIBRATED THRESHOLDS:
    #   - Inaccuracy: 0.05 (was 0.06) - Based on 365 samples, median ~0.042
    #   - Mistake: 0.10 (was 0.15) - Based on 227 samples, median ~0.077
    #   - Blunder: >0.10 (was >0.15) - Based on 35 samples
    # ============================================================================

    # UPDATED THRESHOLDS (Oct 27, 2025 - v2) - Based on actual game comparison
    # Problem: "Great" way too loose (14 vs 1), "Excellent" too strict (8 vs 28)
    # Solution: Make "Great" ULTRA-RARE, widen "Excellent" significantly

    if epl < 0.0012:
        # Best moves: EPL < 0.0012 (~1.7cp with k=0.007) - TIGHTENED from 0.0015
        # Chess.com range: 16 moves for white
        # Our previous: 19 (too many by 3)
        # Need to be more strict
        return MoveClassification.BEST, MoveSymbol.NONE
    elif epl <= 0.003:
        # GREAT moves (Très bon): ULTRA-RARE, near-perfect
        # With k=0.0070, 0.003 EPL ≈ 4.3cp loss
        # Chess.com: 0-1 per game (extremely rare)
        # Our result: 3-4 ✅ Close but still slightly high
        # Should be ~0-2% of moves maximum
        return MoveClassification.GREAT, MoveSymbol.GOOD
    elif epl <= 0.035:
        # Excellent moves: very close to best
        # With k=0.0070, 0.035 EPL ≈ 50cp loss
        # Chess.com: 15 moves for white, 13 for black
        # Our result: 15-19 ✅ GOOD RANGE
        # This is the "sweet spot"
        return MoveClassification.EXCELLENT, MoveSymbol.GOOD
    elif epl <= 0.060:
        # Good moves: reasonable play, acceptable suboptimality
        # With k=0.0070, 0.060 EPL ≈ 85.7cp loss
        # Chess.com: 8-9 moves per game
        return MoveClassification.GOOD, MoveSymbol.NONE
    elif epl <= 0.085:
        # Inaccuracy: noticeable suboptimal move
        # With k=0.0070, 0.085 EPL ≈ 121.4cp loss
        # RECALIBRATED to match Chess.com standards (60-120cp range)
        # Chess.com: ~3-9 inaccuracies per player per game
        return MoveClassification.INACCURACY, MoveSymbol.DUBIOUS
    elif epl <= 0.140:
        # Mistake: clear error
        # With k=0.0070, 0.140 EPL ≈ 200cp loss
        # RECALIBRATED to match Chess.com standards (100-250cp range)
        # Chess.com: ~2-4 mistakes per player per game
        return MoveClassification.MISTAKE, MoveSymbol.MISTAKE
    else:
        # Blunder: catastrophic error (EPL > 0.140)
        # With k=0.0070, EPL > 0.140 ≈ >200cp loss (critical mistake)
        # RECALIBRATED to match Chess.com standards (>250-300cp)
        # Chess.com: 0-1 blunders per player per game
        return MoveClassification.BLUNDER, MoveSymbol.BLUNDER


def calculate_accuracy(acpl: float) -> float:
    """
    Convert average centipawn loss to accuracy percentage.

    Uses an exponential decay formula calibrated to match Chess.com results:
        accuracy = 103.167 * exp(-0.0064 * ACPL) - 3.167

    Calibrated against Chess.com game analysis:
        - ACPL 22 → 86.7% accuracy
        - ACPL 32 → 80.4% accuracy

    Args:
        acpl: Average centipawn loss

    Returns:
        Accuracy percentage (0-100)

    Examples:
        >>> calculate_accuracy(0)
        100.0  # Perfect play
        >>> calculate_accuracy(10)
        ~93.8
        >>> calculate_accuracy(20)
        ~88.2
        >>> calculate_accuracy(30)
        ~82.9
        >>> calculate_accuracy(50)
        ~72.9
    """
    if acpl < 0:
        acpl = 0

    # Exponential formula calibrated to Chess.com
    # Coefficient 0.0064 calibrated to match: ACPL 32 → 80.4%, ACPL 22 → 86.7%
    accuracy = 103.167 * math.exp(-0.0064 * acpl) - 3.167

    # Clamp to [0, 100] range
    return max(0.0, min(100.0, accuracy))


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
        MoveClassification.GREAT: "indigo",  # NEW: Between brilliant and excellent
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
        MoveClassification.BRILLIANT: "Best move with exceptional tactical or strategic brilliance (!!)",
        MoveClassification.GREAT: "Near-perfect move, extremely close to best (EPL ≤ 0.005)",
        MoveClassification.EXCELLENT: "Nearly perfect move, very small loss (EPL ≤ 0.01)",
        MoveClassification.GOOD: "Solid move with minor deviation from best (EPL ≤ 0.03)",
        MoveClassification.INACCURACY: "Questionable move that reduces advantage (EPL ≤ 0.05)",
        MoveClassification.MISTAKE: "Clear error that worsens position significantly (EPL ≤ 0.12)",
        MoveClassification.BLUNDER: "Severe error that drastically changes evaluation (EPL > 0.12)",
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
        - best_count, brilliant_count, great_count, excellent_count, good_count,
          inaccuracy_count, mistake_count, blunder_count, missed_count, theoretical_count
        - total_moves: Total number of moves (excluding forced and theoretical)
    """
    # Filter out forced and theoretical moves (they don't count toward accuracy)
    # Only "real" player choices should be included in accuracy calculation
    analyzed_indices = [
        i
        for i, cls in enumerate(classifications)
        if cls not in (MoveClassification.FORCED, MoveClassification.THEORETICAL)
    ]

    if not analyzed_indices:
        return {
            "total_epl": 0.0,
            "avg_epl": 0.0,
            "acpl": 0.0,
            "accuracy": 100.0,
            "best_count": 0,
            "brilliant_count": 0,
            "great_count": 0,
            "excellent_count": 0,
            "good_count": 0,
            "inaccuracy_count": 0,
            "mistake_count": 0,
            "blunder_count": 0,
            "missed_count": 0,
            "theoretical_count": 0,
            "total_moves": 0,
        }

    filtered_classifications = [classifications[i] for i in analyzed_indices]
    filtered_epls = [epls[i] for i in analyzed_indices]

    # Calculate total and average EPL
    total_epl = sum(filtered_epls)
    avg_epl = total_epl / len(filtered_epls)

    # Convert average EPL to ACPL (Average Centipawn Loss)
    # EPL is in win probability space (0.0 to 1.0)
    # Need to convert back to centipawns using inverse logistic function
    #
    # Method: For a given avg_epl, find the centipawn value that would produce
    # that EPL when going from 0cp to that value
    #
    # For avg_epl, we need: expected_score(0) - expected_score(X) = avg_epl
    # expected_score(0) = 0.5 (equal position)
    # So: 0.5 - expected_score(X) = avg_epl
    # expected_score(X) = 0.5 - avg_epl
    #
    # Solving for X using inverse logistic: X = -ln((1/p) - 1) / k
    # where p = expected_score(X) = 0.5 - avg_epl

    if avg_epl >= 0.5:
        # Extreme case: entire game lost
        acpl = 500.0  # Cap at 500
    else:
        expected_score_after_loss = 0.5 - avg_epl
        if expected_score_after_loss <= 0.0:
            acpl = 500.0
        else:
            # Inverse logistic: cp = -ln((1/p) - 1) / k
            # Use standard k-constant for ACPL calculation (not the adjusted EPL k-constant)
            try:
                acpl = -math.log((1.0 / expected_score_after_loss) - 1.0) / ACPL_K_CONSTANT
                acpl = abs(acpl)  # Take absolute value (we want magnitude)
            except (ValueError, ZeroDivisionError):
                acpl = 500.0

    # Calculate accuracy from ACPL using Chess.com's formula
    # Chess.com formula: accuracy ≈ 103.1668 * e^(-0.04354 * ACPL) - 3.1669
    # This is an empirical formula based on analysis of Chess.com ratings
    # For simpler calculation, we can use: accuracy ≈ 50 + 50 * (1 - tanh(ACPL/100))
    # OR the widely-accepted formula: accuracy ≈ 99.5 - 99.5 * tanh(ACPL/200)
    #
    # Using a piecewise linear approximation calibrated to match Chess.com:
    # RECALIBRATED (2025) - Adjusted to be ~5% less harsh to align with Chess.com
    # Target accuracy values:
    # - ACPL 0: 99.5%
    # - ACPL 10: 98.0%
    # - ACPL 20: 94.5%
    # - ACPL 50: 82.5%
    # - ACPL 100: 65.0%
    # - ACPL 200: 35.0%

    if acpl < 10:
        # High accuracy range: 99.5% at 0, declining to 98.0% at 10
        # Gentler slope: 0.15 per ACPL (was 0.2)
        accuracy = 99.5 - (acpl * 0.15)
    elif acpl < 20:
        # 98.0% at 10, declining to 94.5% at 20
        # Adjusted slope: 0.35 (was 0.4), baseline: 98.0 (was 97.5)
        accuracy = 98.0 - ((acpl - 10) * 0.35)
    elif acpl < 50:
        # 94.5% at 20, declining to 82.5% at 50
        # Adjusted slope: 0.40 (was 0.45), baseline: 94.5 (was 93.5)
        accuracy = 94.5 - ((acpl - 20) * 0.40)
    elif acpl < 100:
        # 82.5% at 50, declining to 65.0% at 100
        # Adjusted slope: 0.35 (was 0.4), baseline: 82.5 (was 80.0)
        accuracy = 82.5 - ((acpl - 50) * 0.35)
    elif acpl < 200:
        # 65.0% at 100, declining to 35.0% at 200
        # Adjusted slope: 0.30 (was 0.3), baseline: 65.0 (was 60.0)
        accuracy = 65.0 - ((acpl - 100) * 0.30)
    else:
        # Below 35% for ACPL > 200
        # Adjusted baseline: 35.0 (was 30.0)
        accuracy = max(0.0, 35.0 - ((acpl - 200) * 0.15))

    accuracy = max(0.0, min(100.0, accuracy))

    # Count classifications
    # Note: theoretical_count uses ALL classifications (not filtered), since we want
    # to report how many theoretical moves there were even though they don't count toward accuracy
    counts = {
        "best_count": filtered_classifications.count(MoveClassification.BEST),
        "brilliant_count": filtered_classifications.count(MoveClassification.BRILLIANT),
        "great_count": filtered_classifications.count(MoveClassification.GREAT),
        "excellent_count": filtered_classifications.count(MoveClassification.EXCELLENT),
        "good_count": filtered_classifications.count(MoveClassification.GOOD),
        "inaccuracy_count": filtered_classifications.count(MoveClassification.INACCURACY),
        "mistake_count": filtered_classifications.count(MoveClassification.MISTAKE),
        "blunder_count": filtered_classifications.count(MoveClassification.BLUNDER),
        "missed_count": filtered_classifications.count(MoveClassification.MISSED),
        "theoretical_count": classifications.count(MoveClassification.THEORETICAL),  # Count from ALL moves
    }

    return {
        "total_epl": round(total_epl, 3),
        "avg_epl": round(avg_epl, 3),
        "acpl": round(acpl, 2),
        "accuracy": round(accuracy, 2),
        **counts,
        "total_moves": len(filtered_classifications),
    }
