#!/usr/bin/env python
"""
Test script for GPU detection and CUDA backend configuration.

Run this script to verify your GPU setup and get recommended Leela configuration.
"""

import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent / "src"))

from chess_plugin.gpu_detector import GPUDetector


def main():
    print("=" * 70)
    print("GPU Detection and CUDA Configuration Test")
    print("=" * 70)
    print()

    # Initialize detector
    detector = GPUDetector()

    # Check for nvidia-smi first
    print("[1/3] Detecting NVIDIA GPU via nvidia-smi...")
    gpu_info = detector._detect_nvidia_smi()

    if gpu_info:
        print(f"✓ GPU Detected: {gpu_info.name}")
        print(f"  Memory: {gpu_info.memory_mb} MB")
        print(f"  Driver Version: {gpu_info.driver_version}")
        if gpu_info.cuda_version:
            print(f"  CUDA Version: {gpu_info.cuda_version}")
    else:
        print("✗ No NVIDIA GPU detected via nvidia-smi")
        print("  This is normal if:")
        print("  - You don't have an NVIDIA GPU")
        print("  - NVIDIA drivers are not installed")
        print("  - nvidia-smi is not in PATH")

    print()

    # Check lc0 backends
    print("[2/3] Detecting lc0 backends...")

    lc0_paths = [
        Path("lc0-v0.32.0-windows-cpu-dnnl/lc0.exe"),
        Path("lc0-cuda/lc0.exe"),
        Path("engines/lc0-cuda/lc0.exe"),
    ]

    lc0_found = None
    for lc0_path in lc0_paths:
        if lc0_path.exists():
            lc0_found = lc0_path
            print(f"✓ Found lc0 at: {lc0_path}")
            break

    if lc0_found:
        backends = detector._detect_lc0_backends(lc0_found)
        if backends:
            print(f"  Available backends ({len(backends)}):")
            for backend in backends:
                print(f"    - {backend.backend.value}")
        else:
            print("  Could not detect backends (this may be normal)")
    else:
        print("✗ lc0 executable not found")
        print("  Searched in:")
        for path in lc0_paths:
            print(f"    - {path}")

    print()

    # Full detection and recommendations
    print("[3/3] Getting recommendations...")
    backend_info = detector.detect_all(lc0_found)

    print(f"\nBest Available Backend: {backend_info.backend.value}")
    print(f"Available: {backend_info.available}")

    if backend_info.error_message:
        print(f"Error: {backend_info.error_message}")

    # Get recommended options
    if backend_info.available:
        print("\n" + "=" * 70)
        print("Recommended Leela UCI Options:")
        print("=" * 70)

        recommended = detector.get_recommended_options(backend_info)
        for key, value in recommended.items():
            print(f"  {key}: {value}")

        print("\nAdd these to your config/engines.json:")
        print('  "leela": {')
        print(f'    "path": "{lc0_found if lc0_found else "path/to/lc0.exe"}",')
        print('    "options": {')
        for i, (key, value) in enumerate(recommended.items()):
            comma = "," if i < len(recommended) - 1 else ""
            if isinstance(value, str):
                print(f'      "{key}": "{value}"{comma}')
            else:
                print(f'      "{key}": {value}{comma}')
        print('    }')
        print('  }')

    # Summary
    print("\n" + "=" * 70)
    print("Detection Summary:")
    print("=" * 70)

    summary = detector.get_detection_summary()
    print(f"GPU Detected: {summary['gpu_detected']}")

    if summary['gpu_info']:
        print(f"GPU: {summary['gpu_info']['name']}")
        print(f"Memory: {summary['gpu_info']['memory_mb']} MB")

    print(f"Best Backend: {summary['best_backend']['backend']}")
    print(f"Backend Available: {summary['best_backend']['available']}")

    print("\n" + "=" * 70)

    # Performance expectations
    if backend_info.backend.value in ["cuda", "cudnn"]:
        print("\nExpected Performance (Leela):")
        if gpu_info and gpu_info.name:
            if "RTX 40" in gpu_info.name or "RTX 30" in gpu_info.name:
                print("  🚀 High-end GPU: 30,000-100,000 nps")
            elif "RTX" in gpu_info.name or "GTX 16" in gpu_info.name:
                print("  ⚡ Mid-range GPU: 10,000-30,000 nps")
            else:
                print("  ✓ GPU acceleration: 5,000-15,000 nps")
        else:
            print("  ✓ CUDA available: 10,000-50,000 nps (GPU-dependent)")
        print("  vs CPU: 500-2,000 nps (10-50x faster)")
    else:
        print("\nExpected Performance (Leela):")
        print("  CPU mode: 500-2,000 nps")
        print("  Recommendation: Install CUDA for 10-50x speedup")

    print()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\nTest interrupted by user")
        sys.exit(1)
    except Exception as e:
        print(f"\n\nError during test: {e}")
        import traceback

        traceback.print_exc()
        sys.exit(1)
