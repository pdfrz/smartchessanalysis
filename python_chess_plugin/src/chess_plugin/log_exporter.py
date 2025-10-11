"""
Log export utilities for chess analysis.

Exports analysis logs to various formats: JSON, CSV, PGN with annotations.
"""

from __future__ import annotations

import csv
import gzip
import json
import logging
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


class LogExporter:
    """Exports analysis logs to various formats."""

    def __init__(self, log_file_path: Path | str) -> None:
        """
        Initialize log exporter.

        Args:
            log_file_path: Path to the JSON log file
        """
        self.log_file_path = Path(log_file_path)
        self.log_data: dict[str, Any] | None = None

    def load_log(self) -> dict[str, Any]:
        """
        Load log data from file.

        Returns:
            Loaded log data dictionary

        Raises:
            FileNotFoundError: If log file doesn't exist
            json.JSONDecodeError: If log file is invalid JSON
        """
        if not self.log_file_path.exists():
            raise FileNotFoundError(f"Log file not found: {self.log_file_path}")

        # Check if compressed
        if self.log_file_path.suffix == ".gz":
            with gzip.open(self.log_file_path, "rt", encoding="utf-8") as f:
                self.log_data = json.load(f)
        else:
            with open(self.log_file_path, "r", encoding="utf-8") as f:
                self.log_data = json.load(f)

        logger.info(f"Loaded log from: {self.log_file_path}")
        return self.log_data

    def export_to_json(self, output_path: Path | str, pretty: bool = True) -> Path:
        """
        Export to JSON format.

        Args:
            output_path: Output file path
            pretty: Whether to pretty-print (indent) the JSON

        Returns:
            Path to exported file
        """
        if self.log_data is None:
            self.load_log()

        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        indent = 2 if pretty else None

        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(self.log_data, f, indent=indent)

        logger.info(f"Exported to JSON: {output_path}")
        return output_path

    def export_to_csv(self, output_path: Path | str) -> Path:
        """
        Export to CSV format (flattened tabular data).

        Args:
            output_path: Output file path

        Returns:
            Path to exported file
        """
        if self.log_data is None:
            self.load_log()

        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        # Extract positions for CSV
        positions = self.log_data.get("positions", [])

        if not positions:
            logger.warning("No positions to export")
            return output_path

        # Prepare CSV rows
        rows = []
        for pos in positions:
            # Get final analysis if available
            final_analysis = pos.get("final_analysis", {})

            row = {
                "fen": pos.get("fen", ""),
                "move_number": pos.get("move_number", 0),
                "move_san": pos.get("move_san", ""),
                "move_uci": pos.get("move_uci", ""),
                "depth": final_analysis.get("depth", 0),
                "nodes": final_analysis.get("nodes", 0),
                "nps": final_analysis.get("nps", 0),
                "time_ms": final_analysis.get("time_ms", 0),
            }

            # Extract score
            score = final_analysis.get("score", {})
            if "value" in score:
                score_value = score["value"]
                if isinstance(score_value, dict):
                    if "Cp" in score_value:
                        row["score_cp"] = score_value["Cp"]
                        row["score_mate"] = None
                    elif "Mate" in score_value:
                        row["score_cp"] = None
                        row["score_mate"] = score_value["Mate"]
                else:
                    row["score_cp"] = None
                    row["score_mate"] = None
            else:
                row["score_cp"] = None
                row["score_mate"] = None

            # Extract best move
            uci_moves = final_analysis.get("uciMoves", [])
            san_moves = final_analysis.get("sanMoves", [])
            row["best_move_uci"] = uci_moves[0] if uci_moves else ""
            row["best_move_san"] = san_moves[0] if san_moves else ""

            # Extract PV (first 5 moves)
            pv_str = " ".join(san_moves[:5]) if san_moves else ""
            row["pv"] = pv_str

            rows.append(row)

        # Write CSV
        if rows:
            fieldnames = list(rows[0].keys())
            with open(output_path, "w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=fieldnames)
                writer.writeheader()
                writer.writerows(rows)

        logger.info(f"Exported to CSV: {output_path}")
        return output_path

    def export_to_pgn(self, output_path: Path | str, annotate_variations: bool = True) -> Path:
        """
        Export to PGN format with annotations.

        Args:
            output_path: Output file path
            annotate_variations: Whether to include variations (PV lines)

        Returns:
            Path to exported file
        """
        if self.log_data is None:
            self.load_log()

        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        positions = self.log_data.get("positions", [])
        engine_info = self.log_data.get("engine", {})

        # Build PGN
        pgn_lines = []

        # Headers
        pgn_lines.append('[Event "Analysis Session"]')
        pgn_lines.append(f'[Site "{self.log_data.get("session_id", "Unknown")}"]')
        pgn_lines.append(f'[Date "{self.log_data.get("timestamp", "????.??.??")[:10]}"]')
        pgn_lines.append('[Round "-"]')
        pgn_lines.append('[White "?"]')
        pgn_lines.append('[Black "?"]')
        pgn_lines.append('[Result "*"]')
        pgn_lines.append(f'[Annotator "{engine_info.get("name", "Unknown Engine")}"]')
        pgn_lines.append("")

        # Moves with annotations
        move_texts = []

        for pos in positions:
            move_number = pos.get("move_number", 0)
            move_san = pos.get("move_san", "")
            final_analysis = pos.get("final_analysis", {})

            if not move_san:
                continue

            # Format move number
            if move_number > 0:
                move_prefix = f"{move_number}. " if move_number % 2 == 1 else ""
            else:
                move_prefix = ""

            # Build annotation
            annotation_parts = []

            # Score annotation
            score = final_analysis.get("score", {})
            if "value" in score:
                score_value = score["value"]
                if isinstance(score_value, dict):
                    if "Cp" in score_value:
                        cp = score_value["Cp"]
                        pawns = cp / 100.0
                        annotation_parts.append(f"{pawns:+.2f}")
                    elif "Mate" in score_value:
                        mate = score_value["Mate"]
                        annotation_parts.append(f"M{mate}")

            # Depth
            depth = final_analysis.get("depth")
            if depth:
                annotation_parts.append(f"d{depth}")

            # Combine annotations
            if annotation_parts:
                annotation = " ".join(annotation_parts)
                move_text = f"{move_prefix}{move_san} {{ {annotation} }}"
            else:
                move_text = f"{move_prefix}{move_san}"

            # Add variation (PV) if requested
            if annotate_variations:
                san_moves = final_analysis.get("sanMoves", [])
                if len(san_moves) > 1:
                    # PV starting from second move
                    variation = " ".join(san_moves[1:6])  # Show first 5 moves of PV
                    if variation:
                        move_text += f" ( {variation} )"

            move_texts.append(move_text)

        # Join moves
        pgn_lines.append(" ".join(move_texts))
        pgn_lines.append("")
        pgn_lines.append("*")
        pgn_lines.append("")

        # Write PGN
        pgn_content = "\n".join(pgn_lines)
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(pgn_content)

        logger.info(f"Exported to PGN: {output_path}")
        return output_path

    def export_all(
        self, output_directory: Path | str, base_name: str | None = None
    ) -> dict[str, Path]:
        """
        Export to all supported formats.

        Args:
            output_directory: Directory for exported files
            base_name: Base filename (without extension)

        Returns:
            Dictionary mapping format names to file paths
        """
        if self.log_data is None:
            self.load_log()

        output_dir = Path(output_directory)
        output_dir.mkdir(parents=True, exist_ok=True)

        if base_name is None:
            base_name = f"export_{self.log_data.get('session_id', 'unknown')}"

        exported_files = {}

        # Export to JSON
        json_path = output_dir / f"{base_name}.json"
        exported_files["json"] = self.export_to_json(json_path)

        # Export to CSV
        csv_path = output_dir / f"{base_name}.csv"
        exported_files["csv"] = self.export_to_csv(csv_path)

        # Export to PGN
        pgn_path = output_dir / f"{base_name}.pgn"
        exported_files["pgn"] = self.export_to_pgn(pgn_path)

        logger.info(f"Exported all formats to: {output_dir}")
        return exported_files


class ComparisonExporter:
    """Exports comparison logs to various formats."""

    def __init__(self, comparison_file_path: Path | str) -> None:
        """
        Initialize comparison exporter.

        Args:
            comparison_file_path: Path to comparison JSON file
        """
        self.comparison_file_path = Path(comparison_file_path)
        self.comparison_data: dict[str, Any] | None = None

    def load_comparison(self) -> dict[str, Any]:
        """Load comparison data from file."""
        if not self.comparison_file_path.exists():
            raise FileNotFoundError(f"Comparison file not found: {self.comparison_file_path}")

        # Check if compressed
        if self.comparison_file_path.suffix == ".gz":
            with gzip.open(self.comparison_file_path, "rt", encoding="utf-8") as f:
                self.comparison_data = json.load(f)
        else:
            with open(self.comparison_file_path, "r", encoding="utf-8") as f:
                self.comparison_data = json.load(f)

        logger.info(f"Loaded comparison from: {self.comparison_file_path}")
        return self.comparison_data

    def export_disagreements_to_csv(self, output_path: Path | str) -> Path:
        """
        Export disagreements to CSV.

        Args:
            output_path: Output file path

        Returns:
            Path to exported file
        """
        if self.comparison_data is None:
            self.load_comparison()

        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        positions = self.comparison_data.get("positions", [])

        # Filter disagreements
        disagreement_rows = []

        for pos in positions:
            comparison = pos.get("comparison", {})
            if comparison.get("has_disagreement", False):
                engines = comparison.get("engines", {})
                engine_names = list(engines.keys())

                if len(engine_names) >= 2:
                    row = {
                        "fen": pos.get("fen", ""),
                        "move_number": pos.get("move_number", 0),
                        "significance": comparison.get("significance", ""),
                        "eval_delta_cp": comparison.get("eval_delta_cp", 0),
                        "move_agreement": comparison.get("move_agreement", False),
                    }

                    # Add best moves from each engine
                    best_moves = comparison.get("best_moves", {})
                    for i, engine_name in enumerate(engine_names[:2]):
                        row[f"engine{i+1}_name"] = engine_name
                        row[f"engine{i+1}_move"] = best_moves.get(engine_name, "")

                        # Add scores
                        engine_data = engines.get(engine_name, {})
                        if isinstance(engine_data, dict):
                            score = engine_data.get("score", {})
                            if "value" in score:
                                score_val = score["value"]
                                if isinstance(score_val, dict):
                                    if "Cp" in score_val:
                                        row[f"engine{i+1}_score_cp"] = score_val["Cp"]
                                    elif "Mate" in score_val:
                                        row[f"engine{i+1}_score_mate"] = score_val["Mate"]

                    disagreement_rows.append(row)

        # Write CSV
        if disagreement_rows:
            fieldnames = list(disagreement_rows[0].keys())
            with open(output_path, "w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=fieldnames)
                writer.writeheader()
                writer.writerows(disagreement_rows)

        logger.info(f"Exported disagreements to CSV: {output_path}")
        return output_path
