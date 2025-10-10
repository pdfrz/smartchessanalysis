# Integration Guide

This guide explains how to integrate the Python Chess Analysis Plugin with En-Croissant.

## Prerequisites

- Python 3.10 or higher installed and in PATH
- Stockfish engine binary (optional: Leela Chess Zero)
- En-Croissant source code (`enhanced-chess-analysis/`)

## Step 1: Install Python Plugin

### 1.1 Create Virtual Environment

```bash
cd enhanced-chess-analysis/python_chess_plugin

# Create virtual environment
python -m venv venv

# Activate (Windows)
venv\Scripts\activate

# Activate (Linux/Mac)
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

### 1.2 Verify Installation

```bash
# Test import
python -c "import chess; print(chess.__version__)"
# Should output: 1.11.2 (or compatible version)

# Run unit tests
pytest
```

## Step 2: Configure Engine Paths

### 2.1 Create Configuration File

```bash
cp config/engines.json.example config/engines.json
```

### 2.2 Edit Configuration

Edit `config/engines.json` with your engine paths:

```json
{
  "engines": {
    "stockfish": {
      "path": "C:/Users/YourName/engines/stockfish.exe",
      "name": "Stockfish 16.1",
      "options": {
        "Threads": 4,
        "Hash": 128,
        "MultiPV": 1
      }
    },
    "leela": {
      "path": "C:/Users/YourName/engines/lc0.exe",
      "name": "Leela Chess Zero",
      "options": {
        "Threads": 2,
        "Backend": "cuda"
      }
    }
  }
}
```

**Important**: Use absolute paths! En-Croissant may use different engine paths from the existing engines.json.

## Step 3: Integrate with Rust Backend

### 3.1 Add Python Plugin Module to Rust

Edit `src-tauri/src/main.rs`:

```rust
mod python_plugin;  // Add this line
```

### 3.2 Register Plugin State

In `main.rs`, add the plugin state to the Tauri builder:

```rust
use std::sync::Arc;
use tauri::async_runtime::Mutex;
use crate::python_plugin::PythonPlugin;

// In the AppState struct:
pub struct AppState {
    // ... existing fields ...
    python_plugin: Arc<Mutex<Option<PythonPlugin>>>,
}

// In main():
tauri::Builder::default()
    // ... existing setup ...
    .manage(Arc::new(Mutex::new(None::<PythonPlugin>)))
    // ... rest of setup ...
```

### 3.3 Register Tauri Commands

Add Python plugin commands to the specta builder in `main.rs`:

```rust
let specta_builder = tauri_specta::Builder::new()
    .commands(tauri_specta::collect_commands!(
        // ... existing commands ...
        get_best_moves_python,
        ping_python_plugin,
        shutdown_python_plugin
    ))
    // ... rest of builder ...
```

### 3.4 Add Python Plugin Imports

In `src-tauri/src/main.rs`:

```rust
use crate::python_plugin::{
    get_best_moves_python,
    ping_python_plugin,
    shutdown_python_plugin,
};
```

## Step 4: Update Cargo.toml (Optional)

If you need additional dependencies for JSON handling, they should already be present in `Cargo.toml`:

```toml
serde_json = "1.0"
serde = { version = "1.0", features = ["derive"] }
```

## Step 5: TypeScript Integration (Frontend)

### 5.1 Regenerate TypeScript Bindings

The bindings will be auto-generated when you build:

```bash
cd enhanced-chess-analysis
pnpm build
```

This creates/updates `src/bindings/generated.ts` with the new commands.

### 5.2 Add UI Toggle (Optional)

Create a settings option to choose between Rust and Python backends.

In a settings component:

```typescript
import { commands } from "@/bindings";

// Add state
const [analysisBackend, setAnalysisBackend] = useState<"rust" | "python">("rust");

// Use appropriate command based on selection
const analyzePosition = async () => {
  if (analysisBackend === "python") {
    return await commands.getBestMovesPython(/* ... */);
  } else {
    return await commands.getBestMoves(/* ... */);
  }
};
```

## Step 6: Testing the Integration

### 6.1 Test Python Plugin Standalone

First, verify the Python plugin works independently:

```bash
cd python_chess_plugin

# Activate venv
venv\Scripts\activate

# Run plugin
python -m chess_plugin.main
```

Then send a test request via stdin (paste this JSON and press Enter):

```json
{"id":"test1","method":"ping","params":{}}
```

Expected response:
```json
{"id":"test1","result":{"status":"ok","loaded_engines":[]}}
```

Press Ctrl+C to exit.

### 6.2 Test from En-Croissant

Build and run En-Croissant:

```bash
cd enhanced-chess-analysis
pnpm dev
```

In the browser console:

```javascript
// Test ping
await window.__TAURI_INVOKE__("ping_python_plugin");

// Test analysis (with actual engine path)
await window.__TAURI_INVOKE__("get_best_moves_python", {
  id: "test",
  enginePath: "C:/path/to/stockfish.exe",
  tab: "test-tab",
  goMode: { t: "Depth", c: 15 },
  options: {
    fen: "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
    moves: [],
    extraOptions: [
      { name: "Threads", value: "2" },
      { name: "Hash", value: "64" }
    ]
  }
});
```

### 6.3 Check Logs

**Python logs** (stderr):
- Should see: "Bridge started, waiting for messages..."
- Should see: "Received analyze request"

**Rust logs** (console output):
- Should see subprocess spawn messages

## Step 7: Production Deployment

### 7.1 Bundle Python with Application

For distribution, you may need to bundle Python:

**Option A**: Embed Python (pyoxidizer)
**Option B**: Require user to install Python 3.10+
**Option C**: Bundle standalone Python distribution

### 7.2 Modify Python Path in Rust

Edit `python_plugin.rs` to use bundled Python:

```rust
// Use bundled Python path
let python_exe = app.path_resolver()
    .resource_dir()
    .unwrap()
    .join("python/python.exe");
```

### 7.3 Include Plugin in Bundle

Add to `tauri.conf.json`:

```json
{
  "tauri": {
    "bundle": {
      "resources": [
        "python_chess_plugin/**"
      ]
    }
  }
}
```

## Troubleshooting

### Issue: "Python not found"

**Solution**: Ensure Python is in PATH or provide absolute path

```rust
PythonPlugin::new(Some(PathBuf::from("C:/Python310/python.exe")))
```

### Issue: "Module 'chess' not found"

**Solution**: Activate venv or install globally

```bash
pip install chess==1.11.2
```

### Issue: "Engine binary not found"

**Solution**: Use absolute paths in config.json

### Issue: "Subprocess hangs"

**Symptoms**: Request never returns

**Debugging**:
1. Check Python stderr logs
2. Test plugin standalone (Step 6.1)
3. Verify JSON-RPC format

**Common cause**: Invalid JSON request

### Issue: "Permission denied (Windows)"

**Solution**: Mark engine executable as safe:
- Right-click engine → Properties → Unblock
- Or run from elevated command prompt

## Advanced Configuration

### Custom Engine Options

Configure Stockfish NNUE:

```json
{
  "engines": {
    "stockfish": {
      "options": {
        "Threads": 8,
        "Hash": 2048,
        "MultiPV": 3,
        "UCI_AnalyseMode": "true",
        "EvalFile": "path/to/nn-13406b1dcbe0.nnue"
      }
    }
  }
}
```

### Leela Chess Zero Backend Selection

```json
{
  "engines": {
    "leela": {
      "options": {
        "Backend": "cuda-fp16",
        "BackendOptions": "gpu=0",
        "Threads": 2,
        "NNCacheSize": "5000000",
        "WeightsFile": "path/to/weights.pb.gz"
      }
    }
  }
}
```

### Analysis Profiles

Define presets in config.json:

```json
{
  "analysis_profiles": {
    "quick": {
      "go_mode": { "t": "Depth", "c": 12 },
      "multipv": 1
    },
    "thorough": {
      "go_mode": { "t": "Time", "c": 30000 },
      "multipv": 5
    }
  }
}
```

## Performance Tuning

### Memory Settings

Adjust based on available RAM:

```json
{
  "stockfish": {
    "options": {
      "Hash": 2048  // MB (2GB)
    }
  },
  "leela": {
    "options": {
      "NNCacheSize": "10000000"  // positions
    }
  }
}
```

### Thread Settings

Match your CPU core count:

```json
{
  "options": {
    "Threads": 8  // For 8-core CPU
  }
}
```

### Analysis Time Limits

Balance speed vs accuracy:

- **Fast**: `{"t": "Depth", "c": 15}` → ~1s
- **Balanced**: `{"t": "Depth", "c": 20}` → ~2-3s
- **Deep**: `{"t": "Depth", "c": 25}` → ~10-15s

## Support

For issues specific to:
- **Python Plugin**: Check `python_chess_plugin/README.md`
- **En-Croissant**: See main repository issues
- **python-chess**: Visit https://python-chess.readthedocs.io/
