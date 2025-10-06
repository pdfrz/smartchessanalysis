# 📖 Detailed Installation Guide

This guide provides comprehensive instructions for installing the Stockfish plugin for En Croissant on all supported platforms.

## 📋 Prerequisites

### System Requirements

| Component | Minimum | Recommended |
|-----------|---------|-------------|
| **RAM** | 2GB | 8GB+ |
| **CPU** | 2 cores | 4+ cores |
| **Storage** | 100MB | 500MB |
| **OS** | Windows 10+ / macOS 10.14+ / Linux | Latest versions |

### Required Software

1. **En Croissant Desktop Application**
   - Download from: https://www.encroissant.org/
   - Run at least once to create data directories

2. **Node.js and npm** (for building)
   - Node.js 16.0.0 or later
   - Download from: https://nodejs.org/

3. **Git** (for cloning repository)
   - Download from: https://git-scm.com/

4. **Build Tools** (platform-specific, see below)

## 🖥️ Platform-Specific Setup

### Windows Setup

#### Option 1: MSYS2 (Recommended)
```powershell
# Install MSYS2
winget install MSYS2.MSYS2
# OR download installer from https://www.msys2.org/

# Open MSYS2 terminal and install build tools
pacman -S mingw-w64-x86_64-gcc mingw-w64-x86_64-make git
```

#### Option 2: Visual Studio Build Tools
```powershell
# Download Visual Studio Installer
# Install "C++ build tools" workload
# Includes MSVC compiler and Windows SDK
```

#### Option 3: Git for Windows with MinGW
```powershell
# Download Git for Windows (includes MinGW)
# Ensure "Git Bash" and "MinGW" options are selected during installation
```

### macOS Setup

```bash
# Install Xcode Command Line Tools
xcode-select --install

# Verify installation
gcc --version
make --version
```

### Linux Setup

#### Ubuntu/Debian:
```bash
sudo apt update
sudo apt install build-essential git nodejs npm
```

#### CentOS/RHEL/Fedora:
```bash
# CentOS/RHEL
sudo yum groupinstall "Development Tools"
sudo yum install git nodejs npm

# Fedora
sudo dnf groupinstall "Development Tools"
sudo dnf install git nodejs npm
```

#### Arch Linux:
```bash
sudo pacman -S base-devel git nodejs npm
```

#### Alpine Linux:
```bash
sudo apk add build-base git nodejs npm
```

## 🚀 Installation Steps

### Step 1: Download Plugin

```bash
# Clone the repository
git clone https://github.com/your-repo/en-croissant-stockfish-plugin.git
cd en-croissant-stockfish-plugin

# Verify contents
ls -la
```

Expected files:
```
├── README.md
├── package.json
├── build/
│   ├── build-stockfish.sh
│   └── build-stockfish.ps1
├── install/
│   ├── install.sh
│   ├── install.ps1
│   └── stockfish-config.json
├── test/
│   └── verify-installation.py
└── docs/
    └── INSTALLATION.md
```

### Step 2: Build Stockfish

#### Windows:
```powershell
# Option 1: Use npm script (recommended)
npm run build:windows

# Option 2: Run PowerShell script directly
powershell -ExecutionPolicy Bypass -File .\build\build-stockfish.ps1

# Option 3: Manual build (advanced users)
git clone https://github.com/official-stockfish/Stockfish.git
cd Stockfish\src
make build ARCH=x86-64-modern COMP=mingw
```

#### macOS/Linux:
```bash
# Option 1: Use npm script (recommended)
npm run build:unix

# Option 2: Run shell script directly
bash ./build/build-stockfish.sh

# Option 3: Manual build (advanced users)
git clone https://github.com/official-stockfish/Stockfish.git
cd Stockfish/src
make build ARCH=x86-64-modern
```

#### Build Output:
Successful build will create:
- Windows: `./build/binaries/stockfish-windows.exe`
- macOS: `./build/binaries/stockfish-macos`
- Linux: `./build/binaries/stockfish-linux`

### Step 3: Install Plugin

#### Windows:
```powershell
# Option 1: Use npm script (recommended)
npm run install:windows

# Option 2: Run PowerShell script directly
powershell -ExecutionPolicy Bypass -File .\install\install.ps1
```

#### macOS/Linux:
```bash
# Option 1: Use npm script (recommended)
npm run install:unix

# Option 2: Run shell script directly
bash ./install/install.sh
```

#### Installation Process:
1. **Detects En Croissant data directory**
2. **Creates backup of existing engines.json**
3. **Copies Stockfish binary to engines folder**
4. **Updates engines.json with Stockfish configuration**
5. **Verifies installation integrity**

### Step 4: Verify Installation

```bash
# Run comprehensive verification
npm run verify

# Or run Python script directly
python3 ./test/verify-installation.py
```

The verification script tests:
- ✅ Environment setup
- ✅ Binary existence and permissions
- ✅ Binary execution
- ✅ UCI protocol communication
- ✅ JSON configuration validity
- ✅ Analysis simulation
- ✅ Performance metrics

## 🔍 Post-Installation Verification

### Manual Testing

1. **Launch En Croissant**
   ```bash
   # On most systems, En Croissant should be in Applications or Start Menu
   ```

2. **Navigate to Engine Settings**
   - Go to: **Settings** → **Engines**
   - Look for **"Stockfish 16"** in the engine list

3. **Verify Engine Status**
   - Engine should show as **"Loaded: ✅"**
   - Engine should show as **"Enabled: ✅"**

4. **Test Analysis**
   - Open any chess position (or start from initial position)
   - Go to **Analysis** panel
   - Enable **Stockfish 16**
   - Should see analysis starting within 1-2 seconds

5. **Check Analysis Output**
   - Depth should increase progressively (1, 2, 3, 4, ...)
   - Evaluation should show (e.g., "+0.25", "=", "-0.15")
   - Principal variation should show best moves
   - Time and nodes per second should be displayed

### Engine Configuration Test

1. **Open Engine Settings**
   - Go to: **Settings** → **Engines**
   - Select **"Stockfish 16"**

2. **Verify Default Settings**
   ```json
   {
     "Hash": 256,
     "Threads": 4,
     "MultiPV": 1,
     "UCI_AnalyseMode": true,
     "Use NNUE": true
   }
   ```

3. **Test Setting Changes**
   - Change **MultiPV** to 3
   - Start analysis
   - Should see 3 best moves instead of 1

## 🐛 Troubleshooting Installation

### Common Build Issues

#### Windows: "make: command not found"
```powershell
# MSYS2 not in PATH, use full MSYS2 terminal
# OR install via winget:
winget install MSYS2.MSYS2

# Then in MSYS2 terminal:
pacman -S mingw-w64-x86_64-gcc mingw-w64-x86_64-make
```

#### macOS: "xcrun: error: invalid active developer path"
```bash
# Install Xcode Command Line Tools
sudo xcode-select --install

# If already installed, reset:
sudo xcode-select --reset
```

#### Linux: "gcc: command not found"
```bash
# Ubuntu/Debian
sudo apt install build-essential

# CentOS/RHEL
sudo yum groupinstall "Development Tools"

# Arch
sudo pacman -S base-devel
```

### Common Installation Issues

#### "En Croissant not found"
```bash
# Make sure En Croissant is installed and has been run at least once
# Data directory locations:
# Windows: %APPDATA%\en-croissant
# macOS: ~/Library/Application Support/en-croissant  
# Linux: ~/.local/share/en-croissant
```

#### "Permission denied" (Linux/macOS)
```bash
# Make sure script is executable
chmod +x ./install/install.sh
chmod +x ./build/build-stockfish.sh

# Run with explicit interpreter
bash ./install/install.sh
```

#### "engines.json syntax error"
```bash
# Validate JSON syntax
python -m json.tool engines.json

# Or use online validator: https://jsonlint.com/

# Restore from backup if needed
cp engines.json.backup engines.json
```

### Advanced Troubleshooting

#### Debug Mode Installation

**Windows:**
```powershell
# Run with verbose output
powershell -ExecutionPolicy Bypass -File .\install\install.ps1 -Verbose
```

**Linux/macOS:**
```bash
# Run with debug output
bash -x ./install/install.sh
```

#### Clean Installation
```bash
# Remove any existing installation
rm -f ~/.local/share/en-croissant/engines/stockfish*  # Linux
rm -f "~/Library/Application Support/en-croissant/engines/stockfish*"  # macOS
del "%APPDATA%\en-croissant\engines\stockfish*"  # Windows

# Clean build artifacts
npm run clean

# Rebuild and reinstall
npm run build:unix && npm run install:unix    # Linux/macOS
npm run build:windows && npm run install:windows  # Windows
```

#### Manual Installation

If automated scripts fail, you can install manually:

1. **Build Stockfish manually:**
   ```bash
   git clone https://github.com/official-stockfish/Stockfish.git
   cd Stockfish/src
   make build ARCH=x86-64-modern
   ```

2. **Copy binary to En Croissant:**
   ```bash
   # Find your En Croissant data directory
   # Copy stockfish binary to engines/ subdirectory
   # Make sure it's executable (Linux/macOS): chmod +x stockfish
   ```

3. **Update engines.json manually:**
   ```json
   // Add this object to the engines array in engines.json:
   {
     "type": "local",
     "name": "Stockfish 16",
     "version": "16.0", 
     "path": "/full/path/to/stockfish",
     "loaded": true,
     "enabled": true,
     // ... (see install/stockfish-config.json for complete config)
   }
   ```

## 📊 Performance Optimization

### Hardware-Specific Builds

#### Intel BMI2 Support:
```bash
# Check if your CPU supports BMI2
grep bmi2 /proc/cpuinfo  # Linux
sysctl machdep.cpu.features | grep BMI2  # macOS

# Build with BMI2 support
make build ARCH=x86-64-bmi2
```

#### ARM/Apple Silicon:
```bash
# macOS Apple Silicon
make build ARCH=apple-silicon

# Linux ARM64
make build ARCH=armv8
```

#### High-Performance Build:
```bash
# Maximum optimization (longer compile time)
make build ARCH=x86-64-modern COMP=gcc CXXFLAGS="-O3 -flto -march=native -mtune=native"
```

### Memory and CPU Configuration

The installer automatically configures optimal settings based on your system:

```python
# CPU threads: min(cpu_cores, 8) with 1-2 cores left for system
threads = min(multiprocessing.cpu_count(), 8)

# Memory: Conservative default, user can increase
hash_size = 256  # MB, can be increased to 25-50% of total RAM
```

## ✅ Installation Checklist

Print this checklist and check off each step:

- [ ] **Prerequisites installed**
  - [ ] En Croissant desktop app installed and run once
  - [ ] Node.js 16+ and npm installed
  - [ ] Git installed
  - [ ] Platform-specific build tools installed

- [ ] **Repository cloned and build completed**
  - [ ] Repository cloned successfully
  - [ ] Build script executed without errors
  - [ ] Binary file created in `./build/binaries/`

- [ ] **Plugin installed**
  - [ ] Installation script completed successfully
  - [ ] No error messages during installation
  - [ ] Binary copied to En Croissant engines directory

- [ ] **Installation verified**
  - [ ] Verification script passes all tests
  - [ ] En Croissant shows "Stockfish 16" in engine list
  - [ ] Engine marked as loaded and enabled
  - [ ] Analysis starts when engine is enabled

- [ ] **Performance tested**
  - [ ] Analysis produces reasonable depth (15+ in 10 seconds)
  - [ ] Nodes per second > 100K on modern hardware
  - [ ] Multiple analysis lines work (MultiPV > 1)
  - [ ] Engine responds to stop/start commands

**If all items are checked:** 🎉 **Installation successful!**

**If any items fail:** 📚 **Review troubleshooting section above**

---

Need help? [Open an issue](https://github.com/your-repo/en-croissant-stockfish-plugin/issues) with:
- Your operating system and version
- Output from `npm run verify`
- Any error messages you encountered
