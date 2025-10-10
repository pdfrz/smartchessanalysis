# Python Chess Analysis Plugin for En-Croissant

A Python-based chess analysis backend for the En-Croissant chess GUI, using the powerful [python-chess](https://github.com/niklasf/python-chess) library (v1.11.2) for all chess logic and UCI engine communication.

## Features

- **Concurrent Multi-Engine Analysis**: Analyze positions with both Stockfish and Leela Chess Zero simultaneously
- **Full UCI Protocol Support**: Leverages python-chess's robust UCI implementation
- **Evaluation Consensus**: Combines evaluations from multiple engines with configurable weights
- **JSON-RPC Bridge**: Clean subprocess-based integration with the Rust host application
- **Type-Safe**: Full type hints throughout the codebase
- **Well-Tested**: Comprehensive unit and integration tests

## Requirements

- **Python**: 3.10 or higher (tested up to 3.13)
- **python-chess**: 1.11.2 (installed automatically)
- **Chess Engines**:
  - Stockfish (recommended: version 16+)
  - Leela Chess Zero (optional)

## Quick Start

### Installation

```bash
# Clone the repository
cd enhanced-chess-analysis/python_chess_plugin

# Create virtual environment
python -m venv venv

# Activate virtual environment
# Windows:
venv\Scripts\activate
# Linux/Mac:
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Or install in development mode
pip install -e .
```

### Configuration

1. Copy the example configuration:
```bash
cp config/engines.json.example config/engines.json
```

2. Edit `config/engines.json` to set your engine paths:
```json
{
  "engines": {
    "stockfish": {
      "path": "C:/path/to/stockfish.exe",
      "name": "Stockfish 16.1",
      "options": {
        "Threads": 4,
        "Hash": 128,
        "MultiPV": 1
      }
    }
  }
}
```

### Running as Standalone

```bash
# Test the plugin directly
python -m chess_plugin.main
```

The plugin will start and wait for JSON-RPC commands on stdin.

### Example JSON-RPC Request

```json
{
  "id": "req_001",
  "method": "analyze",
  "params": {
    "fen": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
    "moves": [],
    "engines": {
      "stockfish": {
        "path": "C:/engines/stockfish.exe",
        "options": {"Threads": 4, "Hash": 128}
      }
    },
    "go_mode": {"t": "Depth", "c": 20},
    "multipv": 3
  }
}
```

### Example JSON-RPC Response

```json
{
  "id": "req_001",
  "result": {
    "stockfish": [
      {
        "nodes": 1000000,
        "depth": 20,
        "score": {"value": {"Cp": 25}, "wdl": null},
        "uciMoves": ["e2e4", "e7e5", "g1f3"],
        "sanMoves": ["e4", "e5", "Nf3"],
        "multipv": 1,
        "nps": 500000
      }
    ],
    "consensus": {
      "score": {"value": {"Cp": 25}, "wdl": null},
      "disagreement": false,
      "description": "Position is equal"
    }
  }
}
```

## Architecture

### Components

1. **models.py**: Data models matching En-Croissant's Rust types
2. **bridge.py**: JSON-RPC communication over stdin/stdout
3. **engine_manager.py**: Async UCI engine lifecycle management
4. **analyzer.py**: Concurrent position analysis orchestration
5. **evaluator.py**: Multi-engine evaluation aggregation
6. **main.py**: Entry point and service coordinator

### Communication Flow

```
En-Croissant (Rust)
    ↓ spawn subprocess
Python Plugin (main.py)
    ↓ stdin/stdout JSON-RPC
ChessPluginService
    ↓ manages
EngineManager → Stockfish/Leela
    ↓ UCI protocol
ConcurrentAnalyzer → Analysis Results
    ↓ aggregates
EvaluationAggregator → Consensus
    ↓ JSON response
Back to Rust → Frontend (TypeScript)
```

## Development

### Running Tests

```bash
# Run all tests
pytest

# Run with coverage
pytest --cov=chess_plugin --cov-report=html

# Run specific test file
pytest tests/test_models.py -v
```

### Code Quality

```bash
# Format code
black src/ tests/

# Lint code
ruff check src/ tests/

# Type check
mypy src/
```

## Integration with En-Croissant

The plugin integrates with En-Croissant via a new Rust module that spawns the Python process and communicates over JSON-RPC. See `docs/INTEGRATION.md` for detailed integration steps.

### Rust Integration Points

1. **src-tauri/src/python_plugin.rs**: Rust module that spawns Python subprocess
2. **Tauri Command**: `get_best_moves_python` - Alternative to existing `get_best_moves`
3. **Frontend**: Optional toggle to switch between Rust (shakmaty) and Python (python-chess) backends

## API Reference

### Supported JSON-RPC Methods

#### `analyze`
Analyze a chess position with multiple engines.

**Parameters**:
- `fen`: Position in FEN notation
- `moves`: Array of UCI moves from FEN position
- `engines`: Engine configurations
- `go_mode`: Analysis mode (Depth/Time/Nodes/Infinite)
- `multipv`: Number of principal variations

**Returns**: Analysis results from each engine + consensus evaluation

#### `configure_engines`
Load and configure chess engines.

**Parameters**:
- `engines`: Engine configurations

**Returns**: List of successfully loaded engines

#### `ping`
Health check.

**Returns**: Status and loaded engines list

#### `shutdown`
Gracefully shutdown the plugin.

## Performance

- **Analysis Latency**: <2s for standard position at depth 20 (Stockfish on modern CPU)
- **Concurrent Analysis**: ~1.5x faster than sequential (Stockfish + Leela)
- **Memory Usage**: ~50MB baseline + engine memory (configurable via Hash option)
- **Startup Time**: <1s cold start

## Troubleshooting

### Engine Not Found
```
EngineError: Engine binary not found: /path/to/engine
```
**Solution**: Verify engine path in configuration file

### Python Version
```
This package requires Python 3.10+
```
**Solution**: Upgrade Python or use pyenv/conda to install Python 3.10

### Permission Denied (Windows)
```
PermissionError: [WinError 5] Access is denied
```
**Solution**: Mark engine executable as trusted or run from command prompt with admin rights

## License

GPL-3.0-only (same as En-Croissant)

## Contributing

Contributions welcome! Please:
1. Run tests before submitting: `pytest`
2. Format code: `black src/ tests/`
3. Update documentation for API changes

## Credits

- Built with [python-chess](https://github.com/niklasf/python-chess) by Niklas Fiekas
- Integrates with [En-Croissant](https://github.com/franciscoBSalgueiro/en-croissant) by Francisco Salgueiro
- Supports [Stockfish](https://stockfishchess.org/) and [Leela Chess Zero](https://lczero.org/)
