"""
Test script to validate fixes for Issues #1, #2, and #3 using the example game.

This script analyzes the example game from the task description and compares
results against Chess.com expected values.

Expected Results (Chess.com):
- White: accuracy=84.5%, best=10, excellent=8, good=6, theoretical=3, inaccuracies=2, mistakes=2, missed=1
- Black: accuracy=78.1%, best=12, excellent=3, good=6, theoretical=3, inaccuracies=3, mistakes=2, missed=2
"""

import asyncio
import json
import logging
import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent / "python_chess_plugin" / "src"))

from chess_plugin.engine_manager import EngineManager
from chess_plugin.game_analyzer import GameAnalyzer
from chess_plugin.models import EngineConfig

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] %(levelname)s [%(name)s] %(message)s",
)

logger = logging.getLogger(__name__)

# Example game from task description
EXAMPLE_GAME_PGN = """[Event "Live Chess"]
[Site "Chess.com"]
[Date "2025.11.16"]
[Round "-"]
[White "capybaras_vacation"]
[Black "DANH_BABE"]
[Result "1-0"]
[WhiteElo "1416"]
[BlackElo "1367"]
[TimeControl "600"]

1. d4 e5 2. dxe5 Nc6 3. Nf3 Qe7 4. Nc3 Nxe5 5. Nxe5 Qxe5 6. g3 Bb4 7. Bd2 Nf6 8. Bg2 O-O 9. O-O h6 10. a3 Bxc3 11. Bxc3 Qe6 12. e3 d6 13. Qe2 c6 14. Rfd1 d5 15. Bb4 Re8 16. Rac1 a5 17. Bc5 Ne4 18. Bxe4 Qxe4 19. Rd4 Qe5 20. Rf4 Bh3 21. Bd4 Qe6 22. c3 Rac8 23. b4 b6 24. Bxb6 c5 25. Bxc5 Qc6 26. Qf3 axb4 27. axb4 Qa4 28. g4 Qa3 29. Rd1 Qb3 30. Rfd4 Bxg4 31. Qxg4 Qxc3 32. Rxd5 1-0
"""

# Chess.com expected values
EXPECTED_WHITE = {
    "accuracy": 84.5,
    "best": 10,
    "excellent": 8,
    "good": 6,
    "theoretical": 3,
    "inaccuracies": 2,
    "mistakes": 2,
    "missed": 1,
    "blunders": 0,
}

EXPECTED_BLACK = {
    "accuracy": 78.1,
    "best": 12,
    "excellent": 3,
    "good": 6,
    "theoretical": 3,
    "inaccuracies": 3,
    "mistakes": 2,
    "missed": 2,
    "blunders": 0,
}


def compare_results(player_name, actual_stats, expected_values):
    """Compare actual results with expected Chess.com values."""
    print(f"\n   {player_name} Statistics Comparison:")
    print(f"   {'Metric':<15} {'Expected':<12} {'Actual':<12} {'Diff':<12} {'Status'}")
    print(f"   {'-'*60}")

    differences = {}
    all_good = True

    # Accuracy comparison
    expected_acc = expected_values["accuracy"]
    actual_acc = actual_stats.accuracy
    diff_acc = actual_acc - expected_acc
    status = "✅" if abs(diff_acc) <= 3.0 else ("⚠️" if abs(diff_acc) <= 5.0 else "❌")
    print(f"   {'Accuracy':<15} {expected_acc:<12.1f} {actual_acc:<12.1f} {diff_acc:+12.1f} {status}")
    differences["accuracy"] = diff_acc
    if abs(diff_acc) > 3.0:
        all_good = False

    # Move count comparisons
    metrics = [
        ("best", actual_stats.best_count),
        ("excellent", actual_stats.excellent_count),
        ("good", actual_stats.good_count),
        ("theoretical", actual_stats.theoretical_count),
        ("inaccuracies", actual_stats.inaccuracy_count),
        ("mistakes", actual_stats.mistake_count),
        ("missed", actual_stats.missed_count),
        ("blunders", actual_stats.blunder_count),
    ]

    for metric_name, actual_value in metrics:
        expected_value = expected_values.get(metric_name, 0)
        diff = actual_value - expected_value
        # Allow ±1 difference for move counts
        status = "✅" if abs(diff) <= 1 else ("⚠️" if abs(diff) <= 2 else "❌")
        print(f"   {metric_name.capitalize():<15} {expected_value:<12} {actual_value:<12} {diff:+12} {status}")
        differences[metric_name] = diff
        if abs(diff) > 1:
            all_good = False

    return all_good, differences


async def test_example_game():
    """Test the fixes with the example game."""
    logger.info("=" * 70)
    logger.info("Testing Fixes for Issues #1, #2, #3 with Example Game")
    logger.info("=" * 70)

    # Initialize engine manager
    engine_manager = EngineManager()

    try:
        # Try to find Stockfish - check multiple common locations
        possible_stockfish_paths = [
            Path(__file__).parent / "python_chess_plugin" / "stockfish-windows-x86-64-avx2" / "stockfish" / "stockfish-windows-x86-64-avx2.exe",
            Path(__file__).parent / "stockfish" / "stockfish.exe",
            Path(__file__).parent / "stockfish",
            Path("/usr/bin/stockfish"),
            Path("/usr/local/bin/stockfish"),
        ]

        stockfish_path = None
        for path in possible_stockfish_paths:
            if path.exists():
                stockfish_path = path
                break

        if not stockfish_path:
            logger.error("❌ Stockfish not found!")
            logger.error("   Checked locations:")
            for path in possible_stockfish_paths:
                logger.error(f"      - {path}")
            logger.error("\n   Please install Stockfish and update the path in this script.")
            logger.error("   You can download Stockfish from: https://stockfishchess.org/download/")
            return

        logger.info(f"✓ Found Stockfish at: {stockfish_path}")

        # Configure Stockfish
        stockfish_config = EngineConfig(
            path=str(stockfish_path),
            name="Stockfish",
            options={"Threads": "4", "Hash": "1024"},
        )

        await engine_manager.load_engine("stockfish", stockfish_config)
        logger.info("✓ Stockfish loaded successfully")

        # Initialize game analyzer (Stockfish only for faster testing)
        game_analyzer = GameAnalyzer(
            engine_manager=engine_manager,
            stockfish_name="stockfish",
            leela_name=None,  # Skip Leela for faster testing
        )

        # Analyze the example game
        logger.info("\n" + "=" * 70)
        logger.info("Analyzing Example Game (32 moves)")
        logger.info("=" * 70)

        analysis = await game_analyzer.analyze_pgn(
            pgn_string=EXAMPLE_GAME_PGN,
            mode="balanced",  # Use balanced mode for accurate results
            include_leela=False,  # Skip Leela for speed
        )

        print("\n" + "=" * 70)
        print("📊 ANALYSIS RESULTS")
        print("=" * 70)

        print(f"\n   Total moves analyzed: {len(analysis.moves)}")
        print(f"   Game result: {analysis.result}")

        # White statistics
        white_good, white_diffs = compare_results("WHITE", analysis.white_stats, EXPECTED_WHITE)

        # Black statistics
        black_good, black_diffs = compare_results("BLACK", analysis.black_stats, EXPECTED_BLACK)

        # Overall assessment
        print("\n" + "=" * 70)
        print("🎯 OVERALL ASSESSMENT")
        print("=" * 70)

        if white_good and black_good:
            print("\n   ✅ SUCCESS! Results closely match Chess.com values.")
            print("   All fixes appear to be working correctly.")
        elif white_good or black_good:
            print("\n   ⚠️  PARTIAL SUCCESS - Some discrepancies remain.")
            if not white_good:
                print("   White statistics need adjustment.")
            if not black_good:
                print("   Black statistics need adjustment.")
        else:
            print("\n   ❌ SIGNIFICANT DISCREPANCIES - Further tuning needed.")

        # Detailed move breakdown for first few moves
        print("\n" + "=" * 70)
        print("📋 FIRST 10 MOVES BREAKDOWN (for verification)")
        print("=" * 70)

        for i, move in enumerate(analysis.moves[:10]):
            symbol = move.symbol.value if move.symbol.value else ""
            print(
                f"\n   Move {move.move_number}. {move.move_san}{symbol} ({move.player})"
            )
            print(f"      Classification: {move.classification.value}")
            print(f"      EPL: {move.epl:.4f}")
            print(f"      Eval: {move.eval_before.value or 0:+d}cp → {move.eval_after.value or 0:+d}cp")
            if move.is_theoretical:
                print(f"      ✓ Theoretical move (from opening book)")
            if move.best_move_san and move.best_move_san != move.move_san:
                print(f"      Best was: {move.best_move_san}")

        # Export to JSON for further analysis
        output_file = Path(__file__).parent / "example_game_analysis_results.json"
        with open(output_file, "w") as f:
            json.dump(analysis.to_dict(), f, indent=2)
        print(f"\n   ✓ Full analysis saved to: {output_file}")

        print("\n" + "=" * 70)
        logger.info("✅ Test Complete!")
        print("=" * 70)

    except Exception as e:
        logger.error(f"❌ Test failed: {e}", exc_info=True)
        raise

    finally:
        # Cleanup
        await engine_manager.shutdown_all()
        logger.info("✓ Engines shut down")


if __name__ == "__main__":
    asyncio.run(test_example_game())
