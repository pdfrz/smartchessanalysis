#!/bin/bash
set -e

echo "🎯 Installing Stockfish plugin for En Croissant"

# Function to detect the number of CPU cores
get_cpu_cores() {
    if command -v nproc &> /dev/null; then
        nproc
    elif command -v sysctl &> /dev/null; then
        sysctl -n hw.ncpu
    else
        echo 4
    fi
}

# Function to format file sizes
format_size() {
    local size=$1
    if [ $size -gt 1048576 ]; then
        echo "$(( size / 1048576 )) MB"
    elif [ $size -gt 1024 ]; then
        echo "$(( size / 1024 )) KB"
    else
        echo "$size bytes"
    fi
}

# Detect OS
OS=$(uname -s)
case "$OS" in
    "Linux") 
        BINARY="stockfish-linux"
        PLATFORM="Linux"
        ;;
    "Darwin") 
        BINARY="stockfish-macos"
        PLATFORM="macOS"
        ;;
    *) 
        echo "❌ Unsupported OS: $OS"
        echo "Supported platforms: Linux, macOS"
        exit 1
        ;;
esac

echo "🖥️  Platform: $PLATFORM"

# Find En Croissant app data directory
if [ "$OS" = "Darwin" ]; then
    APP_DATA="$HOME/Library/Application Support/en-croissant"
elif [ "$OS" = "Linux" ]; then
    if [ -n "$XDG_DATA_HOME" ]; then
        APP_DATA="$XDG_DATA_HOME/en-croissant"
    else
        APP_DATA="$HOME/.local/share/en-croissant"
    fi
fi

ENGINES_DIR="$APP_DATA/engines"
ENGINES_JSON="$ENGINES_DIR/engines.json"

echo "📂 En Croissant data directory: $APP_DATA"

# Check if En Croissant is installed
if [ ! -d "$APP_DATA" ]; then
    echo "❌ En Croissant not found at: $APP_DATA"
    echo ""
    echo "Please install En Croissant first:"
    echo "  Download from: https://www.encroissant.org/"
    echo "  Run En Croissant at least once to create the data directory"
    exit 1
fi

# Create engines directory if it doesn't exist
mkdir -p "$ENGINES_DIR"
echo "✅ Engines directory ready: $ENGINES_DIR"

# Check if binary exists
BINARY_PATH="./build/binaries/$BINARY"
if [ ! -f "$BINARY_PATH" ]; then
    echo "❌ Stockfish binary not found: $BINARY_PATH"
    echo ""
    echo "Please build Stockfish first:"
    echo "  npm run build:unix"
    echo ""
    echo "Or download a pre-built binary to ./build/binaries/"
    exit 1
fi

# Get binary size and check if it's reasonable
BINARY_SIZE=$(stat -f%z "$BINARY_PATH" 2>/dev/null || stat -c%s "$BINARY_PATH" 2>/dev/null || echo 0)
FORMATTED_SIZE=$(format_size $BINARY_SIZE)

if [ $BINARY_SIZE -lt 1000000 ]; then
    echo "⚠️  Warning: Binary size seems small ($FORMATTED_SIZE)"
    echo "   This might indicate a build issue"
fi

echo "📦 Binary size: $FORMATTED_SIZE"

# Test binary before installation
echo "🧪 Testing binary..."
if timeout 5s echo "quit" | "$BINARY_PATH" > /dev/null 2>&1; then
    echo "✅ Binary test passed"
else
    echo "❌ Binary test failed"
    echo "   The binary might not be compatible with this system"
    echo "   Continuing anyway - manual testing required"
fi

# Copy Stockfish binary
STOCKFISH_PATH="$ENGINES_DIR/stockfish"
cp "$BINARY_PATH" "$STOCKFISH_PATH"
chmod +x "$STOCKFISH_PATH"

echo "✅ Copied Stockfish binary to: $STOCKFISH_PATH"

# Create backup of engines.json if it exists
if [ -f "$ENGINES_JSON" ]; then
    BACKUP_PATH="$ENGINES_JSON.backup.$(date +%Y%m%d_%H%M%S)"
    cp "$ENGINES_JSON" "$BACKUP_PATH"
    echo "💾 Backed up engines.json to: $BACKUP_PATH"
fi

# Create or update engines.json
if [ ! -f "$ENGINES_JSON" ]; then
    echo "[]" > "$ENGINES_JSON"
    echo "📝 Created new engines.json"
fi

# Use Python to safely update JSON (more reliable than shell JSON manipulation)
python3 - << EOF
import json
import sys
import os

engines_file = "$ENGINES_JSON"
stockfish_path = "$STOCKFISH_PATH"
cpu_cores = $(get_cpu_cores)

# Read existing engines
try:
    with open(engines_file, 'r') as f:
        engines = json.load(f)
except Exception as e:
    print(f"❌ Error reading engines.json: {e}")
    engines = []

# Check if Stockfish already exists
stockfish_exists = False
for i, engine in enumerate(engines):
    if engine.get('name') == 'Stockfish 16':
        # Update existing entry
        engine['path'] = stockfish_path
        engine['loaded'] = True
        # Update thread count to match system
        if 'settings' in engine:
            for setting in engine['settings']:
                if setting['name'] == 'Threads':
                    setting['value'] = min(cpu_cores, 8)  # Cap at 8 threads
        stockfish_exists = True
        print("🔄 Updated existing Stockfish 16 configuration")
        break

if not stockfish_exists:
    # Add new Stockfish configuration
    stockfish_config = {
        "type": "local",
        "name": "Stockfish 16",
        "version": "16.0",
        "path": stockfish_path,
        "image": None,
        "elo": 3500,
        "downloadSize": None,
        "downloadLink": None,
        "loaded": True,
        "enabled": True,
        "go": {"t": "Infinite"},
        "settings": [
            {"name": "Hash", "value": 256},
            {"name": "Threads", "value": min(cpu_cores, 8)},
            {"name": "MultiPV", "value": 1},
            {"name": "UCI_AnalyseMode", "value": True},
            {"name": "UCI_Chess960", "value": False},
            {"name": "Contempt", "value": 0},
            {"name": "Use NNUE", "value": True},
            {"name": "UCI_ShowWDL", "value": False},
            {"name": "UCI_LimitStrength", "value": False},
            {"name": "Skill Level", "value": 20}
        ]
    }
    
    engines.append(stockfish_config)
    print("✅ Added Stockfish 16 to engines.json")

# Write back to file with proper formatting
try:
    with open(engines_file, 'w') as f:
        json.dump(engines, f, indent=2, ensure_ascii=False)
    print(f"💾 Successfully updated engines.json with {len(engines)} engines")
except Exception as e:
    print(f"❌ Error writing engines.json: {e}")
    sys.exit(1)
EOF

# Verify JSON syntax
if python3 -m json.tool "$ENGINES_JSON" > /dev/null 2>&1; then
    echo "✅ engines.json syntax verified"
else
    echo "❌ engines.json syntax error - restoring backup"
    if [ -f "$BACKUP_PATH" ]; then
        cp "$BACKUP_PATH" "$ENGINES_JSON"
    fi
    exit 1
fi

echo ""
echo "🎉 Installation complete!"
echo ""
echo "📋 Installation Summary:"
echo "   • Platform: $PLATFORM"
echo "   • Binary: $STOCKFISH_PATH"
echo "   • Size: $FORMATTED_SIZE"
echo "   • CPU Cores: $(get_cpu_cores)"
echo "   • Configuration: $ENGINES_JSON"
echo ""
echo "🚀 Next steps:"
echo "   1. Launch En Croissant"
echo "   2. Go to Settings > Engines"
echo "   3. Look for 'Stockfish 16' in the engine list"
echo "   4. Open any game/position and enable Stockfish analysis"
echo ""
echo "🔧 Optimization tips:"
echo "   • Increase Hash size for more RAM"
echo "   • Adjust Threads based on your CPU"
echo "   • Set MultiPV > 1 to see multiple best moves"
echo ""
echo "Enjoy your enhanced chess analysis! ♟️🔍"
