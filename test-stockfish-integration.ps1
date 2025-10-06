#!/usr/bin/env powershell

param(
    [switch]$Verbose,
    [switch]$Quick
)

$ErrorActionPreference = "Stop"

Write-Host "🧪 Testing En Croissant + Stockfish Integration" -ForegroundColor Cyan

function Write-Test {
    param([string]$TestName, [string]$Status, [string]$Message = "")
    
    $icon = switch ($Status) {
        "PASS" { "✅"; $color = "Green" }
        "FAIL" { "❌"; $color = "Red" }
        "WARN" { "⚠️"; $color = "Yellow" }
        "INFO" { "ℹ️"; $color = "Blue" }
        default { "🔍"; $color = "White" }
    }
    
    Write-Host "$icon $TestName`: $Status" -ForegroundColor $color
    if ($Message) {
        Write-Host "   $Message" -ForegroundColor White
    }
}

function Test-FileExists {
    param([string]$Path, [string]$Description)
    
    if (Test-Path $Path) {
        $size = if ((Get-Item $Path).PSIsContainer) { "directory" } else { 
            [math]::Round((Get-Item $Path).Length / 1MB, 2).ToString() + " MB"
        }
        return $true, "$Description found ($size)"
    } else {
        return $false, "$Description not found at: $Path"
    }
}

function Test-StockfishExecution {
    param([string]$BinaryPath)
    
    try {
        $process = Start-Process -FilePath $BinaryPath -ArgumentList "" -PassThru -WindowStyle Hidden -RedirectStandardInput $true -RedirectStandardOutput $true
        $process.StandardInput.WriteLine("quit")
        $process.StandardInput.Close()
        
        if ($process.WaitForExit(5000)) {
            if ($process.ExitCode -eq 0) {
                return $true, "Binary executes successfully (exit code: 0)"
            } else {
                return $false, "Binary execution failed (exit code: $($process.ExitCode))"
            }
        } else {
            $process.Kill()
            return $false, "Binary execution timed out (>5 seconds)"
        }
    } catch {
        return $false, "Binary execution error: $($_.Exception.Message)"
    }
}

function Test-UCICommunication {
    param([string]$BinaryPath)
    
    try {
        $stopwatch = [System.Diagnostics.Stopwatch]::StartNew()
        $result = "uci`nisready`nquit`n" | & $BinaryPath 2>$null
        $stopwatch.Stop()
        
        $lines = $result -split "`n" | Where-Object { $_ -ne "" }
        
        $hasUciOk = $result -match "uciok"
        $hasReadyOk = $result -match "readyok"
        $hasEngineName = $result -match "id name"
        
        if ($hasUciOk -and $hasReadyOk) {
            $engineName = ($lines | Where-Object { $_ -match "id name" } | Select-Object -First 1) -replace "id name ", ""
            return $true, "UCI communication successful - Engine: $engineName (${stopwatch.ElapsedMilliseconds}ms)"
        } else {
            return $false, "UCI communication failed - Missing required responses"
        }
    } catch {
        return $false, "UCI communication error: $($_.Exception.Message)"
    }
}

function Test-AnalysisSimulation {
    param([string]$BinaryPath)
    
    if ($Quick) {
        return $true, "Skipped (quick mode)"
    }
    
    try {
        $stopwatch = [System.Diagnostics.Stopwatch]::StartNew()
        $analysisCommands = "uci`nisready`nposition startpos`ngo depth 10`nquit`n"
        $result = $analysisCommands | & $BinaryPath 2>$null
        $stopwatch.Stop()
        
        if ($result -match "bestmove") {
            $bestmove = ($result -split "`n" | Where-Object { $_ -match "bestmove" } | Select-Object -First 1)
            return $true, "Analysis successful - $bestmove (${stopwatch.ElapsedMilliseconds}ms)"
        } else {
            return $false, "Analysis failed - No bestmove found"
        }
    } catch {
        return $false, "Analysis simulation error: $($_.Exception.Message)"
    }
}

function Test-PerformanceMetrics {
    param([string]$BinaryPath)
    
    if ($Quick) {
        return $true, "Skipped (quick mode)"
    }
    
    try {
        $stopwatch = [System.Diagnostics.Stopwatch]::StartNew()
        $perfCommands = "uci`nsetoption name Hash value 64`nsetoption name Threads value 1`nisready`nposition startpos`ngo movetime 2000`nquit`n"
        $result = $perfCommands | & $BinaryPath 2>$null
        $stopwatch.Stop()
        
        $lines = $result -split "`n"
        $nodes = 0
        $depth = 0
        
        foreach ($line in $lines) {
            if ($line -match "info.*nodes (\d+)") {
                $nodes = [math]::Max($nodes, [int]$matches[1])
            }
            if ($line -match "info.*depth (\d+)") {
                $depth = [math]::Max($depth, [int]$matches[1])
            }
        }
        
        if ($nodes -gt 0) {
            $nps = [math]::Round($nodes / 2000 * 1000, 0)  # Nodes per second
            return $true, "Performance: $nodes nodes, depth $depth, ${nps} NPS"
        } else {
            return $true, "Performance test completed (no metrics extracted)"
        }
    } catch {
        return $false, "Performance test error: $($_.Exception.Message)"
    }
}

function Test-ProjectStructure {
    $requiredFiles = @{
        "package.json" = "Package configuration"
        "src-tauri\Cargo.toml" = "Rust project configuration"
        "src-tauri\tauri.conf.json" = "Tauri configuration"
        "src\App.tsx" = "Main React component"
        "src\bindings\generated.ts" = "Tauri bindings"
    }
    
    $allGood = $true
    foreach ($file in $requiredFiles.Keys) {
        $exists, $message = Test-FileExists $file $requiredFiles[$file]
        if ($exists) {
            Write-Test "Project File: $file" "PASS" $message
        } else {
            Write-Test "Project File: $file" "FAIL" $message
            $allGood = $false
        }
    }
    
    return $allGood
}

# Main test execution
Write-Host "🔍 Running integration tests..." -ForegroundColor Blue

$testResults = @()
$passedTests = 0
$totalTests = 0

# Test 1: Project Structure
Write-Host "`n📁 Testing project structure..." -ForegroundColor Blue
$totalTests++
if (Test-ProjectStructure) {
    Write-Test "Project Structure" "PASS" "All required files found"
    $passedTests++
} else {
    Write-Test "Project Structure" "FAIL" "Missing required project files"
}

# Test 2: Stockfish Binary
Write-Host "`n🔧 Testing Stockfish binary..." -ForegroundColor Blue
$stockfishPath = "src-tauri\engines\stockfish.exe"
$totalTests++

$exists, $message = Test-FileExists $stockfishPath "Stockfish binary"
if ($exists) {
    Write-Test "Stockfish Binary Exists" "PASS" $message
    $passedTests++
    
    # Test 3: Binary Execution
    $totalTests++
    $success, $message = Test-StockfishExecution $stockfishPath
    Write-Test "Stockfish Execution" $(if ($success) { "PASS" } else { "FAIL" }) $message
    if ($success) { $passedTests++ }
    
    # Test 4: UCI Communication  
    $totalTests++
    $success, $message = Test-UCICommunication $stockfishPath
    Write-Test "UCI Communication" $(if ($success) { "PASS" } else { "FAIL" }) $message
    if ($success) { $passedTests++ }
    
    # Test 5: Analysis Simulation
    if (-not $Quick) {
        $totalTests++
        $success, $message = Test-AnalysisSimulation $stockfishPath
        Write-Test "Analysis Simulation" $(if ($success) { "PASS" } else { "FAIL" }) $message
        if ($success) { $passedTests++ }
        
        # Test 6: Performance Metrics
        $totalTests++
        $success, $message = Test-PerformanceMetrics $stockfishPath
        Write-Test "Performance Metrics" $(if ($success) { "PASS" } else { "FAIL" }) $message
        if ($success) { $passedTests++ }
    }
} else {
    Write-Test "Stockfish Binary Exists" "FAIL" $message
}

# Test 7: Configuration Files
Write-Host "`n⚙️ Testing configuration..." -ForegroundColor Blue
$configPath = "src-tauri\engines\stockfish-config.json"
$totalTests++

$exists, $message = Test-FileExists $configPath "Stockfish configuration"
if ($exists) {
    try {
        $config = Get-Content $configPath | ConvertFrom-Json
        if ($config.name -eq "Stockfish 16" -and $config.type -eq "local") {
            Write-Test "Stockfish Configuration" "PASS" "Valid configuration with $($config.settings.Count) settings"
            $passedTests++
        } else {
            Write-Test "Stockfish Configuration" "FAIL" "Invalid configuration format"
        }
    } catch {
        Write-Test "Stockfish Configuration" "FAIL" "JSON parsing error: $($_.Exception.Message)"
    }
} else {
    Write-Test "Stockfish Configuration" "FAIL" $message
}

# Test 8: Build Artifacts
Write-Host "`n🏗️ Testing build artifacts..." -ForegroundColor Blue
$buildPaths = @{
    "src-tauri\target\debug\en-croissant.exe" = "Debug executable"
    "src-tauri\target\release\en-croissant.exe" = "Release executable"
    "dist\index.html" = "Frontend build"
}

foreach ($path in $buildPaths.Keys) {
    $totalTests++
    $exists, $message = Test-FileExists $path $buildPaths[$path]
    if ($exists) {
        Write-Test "Build Artifact: $($buildPaths[$path])" "PASS" $message
        $passedTests++
    } else {
        Write-Test "Build Artifact: $($buildPaths[$path])" "INFO" "Not found (may not be built yet)"
    }
}

# Summary
Write-Host "`n" + "="*60 -ForegroundColor Cyan
Write-Host "🎯 Test Results Summary" -ForegroundColor Cyan
Write-Host "="*60 -ForegroundColor Cyan

$successRate = [math]::Round(($passedTests / $totalTests) * 100, 1)

if ($passedTests -eq $totalTests) {
    Write-Host "🎉 All tests passed! ($passedTests/$totalTests)" -ForegroundColor Green
} elseif ($passedTests -ge ($totalTests * 0.8)) {
    Write-Host "✅ Most tests passed ($passedTests/$totalTests - $successRate%)" -ForegroundColor Green
} else {
    Write-Host "⚠️ Some tests failed ($passedTests/$totalTests - $successRate%)" -ForegroundColor Yellow
}

Write-Host "`n📊 Test Breakdown:" -ForegroundColor White
Write-Host "   • Passed: $passedTests" -ForegroundColor Green
Write-Host "   • Failed: $($totalTests - $passedTests)" -ForegroundColor Red
Write-Host "   • Total: $totalTests" -ForegroundColor White
Write-Host "   • Success Rate: $successRate%" -ForegroundColor $(if ($successRate -ge 80) { "Green" } else { "Yellow" })

if ($passedTests -eq $totalTests) {
    Write-Host "`n🚀 Integration is ready!" -ForegroundColor Green
    Write-Host "   Next steps:" -ForegroundColor White
    Write-Host "   1. Run: .\build-with-stockfish.ps1" -ForegroundColor Gray
    Write-Host "   2. Test: pnpm run dev" -ForegroundColor Gray
    Write-Host "   3. Check Settings > Engines for 'Stockfish 16'" -ForegroundColor Gray
} else {
    Write-Host "`n🔧 Issues found:" -ForegroundColor Yellow
    Write-Host "   • Run: .\build-with-stockfish.ps1" -ForegroundColor Gray
    Write-Host "   • Check build logs for errors" -ForegroundColor Gray
    Write-Host "   • Verify all prerequisites are installed" -ForegroundColor Gray
}

# Exit with appropriate code
exit $(if ($passedTests -eq $totalTests) { 0 } else { 1 })
