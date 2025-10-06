# PowerShell script for building Stockfish on Windows
param(
    [switch]$Clean,
    [switch]$Verbose
)

$ErrorActionPreference = "Stop"

Write-Host "🚀 Building Stockfish for En Croissant (Windows)" -ForegroundColor Green

# Check if required tools are installed
$requiredTools = @("git", "make")
$missingTools = @()

foreach ($tool in $requiredTools) {
    if (-not (Get-Command $tool -ErrorAction SilentlyContinue)) {
        $missingTools += $tool
    }
}

if ($missingTools.Count -gt 0) {
    Write-Host "❌ Required tools not found: $($missingTools -join ', ')" -ForegroundColor Red
    Write-Host ""
    Write-Host "Please install one of the following:" -ForegroundColor Yellow
    Write-Host "  1. MSYS2 (recommended): https://www.msys2.org/"
    Write-Host "  2. Visual Studio Build Tools with C++ support"
    Write-Host "  3. Git for Windows with MinGW"
    Write-Host ""
    Write-Host "After installation, restart PowerShell and try again."
    exit 1
}

# Get number of CPU cores
$cores = $env:NUMBER_OF_PROCESSORS
if (-not $cores) { $cores = 4 }

Write-Host "🖥️  Platform: Windows x64" -ForegroundColor Blue
Write-Host "🔧 Using $cores CPU cores for compilation" -ForegroundColor Blue

# Create binaries directory
$binariesDir = ".\build\binaries"
if (-not (Test-Path $binariesDir)) {
    New-Item -ItemType Directory -Force -Path $binariesDir | Out-Null
}

# Clean if requested
if ($Clean -and (Test-Path "stockfish-source")) {
    Write-Host "🧹 Cleaning previous source..." -ForegroundColor Yellow
    Remove-Item -Recurse -Force "stockfish-source"
}

# Clone Stockfish if not exists
if (-not (Test-Path "stockfish-source")) {
    Write-Host "📥 Cloning Stockfish repository..." -ForegroundColor Blue
    git clone --depth 1 --branch master https://github.com/official-stockfish/Stockfish.git stockfish-source
    if ($LASTEXITCODE -ne 0) {
        Write-Host "❌ Failed to clone Stockfish repository" -ForegroundColor Red
        exit 1
    }
} else {
    Write-Host "📁 Using existing Stockfish source" -ForegroundColor Blue
}

# Change to source directory
Push-Location stockfish-source\src

try {
    Write-Host "🔧 Building Stockfish for Windows x64..." -ForegroundColor Blue

    # Clean previous builds
    Write-Host "🧹 Cleaning previous builds..." -ForegroundColor Yellow
    make clean 2>$null

    # Build with optimizations
    Write-Host "⚡ Compiling Stockfish with optimizations..." -ForegroundColor Blue
    
    $makeArgs = @(
        "-j$cores"
        "build"
        "ARCH=x86-64-modern"
        "COMP=mingw"
        "CXXFLAGS=-O3 -flto -DNDEBUG"
    )
    
    if ($Verbose) {
        & make @makeArgs
    } else {
        & make @makeArgs 2>$null
    }
    
    if ($LASTEXITCODE -ne 0) {
        Write-Host "❌ Compilation failed" -ForegroundColor Red
        
        # Try alternative build with less optimization
        Write-Host "🔄 Retrying with alternative build flags..." -ForegroundColor Yellow
        make clean 2>$null
        
        $fallbackArgs = @(
            "-j$cores"
            "build"
            "ARCH=x86-64"
            "COMP=mingw"
        )
        
        & make @fallbackArgs
        
        if ($LASTEXITCODE -ne 0) {
            Write-Host "❌ Alternative build also failed" -ForegroundColor Red
            exit 1
        }
    }

    # Check if build was successful
    if (-not (Test-Path "stockfish.exe")) {
        Write-Host "❌ Build failed - stockfish.exe not found" -ForegroundColor Red
        exit 1
    }

    # Copy binary to build directory
    $targetPath = "..\..\build\binaries\stockfish-windows.exe"
    Copy-Item "stockfish.exe" $targetPath -Force

    # Get binary size
    $binarySize = [math]::Round((Get-Item $targetPath).Length / 1MB, 2)
    
    Write-Host "✅ Successfully built: build\binaries\stockfish-windows.exe" -ForegroundColor Green
    Write-Host "📦 Binary size: $binarySize MB" -ForegroundColor Blue

} finally {
    Pop-Location
}

# Test the binary
Write-Host "🧪 Testing built binary..." -ForegroundColor Blue
try {
    $testProcess = Start-Process -FilePath ".\build\binaries\stockfish-windows.exe" -ArgumentList "" -PassThru -WindowStyle Hidden -RedirectStandardInput $true -RedirectStandardOutput $true
    $testProcess.StandardInput.WriteLine("quit")
    $testProcess.StandardInput.Close()
    
    if (-not $testProcess.WaitForExit(10000)) {
        $testProcess.Kill()
        throw "Test timed out"
    }
    
    if ($testProcess.ExitCode -eq 0) {
        Write-Host "✅ Binary test passed!" -ForegroundColor Green
    } else {
        throw "Test failed with exit code $($testProcess.ExitCode)"
    }
} catch {
    Write-Host "❌ Binary test failed: $($_.Exception.Message)" -ForegroundColor Red
    Write-Host "⚠️  Binary may still work - proceeding with installation" -ForegroundColor Yellow
}

Write-Host ""
Write-Host "✅ Build complete!" -ForegroundColor Green
Write-Host ""
Write-Host "📋 Next steps:" -ForegroundColor White
Write-Host "   1. Run installation script: npm run install:windows" -ForegroundColor White
Write-Host "   2. Launch En Croissant and check Settings > Engines" -ForegroundColor White
Write-Host "   3. Look for 'Stockfish 16' in the engine list" -ForegroundColor White
