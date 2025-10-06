# 🎯 En Croissant + Stockfish Integration Guide

This guide will help you integrate Stockfish 16 directly into the En Croissant Windows application and compile a custom build with Stockfish included.

## 📋 Prerequisites

### Required Software

1. **Rust and Cargo** (for Tauri backend)
   ```powershell
   # Install Rust
   winget install Rustlang.Rustup
   # OR download from https://rustup.rs/
   ```

2. **Node.js and pnpm** (for frontend)
   ```powershell
   # Install Node.js
   winget install OpenJS.NodeJS
   
   # Install pnpm
   npm install -g pnpm
   ```

3. **Tauri CLI**
   ```powershell
   cargo install tauri-cli
   ```

4. **Build Tools for Stockfish**
   ```powershell
   # Option 1: MSYS2 (Recommended)
   winget install MSYS2.MSYS2
   
   # Then in MSYS2 terminal:
   pacman -S mingw-w64-x86_64-gcc mingw-w64-x86_64-make git
   ```

5. **Visual Studio Build Tools** (for Windows SDK)
   ```powershell
   # Install Visual Studio Build Tools with C++ workload
   winget install Microsoft.VisualStudio.2022.BuildTools
   ```

### System Requirements
- **Windows 10/11** (64-bit)
- **8GB RAM** minimum, 16GB+ recommended
- **4GB free disk space**
- **Modern CPU** (Intel Core i5/AMD Ryzen 5 or better)

## 🏗️ Integration Steps

### Step 1: Prepare Stockfish Binary

Let's integrate Stockfish directly into the En Croissant project:

```powershell
# Navigate to En Croissant project
cd C:\Users\mathi\Documents\enhanced-chess-analysis

# Create engines directory in src-tauri
mkdir src-tauri\engines -Force

# Clone and build Stockfish
git clone https://github.com/official-stockfish/Stockfish.git stockfish-temp
cd stockfish-temp\src

# Build optimized Stockfish for Windows
make -j%NUMBER_OF_PROCESSORS% build ARCH=x86-64-modern COMP=mingw CXX=x86_64-w64-mingw32-g++

# Copy binary to En Croissant engines directory
copy stockfish.exe ..\..\src-tauri\engines\stockfish.exe

# Clean up
cd ..\..
rmdir /s /q stockfish-temp
```

### Step 2: Modify Tauri Configuration

Update `src-tauri/tauri.conf.json` to include the Stockfish binary:

```json
{
  "bundle": {
    "resources": [
      "engines/stockfish.exe"
    ],
    // ... rest of config
  }
}
```

### Step 3: Update Rust Backend

Add Stockfish-specific engine management in `src-tauri/src/main.rs`:

```rust
// Add to the REQUIRED_FILES constant
const REQUIRED_FILES: &[(BaseDirectory, &str, &str)] = &[
    (BaseDirectory::AppData, "engines/engines.json", "[]"),
    // Add Stockfish default configuration
    (BaseDirectory::AppData, "engines/stockfish-default.json", include_str!("../engines/stockfish-config.json")),
];
```

### Step 4: Create Stockfish Configuration

Create `src-tauri/engines/stockfish-config.json`:

```json
{
  "type": "local",
  "name": "Stockfish 16",
  "version": "16.0",
  "path": "stockfish.exe",
  "image": null,
  "elo": 3500,
  "downloadSize": null,
  "downloadLink": null,
  "loaded": true,
  "enabled": true,
  "go": {
    "t": "Infinite"
  },
  "settings": [
    {
      "name": "Hash",
      "value": 512
    },
    {
      "name": "Threads",
      "value": 6
    },
    {
      "name": "MultiPV",
      "value": 1
    },
    {
      "name": "UCI_AnalyseMode",
      "value": true
    },
    {
      "name": "Use NNUE",
      "value": true
    }
  ]
}
```

### Step 5: Auto-Register Stockfish

Add auto-registration logic in `src-tauri/src/main.rs`:

```rust
use std::fs;
use tauri::Manager;

#[tauri::command]
async fn ensure_stockfish_registered(app: tauri::AppHandle) -> Result<(), String> {
    let app_data_dir = app.path().app_data_dir().map_err(|e| e.to_string())?;
    let engines_json = app_data_dir.join("engines").join("engines.json");
    
    if !engines_json.exists() {
        return Err("engines.json not found".to_string());
    }
    
    let engines_content = fs::read_to_string(&engines_json).map_err(|e| e.to_string())?;
    let mut engines: Vec<serde_json::Value> = serde_json::from_str(&engines_content)
        .map_err(|e| e.to_string())?;
    
    // Check if Stockfish is already registered
    let stockfish_exists = engines.iter().any(|engine| {
        engine.get("name")
            .and_then(|n| n.as_str())
            .map(|name| name == "Stockfish 16")
            .unwrap_or(false)
    });
    
    if !stockfish_exists {
        // Get Stockfish binary path
        let engine_path = app.path().resource_dir()
            .map_err(|e| e.to_string())?
            .join("stockfish.exe");
            
        let stockfish_config = serde_json::json!({
            "type": "local",
            "name": "Stockfish 16",
            "version": "16.0",
            "path": engine_path.to_string_lossy(),
            "image": null,
            "elo": 3500,
            "loaded": true,
            "enabled": true,
            "go": {"t": "Infinite"},
            "settings": [
                {"name": "Hash", "value": 512},
                {"name": "Threads", "value": 6},
                {"name": "MultiPV", "value": 1},
                {"name": "UCI_AnalyseMode", "value": true},
                {"name": "Use NNUE", "value": true}
            ]
        });
        
        engines.push(stockfish_config);
        
        let updated_content = serde_json::to_string_pretty(&engines)
            .map_err(|e| e.to_string())?;
            
        fs::write(&engines_json, updated_content).map_err(|e| e.to_string())?;
    }
    
    Ok(())
}

// Add to main function
fn main() {
    tauri::Builder::default()
        .invoke_handler(tauri::generate_handler![
            // ... existing handlers
            ensure_stockfish_registered
        ])
        .setup(|app| {
            // Auto-register Stockfish on startup
            let app_handle = app.handle().clone();
            tauri::async_runtime::spawn(async move {
                if let Err(e) = ensure_stockfish_registered(app_handle).await {
                    eprintln!("Failed to register Stockfish: {}", e);
                }
            });
            Ok(())
        })
        // ... rest of setup
}
```

### Step 6: Update Frontend Bindings

Add the new command to `src/bindings/generated.ts`:

```typescript
export async function ensureStockfishRegistered(): Promise<void> {
  await invoke('ensure_stockfish_registered')
}
```

And import it in `src/bindings/index.ts`:

```typescript
export { ensureStockfishRegistered } from './generated'
```

### Step 7: Frontend Integration

Add auto-registration call in `src/App.tsx`:

```typescript
import { ensureStockfishRegistered } from '@/bindings'

// Add to App component useEffect
useEffect(() => {
  // Ensure Stockfish is registered on app startup
  ensureStockfishRegistered().catch(console.error)
}, [])
```

## 🔨 Building the Application

### Development Build

```powershell
# Install dependencies
pnpm install

# Start development server
pnpm run dev
```

### Production Build

```powershell
# Build for Windows
pnpm run build

# Create installer (optional)
pnpm run tauri build
```

### Custom Build Script

Create `build-with-stockfish.ps1`:

```powershell
#!/usr/bin/env powershell

Write-Host "🚀 Building En Croissant with Stockfish Integration" -ForegroundColor Green

# Check prerequisites
$requiredTools = @("rustc", "cargo", "node", "pnpm", "git", "make")
foreach ($tool in $requiredTools) {
    if (-not (Get-Command $tool -ErrorAction SilentlyContinue)) {
        Write-Host "❌ Missing required tool: $tool" -ForegroundColor Red
        exit 1
    }
}

Write-Host "✅ All prerequisites found" -ForegroundColor Green

# Step 1: Build Stockfish
Write-Host "🔧 Building Stockfish..." -ForegroundColor Blue

if (Test-Path "stockfish-temp") {
    Remove-Item -Recurse -Force "stockfish-temp"
}

git clone --depth 1 https://github.com/official-stockfish/Stockfish.git stockfish-temp
Push-Location "stockfish-temp\src"

try {
    make -j$env:NUMBER_OF_PROCESSORS build ARCH=x86-64-modern COMP=mingw
    
    if (Test-Path "stockfish.exe") {
        Write-Host "✅ Stockfish built successfully" -ForegroundColor Green
        
        # Create engines directory
        New-Item -ItemType Directory -Force -Path "..\..\src-tauri\engines" | Out-Null
        
        # Copy binary
        Copy-Item "stockfish.exe" "..\..\src-tauri\engines\stockfish.exe" -Force
        Write-Host "✅ Stockfish binary copied to src-tauri\engines\" -ForegroundColor Green
    } else {
        Write-Host "❌ Stockfish build failed" -ForegroundColor Red
        exit 1
    }
} finally {
    Pop-Location
    Remove-Item -Recurse -Force "stockfish-temp"
}

# Step 2: Install Node dependencies
Write-Host "📦 Installing Node.js dependencies..." -ForegroundColor Blue
pnpm install

# Step 3: Build En Croissant
Write-Host "🏗️ Building En Croissant..." -ForegroundColor Blue
pnpm run build

# Step 4: Build Tauri app
Write-Host "📱 Building Tauri application..." -ForegroundColor Blue
pnpm run tauri build

Write-Host "🎉 Build complete!" -ForegroundColor Green
Write-Host "📁 Output files:" -ForegroundColor White
Write-Host "   • Executable: src-tauri\target\release\en-croissant.exe" -ForegroundColor White
Write-Host "   • Installer: src-tauri\target\release\bundle\msi\*.msi" -ForegroundColor White
```

## 🧪 Testing the Integration

### Manual Testing

1. **Start the application:**
   ```powershell
   pnpm run dev
   ```

2. **Check engine registration:**
   - Go to Settings → Engines
   - Look for "Stockfish 16" in the list
   - Verify it shows as "Loaded" and "Enabled"

3. **Test analysis:**
   - Open any chess position
   - Go to Analysis panel
   - Enable Stockfish 16
   - Verify analysis starts within 1-2 seconds

### Automated Testing

Create `test-stockfish-integration.ps1`:

```powershell
#!/usr/bin/env powershell

Write-Host "🧪 Testing Stockfish Integration" -ForegroundColor Cyan

# Test 1: Check if Stockfish binary exists
$stockfishPath = "src-tauri\engines\stockfish.exe"
if (Test-Path $stockfishPath) {
    Write-Host "✅ Stockfish binary found" -ForegroundColor Green
} else {
    Write-Host "❌ Stockfish binary missing" -ForegroundColor Red
    exit 1
}

# Test 2: Test Stockfish execution
Write-Host "🔍 Testing Stockfish execution..." -ForegroundColor Blue
try {
    $process = Start-Process -FilePath $stockfishPath -ArgumentList "" -PassThru -WindowStyle Hidden -RedirectStandardInput $true -RedirectStandardOutput $true
    $process.StandardInput.WriteLine("quit")
    $process.StandardInput.Close()
    
    if ($process.WaitForExit(5000)) {
        Write-Host "✅ Stockfish execution test passed" -ForegroundColor Green
    } else {
        $process.Kill()
        Write-Host "❌ Stockfish execution timed out" -ForegroundColor Red
        exit 1
    }
} catch {
    Write-Host "❌ Stockfish execution failed: $($_.Exception.Message)" -ForegroundColor Red
    exit 1
}

# Test 3: Check UCI communication
Write-Host "🔌 Testing UCI communication..." -ForegroundColor Blue
try {
    $uciTest = "uci`nquit`n"
    $result = $uciTest | & $stockfishPath
    
    if ($result -match "uciok") {
        Write-Host "✅ UCI communication test passed" -ForegroundColor Green
    } else {
        Write-Host "❌ UCI communication test failed" -ForegroundColor Red
        exit 1
    }
} catch {
    Write-Host "❌ UCI test failed: $($_.Exception.Message)" -ForegroundColor Red
    exit 1
}

Write-Host "🎉 All tests passed! Stockfish integration is working correctly." -ForegroundColor Green
```

## 🚀 Advanced Configuration

### Performance Optimization

For maximum performance, customize the Stockfish build:

```powershell
# High-performance build
make -j%NUMBER_OF_PROCESSORS% build ARCH=x86-64-bmi2 COMP=gcc CXXFLAGS="-O3 -flto -march=native"

# For older CPUs
make -j%NUMBER_OF_PROCESSORS% build ARCH=x86-64 COMP=gcc
```

### Memory Configuration

Optimize for your system RAM:

```json
{
  "settings": [
    {
      "name": "Hash",
      "value": 2048  // 2GB for systems with 16GB+ RAM
    },
    {
      "name": "Threads", 
      "value": 12     // CPU cores - 2
    }
  ]
}
```

### Distribution

To distribute your custom En Croissant with Stockfish:

```powershell
# Create redistributable installer
pnpm run tauri build

# The installer will be in:
# src-tauri\target\release\bundle\msi\En Croissant_0.11.1_x64_en-US.msi
```

## 🐛 Troubleshooting

### Build Issues

**"make: command not found"**
```powershell
# Ensure MSYS2 is in PATH or use full path
$env:PATH += ";C:\msys64\mingw64\bin"
```

**"Stockfish build fails"**
```powershell
# Try alternative compiler
make build COMP=clang
# OR
make build COMP=gcc-cross CXXFLAGS="-static"
```

### Runtime Issues

**"Engine not found"**
- Check `src-tauri/engines/stockfish.exe` exists
- Verify `tauri.conf.json` includes the binary in resources
- Check file permissions

**"Analysis not starting"**
- Verify UCI communication works
- Check Windows Defender isn't blocking the binary
- Ensure sufficient system resources

### Common Fixes

```powershell
# Rebuild everything
Remove-Item -Recurse -Force node_modules, src-tauri\target
pnpm install
pnpm run build

# Test Stockfish directly
.\src-tauri\engines\stockfish.exe
# Should open Stockfish prompt - type "quit" to exit
```

## 📁 Final Project Structure

```
enhanced-chess-analysis/
├── src/                          # React frontend
├── src-tauri/
│   ├── engines/
│   │   ├── stockfish.exe         # ✅ Stockfish binary
│   │   └── stockfish-config.json # ✅ Default config
│   ├── src/
│   │   └── main.rs               # ✅ Modified with auto-registration
│   └── tauri.conf.json           # ✅ Updated with resources
├── build-with-stockfish.ps1      # ✅ Build script
├── test-stockfish-integration.ps1 # ✅ Test script
└── STOCKFISH_INTEGRATION_GUIDE.md # ✅ This guide
```

## 🎯 Success Verification

After completing this guide, you should have:

- ✅ **Stockfish 16 binary** integrated into En Croissant
- ✅ **Automatic engine registration** on app startup
- ✅ **Custom Windows build** with Stockfish included
- ✅ **Professional-grade analysis** capabilities
- ✅ **Redistributable installer** for sharing

**Final Test:** Launch your custom En Croissant → Settings → Engines → Find "Stockfish 16" → Start analyzing! 🎉

---

**Need help?** Check the troubleshooting section or open an issue with your build logs and system information.
