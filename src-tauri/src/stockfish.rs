use std::fs;
use std::path::PathBuf;
use std::process::{Command, Stdio};
use std::io::Write;

use serde_json::{json, Value};
use specta::Type;
use tauri::{AppHandle, Manager};

use crate::error::Error;

#[derive(Debug, serde::Serialize, serde::Deserialize, Type)]
pub struct StockfishInfo {
    pub name: String,
    pub version: String,
    pub path: String,
    pub exists: bool,
    pub executable: bool,
    pub size_mb: f64,
}

/// Ensures Stockfish is registered in the engines.json file
#[tauri::command]
#[specta::specta]
pub async fn ensure_stockfish_registered(app: AppHandle) -> Result<(), String> {
    log::info!("Starting Stockfish auto-registration");
    
    // Get app data directory
    let app_data_dir = app.path().app_data_dir().map_err(|e| {
        log::error!("Failed to get app data directory: {}", e);
        e.to_string()
    })?;
    
    let engines_dir = app_data_dir.join("engines");
    let engines_json = engines_dir.join("engines.json");
    
    // Ensure engines directory exists
    if !engines_dir.exists() {
        fs::create_dir_all(&engines_dir).map_err(|e| {
            log::error!("Failed to create engines directory: {}", e);
            e.to_string()
        })?;
    }
    
    // Ensure engines.json exists
    if !engines_json.exists() {
        fs::write(&engines_json, "[]").map_err(|e| {
            log::error!("Failed to create engines.json: {}", e);
            e.to_string()
        })?;
    }
    
    // Read current engines
    let engines_content = fs::read_to_string(&engines_json).map_err(|e| {
        log::error!("Failed to read engines.json: {}", e);
        e.to_string()
    })?;
    
    let mut engines: Vec<Value> = serde_json::from_str(&engines_content).map_err(|e| {
        log::error!("Failed to parse engines.json: {}", e);
        e.to_string()
    })?;
    
    // Check if Stockfish is already registered
    let stockfish_exists = engines.iter().any(|engine| {
        engine.get("name")
            .and_then(|n| n.as_str())
            .map(|name| name.contains("Stockfish"))
            .unwrap_or(false)
    });
    
    if stockfish_exists {
        log::info!("Stockfish already registered");
        return Ok(());
    }
    
    // Get best available Stockfish binary path (prefer system installation)
    let stockfish_path = get_best_stockfish_path(&app).await?;
    
    // Verify Stockfish binary exists
    if !stockfish_path.exists() {
        let error_msg = format!("Stockfish binary not found at: {}", stockfish_path.display());
        log::error!("{}", error_msg);
        return Err(error_msg);
    }
    
    // Get system information for optimal configuration
    let cpu_cores = num_cpus::get();
    let total_memory_mb = get_system_memory_mb();
    
    // Calculate optimal settings
    let hash_size = calculate_optimal_hash_size(total_memory_mb);
    let thread_count = calculate_optimal_threads(cpu_cores);
    
    log::info!("System info - CPU cores: {}, Memory: {}MB, Hash: {}MB, Threads: {}", 
               cpu_cores, total_memory_mb, hash_size, thread_count);
    
    // Create Stockfish configuration
    let stockfish_config = json!({
        "type": "local",
        "name": "Stockfish 17.1",
        "version": "17.1",
        "path": stockfish_path.to_string_lossy(),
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
                "value": hash_size
            },
            {
                "name": "Threads",
                "value": thread_count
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
            },
            {
                "name": "Contempt",
                "value": 0
            },
            {
                "name": "UCI_ShowWDL",
                "value": false
            },
            {
                "name": "UCI_Chess960",
                "value": false
            }
        ]
    });
    
    // Add to engines list
    engines.push(stockfish_config);
    
    // Write updated engines.json
    let updated_content = serde_json::to_string_pretty(&engines).map_err(|e| {
        log::error!("Failed to serialize engines.json: {}", e);
        e.to_string()
    })?;
    
    fs::write(&engines_json, updated_content).map_err(|e| {
        log::error!("Failed to write engines.json: {}", e);
        e.to_string()
    })?;
    
    log::info!("Successfully registered Stockfish 17.1 with {} threads and {}MB hash", 
               thread_count, hash_size);
    
    Ok(())
}

/// Verifies that Stockfish is working correctly
#[tauri::command]
#[specta::specta]
pub async fn verify_stockfish(app: AppHandle) -> Result<bool, String> {
    log::info!("Verifying Stockfish installation");
    
    // Get Stockfish binary path
    let resource_dir = app.path().resource_dir().map_err(|e| {
        log::error!("Failed to get resource directory: {}", e);
        e.to_string()
    })?;
    
    let stockfish_path = resource_dir.join("stockfish.exe");
    
    // Check if binary exists
    if !stockfish_path.exists() {
        log::error!("Stockfish binary not found at: {}", stockfish_path.display());
        return Ok(false);
    }
    
    // Test UCI communication
    match test_uci_communication(&stockfish_path).await {
        Ok(success) => {
            if success {
                log::info!("Stockfish verification successful");
            } else {
                log::warn!("Stockfish verification failed - UCI communication error");
            }
            Ok(success)
        }
        Err(e) => {
            log::error!("Stockfish verification error: {}", e);
            Ok(false)
        }
    }
}

/// Gets information about the Stockfish installation
#[tauri::command]
#[specta::specta]
pub async fn get_stockfish_info(app: AppHandle) -> Result<StockfishInfo, String> {
    log::info!("Getting Stockfish information");
    
    // Get Stockfish binary path
    let resource_dir = app.path().resource_dir().map_err(|e| {
        log::error!("Failed to get resource directory: {}", e);
        e.to_string()
    })?;
    
    let stockfish_path = resource_dir.join("stockfish.exe");
    let path_str = stockfish_path.to_string_lossy().to_string();
    
    // Check if binary exists
    let exists = stockfish_path.exists();
    let mut size_mb = 0.0;
    let mut executable = false;
    
    if exists {
        // Get file size
        if let Ok(metadata) = fs::metadata(&stockfish_path) {
            size_mb = metadata.len() as f64 / (1024.0 * 1024.0);
        }
        
        // Test if executable
        executable = test_stockfish_executable(&stockfish_path).await.unwrap_or(false);
    }
    
    let info = StockfishInfo {
        name: "Stockfish 17.1".to_string(),
        version: "17.1".to_string(),
        path: path_str,
        exists,
        executable,
        size_mb,
    };
    
    log::info!("Stockfish info - exists: {}, executable: {}, size: {:.2}MB", 
               info.exists, info.executable, info.size_mb);
    
    Ok(info)
}

/// Calculate optimal hash size based on system memory
fn calculate_optimal_hash_size(total_memory_mb: u64) -> u64 {
    // Use 25% of system RAM, but cap between 256MB and 4GB
    let optimal = (total_memory_mb as f64 * 0.25) as u64;
    optimal.max(256).min(4096)
}

/// Calculate optimal thread count based on CPU cores
fn calculate_optimal_threads(cpu_cores: usize) -> u64 {
    // Use all cores but leave at least 1 for the system, cap at 16
    let optimal = if cpu_cores > 1 { cpu_cores - 1 } else { 1 };
    (optimal as u64).min(16)
}

/// Get system memory in MB
fn get_system_memory_mb() -> u64 {
    use sysinfo::{System, SystemExt};
    let system = System::new_all();
    (system.total_memory() / 1024 / 1024) as u64
}

/// Test UCI communication with Stockfish
async fn test_uci_communication(stockfish_path: &PathBuf) -> Result<bool, Error> {
    let mut child = Command::new(stockfish_path)
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()?;
    
    // Send UCI command
    if let Some(stdin) = child.stdin.as_mut() {
        stdin.write_all(b"uci\n")?;
        stdin.write_all(b"quit\n")?;
    }
    
    // Read output
    let output = child.wait_with_output()?;
    let stdout = String::from_utf8_lossy(&output.stdout);
    
    // Check for UCI response
    let uci_ok = stdout.contains("uciok");
    let has_stockfish = stdout.contains("Stockfish");
    
    Ok(uci_ok && has_stockfish)
}

/// Finds the best available Stockfish installation
async fn get_best_stockfish_path(app: &AppHandle) -> Result<PathBuf, String> {
    // Priority order:
    // 1. User's system Stockfish (D:\stockfish-windows-x86-64-avx2\stockfish.exe)
    // 2. Other common system locations
    // 3. Bundled Stockfish 17.1.1
    
    let system_paths = vec![
        "D:\\stockfish-windows-x86-64-avx2\\stockfish.exe",
        "D:\\stockfish-windows-x86-64-avx2\\stockfish",
        "stockfish.exe",
        "stockfish",
        "C:\\Program Files\\Stockfish\\stockfish.exe",
        "C:\\Users\\%USERNAME%\\AppData\\Local\\Stockfish\\stockfish.exe",
    ];
    
    for path_str in system_paths {
        let path = PathBuf::from(path_str);
        if path.exists() {
            if let Ok(version) = get_stockfish_version(&path).await {
                log::info!("Found system Stockfish: {} ({})", path.display(), version);
                return Ok(path);
            }
        }
        
        // Also try as command
        if Command::new(path_str).arg("--help").output().is_ok() {
            let path = PathBuf::from(path_str);
            if let Ok(version) = get_stockfish_version(&path).await {
                log::info!("Found system Stockfish command: {} ({})", path_str, version);
                return Ok(path);
            }
        }
    }
    
    // Fallback to bundled version
    let resource_dir = app.path().resource_dir().map_err(|e| {
        log::error!("Failed to get resource directory: {}", e);
        e.to_string()
    })?;
    let bundled_path = resource_dir.join("stockfish.exe");
    
    if bundled_path.exists() {
        log::info!("Using bundled Stockfish: {}", bundled_path.display());
        Ok(bundled_path)
    } else {
        Err("No Stockfish installation found".to_string())
    }
}

pub async fn get_stockfish_version(path: &PathBuf) -> Result<String, String> {
    use std::io::{BufRead, BufReader, Write};

    let mut child = Command::new(path)
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .map_err(|e| format!("Failed to start Stockfish: {}", e))?;

    let stdin = child.stdin.as_mut().ok_or("Failed to open stdin")?;
    let stdout = child.stdout.as_mut().ok_or("Failed to open stdout")?;
    let mut reader = BufReader::new(stdout);

    // Send UCI command
    writeln!(stdin, "uci").map_err(|e| format!("Failed to write uci command: {}", e))?;
    stdin.flush().map_err(|e| format!("Failed to flush stdin: {}", e))?;

    let mut version_line = String::new();
    let timeout = std::time::Duration::from_secs(5);
    let start = std::time::Instant::now();

    // Read UCI response looking for id name line
    loop {
        if start.elapsed() > timeout {
            let _ = child.kill();
            return Err("Timeout waiting for Stockfish version".to_string());
        }

        let mut line = String::new();
        match reader.read_line(&mut line) {
            Ok(0) => break, // EOF
            Ok(_) => {
                let line = line.trim();
                if line.starts_with("id name ") {
                    version_line = line.strip_prefix("id name ").unwrap_or("Stockfish").to_string();
                } else if line == "uciok" {
                    break;
                }
            }
            Err(_) => break,
        }
    }

    // Cleanup
    let _ = writeln!(stdin, "quit");
    let _ = child.wait();

    if version_line.is_empty() {
        Ok("Stockfish (Unknown Version)".to_string())
    } else {
        Ok(version_line)
    }
}

/// Test if Stockfish executable can be run
async fn test_stockfish_executable(stockfish_path: &PathBuf) -> Result<bool, Error> {
    let output = Command::new(stockfish_path)
        .arg("--help")
        .output();
    
    match output {
        Ok(_) => Ok(true),
        Err(_) => {
            // Try without arguments
            let output = Command::new(stockfish_path)
                .stdin(Stdio::piped())
                .stdout(Stdio::piped())
                .stderr(Stdio::piped())
                .spawn();
            
            match output {
                Ok(mut child) => {
                    // Send quit command immediately
                    if let Some(stdin) = child.stdin.as_mut() {
                        let _ = stdin.write_all(b"quit\n");
                    }
                    let _ = child.wait();
                    Ok(true)
                }
                Err(_) => Ok(false)
            }
        }
    }
}