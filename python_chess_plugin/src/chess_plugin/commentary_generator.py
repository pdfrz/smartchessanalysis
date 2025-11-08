"""
Natural language game commentary generation.

Generates educational chess commentary for key moments in games,
explaining WHY moves are good or bad from a player's perspective.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .game_analyzer import MoveAnalysis
    from .move_classifier import MoveClassification

logger = logging.getLogger(__name__)


@dataclass
class GameCommentary:
    """Commentary for a key moment in the game."""

    move_number: int
    player: str
    move_san: str
    commentary_type: str  # brilliant, critical_mistake, turning_point, tactical_sequence, etc.
    commentary: str
    importance: str  # HIGH, MEDIUM, LOW


class CommentaryGenerator:
    """
    Generates natural language commentary for chess games.

    Target audience: Intermediate players (1200-1800 ELO)
    Tone: Educational, clear, encouraging but honest
    """

    def __init__(self) -> None:
        """Initialize commentary generator."""
        self.commentaries: list[GameCommentary] = []

    def generate_game_commentary(
        self, moves: list[MoveAnalysis]
    ) -> list[GameCommentary]:
        """
        Generate commentary for key moments in a game.

        Identifies 3-5 key moments and creates educational commentary.

        Args:
            moves: List of all analyzed moves in the game

        Returns:
            List of GameCommentary objects (3-5 key moments)
        """
        logger.debug(f"[COMMENTARY] Starting commentary generation for {len(moves)} moves")
        commentaries = []

        # 1. Identify brilliant moves
        brilliant_count = sum(1 for m in moves if m.is_brilliant)
        logger.debug(f"[COMMENTARY] Found {brilliant_count} brilliant moves")
        for move in moves:
            if move.is_brilliant:
                logger.debug(f"[COMMENTARY] Generating brilliant commentary for move {move.move_number} {move.move_san}")
                commentary = self._generate_brilliant_commentary(move)
                commentaries.append(commentary)

        # 2. Identify critical mistakes (mistakes and blunders)
        mistakes = [m for m in moves if m.classification.name in ["MISTAKE", "BLUNDER"]]
        logger.debug(f"[COMMENTARY] Found {len(mistakes)} mistakes/blunders")
        for move in mistakes:
            logger.debug(f"[COMMENTARY] Generating mistake commentary for move {move.move_number} {move.move_san}")
            commentary = self._generate_mistake_commentary(move)
            commentaries.append(commentary)

        # 3. Identify turning points (large eval swings)
        turning_points = self._identify_turning_points(moves)
        logger.debug(f"[COMMENTARY] Found {len(turning_points)} turning points")
        for move in turning_points[:2]:  # Max 2 turning points
            logger.debug(f"[COMMENTARY] Generating turning point commentary for move {move.move_number} {move.move_san}")
            commentary = self._generate_turning_point_commentary(move)
            commentaries.append(commentary)

        # 4. Identify tactical sequences (3+ forcing moves in a row)
        tactical_sequences = self._identify_tactical_sequences(moves)
        logger.debug(f"[COMMENTARY] Found {len(tactical_sequences)} tactical sequences")
        for sequence in tactical_sequences[:1]:  # Max 1 tactical sequence
            commentary = self._generate_tactical_sequence_commentary(sequence)
            if commentary is not None:
                logger.debug(f"[COMMENTARY] Generated tactical sequence commentary")
                commentaries.append(commentary)

        # 5. Identify missed opportunities
        missed_moves = [m for m in moves if m.is_missed]
        logger.debug(f"[COMMENTARY] Found {len(missed_moves)} missed opportunities")
        for move in missed_moves[:2]:  # Max 2 missed opportunities
            logger.debug(f"[COMMENTARY] Generating missed opportunity commentary for move {move.move_number} {move.move_san}")
            commentary = self._generate_missed_opportunity_commentary(move)
            commentaries.append(commentary)

        # Sort by importance and limit to 3-5 key moments
        logger.debug(f"[COMMENTARY] Total commentaries before sorting: {len(commentaries)}")
        commentaries.sort(key=lambda c: self._importance_score(c), reverse=True)
        final_commentaries = commentaries[:5]
        logger.info(f"[COMMENTARY] Generated {len(final_commentaries)} key moment commentaries")
        return final_commentaries

    def _generate_brilliant_commentary(self, move: MoveAnalysis) -> GameCommentary:
        """Generate commentary for a brilliant move."""
        player = "White" if move.player == "white" else "Black"

        # Extract tactical patterns if available
        patterns = ""
        if move.tactical_patterns:
            pattern_types = [p["type"] for p in move.tactical_patterns]
            if pattern_types:
                patterns = f" This {', '.join(pattern_types[:2])} "

        # Build commentary
        if move.is_sacrifice:
            material_lost = abs(move.material_delta) // 100
            commentary = (
                f"In this position, {player} found the brilliant {move.move_san}! "
                f"This spectacular sacrifice of {material_lost} points of material "
                f"{patterns}leads to a decisive advantage. "
                f"After this move, the evaluation swung by {move.eval_swing}cp, "
                f"demonstrating excellent calculation and tactical vision."
            )
        elif move.is_forcing:
            commentary = (
                f"{player}'s {move.move_san} is a brilliant tactical blow! "
                f"{patterns or 'This forcing move '}"
                f"creates unstoppable threats and improves the position dramatically. "
                f"The evaluation jumped by {move.eval_swing}cp, showing the power of this move."
            )
        else:
            commentary = (
                f"{player} played the brilliant {move.move_san}! "
                f"This exceptional move{patterns}demonstrates deep positional understanding. "
                f"Despite not being immediately forcing, it creates long-term advantages "
                f"that are difficult for the opponent to counter."
            )

        return GameCommentary(
            move_number=move.move_number,
            player=move.player,
            move_san=move.move_san,
            commentary_type="brilliant",
            commentary=commentary,
            importance="HIGH",
        )

    def _generate_mistake_commentary(self, move: MoveAnalysis) -> GameCommentary:
        """Generate commentary for mistakes and blunders."""
        player = "White" if move.player == "white" else "Black"
        severity = "blunder" if move.classification.name == "BLUNDER" else "mistake"

        # Extract best move if available
        best_move_info = ""
        if move.best_move_san and move.best_move_san != move.move_san:
            cp_difference = abs(move.eval_swing)
            best_move_info = (
                f" Instead, {move.best_move_san} would have "
                f"{'maintained the advantage' if cp_difference < 100 else 'been much stronger'}, "
                f"avoiding a {cp_difference}cp evaluation drop."
            )

        # Identify what went wrong
        problem = ""
        if move.is_sacrifice and move.eval_swing < 0:
            problem = "sacrificed material without adequate compensation"
        elif move.tactical_patterns:
            pattern_types = [p["type"] for p in move.tactical_patterns]
            if "pin" in pattern_types or "fork" in pattern_types:
                problem = f"allowed a tactical blow ({', '.join(pattern_types[:2])})"
            else:
                problem = "overlooked the opponent's tactical resources"
        else:
            problem = "weakened the position significantly"

        commentary = (
            f"Here {player} played {move.move_san}, which {problem}. "
            f"This {severity} cost approximately {abs(move.eval_swing)}cp, "
            f"shifting the game's momentum.{best_move_info} "
            f"This illustrates the importance of careful calculation in critical positions."
        )

        return GameCommentary(
            move_number=move.move_number,
            player=move.player,
            move_san=move.move_san,
            commentary_type="critical_mistake",
            commentary=commentary,
            importance="HIGH" if severity == "blunder" else "MEDIUM",
        )

    def _generate_turning_point_commentary(self, move: MoveAnalysis) -> GameCommentary:
        """Generate commentary for turning points (large eval swings)."""
        player = "White" if move.player == "white" else "Black"
        opponent = "Black" if player == "White" else "White"

        eval_before = move.eval_before.value or 0
        eval_after = move.eval_after.value or 0

        # Determine who benefited
        if (eval_after > eval_before and move.player == "white") or \
           (eval_after < eval_before and move.player == "black"):
            beneficiary = player
            result = "seized the initiative"
        else:
            beneficiary = opponent
            result = "lost their advantage"

        commentary = (
            f"This was a critical turning point in the game. "
            f"After {player}'s {move.move_san}, the evaluation shifted by {abs(move.eval_swing)}cp. "
            f"{beneficiary} {result}, fundamentally changing the game's trajectory. "
            f"From this point forward, {'the advantage was clear' if abs(eval_after) > 200 else 'the position became complex'}."
        )

        return GameCommentary(
            move_number=move.move_number,
            player=move.player,
            move_san=move.move_san,
            commentary_type="turning_point",
            commentary=commentary,
            importance="HIGH",
        )

    def _generate_tactical_sequence_commentary(
        self, sequence: list[MoveAnalysis]
    ) -> GameCommentary | None:
        """Generate commentary for tactical sequences."""
        if not sequence:
            return None

        first_move = sequence[0]
        player = "White" if first_move.player == "white" else "Black"

        # Get move sequence
        move_list = ", ".join([m.move_san for m in sequence[:4]])

        # Calculate overall EPL (should be very low for good sequences)
        avg_epl = sum(m.epl for m in sequence) / len(sequence)
        accuracy = "excellent" if avg_epl < 0.01 else "strong"

        commentary = (
            f"{accuracy.capitalize()} tactical calculation by {player} in this sequence: "
            f"{move_list}. "
            f"This series of forcing moves maintained precision throughout, "
            f"demonstrating {accuracy} pattern recognition and calculation. "
            f"Each move in the sequence created concrete threats, "
            f"limiting the opponent's options and building on the previous advantages."
        )

        return GameCommentary(
            move_number=first_move.move_number,
            player=first_move.player,
            move_san=first_move.move_san,
            commentary_type="tactical_sequence",
            commentary=commentary,
            importance="MEDIUM",
        )

    def _generate_missed_opportunity_commentary(
        self, move: MoveAnalysis
    ) -> GameCommentary:
        """Generate commentary for missed opportunities."""
        player = "White" if move.player == "white" else "Black"

        best_move_info = ""
        if move.best_move_san:
            best_move_info = (
                f"Instead of {move.move_san}, {move.best_move_san} would have "
                f"significantly improved the position. "
            )

        commentary = (
            f"{player} missed a strong opportunity in this position. "
            f"{best_move_info}"
            f"This type of position requires careful evaluation of all tactical resources. "
            f"The difference in evaluation between the played move and the best move "
            f"was substantial, highlighting the importance of thorough calculation."
        )

        return GameCommentary(
            move_number=move.move_number,
            player=move.player,
            move_san=move.move_san,
            commentary_type="missed_opportunity",
            commentary=commentary,
            importance="MEDIUM",
        )

    def _identify_turning_points(
        self, moves: list[MoveAnalysis]
    ) -> list[MoveAnalysis]:
        """Identify turning points (eval swings > 200cp)."""
        turning_points = []
        for move in moves:
            if move.eval_swing > 200:
                turning_points.append(move)
        return turning_points

    def _identify_tactical_sequences(
        self, moves: list[MoveAnalysis]
    ) -> list[list[MoveAnalysis]]:
        """Identify sequences of 3+ forcing moves with high accuracy."""
        sequences = []
        current_sequence = []

        for move in moves:
            if move.is_forcing and move.epl < 0.02:  # Forcing and accurate
                current_sequence.append(move)
            else:
                if len(current_sequence) >= 3:
                    sequences.append(current_sequence)
                current_sequence = []

        # Don't forget the last sequence
        if len(current_sequence) >= 3:
            sequences.append(current_sequence)

        return sequences

    def _importance_score(self, commentary: GameCommentary) -> int:
        """
        Calculate importance score for sorting.

        Returns:
            Higher score = more important
        """
        base_scores = {
            "brilliant": 100,
            "critical_mistake": 90,
            "turning_point": 85,
            "tactical_sequence": 70,
            "missed_opportunity": 60,
        }

        importance_bonus = {
            "HIGH": 20,
            "MEDIUM": 10,
            "LOW": 0,
        }

        return base_scores.get(commentary.commentary_type, 50) + importance_bonus.get(
            commentary.importance, 0
        )
