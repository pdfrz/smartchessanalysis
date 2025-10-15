"""
Test script for EPL-based move classification system.

Tests the accuracy of Expected Points Lost calculation, move classification,
and Brilliant/Missed move detection.
"""

import sys
from pathlib import Path

# Add src directory to path
sys.path.insert(0, str(Path(__file__).parent / "src"))

from chess_plugin.move_classifier import (
    MoveClassification,
    MoveSymbol,
    TacticalFeatures,
    calculate_expected_score,
    calculate_epl,
    classify_move,
    detect_brilliant_move,
    detect_missed_opportunity,
    get_classification_color,
    get_classification_description,
)


def test_expected_score():
    """Test expected score calculation."""
    print("=" * 70)
    print("TEST 1: Expected Score Calculation")
    print("=" * 70)

    test_cases = [
        (0, 0.5, "Equal position"),
        (100, 0.63, "1 pawn advantage"),
        (300, 0.83, "3 pawn advantage"),
        (-100, 0.37, "1 pawn disadvantage"),
        (-300, 0.17, "3 pawn disadvantage"),
    ]

    all_passed = True
    for cp, expected, description in test_cases:
        result = calculate_expected_score(cp)
        passed = abs(result - expected) < 0.02  # Allow 2% tolerance
        status = "✅ PASS" if passed else "❌ FAIL"
        print(f"{status} | {description:25} | CP: {cp:4d} | Expected: {expected:.2f} | Got: {result:.3f}")
        if not passed:
            all_passed = False

    print(f"\n{'✅ All tests passed!' if all_passed else '❌ Some tests failed!'}\n")
    return all_passed


def test_epl_calculation():
    """Test EPL calculation."""
    print("=" * 70)
    print("TEST 2: EPL (Expected Points Lost) Calculation")
    print("=" * 70)

    test_cases = [
        # (eval_before, eval_after, is_white, expected_epl, description)
        (50, 50, True, 0.0, "Best move (no loss)"),
        (50, 30, True, 0.025, "Lost 20cp (Excellent)"),
        (50, 0, True, 0.063, "Lost 50cp (Inaccuracy)"),
        (50, -100, True, 0.19, "Lost 150cp (Mistake)"),
        (50, -300, True, 0.35, "Lost 350cp (Blunder)"),
        (-50, -50, False, 0.0, "Best move for black"),
        (-50, -30, False, 0.025, "Black lost 20cp"),
    ]

    all_passed = True
    for eval_before, eval_after, is_white, expected_epl, description in test_cases:
        result = calculate_epl(eval_before, eval_after, is_white)
        passed = abs(result - expected_epl) < 0.02  # Allow 2% tolerance
        status = "✅ PASS" if passed else "❌ FAIL"
        player = "White" if is_white else "Black"
        print(f"{status} | {description:30} | {player} | Before: {eval_before:4d} | After: {eval_after:4d} | Expected EPL: {expected_epl:.3f} | Got: {result:.3f}")
        if not passed:
            all_passed = False

    print(f"\n{'✅ All tests passed!' if all_passed else '❌ Some tests failed!'}\n")
    return all_passed


def test_move_classification():
    """Test move classification based on EPL."""
    print("=" * 70)
    print("TEST 3: Move Classification by EPL")
    print("=" * 70)

    test_cases = [
        # (epl, expected_classification, expected_symbol, description)
        (0.000, MoveClassification.BEST, MoveSymbol.NONE, "Exact engine move"),
        (0.010, MoveClassification.EXCELLENT, MoveSymbol.GOOD, "Near-perfect move"),
        (0.030, MoveClassification.GOOD, MoveSymbol.NONE, "Solid move"),
        (0.070, MoveClassification.INACCURACY, MoveSymbol.DUBIOUS, "Questionable move"),
        (0.150, MoveClassification.MISTAKE, MoveSymbol.MISTAKE, "Clear mistake"),
        (0.300, MoveClassification.BLUNDER, MoveSymbol.BLUNDER, "Severe blunder"),
    ]

    all_passed = True
    for epl, expected_class, expected_symbol, description in test_cases:
        classification, symbol = classify_move(epl)
        passed = classification == expected_class and symbol == expected_symbol
        status = "✅ PASS" if passed else "❌ FAIL"
        color = get_classification_color(classification)
        print(f"{status} | EPL: {epl:.3f} | {description:25} | Class: {classification.value:12} | Symbol: {symbol.value:2} | Color: {color}")
        if not passed:
            print(f"      Expected: {expected_class.value} {expected_symbol.value}")
            all_passed = False

    print(f"\n{'✅ All tests passed!' if all_passed else '❌ Some tests failed!'}\n")
    return all_passed


def test_brilliant_detection():
    """Test Brilliant move detection."""
    print("=" * 70)
    print("TEST 4: Brilliant Move Detection")
    print("=" * 70)

    test_cases = [
        # (epl, tactical_features, alternatives, expected_brilliant, description)
        (
            0.0,
            TacticalFeatures(is_sacrifice=True, is_forcing=False, is_quiet=False, material_delta=-300, eval_swing=150),
            [("e4e5", 0.0), ("d2d4", 0.20)],
            True,
            "Queen sacrifice with advantage"
        ),
        (
            0.005,
            TacticalFeatures(is_sacrifice=False, is_forcing=True, is_quiet=False, material_delta=0, eval_swing=250),
            [("b5b6", 0.005), ("a1a2", 0.15)],
            True,
            "Forcing move with huge eval swing"
        ),
        (
            0.0,
            TacticalFeatures(is_sacrifice=False, is_forcing=False, is_quiet=True, material_delta=0, eval_swing=80),
            [("g1f3", 0.0), ("e2e4", 0.03)],
            True,
            "Quiet brilliant positional move"
        ),
        (
            0.05,
            TacticalFeatures(is_sacrifice=True, is_forcing=True, is_quiet=False, material_delta=-500, eval_swing=100),
            None,
            False,
            "Sacrifice but not best move (EPL too high)"
        ),
    ]

    all_passed = True
    for epl, features, alternatives, expected, description in test_cases:
        is_brilliant, reason = detect_brilliant_move(epl, features, alternatives)
        passed = is_brilliant == expected
        status = "✅ PASS" if passed else "❌ FAIL"
        print(f"{status} | {description:40} | Brilliant: {is_brilliant}")
        if is_brilliant:
            print(f"      Reason: {reason}")
        if not passed:
            print(f"      Expected brilliant: {expected}")
            all_passed = False

    print(f"\n{'✅ All tests passed!' if all_passed else '❌ Some tests failed!'}\n")
    return all_passed


def test_missed_detection():
    """Test Missed opportunity detection."""
    print("=" * 70)
    print("TEST 5: Missed Opportunity Detection")
    print("=" * 70)

    test_cases = [
        # (played_move, played_epl, alternatives, expected_missed, description)
        (
            "e2e4",
            0.25,
            [("d2d4", 0.0), ("g1f3", 0.01), ("e2e4", 0.25)],
            True,
            "Played 4th best move with high EPL"
        ),
        (
            "g1f3",
            0.01,
            [("d2d4", 0.0), ("g1f3", 0.01), ("e2e4", 0.05)],
            False,
            "Played 2nd best move (acceptable)"
        ),
        (
            "d2d4",
            0.0,
            [("d2d4", 0.0), ("g1f3", 0.02), ("e2e4", 0.03)],
            False,
            "Played best move"
        ),
    ]

    all_passed = True
    for played, played_epl, alternatives, expected, description in test_cases:
        is_missed, best_move, best_epl = detect_missed_opportunity(
            played, played_epl, alternatives, threshold=0.15
        )
        passed = is_missed == expected
        status = "✅ PASS" if passed else "❌ FAIL"
        print(f"{status} | {description:45} | Missed: {is_missed}")
        if is_missed:
            print(f"      Best alternative: {best_move} (EPL: {best_epl:.3f})")
        if not passed:
            print(f"      Expected missed: {expected}")
            all_passed = False

    print(f"\n{'✅ All tests passed!' if all_passed else '❌ Some tests failed!'}\n")
    return all_passed


def test_classification_ranges():
    """Test all classification tier boundaries."""
    print("=" * 70)
    print("TEST 6: Classification Tier Boundaries")
    print("=" * 70)

    # Test boundary values
    boundaries = [
        (0.000, MoveClassification.BEST, "Best"),
        (0.001, MoveClassification.EXCELLENT, "Excellent (lower bound)"),
        (0.020, MoveClassification.EXCELLENT, "Excellent (upper bound)"),
        (0.021, MoveClassification.GOOD, "Good (lower bound)"),
        (0.050, MoveClassification.GOOD, "Good (upper bound)"),
        (0.051, MoveClassification.INACCURACY, "Inaccuracy (lower bound)"),
        (0.100, MoveClassification.INACCURACY, "Inaccuracy (upper bound)"),
        (0.101, MoveClassification.MISTAKE, "Mistake (lower bound)"),
        (0.200, MoveClassification.MISTAKE, "Mistake (upper bound)"),
        (0.201, MoveClassification.BLUNDER, "Blunder (lower bound)"),
        (0.500, MoveClassification.BLUNDER, "Blunder"),
        (1.000, MoveClassification.BLUNDER, "Blunder (maximum)"),
    ]

    all_passed = True
    for epl, expected_class, description in boundaries:
        classification, _ = classify_move(epl)
        passed = classification == expected_class
        status = "✅ PASS" if passed else "❌ FAIL"
        print(f"{status} | EPL: {epl:.3f} | {description:30} | Got: {classification.value:12} | Expected: {expected_class.value}")
        if not passed:
            all_passed = False

    print(f"\n{'✅ All tests passed!' if all_passed else '❌ Some tests failed!'}\n")
    return all_passed


def main():
    """Run all tests."""
    print("\n" + "=" * 70)
    print("EPL-BASED MOVE CLASSIFICATION SYSTEM - TEST SUITE")
    print("=" * 70 + "\n")

    results = []
    results.append(("Expected Score Calculation", test_expected_score()))
    results.append(("EPL Calculation", test_epl_calculation()))
    results.append(("Move Classification", test_move_classification()))
    results.append(("Brilliant Move Detection", test_brilliant_detection()))
    results.append(("Missed Opportunity Detection", test_missed_detection()))
    results.append(("Classification Boundaries", test_classification_ranges()))

    # Summary
    print("=" * 70)
    print("FINAL SUMMARY")
    print("=" * 70)

    for test_name, passed in results:
        status = "✅ PASS" if passed else "❌ FAIL"
        print(f"{status} | {test_name}")

    total_passed = sum(passed for _, passed in results)
    total_tests = len(results)

    print("\n" + "=" * 70)
    print(f"TOTAL: {total_passed}/{total_tests} test suites passed")
    print("=" * 70 + "\n")

    if total_passed == total_tests:
        print("🎉 All tests passed! EPL classification system is working correctly.\n")
        return 0
    else:
        print("⚠️  Some tests failed. Please review the output above.\n")
        return 1


if __name__ == "__main__":
    exit(main())
