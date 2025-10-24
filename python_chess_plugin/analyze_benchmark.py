"""
Analyze benchmark games from analyzed_games.md to extract move quality patterns.

This script parses Magnus Carlsen games with Chess.com NAG annotations and
extracts patterns to calibrate our EPL-based classification system.

NAG Symbol Mapping (Chess.com):
    $1 = Good move (!)
    $2 = Mistake (?)
    $3 = Brilliant (!!)
    $4 = Blunder (??)
    $6 = Dubious (?!)
    $9 = Best/Interesting move (!?)
"""

import asyncio
import io
import logging
import re
from collections import defaultdict
from dataclasses import dataclass
from typing import Dict, List, Tuple

import chess
import chess.pgn

# Set up logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


@dataclass
class AnnotatedMove:
    """Represents a move with its annotation."""
    game_id: int
    move_number: int
    player: str
    move_san: str
    move_uci: str
    nag: int | None
    nag_symbol: str
    fen_before: str
    fen_after: str
    eval_before_cp: int | None = None
    eval_after_cp: int | None = None
    epl: float | None = None


# NAG to classification mapping
NAG_TO_CLASSIFICATION = {
    1: "good",           # $1 = ! (Good move)
    2: "mistake",        # $2 = ? (Mistake)
    3: "brilliant",      # $3 = !! (Brilliant)
    4: "blunder",        # $4 = ?? (Blunder)
    5: "interesting",    # $5 = !? (Interesting)
    6: "dubious",        # $6 = ?! (Dubious/Inaccuracy)
    7: "forced",         # $7 = □ (Forced/Only move)
    9: "best",           # $9 = Special (appears to be "best" in Magnus games)
}

NAG_SYMBOLS = {
    1: "!",
    2: "?",
    3: "!!",
    4: "??",
    5: "!?",
    6: "?!",
    7: "□",
    9: "⊡",  # Best/Interesting
}


def parse_benchmark_file(filepath: str) -> List[chess.pgn.Game]:
    """Parse all games from the benchmark PGN file."""
    games = []

    with open(filepath, 'r', encoding='utf-8') as f:
        content = f.read()

    # Split into individual games (separated by double newlines after result)
    game_texts = re.split(r'\n\n\[Event', content)

    logger.info(f"Found {len(game_texts)} game sections")

    for idx, game_text in enumerate(game_texts):
        if not game_text.strip():
            continue

        # Add back the [Event that was removed by split (except first game)
        if idx > 0:
            game_text = '[Event' + game_text

        try:
            pgn_io = io.StringIO(game_text)
            game = chess.pgn.read_game(pgn_io)

            if game is not None:
                games.append(game)
                logger.info(f"Parsed game {len(games)}: {game.headers.get('White', 'Unknown')} vs {game.headers.get('Black', 'Unknown')}")
            else:
                logger.warning(f"Could not parse game section {idx}")
        except Exception as e:
            logger.error(f"Error parsing game {idx}: {e}")

    logger.info(f"Successfully parsed {len(games)} games")
    return games


def extract_annotated_moves(game: chess.pgn.Game, game_id: int) -> List[AnnotatedMove]:
    """Extract all moves with NAG annotations from a game."""
    annotated_moves = []
    board = game.board()

    move_count = 0
    node = game

    while node.variations:
        next_node = node.variation(0)
        move = next_node.move

        if move is None:
            break

        move_count += 1
        move_number = (move_count + 1) // 2
        player = "white" if board.turn == chess.WHITE else "black"

        fen_before = board.fen()
        move_san = board.san(move)
        move_uci = move.uci()

        # Make the move
        board.push(move)
        fen_after = board.fen()

        # Check for NAG annotations
        nags = next_node.nags
        if nags:
            for nag in nags:
                classification = NAG_TO_CLASSIFICATION.get(nag, "unknown")
                symbol = NAG_SYMBOLS.get(nag, f"${nag}")

                annotated_move = AnnotatedMove(
                    game_id=game_id,
                    move_number=move_number,
                    player=player,
                    move_san=move_san,
                    move_uci=move_uci,
                    nag=nag,
                    nag_symbol=symbol,
                    fen_before=fen_before,
                    fen_after=fen_after,
                )

                annotated_moves.append(annotated_move)
                logger.debug(f"  Game {game_id}, Move {move_number} ({player}): {move_san} {symbol} -> {classification}")

        node = next_node

    return annotated_moves


def analyze_nag_distribution(annotated_moves: List[AnnotatedMove]) -> Dict:
    """Analyze the distribution of NAG annotations."""
    stats = {
        "total_annotated": len(annotated_moves),
        "by_classification": defaultdict(int),
        "by_player": {"white": defaultdict(int), "black": defaultdict(int)},
        "by_game_phase": {"opening": defaultdict(int), "middlegame": defaultdict(int), "endgame": defaultdict(int)},
    }

    for move in annotated_moves:
        classification = NAG_TO_CLASSIFICATION.get(move.nag, "unknown")

        # Overall distribution
        stats["by_classification"][classification] += 1

        # By player
        stats["by_player"][move.player][classification] += 1

        # By game phase (rough approximation)
        if move.move_number <= 12:
            phase = "opening"
        elif move.move_number <= 30:
            phase = "middlegame"
        else:
            phase = "endgame"

        stats["by_game_phase"][phase][classification] += 1

    return stats


async def analyze_moves_with_engine(annotated_moves: List[AnnotatedMove], engine_path: str, depth: int = 20):
    """
    Analyze annotated moves with Stockfish to get actual evaluations.
    This allows us to calculate EPL for each annotation type.
    """
    import chess.engine

    logger.info(f"Starting engine analysis with Stockfish at depth {depth}")
    logger.info(f"Analyzing {len(annotated_moves)} annotated moves...")

    engine = await chess.engine.popen_uci(engine_path)

    try:
        for idx, move in enumerate(annotated_moves):
            if idx % 10 == 0:
                logger.info(f"Progress: {idx}/{len(annotated_moves)} moves analyzed")

            # Analyze position BEFORE move
            board_before = chess.Board(move.fen_before)
            limit = chess.engine.Limit(depth=depth)

            info_before = await engine.analyse(board_before, limit)
            score_before = info_before["score"].white()
            eval_before_cp = score_before.score() if not score_before.is_mate() else (10000 if score_before.mate() > 0 else -10000)

            # Analyze position AFTER move
            board_after = chess.Board(move.fen_after)
            info_after = await engine.analyse(board_after, limit)
            score_after = info_after["score"].white()
            eval_after_cp = score_after.score() if not score_after.is_mate() else (10000 if score_after.mate() > 0 else -10000)

            # Store evaluations
            move.eval_before_cp = eval_before_cp
            move.eval_after_cp = eval_after_cp

            # Calculate EPL using current formula
            from src.chess_plugin.move_classifier import calculate_epl
            side_to_move_is_white = move.player == "white"
            move.epl = calculate_epl(eval_before_cp, eval_after_cp, side_to_move_is_white)

            logger.debug(
                f"Game {move.game_id}, Move {move.move_number} ({move.player}): {move.move_san} {move.nag_symbol}\n"
                f"  Eval: {eval_before_cp:+d}cp -> {eval_after_cp:+d}cp\n"
                f"  EPL: {move.epl:.4f}"
            )

    finally:
        await engine.quit()

    logger.info("Engine analysis complete!")
    return annotated_moves


def calculate_epl_statistics(annotated_moves: List[AnnotatedMove]) -> Dict:
    """Calculate EPL statistics for each annotation type."""
    epl_by_classification = defaultdict(list)

    for move in annotated_moves:
        if move.epl is not None:
            classification = NAG_TO_CLASSIFICATION.get(move.nag, "unknown")
            epl_by_classification[classification].append(move.epl)

    stats = {}
    for classification, epl_values in epl_by_classification.items():
        if epl_values:
            stats[classification] = {
                "count": len(epl_values),
                "min": min(epl_values),
                "max": max(epl_values),
                "mean": sum(epl_values) / len(epl_values),
                "median": sorted(epl_values)[len(epl_values) // 2],
                "values": epl_values,
            }

    return stats


def print_analysis_report(stats: Dict, epl_stats: Dict | None = None):
    """Print comprehensive analysis report."""
    print("\n" + "=" * 80)
    print("BENCHMARK ANALYSIS REPORT - Magnus Carlsen Games")
    print("=" * 80)

    print(f"\n>> OVERALL STATISTICS")
    print(f"  Total annotated moves: {stats['total_annotated']}")

    print(f"\n>> ANNOTATION DISTRIBUTION")
    for classification, count in sorted(stats['by_classification'].items(), key=lambda x: -x[1]):
        percentage = (count / stats['total_annotated'] * 100) if stats['total_annotated'] > 0 else 0
        print(f"  {classification:15s}: {count:3d} ({percentage:5.1f}%)")

    print(f"\n>> WHITE vs BLACK")
    for player in ["white", "black"]:
        print(f"\n  {player.upper()}:")
        for classification, count in sorted(stats['by_player'][player].items(), key=lambda x: -x[1]):
            print(f"    {classification:15s}: {count:3d}")

    print(f"\n>> BY GAME PHASE")
    for phase in ["opening", "middlegame", "endgame"]:
        print(f"\n  {phase.upper()}:")
        for classification, count in sorted(stats['by_game_phase'][phase].items(), key=lambda x: -x[1]):
            print(f"    {classification:15s}: {count:3d}")

    if epl_stats:
        print(f"\n>> EPL ANALYSIS (Expected Points Lost)")
        print(f"  Classification         Count    Min EPL    Mean EPL   Median EPL   Max EPL")
        print(f"  {'-' * 75}")

        for classification in ["brilliant", "best", "good", "dubious", "mistake", "blunder"]:
            if classification in epl_stats:
                data = epl_stats[classification]
                print(
                    f"  {classification:20s} {data['count']:5d}    "
                    f"{data['min']:7.4f}    {data['mean']:7.4f}    "
                    f"{data['median']:7.4f}    {data['max']:7.4f}"
                )

        print(f"\n💡 RECOMMENDED EPL THRESHOLDS (based on median values):")
        print(f"  {'Classification':20s} {'Current':>12s} {'Recommended':>12s}")
        print(f"  {'-' * 45}")

        # Current thresholds
        current_thresholds = {
            "best": 0.00,
            "brilliant": 0.01,
            "excellent": 0.02,
            "good": 0.05,
            "dubious": 0.10,
            "mistake": 0.20,
            "blunder": 1.00,
        }

        # Recommendations based on analysis
        if "brilliant" in epl_stats:
            brilliant_median = epl_stats['brilliant']['median']
            print(f"  {'Brilliant':20s} {'≤0.01':>12s} {f'≤{brilliant_median:.4f}':>12s}")
        if "best" in epl_stats:
            best_max = epl_stats['best']['max']
            print(f"  {'Best':20s} {'=0.00':>12s} {f'≤{best_max:.4f}':>12s}")
        if "good" in epl_stats:
            good_median = epl_stats['good']['median']
            print(f"  {'Good':20s} {'≤0.05':>12s} {f'≤{good_median:.4f}':>12s}")
        if "dubious" in epl_stats:
            dubious_median = epl_stats['dubious']['median']
            print(f"  {'Dubious/Inaccuracy':20s} {'≤0.10':>12s} {f'≤{dubious_median:.4f}':>12s}")
        if "mistake" in epl_stats:
            mistake_median = epl_stats['mistake']['median']
            print(f"  {'Mistake':20s} {'≤0.20':>12s} {f'≤{mistake_median:.4f}':>12s}")
        if "blunder" in epl_stats:
            blunder_min = epl_stats['blunder']['min']
            print(f"  {'Blunder':20s} {'>0.20':>12s} {f'>{blunder_min:.4f}':>12s}")

    print("\n" + "=" * 80)


async def main():
    """Main analysis workflow."""
    import sys
    import os

    # Fix Windows console encoding
    if os.name == 'nt':
        os.system('chcp 65001 > nul')

    # Parse benchmark file
    benchmark_file = r"D:\chesstest\smartchessanalysis\analyzed_games.md"

    print("[*] Parsing benchmark games...")
    games = parse_benchmark_file(benchmark_file)

    if not games:
        print("[!] No games found in benchmark file!")
        return

    print(f"[+] Parsed {len(games)} games\n")

    # Extract annotated moves
    print("[*] Extracting annotated moves...")
    all_annotated_moves = []

    for game_id, game in enumerate(games, start=1):
        white = game.headers.get("White", "Unknown")
        black = game.headers.get("Black", "Unknown")
        print(f"  Game {game_id}: {white} vs {black}")

        annotated_moves = extract_annotated_moves(game, game_id)
        all_annotated_moves.extend(annotated_moves)
        print(f"    Found {len(annotated_moves)} annotated moves")

    print(f"\n[+] Total annotated moves: {len(all_annotated_moves)}\n")

    # Analyze distribution
    print("[*] Analyzing annotation distribution...")
    stats = analyze_nag_distribution(all_annotated_moves)

    # Ask user if they want engine analysis
    print("\n" + "=" * 80)
    print("ENGINE ANALYSIS OPTIONS")
    print("=" * 80)
    print("\nTo calculate EPL values for each annotation, we need to analyze positions with Stockfish.")
    print("This will take approximately 5-10 minutes depending on depth.")
    print("\nOptions:")
    print("  1. Quick analysis (depth=15, ~3-5 minutes)")
    print("  2. Standard analysis (depth=20, ~5-8 minutes)")
    print("  3. Deep analysis (depth=25, ~10-15 minutes)")
    print("  4. Skip engine analysis (just show annotation statistics)")

    choice = input("\nEnter choice (1-4): ").strip()

    epl_stats = None

    if choice in ["1", "2", "3"]:
        depth_map = {"1": 15, "2": 20, "3": 25}
        depth = depth_map[choice]

        # Find Stockfish
        stockfish_path = r"D:\chesstest\smartchessanalysis\engines\stockfish\stockfish-windows-x86-64-avx2.exe"

        print(f"\n[*] Starting Stockfish analysis at depth {depth}...")
        all_annotated_moves = await analyze_moves_with_engine(all_annotated_moves, stockfish_path, depth)

        print("\n[*] Calculating EPL statistics...")
        epl_stats = calculate_epl_statistics(all_annotated_moves)

    # Print report
    print_analysis_report(stats, epl_stats)

    # Save detailed results
    output_file = r"D:\chesstest\smartchessanalysis\benchmark_analysis_results.txt"
    with open(output_file, 'w', encoding='utf-8') as f:
        f.write("BENCHMARK ANALYSIS - Detailed Results\n")
        f.write("=" * 80 + "\n\n")

        f.write("ANNOTATED MOVES:\n")
        f.write(f"{'Game':<6} {'Move':<6} {'Player':<8} {'SAN':<10} {'NAG':<6} {'Classification':<15} {'EPL':<10}\n")
        f.write("-" * 80 + "\n")

        for move in all_annotated_moves:
            classification = NAG_TO_CLASSIFICATION.get(move.nag, "unknown")
            epl_str = f"{move.epl:.4f}" if move.epl is not None else "N/A"
            f.write(
                f"{move.game_id:<6} {move.move_number:<6} {move.player:<8} "
                f"{move.move_san:<10} {move.nag_symbol:<6} {classification:<15} {epl_str:<10}\n"
            )

    print(f"\n[+] Detailed results saved to: {output_file}")


if __name__ == "__main__":
    asyncio.run(main())
