"""
GPU detection and capability analysis for chess engines.

This module detects NVIDIA CUDA GPUs and determines the best backend
configuration for Leela Chess Zero.
"""

from __future__ import annotations

import logging
import re
import subprocess
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


class Backend(Enum):
    """Supported engine backends."""

    CUDNN = "cudnn"
    CUDA = "cuda"
    OPENCL = "opencl"
    BLAS = "blas"
    DNNL = "dnnl"
    EIGEN = "eigen"
    UNKNOWN = "unknown"


@dataclass
class GPUInfo:
    """Information about detected GPU."""

    name: str
    memory_mb: int | None = None
    cuda_version: str | None = None
    compute_capability: str | None = None
    driver_version: str | None = None
    available: bool = True

    def to_dict(self) -> dict[str, Any]:
        """Serialize to dictionary."""
        return {
            "name": self.name,
            "memory_mb": self.memory_mb,
            "cuda_version": self.cuda_version,
            "compute_capability": self.compute_capability,
            "driver_version": self.driver_version,
            "available": self.available,
        }


@dataclass
class BackendInfo:
    """Information about detected engine backend."""

    backend: Backend
    available: bool
    gpu_info: GPUInfo | None = None
    error_message: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize to dictionary."""
        return {
            "backend": self.backend.value,
            "available": self.available,
            "gpu_info": self.gpu_info.to_dict() if self.gpu_info else None,
            "error_message": self.error_message,
        }


class GPUDetector:
    """
    Detects GPU capabilities and recommends optimal engine configuration.

    Supports multiple detection methods:
    1. lc0 --show-backend (engine-specific)
    2. nvidia-smi (NVIDIA GPUs)
    3. System checks for CUDA/OpenCL libraries
    """

    def __init__(self) -> None:
        """Initialize GPU detector."""
        self.gpu_info: GPUInfo | None = None
        self.available_backends: list[BackendInfo] = []

    def detect_all(self, lc0_path: str | Path | None = None) -> BackendInfo:
        """
        Detect GPU and available backends.

        Args:
            lc0_path: Path to lc0 executable (for backend detection)

        Returns:
            Best available backend info
        """
        logger.info("Starting GPU detection")

        # Try to detect GPU via nvidia-smi
        self.gpu_info = self._detect_nvidia_smi()

        # Try to detect backends via lc0
        if lc0_path:
            self.available_backends = self._detect_lc0_backends(lc0_path)
        else:
            logger.info("No lc0 path provided, skipping backend detection")

        # Determine best backend
        best_backend = self._select_best_backend()

        logger.info(f"GPU detection complete: {best_backend.backend.value} (available={best_backend.available})")

        return best_backend

    def _detect_nvidia_smi(self) -> GPUInfo | None:
        """
        Detect NVIDIA GPU using nvidia-smi.

        Returns:
            GPUInfo if GPU detected, None otherwise
        """
        try:
            logger.debug("Attempting nvidia-smi detection")

            result = subprocess.run(
                ["nvidia-smi", "--query-gpu=name,memory.total,driver_version", "--format=csv,noheader,nounits"],
                capture_output=True,
                text=True,
                timeout=5,
            )

            if result.returncode == 0 and result.stdout.strip():
                # Parse nvidia-smi output: "GPU Name, Memory MB, Driver Version"
                parts = result.stdout.strip().split(",")
                if len(parts) >= 3:
                    gpu_info = GPUInfo(
                        name=parts[0].strip(),
                        memory_mb=int(float(parts[1].strip())),
                        driver_version=parts[2].strip(),
                        available=True,
                    )

                    # Try to get CUDA version
                    cuda_result = subprocess.run(
                        ["nvidia-smi", "--query-gpu=cuda_version", "--format=csv,noheader"],
                        capture_output=True,
                        text=True,
                        timeout=5,
                    )
                    if cuda_result.returncode == 0:
                        cuda_version = cuda_result.stdout.strip()
                        if cuda_version and cuda_version != "N/A":
                            gpu_info.cuda_version = cuda_version

                    logger.info(f"Detected GPU: {gpu_info.name} ({gpu_info.memory_mb} MB)")
                    return gpu_info

        except FileNotFoundError:
            logger.debug("nvidia-smi not found in PATH")
        except subprocess.TimeoutExpired:
            logger.warning("nvidia-smi timed out")
        except Exception as e:
            logger.debug(f"nvidia-smi detection failed: {e}")

        return None

    def _detect_lc0_backends(self, lc0_path: str | Path) -> list[BackendInfo]:
        """
        Detect available backends using lc0 --show-backend.

        Args:
            lc0_path: Path to lc0 executable

        Returns:
            List of available backends
        """
        backends = []
        lc0_path = Path(lc0_path)

        if not lc0_path.exists():
            logger.warning(f"lc0 executable not found: {lc0_path}")
            return backends

        try:
            logger.debug(f"Running lc0 --show-backend: {lc0_path}")

            result = subprocess.run(
                [str(lc0_path), "--show-backend"],
                capture_output=True,
                text=True,
                timeout=10,
            )

            if result.returncode == 0:
                # Parse backend output
                output = result.stdout + result.stderr

                # Look for backend identifiers
                backend_patterns = {
                    Backend.CUDNN: r"cudnn|cuda-fp16|cuda-auto",
                    Backend.CUDA: r"cuda(?!nn)",
                    Backend.OPENCL: r"opencl",
                    Backend.BLAS: r"blas|openblas",
                    Backend.DNNL: r"dnnl",
                    Backend.EIGEN: r"eigen",
                }

                for backend_type, pattern in backend_patterns.items():
                    if re.search(pattern, output, re.IGNORECASE):
                        backend_info = BackendInfo(
                            backend=backend_type, available=True, gpu_info=self.gpu_info
                        )
                        backends.append(backend_info)
                        logger.info(f"Detected backend: {backend_type.value}")

                # If no specific backend found but lc0 ran, assume at least CPU backend
                if not backends:
                    logger.info("No specific backends detected, assuming CPU backend")
                    backends.append(BackendInfo(backend=Backend.EIGEN, available=True))

            else:
                logger.warning(f"lc0 --show-backend failed with code {result.returncode}")
                logger.debug(f"stderr: {result.stderr}")

        except subprocess.TimeoutExpired:
            logger.warning("lc0 --show-backend timed out")
        except Exception as e:
            logger.error(f"Error detecting lc0 backends: {e}")

        return backends

    def _select_best_backend(self) -> BackendInfo:
        """
        Select the best available backend.

        Priority order:
        1. cuDNN (best for NVIDIA GPUs)
        2. CUDA (good for NVIDIA GPUs)
        3. OpenCL (good for AMD/other GPUs)
        4. DNNL (optimized CPU)
        5. BLAS (CPU)
        6. Eigen (CPU fallback)

        Returns:
            Best available backend
        """
        priority_order = [
            Backend.CUDNN,
            Backend.CUDA,
            Backend.OPENCL,
            Backend.DNNL,
            Backend.BLAS,
            Backend.EIGEN,
        ]

        for backend_type in priority_order:
            for backend_info in self.available_backends:
                if backend_info.backend == backend_type and backend_info.available:
                    return backend_info

        # Fallback: return unknown backend
        logger.warning("No backend detected, returning unknown")
        return BackendInfo(
            backend=Backend.UNKNOWN,
            available=False,
            error_message="No compatible backend found",
        )

    def get_recommended_options(self, backend: BackendInfo) -> dict[str, Any]:
        """
        Get recommended UCI options for the detected backend.

        Args:
            backend: Backend information

        Returns:
            Dictionary of recommended UCI options
        """
        options: dict[str, Any] = {}

        if backend.backend == Backend.CUDNN:
            # cuDNN optimizations
            options["Backend"] = "cudnn"

            # GPU configuration based on detected GPU
            if backend.gpu_info and backend.gpu_info.memory_mb:
                if backend.gpu_info.memory_mb >= 8000:  # 8+ GB
                    options["BackendOptions"] = "gpu=0,max_batch=1024"
                    options["MinibatchSize"] = "256"
                elif backend.gpu_info.memory_mb >= 4000:  # 4-8 GB
                    options["BackendOptions"] = "gpu=0,max_batch=512"
                    options["MinibatchSize"] = "128"
                else:  # < 4 GB
                    options["BackendOptions"] = "gpu=0,max_batch=256"
                    options["MinibatchSize"] = "64"
            else:
                # Conservative defaults
                options["BackendOptions"] = "gpu=0,max_batch=512"
                options["MinibatchSize"] = "128"

            options["Threads"] = "2"
            options["NNCacheSize"] = "2000000"

        elif backend.backend == Backend.CUDA:
            # Standard CUDA
            options["Backend"] = "cuda"
            options["BackendOptions"] = "gpu=0"
            options["Threads"] = "2"
            options["NNCacheSize"] = "2000000"

        elif backend.backend == Backend.OPENCL:
            # OpenCL for AMD/other GPUs
            options["Backend"] = "opencl"
            options["Threads"] = "2"
            options["NNCacheSize"] = "1000000"

        elif backend.backend in [Backend.DNNL, Backend.BLAS, Backend.EIGEN]:
            # CPU backends
            options["Backend"] = backend.backend.value
            options["Threads"] = "4"  # More threads for CPU
            options["NNCacheSize"] = "500000"

        return options

    def get_detection_summary(self) -> dict[str, Any]:
        """
        Get summary of detection results.

        Returns:
            Dictionary with detection summary
        """
        return {
            "gpu_detected": self.gpu_info is not None,
            "gpu_info": self.gpu_info.to_dict() if self.gpu_info else None,
            "available_backends": [b.to_dict() for b in self.available_backends],
            "best_backend": self._select_best_backend().to_dict(),
        }


def detect_gpu_capabilities(lc0_path: str | Path | None = None) -> BackendInfo:
    """
    Convenience function to detect GPU capabilities.

    Args:
        lc0_path: Path to lc0 executable

    Returns:
        Best available backend info
    """
    detector = GPUDetector()
    return detector.detect_all(lc0_path)
