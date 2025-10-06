#!/bin/bash
set -e

echo "🚀 Building Stockfish for En Croissant"

# Detect OS and architecture
OS=$(uname -s)
ARCH=$(uname -m)

# Get number of CPU cores for parallel compilation
if command -v nproc &> /dev/null; then
    CORES=$(nproc)
elif command -v sysctl &> /dev/null; then
    CORES=$(sysctl -n hw.ncpu)
else
    CORES=4
fi

echo "🖥️  Platform: $OS ($ARCH)"
echo "🔧 Using $CORES CPU cores for compilation"

# Create binaries directory
mkdir -p ./build/binaries

# Clone Stockfish if not exists
if [ ! -d "stockfish-source" ]; then
    echo "📥 Cloning Stockfish repository..."
    git clone --depth 1 --branch master https://github.com/official-stockfish/Stockfish.git stockfish-source
else
    echo "📁 Using existing Stockfish source"
fi

cd stockfish-source/src

# Determine build target based on OS and architecture
case "$OS" in
    "Linux")
        TARGET="stockfish-linux"
        COMP="gcc"
        if [ "$ARCH" = "x86_64" ]; then
            ARCH_FLAG="x86-64-modern"
        elif [ "$ARCH" = "aarch64" ]; then
            ARCH_FLAG="armv8"
        else
            echo "⚠️  Unknown architecture $ARCH, using x86-64-modern"
            ARCH_FLAG="x86-64-modern"
        fi
        EXTRA_FLAGS="-static-libgcc -static-libstdc++"
        ;;
    "Darwin")
        TARGET="stockfish-macos"
        COMP="clang"
        if [ "$ARCH" = "arm64" ]; then
            ARCH_FLAG="apple-silicon"
        else
            ARCH_FLAG="x86-64-modern"
        fi
        EXTRA_FLAGS=""
        ;;
    *)
        echo "❌ Unsupported OS: $OS"
        echo "Supported platforms: Linux, macOS"
        exit 1
        ;;
esac

echo "🔧 Building for $OS ($ARCH) -> $TARGET"
echo "🏗️  Architecture: $ARCH_FLAG, Compiler: $COMP"

# Clean previous builds
echo "🧹 Cleaning previous builds..."
make clean

# Build Stockfish with optimizations
echo "⚡ Compiling Stockfish with optimizations..."
make -j$CORES build \
    ARCH=$ARCH_FLAG \
    COMP=$COMP \
    CXXFLAGS="-O3 -flto -DNDEBUG" \
    LDFLAGS="$EXTRA_FLAGS"

# Check if build was successful
if [ ! -f "stockfish" ]; then
    echo "❌ Build failed - stockfish binary not found"
    exit 1
fi

# Copy binary to build directory
cp stockfish "../../build/binaries/$TARGET"
chmod +x "../../build/binaries/$TARGET"

cd ../..

echo "✅ Successfully built: build/binaries/$TARGET"

# Test the binary
echo "🧪 Testing built binary..."
timeout 10s echo "quit" | "./build/binaries/$TARGET" > /dev/null 2>&1 || {
    echo "❌ Binary test failed"
    exit 1
}

# Get binary size
BINARY_SIZE=$(ls -lh "./build/binaries/$TARGET" | awk '{print $5}')
echo "📦 Binary size: $BINARY_SIZE"

echo "✅ Build complete and tested!"
echo ""
echo "📋 Next steps:"
echo "   1. Run installation script: npm run install:unix"
echo "   2. Launch En Croissant and check Settings > Engines"
echo "   3. Look for 'Stockfish 16' in the engine list"
