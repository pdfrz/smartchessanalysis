"""
Test harness for EPL calculation validation.

Tests the current implementation against known values and identifies bugs.
"""

import math
import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent / "src"))

from chess_plugin.move_classifier import (
    EPL_K_CONSTANT,
    calculate_expected_score,
    calculate_epl,
    calculate_move_statistics,
    MoveClassification,
)


def test_expected_score_function():
    """Test the logistic function for converting CP to win probability."""
    print("=" * 60)
    print("TEST 1: Expected Score Function (Logistic)")
    print("=" * 60)

    test_cases = [
        (0, 0.5, "Equal position"),
        (100, 0.634, "+1 pawn advantage"),
        (-100, 0.366, "-1 pawn advantage"),
        (300, 0.835, "+3 pawn advantage"),
        (-300, 0.165, "-3 pawn advantage"),
        (50, 0.563, "+0.5 pawn"),
        (-50, 0.437, "-0.5 pawn"),
    ]

    all_passed = True
    for cp, expected, description in test_cases:
        result = calculate_expected_score(cp)
        passed = abs(result - expected) < 0.01
        status = "✅ PASS" if passed else "❌ FAIL"
        print(f"{status} | {description:30s} | {cp:+5d}cp → {result:.4f} (expected {expected:.4f})")
        if not passed:
            all_passed = False

    print()
    return all_passed


def test_epl_calculation():
    """Test EPL calculation for both white and black moves."""
    print("=" * 60)
    print("TEST 2: EPL Calculation (Perspective Handling)")
    print("=" * 60)

    test_cases = [
        # (eval_before, eval_after, side_to_move_is_white, expected_epl, description)
        (50, 50, True, 0.0, "White best move (no loss)"),
        (50, 30, True, 0.0073, "White loses 20cp"),
        (50, 0, True, 0.0184, "White loses 50cp"),
        (50, -50, True, 0.0366, "White loses 100cp"),

        (-50, -80, False, 0.0, "Black best move (improves from -50 to -80)"),
        (-50, -30, False, 0.0073, "Black loses 20cp (from -50 to -30)"),
        (-50, 0, False, 0.0184, "Black loses 50cp (from -50 to 0)"),
        (-50, 50, False, 0.0366, "Black loses 100cp (from -50 to +50)"),

        (0, 0, True, 0.0, "Equal position, best move"),
        (100, 100, True, 0.0, "Winning position, best move"),
        (-100, -100, False, 0.0, "Losing position, best move (from black's POV)"),
    ]

    all_passed = True
    for eval_before, eval_after, side_white, expected_epl, description in test_cases:
        result = calculate_epl(eval_before, eval_after, side_white)
        # Allow 10% tolerance
        passed = abs(result - expected_epl) < 0.002
        status = "✅ PASS" if passed else "❌ FAIL"
        player = "White" if side_white else "Black"
        print(f"{status} | {description:45s}")
        print(f"       {player} to move | {eval_before:+4d}cp → {eval_after:+4d}cp | EPL={result:.4f} (expected {expected_epl:.4f})")
        if not passed:
            all_passed = False

    print()
    return all_passed


def test_acpl_calculation_bug():
    """Test ACPL calculation - THIS SHOULD REVEAL THE BUG."""
    print("=" * 60)
    print("TEST 3: ACPL Calculation (BUG DETECTION)")
    print("=" * 60)

    # Simulate a simple 2-move sequence
    # Move 1: Position goes from +100cp → +90cp (White loses 10cp)
    # Move 2: Position goes from +90cp → +80cp (White loses 10cp)
    # Expected ACPL: 10cp

    moves = [
        MoveClassification.GOOD,
        MoveClassification.GOOD,
    ]

    # Calculate EPL for each move
    epl1 = calculate_epl(100, 90, True)  # White loses 10cp
    epl2 = calculate_epl(90, 80, True)   # White loses 10cp

    epls = [epl1, epl2]
    avg_epl = sum(epls) / len(epls)

    print(f"Move 1: +100cp → +90cp, EPL = {epl1:.6f}")
    print(f"Move 2: +90cp → +80cp, EPL = {epl2:.6f}")
    print(f"Average EPL: {avg_epl:.6f}")
    print()

    # Calculate statistics using current implementation
    stats = calculate_move_statistics(moves, epls)

    print(f"Current Implementation Results:")
    print(f"  ACPL: {stats['acpl']:.2f} cp")
    print(f"  Accuracy: {stats['accuracy']:.2f}%")
    print()

    # Expected values
    expected_acpl = 10.0  # Each move lost 10cp
    expected_accuracy = 97.5  # ~97-98% for ACPL = 10

    acpl_passed = abs(stats['acpl'] - expected_acpl) < 5.0
    accuracy_passed = abs(stats['accuracy'] - expected_accuracy) < 5.0

    print(f"Expected Results:")
    print(f"  ACPL: ~{expected_acpl:.2f} cp")
    print(f"  Accuracy: ~{expected_accuracy:.2f}%")
    print()

    if acpl_passed and accuracy_passed:
        print("✅ PASS: ACPL calculation is CORRECT")
        return True
    else:
        print("❌ FAIL: ACPL calculation has BUG")
        print()
        print("BUG ANALYSIS:")
        print(f"  ACPL Error: {stats['acpl'] - expected_acpl:+.2f} cp ({((stats['acpl'] - expected_acpl) / expected_acpl * 100):.1f}% deviation)")
        print(f"  Accuracy Error: {stats['accuracy'] - expected_accuracy:+.2f}% points")
        print()
        print("ROOT CAUSE:")
        print("  The ACPL inverse function assumes all EPL is from an equal")
        print("  position (0cp baseline), which is INCORRECT for real games.")
        print()
        return False


def test_acpl_inverse_function():
    """Test the mathematical validity of EPL → ACPL conversion."""
    print("=" * 60)
    print("TEST 4: EPL → ACPL → EPL Round-Trip Validation")
    print("=" * 60)

    # Test: If we lose X centipawns from 0cp, can we recover X from EPL?

    test_cases = [
        (10, "Small loss"),
        (20, "Moderate loss"),
        (50, "Large loss"),
        (100, "Very large loss"),
    ]

    all_passed = True
    for cp_loss, description in test_cases:
        # Calculate EPL from going from 0cp to -cp_loss
        epl = calculate_epl(0, -cp_loss, True)

        # Current inverse calculation (from move_classifier.py)
        if epl >= 0.5:
            acpl = 500.0
        else:
            expected_score_after_loss = 0.5 - epl
            if expected_score_after_loss <= 0.0:
                acpl = 500.0
            else:
                try:
                    acpl = -math.log((1.0 / expected_score_after_loss) - 1.0) / EPL_K_CONSTANT
                    acpl = abs(acpl)
                except (ValueError, ZeroDivisionError):
                    acpl = 500.0

        error = abs(acpl - cp_loss)
        passed = error < cp_loss * 0.1  # Allow 10% error

        status = "✅ PASS" if passed else "❌ FAIL"
        print(f"{status} | {description:20s} | Lost {cp_loss}cp → EPL={epl:.6f} → ACPL={acpl:.2f}cp (error: {error:.2f}cp)")
        if not passed:
            all_passed = False

    print()
    return all_passed


def test_winner_vs_loser_accuracy():
    """Test that winners have >= accuracy than losers."""
    print("=" * 60)
    print("TEST 5: Winner vs Loser Accuracy Comparison")
    print("=" * 60)

    # Simulate a game where White wins
    # White plays well (low EPL), Black makes mistakes (higher EPL)

    white_moves = [
        MoveClassification.EXCELLENT,
        MoveClassification.GOOD,
        MoveClassification.EXCELLENT,
        MoveClassification.BEST,
    ]
    white_epls = [0.01, 0.025, 0.015, 0.0]

    black_moves = [
        MoveClassification.GOOD,
        MoveClassification.INACCURACY,
        MoveClassification.MISTAKE,
        MoveClassification.BLUNDER,
    ]
    black_epls = [0.025, 0.05, 0.10, 0.20]

    white_stats = calculate_move_statistics(white_moves, white_epls)
    black_stats = calculate_move_statistics(black_moves, black_epls)

    print(f"White (Winner):")
    print(f"  Avg EPL: {white_stats['avg_epl']:.4f}")
    print(f"  ACPL: {white_stats['acpl']:.2f} cp")
    print(f"  Accuracy: {white_stats['accuracy']:.2f}%")
    print()

    print(f"Black (Loser):")
    print(f"  Avg EPL: {black_stats['avg_epl']:.4f}")
    print(f"  ACPL: {black_stats['acpl']:.2f} cp")
    print(f"  Accuracy: {black_stats['accuracy']:.2f}%")
    print()

    passed = white_stats['accuracy'] >= black_stats['accuracy']
    status = "✅ PASS" if passed else "❌ FAIL"

    print(f"{status} | Winner accuracy ({white_stats['accuracy']:.2f}%) >= Loser accuracy ({black_stats['accuracy']:.2f}%)")
    print()

    if not passed:
        print("BUG CONFIRMED: Winner has LOWER accuracy than loser!")
        print("This indicates the ACPL/accuracy calculation is broken.")
        print()

    return passed


def main():
    print("\n")
    print("█" * 60)
    print("  EPL CALCULATION VALIDATION TEST SUITE")
    print("█" * 60)
    print()

    results = []

    results.append(("Expected Score Function", test_expected_score_function()))
    results.append(("EPL Calculation", test_epl_calculation()))
    results.append(("ACPL Calculation", test_acpl_calculation_bug()))
    results.append(("EPL→ACPL Round-Trip", test_acpl_inverse_function()))
    results.append(("Winner vs Loser Accuracy", test_winner_vs_loser_accuracy()))

    print("=" * 60)
    print("FINAL RESULTS")
    print("=" * 60)

    all_passed = True
    for test_name, passed in results:
        status = "✅ PASS" if passed else "❌ FAIL"
        print(f"{status} | {test_name}")
        if not passed:
            all_passed = False

    print()
    if all_passed:
        print("🎉 ALL TESTS PASSED - System is working correctly!")
    else:
        print("⚠️  BUGS DETECTED - See failed tests above")

    print()


if __name__ == "__main__":
    main()
