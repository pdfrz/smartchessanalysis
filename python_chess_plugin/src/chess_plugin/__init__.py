"""
Python Chess Analysis Plugin for En-Croissant.

This package provides a python-chess based analysis backend that integrates
with the En-Croissant chess GUI. It supports concurrent analysis with both
Stockfish and Leela Chess Zero engines via the UCI protocol.

The plugin communicates with the Rust host application via JSON-RPC over
stdin/stdout using a subprocess bridge pattern.
"""

from __future__ import annotations

__version__ = "0.1.0"
__author__ = "En-Croissant Contributors"
__license__ = "GPL-3.0-only"

# Re-export main components for convenient imports
from .models import AnalysisResult, EngineConfig, Score
from .engine_manager import EngineManager
from .analyzer import ConcurrentAnalyzer
from .evaluator import EvaluationAggregator

__all__ = [
    "__version__",
    "AnalysisResult",
    "EngineConfig",
    "Score",
    "EngineManager",
    "ConcurrentAnalyzer",
    "EvaluationAggregator",
]
