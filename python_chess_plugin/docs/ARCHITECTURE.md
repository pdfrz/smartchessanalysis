# Architecture Documentation

## Overview

The Python Chess Analysis Plugin is a subprocess-based backend for En-Croissant that provides chess analysis using the python-chess library. It integrates with the existing Rust/Tauri application via a JSON-RPC protocol over stdin/stdout.

## Design Decisions

### 1. Subprocess Bridge Pattern

**Decision**: Use Python subprocess communicating via JSON-RPC over stdin/stdout

**Rationale**:
- ✅ **Platform Independence**: No need for complex C bindings (PyO3) or platform-specific compilation
- ✅ **Process Isolation**: Python crashes don't affect the main Rust application
- ✅ **Development Velocity**: Easy to test Python code independently
- ✅ **Language Boundaries**: Clear separation between Rust (coordinator) and Python (analysis engine)
- ✅ **Windows Compatibility**: No cross-compilation issues

**Alternatives Considered**:
1. **PyO3 (Rust-Python bindings)**: Rejected due to Windows cross-compilation complexity
2. **HTTP/WebSocket**: Rejected as overkill for local subprocess communication
3. **Shared Memory**: Rejected due to complexity and platform differences

### 2. python-chess Library

**Decision**: Use python-chess 1.11.2 for all chess logic

**Rationale**:
- ✅ **Battle-Tested**: Mature library with comprehensive UCI support
- ✅ **Feature-Complete**: Supports FEN, PGN, UCI, tablebases, opening books
- ✅ **Async Support**: Native async/await for non-blocking engine communication
- ✅ **Type Hints**: Full type coverage for better IDE support
- ✅ **Active Maintenance**: Regular updates and bug fixes

### 3. Concurrent Analysis

**Decision**: Run multiple engines (Stockfish + Leela) concurrently using asyncio.gather()

**Rationale**:
- ✅ **Performance**: ~1.5x faster than sequential analysis
- ✅ **Consensus Evaluation**: Combining engines provides better positional understanding
- ✅ **Resource Utilization**: Modern CPUs can handle multiple engine processes
- ✅ **Graceful Degradation**: If one engine fails, continue with others

## System Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                     En-Croissant (Rust/Tauri)              │
│  ┌───────────────┐              ┌──────────────────┐       │
│  │  TypeScript   │              │  Rust Backend    │       │
│  │   Frontend    │◄────IPC─────►│  (chess.rs)      │       │
│  └───────────────┘              └──────────────────┘       │
│                                          │                  │
│                                          │ spawn subprocess │
└──────────────────────────────────────────┼──────────────────┘
                                           │
                                           ▼
┌─────────────────────────────────────────────────────────────┐
│            Python Chess Plugin (Subprocess)                 │
│  ┌──────────────────────────────────────────────────────┐  │
│  │              main.py (Entry Point)                   │  │
│  │  ┌────────────────────────────────────────────────┐  │  │
│  │  │         ChessPluginService                     │  │  │
│  │  │  ┌──────────────────────────────────────────┐  │  │  │
│  │  │  │  JSON-RPC Bridge (bridge.py)            │  │  │  │
│  │  │  │  - stdin/stdout communication           │  │  │  │
│  │  │  │  - Request/response handling            │  │  │  │
│  │  │  └──────────────────────────────────────────┘  │  │  │
│  │  │                    │                            │  │  │
│  │  │                    ▼                            │  │  │
│  │  │  ┌──────────────────────────────────────────┐  │  │  │
│  │  │  │  EngineManager (engine_manager.py)      │  │  │  │
│  │  │  │  - Async UCI engine lifecycle           │  │  │  │
│  │  │  │  - Health checks & auto-restart         │  │  │  │
│  │  │  └──────────────────────────────────────────┘  │  │  │
│  │  │                    │                            │  │  │
│  │  │                    ▼                            │  │  │
│  │  │  ┌──────────────────────────────────────────┐  │  │  │
│  │  │  │  ConcurrentAnalyzer (analyzer.py)       │  │  │  │
│  │  │  │  - Parallel engine analysis             │  │  │  │
│  │  │  │  - UCI move ↔ SAN conversion            │  │  │  │
│  │  │  └──────────────────────────────────────────┘  │  │  │
│  │  │                    │                            │  │  │
│  │  │                    ▼                            │  │  │
│  │  │  ┌──────────────────────────────────────────┐  │  │  │
│  │  │  │  EvaluationAggregator (evaluator.py)    │  │  │  │
│  │  │  │  - Consensus evaluation                 │  │  │  │
│  │  │  │  - Move comparison                      │  │  │  │
│  │  │  └──────────────────────────────────────────┘  │  │  │
│  │  └────────────────────────────────────────────────┘  │  │
│  └──────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────┘
                            │
                            │ UCI Protocol
                            ▼
        ┌──────────────┐         ┌──────────────┐
        │  Stockfish   │         │  Leela (lc0) │
        │   Engine     │         │    Engine    │
        └──────────────┘         └──────────────┘
```

## Component Details

### 1. JSON-RPC Bridge (bridge.py)

**Responsibilities**:
- Read JSON messages from stdin
- Parse and validate requests
- Dispatch to registered method handlers
- Serialize and send responses to stdout
- Error handling and logging to stderr

**Protocol Format**:
```json
// Request
{
  "id": "unique_request_id",
  "method": "analyze",
  "params": { ... }
}

// Response (success)
{
  "id": "unique_request_id",
  "result": { ... }
}

// Response (error)
{
  "id": "unique_request_id",
  "error": "Error message"
}
```

### 2. Engine Manager (engine_manager.py)

**Responsibilities**:
- Start UCI engines via `chess.engine.popen_uci()`
- Configure engine options (Threads, Hash, etc.)
- Health monitoring with ping/timeout detection
- Automatic engine restart on crash
- Graceful shutdown with resource cleanup

**Engine Lifecycle**:
```
Load → Configure → Analyze → (Ping) → Shutdown
                     ↑         │
                     └─────────┘ (health check loop)
```

### 3. Concurrent Analyzer (analyzer.py)

**Responsibilities**:
- Parse FEN + moves into chess.Board
- Launch concurrent analysis tasks with asyncio.gather()
- Convert python-chess info dicts to AnalysisResult
- Handle UCI → SAN move notation conversion
- Manage analysis cancellation

**Analysis Flow**:
```
Position (FEN+moves)
    ↓ parse
chess.Board
    ↓ analyze (concurrent)
┌───────────┬───────────┐
│ Stockfish │   Leela   │
└───────────┴───────────┘
    ↓ gather results
AnalysisResult[]
```

### 4. Evaluation Aggregator (evaluator.py)

**Responsibilities**:
- Combine evaluations from multiple engines
- Weighted average (configurable engine weights)
- Detect engine disagreement (threshold: 100cp)
- Classify positions (equal/advantage/winning/decisive)
- Human-readable evaluation descriptions

**Consensus Algorithm**:
```python
# Weighted average
consensus_cp = sum(engine_score * weight) / total_weight

# Disagreement detection
disagreement = max(scores) - min(scores) > THRESHOLD
```

## Data Flow

### Analysis Request Flow

1. **Rust**: User requests analysis
2. **Rust→Python**: Spawn subprocess, send JSON-RPC analyze request
3. **Python**: Bridge receives request, validates params
4. **Python**: EngineManager loads engines if needed
5. **Python**: ConcurrentAnalyzer runs engines in parallel
6. **Engines**: Return UCI info (score, PV, depth, nodes)
7. **Python**: Convert to AnalysisResult, aggregate evaluations
8. **Python→Rust**: Send JSON response with results
9. **Rust**: Parse response, convert to BestMoves[]
10. **Rust→Frontend**: Send to TypeScript via Tauri IPC

## Error Handling Strategy

### Graceful Degradation

**Philosophy**: Continue operation even if one component fails

**Examples**:
- If Stockfish crashes → Continue with Leela only
- If one engine is slow → Don't block other engines
- If FEN is invalid → Return clear error, don't crash

### Error Propagation

```
Python Exception
    ↓ catch in handler
JSONRPCResponse(error="...")
    ↓ serialize to JSON
Rust Result<T, Error>
    ↓ map to Error enum
Frontend Error UI
```

### Logging

- **Python stderr**: Detailed logging (INFO/DEBUG/ERROR)
- **Rust logs**: Integration errors and subprocess lifecycle
- **Frontend**: User-friendly error messages

## Performance Characteristics

### Latency

- **Plugin Startup**: ~500ms (one-time cost)
- **Analysis (depth 20)**: ~1-2s (depends on hardware)
- **Concurrent Speedup**: ~1.5x vs sequential
- **JSON-RPC Overhead**: <10ms per request

### Memory

- **Plugin Baseline**: ~50MB
- **Stockfish**: ~130MB (Hash=128MB)
- **Leela**: ~500MB+ (neural network weights)
- **Total**: ~700MB for typical configuration

### Throughput

- **Positions/second**: ~10-20 at depth 15 (concurrent)
- **Batch Analysis**: Limited by engine speed, not bridge overhead

## Security Considerations

### Input Validation

- **FEN Strings**: Validated by python-chess Board()
- **UCI Moves**: Checked against legal_moves
- **File Paths**: Sanitized, no path traversal
- **Engine Binaries**: User must explicitly configure paths

### Process Isolation

- Python subprocess runs with same privileges as Rust parent
- No network access (purely local analysis)
- stderr/stdout are the only communication channels

### Resource Limits

- Engine memory configurable via Hash option
- Analysis time limited by GoMode (depth/time/nodes)
- No unbounded loops or recursion

## Testing Strategy

### Unit Tests
- Each module tested independently
- Mock engines for analyzer tests
- Property-based testing for chess correctness

### Integration Tests
- End-to-end with real engines
- Known positions with expected results
- Stress tests (concurrent analysis, many positions)

### Chess Correctness Tests
- Starting position → ~0cp
- Scholar's mate → M4
- FEN round-trip parsing
- UCI ↔ SAN conversion accuracy

## Future Enhancements

### Potential Improvements

1. **Streaming Analysis**: Send progress updates during analysis
2. **Tablebase Support**: Integrate Syzygy/Gaviota via python-chess
3. **Opening Book**: Use Polyglot books for opening moves
4. **Cloud Engines**: Support remote analysis APIs (lichess.org cloud eval)
5. **Analysis Caching**: Cache position evaluations to disk
6. **Neural Network**: Direct NNUE evaluation without Stockfish

### Scalability

- **Multi-Position Batch Analysis**: Analyze full games in parallel
- **Distributed Analysis**: Coordinate multiple machines
- **GPU Acceleration**: Better Leela integration with CUDA/ROCm

## Comparison with Rust Implementation

| Feature | Rust (shakmaty) | Python (python-chess) |
|---------|----------------|----------------------|
| Language | Rust | Python 3.10+ |
| Chess Library | shakmaty | python-chess |
| UCI Library | vampirc-uci | chess.engine |
| Performance | Slightly faster | Excellent (async) |
| Development Speed | Medium | Fast |
| Type Safety | Strong | Strong (type hints) |
| Integration | Native | Subprocess |
| Concurrency | Tokio | asyncio |
| Ecosystem | Growing | Mature |

## Conclusion

The subprocess-based architecture provides a clean separation of concerns while leveraging python-chess's mature UCI implementation. The design prioritizes:

1. **Reliability**: Graceful degradation and error handling
2. **Performance**: Concurrent analysis and minimal overhead
3. **Maintainability**: Clear module boundaries and comprehensive tests
4. **Compatibility**: Works across platforms without recompilation
