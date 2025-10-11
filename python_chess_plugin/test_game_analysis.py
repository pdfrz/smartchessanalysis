"""
Test script for game analysis functionality.

Run this to verify that the game analysis backend works correctly.
"""

import asyncio
import json
import logging
import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent / "src"))

from chess_plugin.engine_manager import EngineManager
from chess_plugin.game_analyzer import GameAnalyzer
from chess_plugin.models import EngineConfig

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] %(levelname)s [%(name)s] %(message)s",
)

logger = logging.getLogger(__name__)


# Sample game PGN (Scholar's Mate example)
SAMPLE_PGN = """[Event "Test Game"]
[Site "?"]
[Date "2025.01.11"]
[Round "?"]
[White "Player1"]
[Black "Player2"]
[Result "1-0"]

1. e4 e5 2. Bc4 Nc6 3. Qh5 Nf6 4. Qxf7# 1-0
"""

# Slightly longer game with some mistakes
LONGER_GAME_PGN = """[Event "Casual Game"]
[Site "?"]
[Date "2025.01.11"]
[Round "?"]
[White "Alice"]
[Black "Bob"]
[Result "1-0"]

1. e4 e5 2. Nf3 Nc6 3. Bc4 Bc5 4. c3 Nf6 5. d4 exd4 6. cxd4 Bb4+
7. Bd2 Bxd2+ 8. Nbxd2 d5 9. exd5 Nxd5 10. Qb3 Nce7 11. O-O O-O
12. Rfe1 c6 13. a4 Kh8 14. a5 a6 15. Ne5 Ng6 16. Nxg6+ hxg6
17. Re5 Nf6 18. Rae1 Be6 19. Bxe6 fxe6 20. Rxe6 Qd5 21. Qxd5 Nxd5
22. R1e5 Nf4 23. Re7 Rf7 24. Rxf7 1-0
"""


async def test_game_analysis():
    """Test the game analysis functionality."""
    logger.info("=" * 60)
    logger.info("Starting Game Analysis Test")
    logger.info("=" * 60)

    # Initialize engine manager
    engine_manager = EngineManager()

    try:
        # Configure Stockfish
        stockfish_path = (
            Path(__file__).parent
            / "stockfish-windows-x86-64-avx2"
            / "stockfish"
            / "stockfish-windows-x86-64-avx2.exe"
        )

        if not stockfish_path.exists():
            logger.error(f"Stockfish not found at: {stockfish_path}")
            logger.error("Please place Stockfish in the expected location")
            return

        logger.info(f"Loading Stockfish from: {stockfish_path}")

        stockfish_config = EngineConfig(
            path=str(stockfish_path),
            name="Stockfish 17",
            options={"Threads": "4", "Hash": "1024"},
        )

        await engine_manager.load_engine("stockfish", stockfish_config)
        logger.info("✓ Stockfish loaded successfully")

        # Initialize game analyzer
        game_analyzer = GameAnalyzer(
            engine_manager=engine_manager, stockfish_name="stockfish"
        )

        # Test 1: Analyze short game (Scholar's Mate)
        logger.info("\n" + "=" * 60)
        logger.info("Test 1: Analyzing Scholar's Mate (4 moves)")
        logger.info("=" * 60)

        analysis1 = await game_analyzer.analyze_pgn(
            pgn_string=SAMPLE_PGN, mode="fast", include_leela=False
        )

        print("\n📊 Game Analysis Results - Scholar's Mate:")
        print(f"   Total moves analyzed: {len(analysis1.moves)}")
        print(f"   Result: {analysis1.result}")
        print(f"\n   White Statistics:")
        print(f"      - ACPL: {analysis1.white_stats.acpl}")
        print(f"      - Accuracy: {analysis1.white_stats.accuracy}%")
        print(f"      - Excellent moves: {analysis1.white_stats.excellent_count}")
        print(f"      - Good moves: {analysis1.white_stats.good_count}")
        print(f"      - Inaccuracies: {analysis1.white_stats.inaccuracy_count}")
        print(f"      - Mistakes: {analysis1.white_stats.mistake_count}")
        print(f"      - Blunders: {analysis1.white_stats.blunder_count}")

        print(f"\n   Black Statistics:")
        print(f"      - ACPL: {analysis1.black_stats.acpl}")
        print(f"      - Accuracy: {analysis1.black_stats.accuracy}%")
        print(f"      - Excellent moves: {analysis1.black_stats.excellent_count}")
        print(f"      - Good moves: {analysis1.black_stats.good_count}")
        print(f"      - Inaccuracies: {analysis1.black_stats.inaccuracy_count}")
        print(f"      - Mistakes: {analysis1.black_stats.mistake_count}")
        print(f"      - Blunders: {analysis1.black_stats.blunder_count}")

        if analysis1.turning_points:
            print(f"\n   Turning points at moves: {analysis1.turning_points}")

        print(f"\n   Strategic summary:")
        print(f"      {analysis1.strategic_summary}")

        # Show move-by-move
        print(f"\n   Move-by-Move Analysis:")
        for move in analysis1.moves:
            symbol = move.symbol.value if move.symbol.value else ""
            print(
                f"      Move {move.move_number} ({move.player}): "
                f"{move.move_san}{symbol} | "
                f"CP Loss: {move.centipawn_loss} | "
                f"Class: {move.classification.value} | "
                f"Eval: {move.eval_after}"
            )

        # Test 2: Analyze longer game
        logger.info("\n" + "=" * 60)
        logger.info("Test 2: Analyzing Longer Game (24 moves)")
        logger.info("=" * 60)

        analysis2 = await game_analyzer.analyze_pgn(
            pgn_string=LONGER_GAME_PGN, mode="fast", include_leela=False
        )

        print("\n📊 Game Analysis Results - Longer Game:")
        print(f"   Total moves analyzed: {len(analysis2.moves)}")
        print(f"   Result: {analysis2.result}")
        print(f"\n   White - Alice:")
        print(f"      ACPL: {analysis2.white_stats.acpl} | Accuracy: {analysis2.white_stats.accuracy}%")
        print(
            f"      Blunders: {analysis2.white_stats.blunder_count} | "
            f"Mistakes: {analysis2.white_stats.mistake_count} | "
            f"Inaccuracies: {analysis2.white_stats.inaccuracy_count}"
        )

        print(f"\n   Black - Bob:")
        print(f"      ACPL: {analysis2.black_stats.acpl} | Accuracy: {analysis2.black_stats.accuracy}%")
        print(
            f"      Blunders: {analysis2.black_stats.blunder_count} | "
            f"Mistakes: {analysis2.black_stats.mistake_count} | "
            f"Inaccuracies: {analysis2.black_stats.inaccuracy_count}"
        )

        if analysis2.turning_points:
            print(f"\n   Turning points at moves: {analysis2.turning_points}")

        print(f"\n   Strategic summary:")
        print(f"      {analysis2.strategic_summary}")

        # Test 3: Export to JSON
        logger.info("\n" + "=" * 60)
        logger.info("Test 3: JSON Serialization")
        logger.info("=" * 60)

        json_output = json.dumps(analysis2.to_dict(), indent=2)
        print(f"\n✓ Successfully serialized to JSON ({len(json_output)} characters)")
        print(f"   First 500 characters:")
        print(f"   {json_output[:500]}...")

        logger.info("\n" + "=" * 60)
        logger.info("✅ All Tests Passed!")
        logger.info("=" * 60)

    except Exception as e:
        logger.error(f"❌ Test failed: {e}", exc_info=True)
        raise

    finally:
        # Cleanup
        await engine_manager.shutdown_all()
        logger.info("✓ Engines shut down")


if __name__ == "__main__":
    asyncio.run(test_game_analysis())
