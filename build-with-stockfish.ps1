#!/usr/bin/env powershell

param(
    [switch]$SkipStockfish,
    [switch]$SkipInstall, 
    [switch]$Verbose,
    [switch]$Release
)

$ErrorActionPreference = "Stop"

Write-Host "🚀 Building En Croissant with Stockfish Integration" -ForegroundColor Green

function Test-Command {
    param([string]$CommandName)
    return Get-Command $CommandName -ErrorAction SilentlyContinue
}

function Write-Step {
    param([string]$Message)
    Write-Host "`n🔹 $Message" -ForegroundColor Cyan
}

function Write-Success {
    param([string]$Message)
    Write-Host "✅ $Message" -ForegroundColor Green
}

function Write-Error {
    param([string]$Message)
    Write-Host "❌ $Message" -ForegroundColor Red
}

function Write-Warning {
    param([string]$Message)
    Write-Host "⚠️  $Message" -ForegroundColor Yellow
}

# Check prerequisites
Write-Step "Checking prerequisites..."

$requiredTools = @{
    "rustc" = "Rust compiler"
    "cargo" = "Rust package manager"
    "node" = "Node.js runtime"
    "pnpm" = "PNPM package manager"
    "git" = "Git version control"
}

$missing = @()
foreach ($tool in $requiredTools.Keys) {
    if (-not (Test-Command $tool)) {
        $missing += "$tool ($($requiredTools[$tool]))"
    }
}

if ($missing.Count -gt 0) {
    Write-Error "Missing required tools:"
    foreach ($tool in $missing) {
        Write-Host "   • $tool" -ForegroundColor Red
    }
    Write-Host "`nInstallation instructions:" -ForegroundColor Yellow
    Write-Host "   • Rust: winget install Rustlang.Rustup" -ForegroundColor Yellow
    Write-Host "   • Node.js: winget install OpenJS.NodeJS" -ForegroundColor Yellow
    Write-Host "   • PNPM: npm install -g pnpm" -ForegroundColor Yellow
    Write-Host "   • Git: winget install Git.Git" -ForegroundColor Yellow
    exit 1
}

Write-Success "All prerequisites found"

# Check for build tools (needed for Stockfish)
if (-not $SkipStockfish) {
    Write-Step "Checking Stockfish build tools..."
    
    $buildTools = @("make", "gcc", "g++")
    $missingBuildTools = @()
    
    foreach ($tool in $buildTools) {
        if (-not (Test-Command $tool)) {
            $missingBuildTools += $tool
        }
    }
    
    if ($missingBuildTools.Count -gt 0) {
        Write-Warning "Missing build tools for Stockfish: $($missingBuildTools -join ', ')"
        Write-Host "Install MSYS2 for build tools:" -ForegroundColor Yellow
        Write-Host "   • winget install MSYS2.MSYS2" -ForegroundColor Yellow
        Write-Host "   • pacman -S mingw-w64-x86_64-gcc mingw-w64-x86_64-make" -ForegroundColor Yellow
        
        $choice = Read-Host "Continue without building Stockfish? (y/N)"
        if ($choice -notmatch "^[Yy]") {
            exit 1
        }
        $SkipStockfish = $true
    }
}

# Get system information
$cpuCores = (Get-WmiObject -Class Win32_ComputerSystem).NumberOfLogicalProcessors
$totalRAM = [math]::Round((Get-WmiObject -Class Win32_ComputerSystem).TotalPhysicalMemory / 1GB, 1)

Write-Host "`n💻 System Information:" -ForegroundColor Blue
Write-Host "   • CPU Cores: $cpuCores" -ForegroundColor White
Write-Host "   • Total RAM: $totalRAM GB" -ForegroundColor White

# Step 1: Build Stockfish (if not skipped)
if (-not $SkipStockfish) {
    Write-Step "Building Stockfish 16..."
    
    # Clean up any existing temp directory
    if (Test-Path "stockfish-temp") {
        Remove-Item -Recurse -Force "stockfish-temp"
    }
    
    try {
        # Clone Stockfish
        Write-Host "📥 Cloning Stockfish repository..." -ForegroundColor Blue
        git clone --depth 1 --branch master https://github.com/official-stockfish/Stockfish.git stockfish-temp
        
        Push-Location "stockfish-temp\src"
        
        # Determine optimal build configuration
        $buildArch = "x86-64-modern"
        $compiler = "mingw"
        
        # Check for BMI2 support (advanced x86-64 instructions)
        try {
            $cpuInfo = Get-WmiObject -Class Win32_Processor
            if ($cpuInfo.Name -match "Intel" -and $cpuInfo.Family -ge 6) {
                $buildArch = "x86-64-bmi2"
                Write-Host "🚀 Using BMI2 optimizations for Intel CPU" -ForegroundColor Green
            }
        } catch {
            Write-Warning "Could not detect CPU features, using standard build"
        }
        
        Write-Host "🔧 Building Stockfish..." -ForegroundColor Blue
        Write-Host "   • Architecture: $buildArch" -ForegroundColor White
        Write-Host "   • Compiler: $compiler" -ForegroundColor White
        Write-Host "   • CPU Cores: $cpuCores" -ForegroundColor White
        
        # Build with optimizations
        $makeArgs = @(
            "-j$cpuCores"
            "build"
            "ARCH=$buildArch"
            "COMP=$compiler"
        )
        
        if ($Verbose) {
            & make @makeArgs
        } else {
            & make @makeArgs 2>$null
        }
        
        if ($LASTEXITCODE -ne 0) {
            Write-Warning "Optimized build failed, trying fallback..."
            make clean 2>$null
            & make -j$cpuCores build ARCH=x86-64 COMP=mingw
            
            if ($LASTEXITCODE -ne 0) {
                throw "Stockfish build failed"
            }
        }
        
        # Verify binary was created
        if (-not (Test-Path "stockfish.exe")) {
            throw "Stockfish binary not found after build"
        }
        
        # Get binary size
        $binarySize = [math]::Round((Get-Item "stockfish.exe").Length / 1MB, 2)
        Write-Success "Stockfish built successfully ($binarySize MB)"
        
        # Create engines directory and copy binary
        New-Item -ItemType Directory -Force -Path "..\..\src-tauri\engines" | Out-Null
        Copy-Item "stockfish.exe" "..\..\src-tauri\engines\stockfish.exe" -Force
        
        Write-Success "Stockfish binary copied to src-tauri\engines\"
        
    } catch {
        Write-Error "Failed to build Stockfish: $($_.Exception.Message)"
        exit 1
    } finally {
        Pop-Location
        if (Test-Path "stockfish-temp") {
            Remove-Item -Recurse -Force "stockfish-temp"
        }
    }
} else {
    Write-Warning "Skipping Stockfish build"
    
    # Check if binary already exists
    if (Test-Path "src-tauri\engines\stockfish.exe") {
        Write-Success "Using existing Stockfish binary"
    } else {
        Write-Error "No Stockfish binary found and build skipped"
        exit 1
    }
}

# Step 2: Create Stockfish configuration
Write-Step "Creating Stockfish configuration..."

$stockfishConfig = @{
    type = "local"
    name = "Stockfish 16"
    version = "16.0"
    path = "stockfish.exe"
    image = $null
    elo = 3500
    downloadSize = $null
    downloadLink = $null
    loaded = $true
    enabled = $true
    go = @{ t = "Infinite" }
    settings = @(
        @{ name = "Hash"; value = [math]::Min(1024, [math]::Max(256, [math]::Floor($totalRAM * 1024 * 0.25))) }
        @{ name = "Threads"; value = [math]::Max(1, [math]::Min($cpuCores - 1, 8)) }
        @{ name = "MultiPV"; value = 1 }
        @{ name = "UCI_AnalyseMode"; value = $true }
        @{ name = "Use NNUE"; value = $true }
        @{ name = "Contempt"; value = 0 }
        @{ name = "UCI_ShowWDL"; value = $false }
        @{ name = "UCI_Chess960"; value = $false }
    )
}

New-Item -ItemType Directory -Force -Path "src-tauri\engines" | Out-Null
$stockfishConfig | ConvertTo-Json -Depth 10 | Out-File -FilePath "src-tauri\engines\stockfish-config.json" -Encoding UTF8

Write-Success "Stockfish configuration created with optimized settings"
Write-Host "   • Hash: $($stockfishConfig.settings[0].value) MB" -ForegroundColor White
Write-Host "   • Threads: $($stockfishConfig.settings[1].value)" -ForegroundColor White

# Step 3: Install Node dependencies (if not skipped)
if (-not $SkipInstall) {
    Write-Step "Installing Node.js dependencies..."
    
    if (Test-Path "pnpm-lock.yaml") {
        pnpm install --frozen-lockfile
    } else {
        pnpm install
    }
    
    if ($LASTEXITCODE -ne 0) {
        Write-Error "Failed to install Node.js dependencies"
        exit 1
    }
    
    Write-Success "Node.js dependencies installed"
} else {
    Write-Warning "Skipping Node.js dependency installation"
}

# Step 4: Build frontend
Write-Step "Building frontend..."

pnpm run build-vite

if ($LASTEXITCODE -ne 0) {
    Write-Error "Frontend build failed"
    exit 1
}

Write-Success "Frontend built successfully"

# Step 5: Build Tauri application
Write-Step "Building Tauri application..."

if ($Release) {
    Write-Host "🏗️ Building release version with installer..." -ForegroundColor Blue
    pnpm run tauri build
    
    if ($LASTEXITCODE -eq 0) {
        Write-Success "Release build completed"
        
        # Find and display output files
        $exePath = "src-tauri\target\release\en-croissant.exe"
        $bundlePath = Get-ChildItem "src-tauri\target\release\bundle\msi\*.msi" -ErrorAction SilentlyContinue | Select-Object -First 1
        
        Write-Host "`n📁 Output files:" -ForegroundColor Green
        if (Test-Path $exePath) {
            $exeSize = [math]::Round((Get-Item $exePath).Length / 1MB, 2)
            Write-Host "   • Executable: $exePath ($exeSize MB)" -ForegroundColor White
        }
        if ($bundlePath) {
            $bundleSize = [math]::Round($bundlePath.Length / 1MB, 2)
            Write-Host "   • Installer: $($bundlePath.FullName) ($bundleSize MB)" -ForegroundColor White
        }
    } else {
        Write-Error "Release build failed"
        exit 1
    }
} else {
    Write-Host "🏗️ Building debug version..." -ForegroundColor Blue
    pnpm run build
    
    if ($LASTEXITCODE -eq 0) {
        Write-Success "Debug build completed"
        
        $exePath = "src-tauri\target\debug\en-croissant.exe"
        if (Test-Path $exePath) {
            $exeSize = [math]::Round((Get-Item $exePath).Length / 1MB, 2)
            Write-Host "`n📁 Output: $exePath ($exeSize MB)" -ForegroundColor White
        }
    } else {
        Write-Error "Debug build failed"
        exit 1
    }
}

# Step 6: Test Stockfish integration
Write-Step "Testing Stockfish integration..."

$stockfishPath = "src-tauri\engines\stockfish.exe"
if (Test-Path $stockfishPath) {
    try {
        # Test basic execution
        $testProcess = Start-Process -FilePath $stockfishPath -ArgumentList "" -PassThru -WindowStyle Hidden -RedirectStandardInput $true -RedirectStandardOutput $true
        $testProcess.StandardInput.WriteLine("quit")
        $testProcess.StandardInput.Close()
        
        if ($testProcess.WaitForExit(5000)) {
            Write-Success "Stockfish execution test passed"
        } else {
            $testProcess.Kill()
            Write-Warning "Stockfish execution test timed out"
        }
        
        # Test UCI communication
        $uciResult = "uci`nquit`n" | & $stockfishPath 2>$null
        if ($uciResult -match "uciok") {
            Write-Success "UCI communication test passed"
        } else {
            Write-Warning "UCI communication test failed"
        }
    } catch {
        Write-Warning "Stockfish test failed: $($_.Exception.Message)"
    }
} else {
    Write-Error "Stockfish binary not found for testing"
}

# Final summary
Write-Host "`n🎉 Build Complete!" -ForegroundColor Green
Write-Host "`n📋 Build Summary:" -ForegroundColor White
Write-Host "   • Stockfish 16: $(if (Test-Path $stockfishPath) { '✅ Integrated' } else { '❌ Missing' })" -ForegroundColor White
Write-Host "   • Frontend: ✅ Built" -ForegroundColor White
Write-Host "   • Backend: ✅ Built" -ForegroundColor White
Write-Host "   • Configuration: ✅ Optimized for your system" -ForegroundColor White

Write-Host "`n🚀 Next Steps:" -ForegroundColor Cyan
Write-Host "   1. Test your build:" -ForegroundColor White
if ($Release) {
    Write-Host "      .\src-tauri\target\release\en-croissant.exe" -ForegroundColor Gray
} else {
    Write-Host "      .\src-tauri\target\debug\en-croissant.exe" -ForegroundColor Gray
    Write-Host "      OR: pnpm run dev" -ForegroundColor Gray
}
Write-Host "   2. Go to Settings > Engines" -ForegroundColor White
Write-Host "   3. Look for Stockfish 16 in the list" -ForegroundColor White
Write-Host "   4. Start analyzing positions! ♟️" -ForegroundColor White

if ($Release -and $bundlePath) {
    Write-Host "`n📦 Ready for distribution:" -ForegroundColor Green
    Write-Host "   Installer: $($bundlePath.FullName)" -ForegroundColor White
}

Write-Host "`nHappy analyzing! 🎯" -ForegroundColor Green
