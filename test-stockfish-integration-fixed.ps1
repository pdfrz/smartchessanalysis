#!/usr/bin/env powershell

param(
    [switch]$Verbose
)

$ErrorActionPreference = "Stop"

Write-Host "Testing En Croissant + Stockfish Integration" -ForegroundColor Cyan

function Write-Test {
    param([string]$Name, [string]$Status, [string]$Message = "")
    $color = switch ($Status) {
        "PASS" { "Green" }
        "FAIL" { "Red" }
        "INFO" { "Blue" }
        default { "Yellow" }
    }
    
    $icon = switch ($Status) {
        "PASS" { "[PASS]" }
        "FAIL" { "[FAIL]" }
        "INFO" { "[INFO]" }
        default { "[WARN]" }
    }
    
    Write-Host "$icon $Name" -ForegroundColor $color
    if ($Message) {
        Write-Host "      $Message" -ForegroundColor Gray
    }
}

function Test-FileExists {
    param([string]$Path, [string]$Description)
    if (Test-Path $Path) {
        $size = [math]::Round((Get-Item $Path).Length / 1MB, 2)
        return $true, "$Description exists ($size MB)"
    } else {
        return $false, "$Description not found at: $Path"
    }
}

function Test-StockfishExecution {
    param([string]$Path)
    try {
        $process = Start-Process -FilePath $Path -ArgumentList "" -PassThru -WindowStyle Hidden -RedirectStandardInput $true -RedirectStandardOutput $true
        $process.StandardInput.WriteLine("quit")
        $process.StandardInput.Close()
        
        if ($process.WaitForExit(5000)) {
            return $true, "Stockfish executable runs successfully"
        } else {
            $process.Kill()
            return $false, "Stockfish execution timed out"
        }
    } catch {
        return $false, "Stockfish execution failed: $($_.Exception.Message)"
    }
}

function Test-UCICommunication {
    param([string]$Path)
    try {
        $uciTest = "uci`nquit`n"
        $result = $uciTest | & $Path 2>$null
        
        if ($result -match "uciok" -and $result -match "Stockfish") {
            $version = ($result | Select-String "id name (.+)" | ForEach-Object { $_.Matches[0].Groups[1].Value })
            return $true, "UCI communication successful - Engine: $version"
        } else {
            return $false, "UCI communication failed - no proper response"
        }
    } catch {
        return $false, "UCI test failed: $($_.Exception.Message)"
    }
}

function Test-AnalysisSimulation {
    param([string]$Path)
    try {
        $analysisTest = @"
uci
position startpos
go depth 5
quit
"@
        $result = $analysisTest | & $Path 2>$null
        
        if ($result -match "bestmove") {
            return $true, "Analysis simulation successful"
        } else {
            return $false, "Analysis simulation failed - no bestmove found"
        }
    } catch {
        return $false, "Analysis simulation failed: $($_.Exception.Message)"
    }
}

function Test-PerformanceMetrics {
    param([string]$Path)
    try {
        $perfTest = @"
uci
position startpos
go depth 10
quit
"@
        $result = $perfTest | & $Path 2>$null
        
        $nodesLine = $result | Select-String "info.*nodes (\d+)" | Select-Object -Last 1
        if ($nodesLine) {
            $nodes = [int]($nodesLine.Matches[0].Groups[1].Value)
            $nps = [math]::Round($nodes / 1000, 0)
            return $true, "Performance test passed - ${nps}k nodes analyzed"
        } else {
            return $false, "Performance test failed - no nodes information"
        }
    } catch {
        return $false, "Performance test failed: $($_.Exception.Message)"
    }
}

# Initialize counters
$totalTests = 0
$passedTests = 0

Write-Host "`nTesting project structure..." -ForegroundColor Blue

# Test 1: Project structure
$totalTests++
$requiredFiles = @(
    "src-tauri/src/main.rs",
    "src-tauri/src/stockfish.rs",
    "src-tauri/Cargo.toml",
    "src-tauri/tauri.conf.json"
)

$structureOk = $true
$missingFiles = @()
foreach ($file in $requiredFiles) {
    if (-not (Test-Path $file)) {
        $structureOk = $false
        $missingFiles += $file
    }
}

if ($structureOk) {
    $passedTests++
    Write-Test "Project Structure" "PASS" "All required files present"
} else {
    Write-Test "Project Structure" "FAIL" "Missing files: $($missingFiles -join ', ')"
}

Write-Host "`nTesting Stockfish binary..." -ForegroundColor Blue
$stockfishPath = "src-tauri\engines\stockfish.exe"
$totalTests++

$exists, $message = Test-FileExists $stockfishPath "Stockfish binary"
if ($exists) {
    $passedTests++
    Write-Test "Stockfish Binary" "PASS" $message
    
    # Test 3: Stockfish execution
    $totalTests++
    $success, $message = Test-StockfishExecution $stockfishPath
    Write-Test "Stockfish Execution" $(if ($success) { "PASS" } else { "FAIL" }) $message
    if ($success) { $passedTests++ }
    
    # Test 4: UCI communication
    $totalTests++
    $success, $message = Test-UCICommunication $stockfishPath
    Write-Test "UCI Communication" $(if ($success) { "PASS" } else { "FAIL" }) $message
    if ($success) { $passedTests++ }
    
    if ($success) {
        # Test 5: Analysis simulation
        $totalTests++
        $success, $message = Test-AnalysisSimulation $stockfishPath
        Write-Test "Analysis Simulation" $(if ($success) { "PASS" } else { "FAIL" }) $message
        if ($success) { $passedTests++ }
        
        # Test 6: Performance metrics
        $totalTests++
        $success, $message = Test-PerformanceMetrics $stockfishPath
        Write-Test "Performance Metrics" $(if ($success) { "PASS" } else { "FAIL" }) $message
        if ($success) { $passedTests++ }
    }
} else {
    Write-Test "Stockfish Binary" "FAIL" $message
}

Write-Host "`nTesting configuration..." -ForegroundColor Blue
$configPath = "src-tauri\engines\stockfish-config.json"
$totalTests++

$exists, $message = Test-FileExists $configPath "Stockfish configuration"
Write-Test "Stockfish Configuration" $(if ($exists) { "PASS" } else { "INFO" }) $(if ($exists) { $message } else { "Configuration will be auto-generated" })
if ($exists) { $passedTests++ }

# Test 7: Tauri configuration
$totalTests++
if (Test-Path "src-tauri\tauri.conf.json") {
    $tauriConfig = Get-Content "src-tauri\tauri.conf.json" | ConvertFrom-Json
    if ($tauriConfig.bundle.resources -contains "engines/stockfish.exe") {
        $passedTests++
        Write-Test "Tauri Configuration" "PASS" "Stockfish binary properly configured for bundling"
    } else {
        Write-Test "Tauri Configuration" "FAIL" "Stockfish binary not configured for bundling"
    }
} else {
    Write-Test "Tauri Configuration" "FAIL" "tauri.conf.json not found"
}

# Test 8: Rust compilation
$totalTests++
Write-Host "`nTesting Rust compilation..." -ForegroundColor Blue
try {
    $compileResult = cargo check --manifest-path src-tauri/Cargo.toml 2>&1
    if ($LASTEXITCODE -eq 0) {
        $passedTests++
        Write-Test "Rust Compilation" "PASS" "All Rust code compiles successfully"
    } else {
        Write-Test "Rust Compilation" "FAIL" "Compilation errors found"
        if ($Verbose) {
            Write-Host "Compilation output:" -ForegroundColor Yellow
            Write-Host $compileResult -ForegroundColor Gray
        }
    }
} catch {
    Write-Test "Rust Compilation" "FAIL" "Failed to run cargo check: $($_.Exception.Message)"
}

# Summary
Write-Host "`n" + "="*60 -ForegroundColor White
Write-Host "TEST SUMMARY" -ForegroundColor White
Write-Host "="*60 -ForegroundColor White

$successRate = [math]::Round(($passedTests / $totalTests) * 100, 1)

if ($passedTests -eq $totalTests) {
    Write-Host "All tests passed! ($passedTests/$totalTests - $successRate%)" -ForegroundColor Green
    Write-Host "`nYour En Croissant + Stockfish integration is ready!" -ForegroundColor Green
    Write-Host "`nNext steps:" -ForegroundColor White
    Write-Host "   1. Run: pnpm run build" -ForegroundColor Gray
    Write-Host "   2. Test: pnpm run dev" -ForegroundColor Gray
    Write-Host "   3. Check Settings > Engines for Stockfish 16" -ForegroundColor Gray
} elseif ($passedTests -ge ($totalTests * 0.8)) {
    Write-Host "Most tests passed ($passedTests/$totalTests - $successRate%)" -ForegroundColor Yellow
    Write-Host "`nMinor issues found, but integration should work." -ForegroundColor Yellow
} else {
    Write-Host "Some tests failed ($passedTests/$totalTests - $successRate%)" -ForegroundColor Red
    Write-Host "`nPlease address the failed tests before proceeding." -ForegroundColor Red
}

Write-Host "`nFor detailed build instructions, see:" -ForegroundColor Blue
Write-Host "   • FINAL_COMPILATION_GUIDE.md" -ForegroundColor Gray
Write-Host "   • STOCKFISH_INTEGRATION_GUIDE.md" -ForegroundColor Gray

if ($passedTests -lt $totalTests) {
    Write-Host "`nTroubleshooting:" -ForegroundColor Yellow
    Write-Host "   • Verify all prerequisites are installed" -ForegroundColor Gray
    Write-Host "   • Check that Stockfish binary exists and is executable" -ForegroundColor Gray
    Write-Host "   • Ensure Rust and Node.js dependencies are up to date" -ForegroundColor Gray
    exit 1
} else {
    exit 0
}