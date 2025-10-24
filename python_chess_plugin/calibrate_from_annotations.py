"""
Calibrate EPL thresholds based on Chess.com annotated games.

This script analyzes the NAG-annotated moves from Magnus Carlsen games
to determine optimal EPL thresholds that match Chess.com's classification system.
"""

import asyncio
import io
import logging
import re
from collections import defaultdict
from pathlib import Path

import chess
import chess.pgn
import chess.engine

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(message)s')
logger = logging.getLogger(__name__)


# NAG symbol mapping
NAG_MAPPING = {
    1: "good",          # ! - Good move
    2: "mistake",       # ? - Mistake
    3: "brilliant",     # !! - Brilliant move
    4: "blunder",       # ?? - Blunder
    6: "inaccuracy",    # ?! - Dubious/Inaccuracy
    9: "best",          # Special (best/interesting in Magnus games)
}


async def analyze_annotated_positions(pgn_file: str, stockfish_path: str, depth: int = 20):
    """
    Analyze all NAG-annotated positions from the benchmark file.

    Returns a dictionary: {nag_type: [(epl, eval_before, eval_after, move_san), ...]}
    """
    logger.info("=" * 80)
    logger.info("EPL CALIBRATION FROM CHESS.COM ANNOTATIONS")
    logger.info("=" * 80)
    logger.info(f"\nConfiguration:")
    logger.info(f"  - Stockfish depth: {depth}")
    logger.info(f"  - PGN file: {pgn_file}")
    logger.info(f"  - Stockfish: {stockfish_path}\n")

    # Parse PGN file
    with open(pgn_file, 'r', encoding='utf-8') as f:
        content = f.read()

    # Split games
    game_texts = re.split(r'\n\n\[Event', content)
    games = []

    for idx, game_text in enumerate(game_texts):
        if not game_text.strip():
            continue
        if idx > 0:
            game_text = '[Event' + game_text

        try:
            game = chess.pgn.read_game(io.StringIO(game_text))
            if game:
                games.append(game)
        except:
            pass

    logger.info(f"Parsed {len(games)} games\n")

    # Start engine
    logger.info("Starting Stockfish engine...")
    transport, engine = await chess.engine.popen_uci(stockfish_path)

    # Collect annotated positions
    results_by_nag = defaultdict(list)
    total_analyzed = 0

    try:
        for game_idx, game in enumerate(games, 1):
            white = game.headers.get("White", "Unknown")
            black = game.headers.get("Black", "Unknown")
            logger.info(f"\n[Game {game_idx}/{len(games)}] {white} vs {black}")

            board = game.board()
            node = game
            move_count = 0

            while node.variations:
                next_node = node.variation(0)
                move = next_node.move

                if not move:
                    break

                move_count += 1
                move_number = (move_count + 1) // 2

                # Check for NAG annotations
                if next_node.nags:
                    for nag in next_node.nags:
                        if nag in NAG_MAPPING:
                            classification = NAG_MAPPING[nag]
                            player = "White" if board.turn == chess.WHITE else "Black"
                            move_san = board.san(move)

                            logger.info(f"  Analyzing: Move {move_number}. {move_san} (${nag} - {classification})")

                            # Analyze position BEFORE move
                            limit = chess.engine.Limit(depth=depth)
                            info_before = await engine.analyse(board, limit)
                            score_before = info_before["score"].white()
                            eval_before = score_before.score() if not score_before.is_mate() else (10000 if score_before.mate() > 0 else -10000)

                            # Make move
                            board.push(move)

                            # Analyze position AFTER move
                            info_after = await engine.analyse(board, limit)
                            score_after = info_after["score"].white()
                            eval_after = score_after.score() if not score_after.is_mate() else (10000 if score_after.mate() > 0 else -10000)

                            # Calculate EPL using CORRECTED formula
                            # Both evals are in white's perspective
                            # For black moves, we need to flip perspective
                            side_to_move_is_white = player == "White"

                            # Convert to current player's perspective
                            if side_to_move_is_white:
                                cp_before = eval_before
                                cp_after = eval_after
                            else:
                                # Black's perspective: flip signs
                                cp_before = -eval_before
                                cp_after = -eval_after

                            # Calculate expected scores using logistic function
                            k = 0.00368
                            import math
                            try:
                                expected_before = 1.0 / (1.0 + math.exp(-k * cp_before))
                                expected_after = 1.0 / (1.0 + math.exp(-k * cp_after))
                            except OverflowError:
                                expected_before = 1.0 if cp_before > 0 else 0.0
                                expected_after = 1.0 if cp_after > 0 else 0.0

                            epl = max(0.0, expected_before - expected_after)

                            # Store result
                            results_by_nag[classification].append({
                                'epl': epl,
                                'eval_before': eval_before,
                                'eval_after': eval_after,
                                'move_san': move_san,
                                'move_number': move_number,
                                'player': player,
                                'game': f"{white} vs {black}"
                            })

                            total_analyzed += 1
                            logger.info(f"    Eval: {eval_before:+d} -> {eval_after:+d} | EPL: {epl:.4f}")

                            # Undo move for next iteration
                            board.pop()
                            board.push(move)  # Re-apply to continue

                # Continue with move
                if move not in board.legal_moves:
                    break
                if node == next_node:
                    break
                board = node.board()
                board.push(move)
                node = next_node

    finally:
        await engine.quit()

    logger.info(f"\n\nTotal annotated moves analyzed: {total_analyzed}")

    return results_by_nag


def calculate_statistics(results_by_nag):
    """Calculate EPL statistics for each annotation type."""
    stats = {}

    for classification, moves in results_by_nag.items():
        if not moves:
            continue

        epls = [m['epl'] for m in moves]
        epls_sorted = sorted(epls)

        stats[classification] = {
            'count': len(epls),
            'min': min(epls),
            'max': max(epls),
            'mean': sum(epls) / len(epls),
            'median': epls_sorted[len(epls) // 2],
            'p25': epls_sorted[len(epls) // 4],
            'p75': epls_sorted[3 * len(epls) // 4],
            'moves': moves
        }

    return stats


def print_calibration_report(stats):
    """Print comprehensive calibration report."""
    logger.info("\n" + "=" * 80)
    logger.info("CALIBRATION RESULTS")
    logger.info("=" * 80)

    logger.info("\n>> EPL DISTRIBUTION BY ANNOTATION TYPE")
    logger.info(f"{'Type':<15} {'Count':<8} {'Min':<10} {'P25':<10} {'Median':<10} {'P75':<10} {'Max':<10}")
    logger.info("-" * 80)

    for classification in ['brilliant', 'best', 'good', 'inaccuracy', 'mistake', 'blunder']:
        if classification in stats:
            s = stats[classification]
            logger.info(
                f"{classification:<15} {s['count']:<8} "
                f"{s['min']:<10.4f} {s['p25']:<10.4f} {s['median']:<10.4f} "
                f"{s['p75']:<10.4f} {s['max']:<10.4f}"
            )

    logger.info("\n>> RECOMMENDED THRESHOLDS (Based on Median + Buffer)")
    logger.info(f"{'Classification':<20} {'Current':<15} {'Recommended':<15} {'Reason':<30}")
    logger.info("-" * 80)

    # Current thresholds
    current = {
        'best': '= 0.00',
        'brilliant': '≤ 0.01',
        'excellent': '≤ 0.02',
        'good': '≤ 0.05',
        'inaccuracy': '≤ 0.10',
        'mistake': '≤ 0.20',
        'blunder': '> 0.20',
    }

    # Generate recommendations
    recommendations = {}

    if 'brilliant' in stats:
        # Brilliant should be near-perfect
        recommendations['brilliant'] = f"≤ {stats['brilliant']['max']:.4f}"

    if 'best' in stats:
        # Best moves should have EPL very close to 0
        recommendations['best'] = f"≤ {stats['best']['p75']:.4f}"

    if 'good' in stats:
        # Good moves: use median as upper bound
        recommendations['good'] = f"≤ {stats['good']['median']:.4f}"

    if 'inaccuracy' in stats:
        # Inaccuracy: use median
        recommendations['inaccuracy'] = f"≤ {stats['inaccuracy']['median']:.4f}"

    if 'mistake' in stats:
        # Mistake: use P25 (lower bound of distribution)
        recommendations['mistake'] = f"≤ {stats['mistake']['p25']:.4f}"

    if 'blunder' in stats:
        # Blunder: anything above mistake threshold
        recommendations['blunder'] = f"> {stats['blunder']['min']:.4f}"

    # Print recommendations
    for classification in ['brilliant', 'best', 'excellent', 'good', 'inaccuracy', 'mistake', 'blunder']:
        curr = current.get(classification, 'N/A')
        rec = recommendations.get(classification, 'Keep current')

        if classification in stats:
            reason = f"Based on {stats[classification]['count']} examples"
        else:
            reason = "No data available"

        logger.info(f"{classification:<20} {curr:<15} {rec:<15} {reason:<30}")

    logger.info("\n>> PROPOSED CODE CHANGES")
    logger.info("-" * 80)
    logger.info("\nIn move_classifier.py, update the classify_move() function thresholds:\n")

    logger.info("```python")
    logger.info("def classify_move(epl: float, ...) -> tuple[MoveClassification, MoveSymbol]:")
    logger.info("    # ... (keep existing brilliant/forced/theoretical checks)")
    logger.info("    ")
    logger.info("    # Classify based on EPL ranges (CALIBRATED VALUES)")
    logger.info("    if epl == 0.0:")
    logger.info("        return MoveClassification.BEST, MoveSymbol.NONE")

    if 'brilliant' in stats and 'best' in stats:
        threshold_excellent = max(stats['best']['max'], stats['brilliant']['max'])
        logger.info(f"    elif epl <= {threshold_excellent:.4f}:")
        logger.info("        return MoveClassification.EXCELLENT, MoveSymbol.GOOD")

    if 'good' in stats:
        logger.info(f"    elif epl <= {stats['good']['median']:.4f}:")
        logger.info("        return MoveClassification.GOOD, MoveSymbol.NONE")

    if 'inaccuracy' in stats:
        logger.info(f"    elif epl <= {stats['inaccuracy']['median']:.4f}:")
        logger.info("        return MoveClassification.INACCURACY, MoveSymbol.DUBIOUS")

    if 'mistake' in stats:
        logger.info(f"    elif epl <= {stats['mistake']['median']:.4f}:")
        logger.info("        return MoveClassification.MISTAKE, MoveSymbol.MISTAKE")

    logger.info("    else:")
    logger.info("        return MoveClassification.BLUNDER, MoveSymbol.BLUNDER")
    logger.info("```")

    logger.info("\n" + "=" * 80)


async def main():
    """Main calibration workflow."""
    pgn_file = r"D:\chesstest\smartchessanalysis\analyzed_games.md"
    stockfish_path = r"D:\chesstest\stockfish-windows-x86-64-avx2\stockfish\stockfish-windows-x86-64-avx2.exe"

    # Run analysis
    logger.info("\nStarting calibration analysis...")
    logger.info("This will analyze all annotated moves from the benchmark games.\n")

    depth = 20  # Standard depth for calibration
    results = await analyze_annotated_positions(pgn_file, stockfish_path, depth)

    # Calculate statistics
    stats = calculate_statistics(results)

    # Print report
    print_calibration_report(stats)

    # Save detailed results
    output_file = Path(pgn_file).parent / "calibration_results.txt"
    with open(output_file, 'w', encoding='utf-8') as f:
        f.write("DETAILED CALIBRATION RESULTS\n")
        f.write("=" * 80 + "\n\n")

        for classification, moves in results.items():
            f.write(f"\n{classification.upper()} MOVES:\n")
            f.write("-" * 80 + "\n")
            for m in sorted(moves, key=lambda x: x['epl']):
                f.write(
                    f"  {m['game']}\n"
                    f"    Move {m['move_number']}. {m['move_san']} ({m['player']})\n"
                    f"    Eval: {m['eval_before']:+d} -> {m['eval_after']:+d} | EPL: {m['epl']:.4f}\n\n"
                )

    logger.info(f"\nDetailed results saved to: {output_file}")


if __name__ == "__main__":
    asyncio.run(main())
