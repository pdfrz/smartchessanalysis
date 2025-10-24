<br />
<div align="center">
  <a href="https://github.com/franciscoBSalgueiro/en-croissant">
    <img width="115" height="115" src="https://github.com/franciscoBSalgueiro/en-croissant/blob/master/src-tauri/icons/icon.png" alt="Logo">
  </a>

<h3 align="center">Smart Chess Analysis (Fork of En Croissant)</h3>

  <p align="center">
    Advanced Chess Analysis with Dual-Engine EPL-Based Classification
    <br />
    <strong>Stockfish 17 + Leela Chess Zero (CUDA)</strong>
    <br />
    <br />
    <a href="https://discord.gg/tdYzfDbSSW">Discord Server</a>
    ·
    <a href="https://www.encroissant.org/download">Original Download</a>
    ·
    <a href="./EPL_IMPLEMENTATION_SUMMARY.md">Implementation Status</a>
  </p>
</div>

**Smart Chess Analysis** is a fork of En-Croissant enhanced with EPL (Expected Points Lost) based move classification, concurrent dual-engine analysis, and advanced tactical/strategic insights.


## Features

### Core Features (From En-Croissant)
- Store and analyze your games from [lichess.org](https://lichess.org) and [chess.com](https://chess.com)
- Multi-engine analysis. Supports all UCI engines
- Prepare a repertoire and train it with spaced repetition
- Simple engine and database installation and management
- Absolute or partial position search in the database

### Enhanced Features (Smart Chess Analysis)
- ✅ **Dual-Engine Concurrent Analysis**: Stockfish 17 + Leela Chess Zero analyze positions simultaneously
- ✅ **EPL-Based Move Classification**: 9-tier system (Best, Brilliant, Excellent, Good, Inaccuracy, Mistake, Blunder, Missed, Forced)
- ✅ **GPU Acceleration**: Leela Chess Zero with CUDA backend for neural network evaluation
- ✅ **Node-Based Leela Limits**: Prevents indefinite hangs (180,000 nodes per position)
- ✅ **Terminal Position Detection**: Properly handles checkmate/stalemate without analyzing illegal positions
- ✅ **PGN NAG Support**: Correctly parses Chess.com PGNs with annotation glyphs ($1, $6, $4, etc.)
- ✅ **Move-by-Move Logging**: Comprehensive INFO-level logs for debugging and validation
- ⚠️ **Accuracy Calculation**: Currently produces incoherent results (needs calibration)
- ⚠️ **Tactical Features**: Sacrifice/forcing/quiet move detection (implemented but needs validation)
- ⚠️ **Engine Synthesis**: Strategic summary combining both engines (partially implemented)

<img src="https://github.com/franciscoBSalgueiro/encroisssant-site/blob/master/assets/showcase.webp" />

## Current Status (2025-10-16)

**⚠️ PARTIALLY WORKING - RESULTS INCOHERENT**

The analysis system successfully completes game analysis without hanging. Both engines work concurrently, move classifications are generated, and the system returns results. However, accuracy calculations and EPL values appear incoherent and don't match expected chess analysis standards.

**What Works:**
- ✅ Full game analysis completes without hanging
- ✅ Stockfish + Leela concurrent analysis
- ✅ PGN parsing with NAG symbols
- ✅ Terminal position detection
- ✅ Move-by-move classification generation

**Known Issues:**
- ❌ Accuracy percentages don't correlate with game quality
- ❌ EPL values appear miscalibrated
- ❌ Move classifications are often incorrect
- ❌ Engine synthesis not generating properly

See [EPL_IMPLEMENTATION_SUMMARY.md](./EPL_IMPLEMENTATION_SUMMARY.md) for detailed status.

## Building from source

### Prerequisites

1. **Tauri Requirements**: Follow [Tauri documentation](https://tauri.app/v1/guides/getting-started/prerequisites)
2. **pnpm**: Install from [pnpm.io](https://pnpm.io/installation)
3. **Python 3.10+**: Required for chess analysis backend
4. **CUDA Toolkit** (optional): For Leela GPU acceleration

### Build Steps

```bash
git clone <this-repository-url>
cd smartchessanalysis
pnpm install
pnpm build
```

The built app can be found at `src-tauri/target/release`

### Python Plugin Setup

```bash
cd python_chess_plugin
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
pip install -e .
```

### Engine Configuration

1. Download Stockfish 17 from [stockfishchess.org](https://stockfishchess.org/download/)
2. Download Leela Chess Zero from [lczero.org](https://lczero.org/play/download/)
3. Update `python_chess_plugin/config/engines.json` with correct paths
4. For GPU support, ensure CUDA 12+ is installed

### Running Tests

```bash
cd python_chess_plugin
python test_epl_classification.py
```

## Donate

If you wish to support the development of this GUI, you can do so [here](https://encroissant.org/support). All donations are greatly appreciated!

## Contributing

### Priority Areas (2025-10-16)

**HIGH PRIORITY - Accuracy Issues:**
1. Validate EPL calculation against Chess.com/Lichess benchmark games
2. Review perspective handling in evaluation conversions
3. Test ACPL inverse function calibration
4. Fix incoherent accuracy percentages

**MEDIUM PRIORITY - Feature Completion:**
1. Complete engine synthesis generation
2. Validate tactical feature detection
3. Improve brilliant move detection heuristics
4. Add frontend validation for suspicious values

For general contributing guidelines, refer to the [Contributing guide](./CONTRIBUTING.md) from the original En-Croissant project.

## Known Technical Debt

1. **EPL Formula Calibration**: k-constant (0.00368) may not be optimal for Stockfish 17
2. **Perspective Handling**: Potential sign errors in white/black perspective conversions
3. **Score Normalization**: `Score.from_chess_score()` behavior needs audit
4. **Leela WDL Integration**: Win/Draw/Loss probabilities not fully integrated
5. **Engine Synthesis**: Strategic summary generation incomplete

## Changelog

### Version 2.1.0 (2025-10-16)
- ✅ Fixed Leela hanging: Node-based limits (180,000 nodes)
- ✅ Terminal position detection for checkmate/stalemate
- ✅ NAG symbol support in PGN parser
- ✅ Concurrent engine stability improvements
- ⚠️ Known issue: Incoherent accuracy calculations

### Version 2.0.0 (2025-10-12)
- EPL-based classification system
- Dual-engine concurrent analysis
- Brilliant move detection
- MultiPV integration

### Version 1.0.0 (2025-10-11)
- Fork from En-Croissant
- Initial GPU CUDA support
- Basic game analysis
