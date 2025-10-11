"""
Main entry point for chess plugin subprocess.

This module runs the JSON-RPC bridge and handles analysis requests
from the Rust host application.
"""

from __future__ import annotations

import asyncio
import logging
import sys
from pathlib import Path
from typing import Any

from .analyzer import ConcurrentAnalyzer
from .bridge import Bridge
from .engine_manager import EngineManager
from .evaluator import EvaluationAggregator
from .models import EngineConfig, GoMode, Position

# Configure logging to stderr (stdout reserved for JSON-RPC)
logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] %(levelname)s [%(name)s] %(message)s",
    handlers=[logging.StreamHandler(sys.stderr)],
)

logger = logging.getLogger(__name__)


class ChessPluginService:
    """
    Main service coordinating all plugin components.

    Handles incoming JSON-RPC requests and manages engine lifecycle.
    """

    def __init__(self) -> None:
        """Initialize service components."""
        self.engine_manager = EngineManager()
        # Initialize analyzer without logging for now (will be configured per-request if needed)
        self.analyzer = ConcurrentAnalyzer(self.engine_manager, enable_logging=False)
        self.evaluator = EvaluationAggregator()
        self.bridge = Bridge()

        # Register JSON-RPC methods
        self.bridge.register_method("analyze", self.handle_analyze)
        self.bridge.register_method("configure_engines", self.handle_configure_engines)
        self.bridge.register_method("get_loaded_engines", self.handle_get_loaded_engines)
        self.bridge.register_method("shutdown_engine", self.handle_shutdown_engine)
        self.bridge.register_method("ping", self.handle_ping)

        logger.info("ChessPluginService initialized")

    async def handle_analyze(self, params: dict[str, Any]) -> dict[str, Any]:
        """
        Handle 'analyze' method request.

        Expected params:
        {
            "fen": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
            "moves": ["e2e4", "e7e5"],
            "engines": {
                "stockfish": {"path": "...", "options": {...}},
                "leela": {"path": "...", "options": {...}}
            },
            "go_mode": {"t": "Depth", "c": 20},
            "multipv": 3
        }

        Returns:
        {
            "stockfish": [{nodes, depth, score, uci_moves, san_moves, multipv, nps}, ...],
            "leela": [...],
            "consensus": {score, disagreement, metadata}
        }
        """
        logger.info("Received analyze request")

        # Parse parameters
        fen = params.get("fen", "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1")
        moves = params.get("moves", [])
        engines_config = params.get("engines", {})
        go_mode_data = params.get("go_mode", {"t": "Depth", "c": 20})
        multipv = params.get("multipv", 1)

        # Create position
        position = Position(fen=fen, moves=moves)

        # Parse go mode
        go_mode = GoMode.from_dict(go_mode_data)

        # Load engines if not already loaded
        for engine_name, engine_data in engines_config.items():
            if not self.engine_manager.is_loaded(engine_name):
                logger.info(f"Loading engine '{engine_name}'")
                config = EngineConfig.from_dict(engine_data)
                await self.engine_manager.load_engine(engine_name, config)

        # Run analysis
        results = await self.analyzer.analyze_position(
            position=position,
            go_mode=go_mode,
            multipv=multipv,
            engine_names=list(engines_config.keys()),
        )

        # Calculate consensus
        consensus_score, disagreement, metadata = self.evaluator.consensus_evaluation(results)

        # Compare moves
        move_agreement, engine_moves = self.evaluator.compare_moves(results)

        # Serialize results
        response_data = {}

        for engine_name, analysis_list in results.items():
            response_data[engine_name] = [result.to_dict() for result in analysis_list]

        # Add consensus information
        response_data["consensus"] = {
            "score": consensus_score.to_dict(),
            "disagreement": disagreement,
            "move_agreement": move_agreement,
            "engine_best_moves": engine_moves,
            "metadata": metadata,
            "description": self.evaluator.describe_evaluation(consensus_score),
        }

        logger.info(f"Analysis complete: {len(results)} engines, consensus={consensus_score}")

        return response_data

    async def handle_configure_engines(self, params: dict[str, Any]) -> dict[str, Any]:
        """
        Handle 'configure_engines' method request.

        Expected params:
        {
            "engines": {
                "stockfish": {"path": "...", "options": {...}},
                "leela": {"path": "...", "options": {...}}
            }
        }

        Returns:
        {
            "loaded": ["stockfish", "leela"]
        }
        """
        logger.info("Received configure_engines request")

        engines_config = params.get("engines", {})
        loaded = []

        for engine_name, engine_data in engines_config.items():
            try:
                config = EngineConfig.from_dict(engine_data)
                await self.engine_manager.load_engine(engine_name, config)
                loaded.append(engine_name)
                logger.info(f"Configured engine '{engine_name}'")
            except Exception as e:
                logger.error(f"Failed to configure engine '{engine_name}': {e}")

        return {"loaded": loaded}

    async def handle_get_loaded_engines(self, params: dict[str, Any]) -> dict[str, Any]:
        """
        Handle 'get_loaded_engines' method request.

        Returns:
        {
            "engines": ["stockfish", "leela"]
        }
        """
        engines = self.engine_manager.get_loaded_engines()
        return {"engines": engines}

    async def handle_shutdown_engine(self, params: dict[str, Any]) -> dict[str, Any]:
        """
        Handle 'shutdown_engine' method request.

        Expected params:
        {
            "name": "stockfish"
        }

        Returns:
        {
            "status": "ok"
        }
        """
        engine_name = params.get("name")

        if not engine_name:
            raise ValueError("Missing engine name")

        await self.engine_manager.shutdown_engine(engine_name)
        logger.info(f"Shut down engine '{engine_name}'")

        return {"status": "ok"}

    async def handle_ping(self, params: dict[str, Any]) -> dict[str, Any]:
        """
        Handle 'ping' method request (health check).

        Returns:
        {
            "status": "ok",
            "loaded_engines": ["stockfish", "leela"]
        }
        """
        return {
            "status": "ok",
            "loaded_engines": self.engine_manager.get_loaded_engines(),
        }

    async def run(self) -> None:
        """Run the service (blocking)."""
        logger.info("Starting chess plugin service")

        try:
            async with self.engine_manager:
                # Run bridge message loop
                await self.bridge.run()
        except KeyboardInterrupt:
            logger.info("Received interrupt signal")
        except Exception as e:
            logger.error(f"Service error: {e}", exc_info=True)
        finally:
            logger.info("Service shutting down")

    async def shutdown(self) -> None:
        """Shutdown the service gracefully."""
        logger.info("Shutting down service")
        await self.engine_manager.shutdown_all()
        self.bridge.stop()


def main() -> None:
    """Main entry point."""
    logger.info("Chess Plugin starting")
    logger.info(f"Python version: {sys.version}")

    service = ChessPluginService()

    try:
        asyncio.run(service.run())
    except Exception as e:
        logger.error(f"Fatal error: {e}", exc_info=True)
        sys.exit(1)

    logger.info("Chess Plugin stopped")
    sys.exit(0)


if __name__ == "__main__":
    main()
