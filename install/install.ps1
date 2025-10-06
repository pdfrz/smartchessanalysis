# PowerShell script for installing Stockfish plugin on Windows
param(
    [switch]$Force,
    [switch]$Verbose
)

$ErrorActionPreference = "Stop"

Write-Host "🎯 Installing Stockfish plugin for En Croissant" -ForegroundColor Green

# Function to format file sizes
function Format-FileSize {
    param([long]$Size)
    
    if ($Size -gt 1GB) {
        return "{0:N2} GB" -f ($Size / 1GB)
    } elseif ($Size -gt 1MB) {
        return "{0:N2} MB" -f ($Size / 1MB)
    } elseif ($Size -gt 1KB) {
        return "{0:N2} KB" -f ($Size / 1KB)
    } else {
        return "$Size bytes"
    }
}

# Function to test JSON syntax
function Test-JsonSyntax {
    param([string]$FilePath)
    
    try {
        Get-Content $FilePath | ConvertFrom-Json | Out-Null
        return $true
    } catch {
        return $false
    }
}

Write-Host "🖥️  Platform: Windows" -ForegroundColor Blue

# Get CPU core count
$cpuCores = (Get-WmiObject -Class Win32_ComputerSystem).NumberOfLogicalProcessors
if (-not $cpuCores) { $cpuCores = 4 }

Write-Host "🔧 Detected $cpuCores CPU cores" -ForegroundColor Blue

# Find En Croissant app data directory
$AppData = "$env:APPDATA\en-croissant"
$EnginesDir = "$AppData\engines"
$EnginesJson = "$EnginesDir\engines.json"

Write-Host "📂 En Croissant data directory: $AppData" -ForegroundColor Blue

# Check if En Croissant is installed
if (-not (Test-Path $AppData)) {
    Write-Host "❌ En Croissant not found at: $AppData" -ForegroundColor Red
    Write-Host ""
    Write-Host "Please install En Croissant first:" -ForegroundColor Yellow
    Write-Host "  Download from: https://www.encroissant.org/" -ForegroundColor Yellow
    Write-Host "  Run En Croissant at least once to create the data directory" -ForegroundColor Yellow
    exit 1
}

# Create engines directory if it doesn't exist
if (-not (Test-Path $EnginesDir)) {
    New-Item -ItemType Directory -Force -Path $EnginesDir | Out-Null
}
Write-Host "✅ Engines directory ready: $EnginesDir" -ForegroundColor Green

# Check if binary exists
$BinaryPath = ".\build\binaries\stockfish-windows.exe"
if (-not (Test-Path $BinaryPath)) {
    Write-Host "❌ Stockfish binary not found: $BinaryPath" -ForegroundColor Red
    Write-Host ""
    Write-Host "Please build Stockfish first:" -ForegroundColor Yellow
    Write-Host "  npm run build:windows" -ForegroundColor Yellow
    Write-Host ""
    Write-Host "Or download a pre-built binary to .\build\binaries\" -ForegroundColor Yellow
    exit 1
}

# Get binary information
$binaryInfo = Get-Item $BinaryPath
$binarySize = $binaryInfo.Length
$formattedSize = Format-FileSize $binarySize

if ($binarySize -lt 1MB) {
    Write-Host "⚠️  Warning: Binary size seems small ($formattedSize)" -ForegroundColor Yellow
    Write-Host "   This might indicate a build issue" -ForegroundColor Yellow
}

Write-Host "📦 Binary size: $formattedSize" -ForegroundColor Blue

# Test binary before installation
Write-Host "🧪 Testing binary..." -ForegroundColor Blue
try {
    $testProcess = Start-Process -FilePath $BinaryPath -ArgumentList "" -PassThru -WindowStyle Hidden -RedirectStandardInput $true -RedirectStandardOutput $true
    $testProcess.StandardInput.WriteLine("quit")
    $testProcess.StandardInput.Close()
    
    if ($testProcess.WaitForExit(5000)) {
        if ($testProcess.ExitCode -eq 0) {
            Write-Host "✅ Binary test passed" -ForegroundColor Green
        } else {
            Write-Host "⚠️  Binary test returned non-zero exit code: $($testProcess.ExitCode)" -ForegroundColor Yellow
        }
    } else {
        $testProcess.Kill()
        Write-Host "⚠️  Binary test timed out" -ForegroundColor Yellow
    }
} catch {
    Write-Host "⚠️  Binary test failed: $($_.Exception.Message)" -ForegroundColor Yellow
    Write-Host "   Continuing anyway - manual testing required" -ForegroundColor Yellow
}

# Copy Stockfish binary
$StockfishPath = "$EnginesDir\stockfish.exe"

# Check if engine already exists
if ((Test-Path $StockfishPath) -and -not $Force) {
    $choice = Read-Host "Stockfish binary already exists. Replace it? (y/N)"
    if ($choice -notmatch "^[Yy]") {
        Write-Host "❌ Installation cancelled by user" -ForegroundColor Red
        exit 1
    }
}

Copy-Item $BinaryPath $StockfishPath -Force
Write-Host "✅ Copied Stockfish binary to: $StockfishPath" -ForegroundColor Green

# Create backup of engines.json if it exists
if (Test-Path $EnginesJson) {
    $timestamp = Get-Date -Format "yyyyMMdd_HHmmss"
    $backupPath = "$EnginesJson.backup.$timestamp"
    Copy-Item $EnginesJson $backupPath
    Write-Host "💾 Backed up engines.json to: $backupPath" -ForegroundColor Blue
}

# Create or update engines.json
if (-not (Test-Path $EnginesJson)) {
    "[]" | Out-File -FilePath $EnginesJson -Encoding UTF8
    Write-Host "📝 Created new engines.json" -ForegroundColor Blue
}

# Update engines.json using PowerShell JSON handling
try {
    $engines = Get-Content $EnginesJson | ConvertFrom-Json
    if (-not $engines) { $engines = @() }
    
    # Convert to ArrayList for easier manipulation
    $enginesList = [System.Collections.ArrayList]::new($engines)
    
    # Check if Stockfish already exists
    $stockfishIndex = -1
    for ($i = 0; $i -lt $enginesList.Count; $i++) {
        if ($enginesList[$i].name -eq "Stockfish 16") {
            $stockfishIndex = $i
            break
        }
    }
    
    # Create Stockfish configuration
    $stockfishConfig = @{
        type = "local"
        name = "Stockfish 16"
        version = "16.0"
        path = $StockfishPath.Replace('\', '/')
        image = $null
        elo = 3500
        downloadSize = $null
        downloadLink = $null
        loaded = $true
        enabled = $true
        go = @{ t = "Infinite" }
        settings = @(
            @{ name = "Hash"; value = 256 }
            @{ name = "Threads"; value = [Math]::Min($cpuCores, 8) }
            @{ name = "MultiPV"; value = 1 }
            @{ name = "UCI_AnalyseMode"; value = $true }
            @{ name = "UCI_Chess960"; value = $false }
            @{ name = "Contempt"; value = 0 }
            @{ name = "Use NNUE"; value = $true }
            @{ name = "UCI_ShowWDL"; value = $false }
            @{ name = "UCI_LimitStrength"; value = $false }
            @{ name = "Skill Level"; value = 20 }
        )
    }
    
    if ($stockfishIndex -ge 0) {
        # Update existing entry
        $enginesList[$stockfishIndex] = $stockfishConfig
        Write-Host "🔄 Updated existing Stockfish 16 configuration" -ForegroundColor Yellow
    } else {
        # Add new entry
        $enginesList.Add($stockfishConfig) | Out-Null
        Write-Host "✅ Added Stockfish 16 to engines.json" -ForegroundColor Green
    }
    
    # Write back to file with proper formatting
    $enginesList | ConvertTo-Json -Depth 10 | Out-File -FilePath $EnginesJson -Encoding UTF8
    Write-Host "💾 Successfully updated engines.json with $($enginesList.Count) engines" -ForegroundColor Green
    
} catch {
    Write-Host "❌ Error updating engines.json: $($_.Exception.Message)" -ForegroundColor Red
    
    # Restore backup if it exists
    if ($backupPath -and (Test-Path $backupPath)) {
        Copy-Item $backupPath $EnginesJson -Force
        Write-Host "🔄 Restored engines.json from backup" -ForegroundColor Yellow
    }
    exit 1
}

# Verify JSON syntax
if (Test-JsonSyntax $EnginesJson) {
    Write-Host "✅ engines.json syntax verified" -ForegroundColor Green
} else {
    Write-Host "❌ engines.json syntax error - restoring backup" -ForegroundColor Red
    if ($backupPath -and (Test-Path $backupPath)) {
        Copy-Item $backupPath $EnginesJson -Force
    }
    exit 1
}

Write-Host ""
Write-Host "🎉 Installation complete!" -ForegroundColor Green
Write-Host ""
Write-Host "📋 Installation Summary:" -ForegroundColor White
Write-Host "   • Platform: Windows x64" -ForegroundColor White
Write-Host "   • Binary: $StockfishPath" -ForegroundColor White
Write-Host "   • Size: $formattedSize" -ForegroundColor White
Write-Host "   • CPU Cores: $cpuCores" -ForegroundColor White
Write-Host "   • Configuration: $EnginesJson" -ForegroundColor White
Write-Host ""
Write-Host "🚀 Next steps:" -ForegroundColor White
Write-Host "   1. Launch En Croissant" -ForegroundColor White
Write-Host "   2. Go to Settings > Engines" -ForegroundColor White
Write-Host "   3. Look for 'Stockfish 16' in the engine list" -ForegroundColor White
Write-Host "   4. Open any game/position and enable Stockfish analysis" -ForegroundColor White
Write-Host ""
Write-Host "🔧 Optimization tips:" -ForegroundColor White
Write-Host "   • Increase Hash size for more RAM (recommended: 25-50% of total RAM)" -ForegroundColor White
Write-Host "   • Adjust Threads based on your CPU (leave 1-2 cores for system)" -ForegroundColor White
Write-Host "   • Set MultiPV > 1 to see multiple best moves" -ForegroundColor White
Write-Host ""
Write-Host "Enjoy your enhanced chess analysis! ♟️🔍" -ForegroundColor White
