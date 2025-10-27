"""
Engine configuration profiles for different analysis modes.

Provides optimized settings for Stockfish and Leela based on:
- Speed requirements (Fast/Balanced/Deep)
- Analysis focus (Tactical/Strategic)
- Available system resources (CPU cores, RAM)
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any


class AnalysisProfile(Enum):
    """Analysis profile types."""

    FAST = "fast"  # Quick analysis: 15-20s per game
    BALANCED = "balanced"  # Standard analysis: 2-3min per game (default)
    DEEP = "deep"  # Thorough analysis: 8-10min per game
    STRATEGIC = "strategic"  # Emphasis on Leela: 4-5min per game


@dataclass
class EngineConfig:
    """Engine configuration settings."""

    # Stockfish settings
    stockfish_depth: int
    stockfish_threads: int
    stockfish_hash_mb: int
    stockfish_multipv: int
    stockfish_use_syzygy: bool = False
    stockfish_syzygy_path: str = ""

    # Leela settings
    leela_nodes: int
    leela_threads: int = 2
    leela_nncache_size: int = 200000
    leela_smart_pruning: bool = False
    leela_temperature: float = 0.0  # 0 = deterministic

    # Analysis settings
    include_leela: bool = True
    concurrent_analysis: bool = True

    def to_stockfish_options(self) -> dict[str, Any]:
        """Convert to Stockfish UCI options."""
        options = {
            "Threads": self.stockfish_threads,
            "Hash": self.stockfish_hash_mb,
            "MultiPV": self.stockfish_multipv,
            "UCI_ShowWDL": True,
            "UCI_AnalyseMode": True,  # Enable analysis mode for deeper search
        }

        if self.stockfish_use_syzygy and self.stockfish_syzygy_path:
            options["SyzygyPath"] = self.stockfish_syzygy_path

        return options

    def to_leela_options(self) -> dict[str, Any]:
        """Convert to Leela options."""
        options = {
            "Backend": "cuda-auto",  # Use GPU if available
            "NNCacheSize": self.leela_nncache_size,
            "MinibatchSize": 256,
        }

        if self.leela_threads > 1:
            options["Threads"] = self.leela_threads

        return options


class EngineProfileManager:
    """
    Manages engine configuration profiles.

    Auto-detects system resources and provides optimized configs.
    """

    def __init__(self) -> None:
        """Initialize profile manager."""
        self.cpu_cores = self._detect_cpu_cores()
        self.available_ram_mb = self._detect_available_ram()

    def get_profile(self, profile: AnalysisProfile) -> EngineConfig:
        """
        Get engine configuration for specified profile.

        Args:
            profile: Analysis profile type

        Returns:
            EngineConfig with optimized settings
        """
        if profile == AnalysisProfile.FAST:
            return self._create_fast_profile()
        elif profile == AnalysisProfile.BALANCED:
            return self._create_balanced_profile()
        elif profile == AnalysisProfile.DEEP:
            return self._create_deep_profile()
        elif profile == AnalysisProfile.STRATEGIC:
            return self._create_strategic_profile()
        else:
            return self._create_balanced_profile()  # Default

    def _create_fast_profile(self) -> EngineConfig:
        """
        Create Fast profile (15-20s per game).

        Optimized for quick analysis with minimal accuracy loss.
        """
        return EngineConfig(
            stockfish_depth=15,
            stockfish_threads=min(self.cpu_cores - 2, 8),
            stockfish_hash_mb=min(512, self.available_ram_mb // 4),
            stockfish_multipv=3,
            leela_nodes=50000,  # Reduced from 180k
            leela_smart_pruning=True,  # Enable for 2-3x speedup
            leela_nncache_size=200000,
        )

    def _create_balanced_profile(self) -> EngineConfig:
        """
        Create Balanced profile (2-3min per game).

        Good balance of speed and accuracy. Default setting.
        """
        return EngineConfig(
            stockfish_depth=20,
            stockfish_threads=min(self.cpu_cores - 2, 12),
            stockfish_hash_mb=min(1024, self.available_ram_mb // 3),
            stockfish_multipv=3,
            leela_nodes=180000,  # Current default
            leela_smart_pruning=False,
            leela_nncache_size=500000,
        )

    def _create_deep_profile(self) -> EngineConfig:
        """
        Create Deep profile (8-10min per game).

        Maximum accuracy, thorough analysis with tablebases.
        """
        return EngineConfig(
            stockfish_depth=25,
            stockfish_threads=min(self.cpu_cores - 2, 16),
            stockfish_hash_mb=min(2048, self.available_ram_mb // 2),
            stockfish_multipv=5,  # More alternatives
            stockfish_use_syzygy=True,  # Enable tablebases if available
            stockfish_syzygy_path="",  # Set by user if tablebases installed
            leela_nodes=500000,  # Deep analysis
            leela_smart_pruning=False,
            leela_nncache_size=2000000,  # Large cache
        )

    def _create_strategic_profile(self) -> EngineConfig:
        """
        Create Strategic profile (4-5min per game).

        Emphasis on Leela for positional understanding.
        """
        return EngineConfig(
            stockfish_depth=18,
            stockfish_threads=min(self.cpu_cores - 2, 6),
            stockfish_hash_mb=min(512, self.available_ram_mb // 4),
            stockfish_multipv=3,
            leela_nodes=300000,  # Higher than balanced
            leela_smart_pruning=False,
            leela_nncache_size=1000000,
            leela_temperature=0.0,  # Deterministic for analysis
        )

    def _detect_cpu_cores(self) -> int:
        """Detect number of CPU cores."""
        try:
            import multiprocessing

            return multiprocessing.cpu_count()
        except Exception:
            return 4  # Default fallback

    def _detect_available_ram(self) -> int:
        """
        Detect available RAM in MB.

        Returns:
            Available RAM in megabytes
        """
        try:
            import psutil

            # Get available memory (not total, but actually available)
            available_bytes = psutil.virtual_memory().available
            return int(available_bytes / (1024 * 1024))  # Convert to MB
        except ImportError:
            # psutil not available, estimate conservatively
            return 4096  # Assume 4GB available

    def print_system_info(self) -> str:
        """
        Print system resource information.

        Returns:
            Formatted string with system info
        """
        return (
            f"System Resources Detected:\n"
            f"  CPU Cores: {self.cpu_cores}\n"
            f"  Available RAM: {self.available_ram_mb} MB\n"
            f"\n"
            f"Recommended Profiles:\n"
            f"  Fast: {self._get_profile_description(AnalysisProfile.FAST)}\n"
            f"  Balanced: {self._get_profile_description(AnalysisProfile.BALANCED)}\n"
            f"  Deep: {self._get_profile_description(AnalysisProfile.DEEP)}\n"
            f"  Strategic: {self._get_profile_description(AnalysisProfile.STRATEGIC)}\n"
        )

    def _get_profile_description(self, profile: AnalysisProfile) -> str:
        """Get profile description with settings."""
        config = self.get_profile(profile)
        return (
            f"Stockfish depth {config.stockfish_depth}, "
            f"{config.stockfish_threads} threads, "
            f"{config.stockfish_hash_mb}MB hash | "
            f"Leela {config.leela_nodes} nodes"
        )


# Convenience function
def get_default_config() -> EngineConfig:
    """
    Get default engine configuration (Balanced profile).

    Returns:
        EngineConfig with balanced settings
    """
    manager = EngineProfileManager()
    return manager.get_profile(AnalysisProfile.BALANCED)
