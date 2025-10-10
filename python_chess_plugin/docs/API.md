# API Documentation

Complete reference for all Python Chess Plugin APIs, including JSON-RPC methods and Python classes.

## JSON-RPC Methods

All methods follow the JSON-RPC 2.0 protocol over stdin/stdout.

### Request Format

```json
{
  "id": "unique_request_id",
  "method": "method_name",
  "params": { /* method-specific parameters */ }
}
```

### Response Format

**Success**:
```json
{
  "id": "unique_request_id",
  "result": { /* method result */ }
}
```

**Error**:
```json
{
  "id": "unique_request_id",
  "error": "Error message"
}
```

---

## Methods

### `analyze`

Analyze a chess position with one or more engines.

**Request Parameters**:

```typescript
{
  fen: string;              // Position in FEN notation
  moves: string[];          // UCI moves from FEN position
  engines: {
    [name: string]: {
      path: string;         // Path to engine binary
      options: {            // UCI options
        [key: string]: any;
      };
    };
  };
  go_mode: GoMode;         // Analysis time/depth limits
  multipv: number;         // Number of principal variations (default: 1)
}
```

**GoMode Formats**:

```typescript
// Depth-based
{ "t": "Depth", "c": 20 }

// Time-based (milliseconds)
{ "t": "Time", "c": 5000 }

// Nodes-based
{ "t": "Nodes", "c": 1000000 }

// Infinite
{ "t": "Infinite" }

// Players time
{
  "t": "PlayersTime",
  "c": {
    "white": 60000,    // ms
    "black": 60000,
    "winc": 1000,
    "binc": 1000
  }
}
```

**Response**:

```typescript
{
  [engineName: string]: AnalysisResult[];  // Results per engine
  consensus: {
    score: Score;
    disagreement: boolean;
    move_agreement: boolean;
    engine_best_moves: { [name: string]: string };
    metadata: {
      type: "centipawn" | "mate";
      engine_scores?: { [name: string]: number };
      classification?: string;
    };
    description: string;
  };
}
```

**AnalysisResult**:

```typescript
{
  nodes: number;        // Nodes searched
  depth: number;        // Search depth
  score: Score;         // Evaluation
  uciMoves: string[];   // Principal variation (UCI)
  sanMoves: string[];   // Principal variation (SAN)
  multipv: number;      // PV line number
  nps: number;          // Nodes per second
}
```

**Score**:

```typescript
{
  value: { Cp: number } | { Mate: number };
  wdl: [number, number, number] | null;  // Win/Draw/Loss
}
```

**Example**:

```json
// Request
{
  "id": "analyze_001",
  "method": "analyze",
  "params": {
    "fen": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
    "moves": [],
    "engines": {
      "stockfish": {
        "path": "C:/engines/stockfish.exe",
        "options": {
          "Threads": 4,
          "Hash": 128,
          "MultiPV": 1
        }
      }
    },
    "go_mode": { "t": "Depth", "c": 20 },
    "multipv": 3
  }
}

// Response
{
  "id": "analyze_001",
  "result": {
    "stockfish": [
      {
        "nodes": 1523641,
        "depth": 20,
        "score": { "value": { "Cp": 25 }, "wdl": null },
        "uciMoves": ["e2e4", "e7e5", "g1f3", "b8c6"],
        "sanMoves": ["e4", "e5", "Nf3", "Nc6"],
        "multipv": 1,
        "nps": 761820
      },
      {
        "nodes": 1523641,
        "depth": 20,
        "score": { "value": { "Cp": 20 }, "wdl": null },
        "uciMoves": ["d2d4", "d7d5", "c2c4"],
        "sanMoves": ["d4", "d5", "c4"],
        "multipv": 2,
        "nps": 761820
      }
    ],
    "consensus": {
      "score": { "value": { "Cp": 25 }, "wdl": null },
      "disagreement": false,
      "move_agreement": true,
      "engine_best_moves": { "stockfish": "e2e4" },
      "metadata": {
        "type": "centipawn",
        "classification": "equal"
      },
      "description": "Position is equal"
    }
  }
}
```

---

### `configure_engines`

Load and configure engines without starting analysis.

**Request Parameters**:

```typescript
{
  engines: {
    [name: string]: {
      path: string;
      options: { [key: string]: any };
    };
  };
}
```

**Response**:

```typescript
{
  loaded: string[];  // Successfully loaded engine names
}
```

**Example**:

```json
{
  "id": "cfg_001",
  "method": "configure_engines",
  "params": {
    "engines": {
      "stockfish": {
        "path": "C:/engines/stockfish.exe",
        "options": { "Threads": 4, "Hash": 128 }
      },
      "leela": {
        "path": "C:/engines/lc0.exe",
        "options": { "Threads": 2, "Backend": "cuda" }
      }
    }
  }
}
```

---

### `get_loaded_engines`

Get list of currently loaded engines.

**Request Parameters**: None (empty object)

**Response**:

```typescript
{
  engines: string[];
}
```

**Example**:

```json
// Request
{
  "id": "list_001",
  "method": "get_loaded_engines",
  "params": {}
}

// Response
{
  "id": "list_001",
  "result": {
    "engines": ["stockfish", "leela"]
  }
}
```

---

### `shutdown_engine`

Shutdown a specific engine.

**Request Parameters**:

```typescript
{
  name: string;
}
```

**Response**:

```typescript
{
  status: "ok";
}
```

**Example**:

```json
{
  "id": "shutdown_001",
  "method": "shutdown_engine",
  "params": {
    "name": "stockfish"
  }
}
```

---

### `ping`

Health check / keep-alive.

**Request Parameters**: None (empty object)

**Response**:

```typescript
{
  status: "ok";
  loaded_engines: string[];
}
```

**Example**:

```json
// Request
{
  "id": "ping_001",
  "method": "ping",
  "params": {}
}

// Response
{
  "id": "ping_001",
  "result": {
    "status": "ok",
    "loaded_engines": ["stockfish"]
  }
}
```

---

### `shutdown`

Gracefully shutdown the plugin.

**Request Parameters**: None (empty object)

**Response**:

```typescript
{
  result: "ok"
}
```

After this command, the plugin will exit.

---

## Python API

### Classes

#### `chess_plugin.models.Score`

Represents a chess position evaluation.

**Attributes**:
- `value: int | None` - Centipawns (positive = white advantage)
- `mate: int | None` - Moves to mate (positive = white mates)
- `wdl: tuple[int, int, int] | None` - Win/Draw/Loss probabilities

**Methods**:

```python
@classmethod
def from_chess_score(
    cls,
    score: chess.engine.Score,
    turn: chess.Color
) -> Score:
    """Convert from python-chess Score."""

def to_dict(self) -> dict[str, Any]:
    """Serialize to dictionary."""

@classmethod
def from_dict(cls, data: dict[str, Any]) -> Score:
    """Deserialize from dictionary."""

def __repr__(self) -> str:
    """Human-readable representation (e.g., "+0.25", "M5")."""
```

**Example**:

```python
from chess_plugin.models import Score

# Centipawn score
score = Score(value=50)  # +0.50 pawns
print(score)  # "+0.50"

# Mate score
mate_score = Score(mate=3)  # White mates in 3
print(mate_score)  # "M3"
```

---

#### `chess_plugin.models.AnalysisResult`

Analysis result from an engine.

**Attributes**:
- `nodes: int` - Nodes searched
- `depth: int` - Search depth
- `score: Score` - Evaluation
- `uci_moves: list[str]` - Principal variation (UCI)
- `san_moves: list[str]` - Principal variation (SAN)
- `multipv: int` - MultiPV line number
- `nps: int` - Nodes per second
- `seldepth: int` - Selective depth
- `time: int` - Time spent (milliseconds)

**Methods**:

```python
def to_dict(self) -> dict[str, Any]:
    """Serialize to dictionary."""

@classmethod
def from_dict(cls, data: dict[str, Any]) -> AnalysisResult:
    """Deserialize from dictionary."""
```

---

#### `chess_plugin.engine_manager.EngineManager`

Manages chess engine lifecycle.

**Methods**:

```python
async def load_engine(
    self,
    name: str,
    config: EngineConfig
) -> None:
    """Load and configure an engine."""

async def get_engine(
    self,
    name: str
) -> chess.engine.SimpleEngine:
    """Get loaded engine (with health check)."""

async def restart_engine(self, name: str) -> None:
    """Restart crashed engine."""

async def shutdown_engine(self, name: str) -> None:
    """Shutdown specific engine."""

async def shutdown_all(self) -> None:
    """Shutdown all engines."""

def is_loaded(self, name: str) -> bool:
    """Check if engine is loaded."""

def get_loaded_engines(self) -> list[str]:
    """Get list of loaded engine names."""
```

**Example**:

```python
from chess_plugin.engine_manager import EngineManager
from chess_plugin.models import EngineConfig

async def main():
    async with EngineManager() as manager:
        config = EngineConfig(
            path="/path/to/stockfish",
            options={"Threads": 4, "Hash": 128}
        )
        await manager.load_engine("stockfish", config)

        engine = await manager.get_engine("stockfish")
        # Use engine...
```

---

#### `chess_plugin.analyzer.ConcurrentAnalyzer`

Coordinates concurrent analysis.

**Methods**:

```python
async def analyze_position(
    self,
    position: Position,
    go_mode: GoMode,
    multipv: int = 1,
    engine_names: list[str] | None = None
) -> dict[str, list[AnalysisResult]]:
    """
    Analyze position with multiple engines concurrently.

    Returns:
        Dictionary mapping engine name to analysis results
    """
```

**Example**:

```python
from chess_plugin.analyzer import ConcurrentAnalyzer
from chess_plugin.models import Position, GoMode, GoModeType

async def analyze():
    analyzer = ConcurrentAnalyzer(engine_manager)

    position = Position(
        fen=chess.STARTING_FEN,
        moves=[]
    )

    go_mode = GoMode(mode_type=GoModeType.DEPTH, value=20)

    results = await analyzer.analyze_position(
        position=position,
        go_mode=go_mode,
        multipv=3
    )

    # results = {
    #     "stockfish": [AnalysisResult(...), ...],
    #     "leela": [AnalysisResult(...), ...]
    # }
```

---

#### `chess_plugin.evaluator.EvaluationAggregator`

Aggregates multi-engine evaluations.

**Methods**:

```python
def consensus_evaluation(
    self,
    results: dict[str, list[AnalysisResult]]
) -> tuple[Score, bool, dict[str, Any]]:
    """
    Calculate consensus evaluation.

    Returns:
        (consensus_score, disagreement_detected, metadata)
    """

def classify_evaluation(self, centipawns: int) -> str:
    """Classify position (equal/advantage/winning/decisive)."""

def describe_evaluation(self, score: Score) -> str:
    """Human-readable evaluation description."""

def compare_moves(
    self,
    results: dict[str, list[AnalysisResult]]
) -> tuple[bool, dict[str, str]]:
    """
    Compare best moves from engines.

    Returns:
        (agreement, engine_best_moves)
    """

def find_interesting_alternatives(
    self,
    results: dict[str, list[AnalysisResult]],
    max_alternatives: int = 3
) -> list[dict[str, Any]]:
    """Find interesting alternative moves."""
```

**Example**:

```python
from chess_plugin.evaluator import EvaluationAggregator

aggregator = EvaluationAggregator(
    weights={"stockfish": 0.6, "leela": 0.4}
)

# After getting analysis results...
consensus, disagreement, metadata = aggregator.consensus_evaluation(results)

print(aggregator.describe_evaluation(consensus))
# "White is slightly better (+0.35)"

agreement, moves = aggregator.compare_moves(results)
if not agreement:
    print(f"Engines disagree! Stockfish: {moves['stockfish']}, Leela: {moves['leela']}")
```

---

## Error Codes

All errors are returned as strings in the `error` field of JSON-RPC responses.

**Common Errors**:

- `"Unknown method: <method>"` - Invalid JSON-RPC method
- `"Engine '<name>' not loaded"` - Attempted to use unloaded engine
- `"Engine binary not found: <path>"` - Invalid engine path
- `"Invalid position: <details>"` - Invalid FEN or illegal moves
- `"Engine '<name>' crashed"` - Engine terminated unexpectedly
- `"Failed to load engine '<name>': <details>"` - Engine initialization failed

---

## Type Definitions (TypeScript)

For TypeScript integration, these types are auto-generated via tauri-specta:

```typescript
// From src/bindings/generated.ts

export type Score = {
  value: { Cp: number } | { Mate: number };
  wdl: [number, number, number] | null;
};

export type BestMoves = {
  nodes: number;
  depth: number;
  score: Score;
  uciMoves: string[];
  sanMoves: string[];
  multipv: number;
  nps: number;
};

export type GoMode =
  | { t: "Depth"; c: number }
  | { t: "Time"; c: number }
  | { t: "Nodes"; c: number }
  | { t: "Infinite" }
  | {
      t: "PlayersTime";
      c: {
        white: number;
        black: number;
        winc: number;
        binc: number;
      };
    };

export type EngineOptions = {
  fen: string;
  moves: string[];
  extraOptions: EngineOption[];
};

export type EngineOption = {
  name: string;
  value: string;
};
```

---

## Versioning

The plugin follows Semantic Versioning (SemVer):

- **MAJOR**: Incompatible API changes
- **MINOR**: Backward-compatible functionality additions
- **PATCH**: Backward-compatible bug fixes

Current version: **0.1.0** (alpha)

---

## Deprecation Policy

When APIs are deprecated:
1. Marked as `@deprecated` in docstrings
2. Warning logged when used
3. Removed in next MAJOR version

Deprecated APIs will be supported for at least one MINOR version before removal.
