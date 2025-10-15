use std::path::PathBuf;
use std::process::Stdio;

use serde::{Deserialize, Serialize};
use serde_json::Value;
use tokio::io::{AsyncBufReadExt, AsyncWriteExt, BufReader};
use tokio::process::{Child, ChildStdin, ChildStdout};

use crate::chess::{BestMoves, EngineOptions, GoMode};
use crate::error::Error;

/// Python plugin process handle
pub struct PythonPlugin {
    stdin: ChildStdin,
    stdout: BufReader<ChildStdout>,
    _child: Child,
}

impl PythonPlugin {
    /// Spawn a new Python plugin process
    pub async fn new(python_path: Option<PathBuf>) -> Result<Self, Error> {
        // Get the current working directory first
        let cwd = std::env::current_dir().unwrap_or_else(|_| PathBuf::from("."));
        log::info!("Python plugin: Current working directory: {:?}", cwd);

        // Get the project root directory (parent of src-tauri)
        let exe_path = std::env::current_exe().ok();
        log::info!("Python plugin: Executable path: {:?}", exe_path);

        let project_root = exe_path
            .as_ref()
            .and_then(|exe| exe.parent().map(|p| p.to_path_buf()))
            .and_then(|target| {
                log::info!("Python plugin: Executable parent: {:?}", target);
                // If in target/debug or target/release, go up 3 levels to project root
                // Path: target/debug/en-croissant.exe -> target/debug -> target -> src-tauri -> project_root
                if target.ends_with("debug") || target.ends_with("release") {
                    let root = target
                        .parent() // target/debug -> target
                        .and_then(|p| p.parent()) // target -> src-tauri
                        .and_then(|p| p.parent()) // src-tauri -> project_root
                        .map(|p| p.to_path_buf());
                    log::info!("Python plugin: Detected dev build, going up to: {:?}", root);
                    root
                } else {
                    // Production build - executable is likely at project root or in a bundle
                    Some(target)
                }
            })
            .unwrap_or_else(|| cwd.clone());

        log::info!("Python plugin: Resolved project root: {:?}", project_root);

        let plugin_dir = project_root.join("python_chess_plugin");
        log::info!("Python plugin: Plugin directory (raw): {:?}", plugin_dir);

        // Don't use canonicalize() on Windows - it creates UNC paths (\\?\C:\...)
        // which Python's subprocess cannot handle, causing Error 267
        // The path is already absolute from project_root resolution
        log::info!("Python plugin: Plugin directory (absolute): {:?}", plugin_dir);
        log::info!("Python plugin: Plugin directory exists: {}", plugin_dir.exists());
        log::info!("Python plugin: Plugin directory is_dir: {}", plugin_dir.is_dir());

        // Validate plugin directory exists and is a directory
        if !plugin_dir.exists() {
            log::error!("Python plugin: Plugin directory not found: {:?}", plugin_dir);
            return Err(Error::Io(std::io::Error::new(
                std::io::ErrorKind::NotFound,
                format!("Plugin directory not found: {:?}", plugin_dir),
            )));
        }

        if !plugin_dir.is_dir() {
            log::error!("Python plugin: Path is not a directory: {:?}", plugin_dir);
            return Err(Error::Io(std::io::Error::new(
                std::io::ErrorKind::InvalidInput,
                format!("Plugin path is not a directory: {:?}", plugin_dir),
            )));
        }

        // Determine Python executable path - use venv python if available
        let python_exe = if let Some(path) = python_path {
            log::info!("Python plugin: Using provided python path: {:?}", path);
            path
        } else {
            // Try venv python first, fallback to system python
            let venv_python = plugin_dir.join("venv").join("Scripts").join("python.exe");
            log::info!("Python plugin: Checking venv python at: {:?}", venv_python);
            log::info!("Python plugin: Venv python exists: {}", venv_python.exists());

            if venv_python.exists() {
                log::info!("Python plugin: Using venv python");
                venv_python
            } else {
                log::info!("Python plugin: Falling back to system python");
                PathBuf::from("python")
            }
        };

        log::info!("Python plugin: Final python executable: {:?}", python_exe);
        log::info!("Python plugin: Setting working directory to: {:?}", plugin_dir);

        // Spawn Python subprocess using module syntax: python -m chess_plugin
        let mut child = tokio::process::Command::new(&python_exe)
            .arg("-m")
            .arg("chess_plugin")
            .current_dir(&plugin_dir) // Set working directory to absolute path
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::inherit()) // Inherit stderr for logging
            .spawn()
            .map_err(|e| {
                log::error!("Python plugin: Failed to spawn process: {}", e);
                log::error!("Python plugin: OS error code: {:?}", e.raw_os_error());
                log::error!("Python plugin: Python exe: {:?}", python_exe);
                log::error!("Python plugin: Working dir: {:?}", plugin_dir);
                log::error!("Python plugin: Working dir exists: {}", plugin_dir.exists());
                log::error!("Python plugin: Working dir is_dir: {}", plugin_dir.is_dir());

                #[cfg(windows)]
                {
                    // Check for Windows UNC path issue
                    if let Some(path_str) = plugin_dir.to_str() {
                        if path_str.starts_with(r"\\?\") {
                            log::error!("Python plugin: WINDOWS UNC PATH DETECTED! This will cause Error 267!");
                            log::error!("Python plugin: UNC path: {}", path_str);
                        }
                    }
                }

                e
            })?;

        // Get stdin/stdout handles
        let stdin = child.stdin.take().ok_or(Error::NoStdin)?;
        let stdout = child.stdout.take().ok_or(Error::NoStdout)?;
        let stdout = BufReader::new(stdout);

        Ok(Self {
            stdin,
            stdout,
            _child: child,
        })
    }

    /// Send a JSON-RPC request and read response
    pub async fn send_request(&mut self, request: &PythonRPCRequest) -> Result<Value, Error> {
        // Serialize request to JSON
        let json_str = serde_json::to_string(request)
            .map_err(|e| Error::Io(std::io::Error::new(std::io::ErrorKind::Other, e)))?;

        // Write to stdin with newline
        self.stdin.write_all(json_str.as_bytes()).await?;
        self.stdin.write_all(b"\n").await?;
        self.stdin.flush().await?;

        // Read response from stdout
        let mut response_line = String::new();
        self.stdout.read_line(&mut response_line).await?;

        // Parse JSON response
        let response: PythonRPCResponse = serde_json::from_str(&response_line)
            .map_err(|e| Error::Io(std::io::Error::new(std::io::ErrorKind::Other, e)))?;

        // Check for error
        if let Some(error_msg) = response.error {
            return Err(Error::Io(std::io::Error::new(
                std::io::ErrorKind::Other,
                error_msg,
            )));
        }

        // Return result
        response.result.ok_or_else(|| {
            Error::Io(std::io::Error::new(
                std::io::ErrorKind::Other,
                "No result in response",
            ))
        })
    }

    /// Shutdown the plugin gracefully
    pub async fn shutdown(&mut self) -> Result<(), Error> {
        let request = PythonRPCRequest {
            id: "shutdown".to_string(),
            method: "shutdown".to_string(),
            params: Value::Object(Default::default()),
        };

        let _ = self.send_request(&request).await;

        Ok(())
    }
}

/// JSON-RPC request structure
#[derive(Serialize, Deserialize, Debug)]
struct PythonRPCRequest {
    id: String,
    method: String,
    params: Value,
}

/// JSON-RPC response structure
#[derive(Serialize, Deserialize, Debug)]
struct PythonRPCResponse {
    id: String,
    #[serde(skip_serializing_if = "Option::is_none")]
    result: Option<Value>,
    #[serde(skip_serializing_if = "Option::is_none")]
    error: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    progress: Option<f64>,
}

/// Python engine configuration
#[derive(Serialize, Deserialize, Debug, Clone, specta::Type)]
pub struct PythonEngineConfig {
    pub path: String,
    pub name: String,
    pub options: std::collections::HashMap<String, String>,
}

/// Game analysis response from Python plugin
#[derive(Serialize, Deserialize, Debug, Clone, specta::Type)]
pub struct GameAnalysisResponse {
    /// Status of the response ("success" or "error")
    pub status: String,
    /// The JSON response data as a string (to be parsed by frontend)
    /// Using string instead of Value because specta doesn't support serde_json::Value
    #[serde(skip_serializing_if = "Option::is_none")]
    pub data: Option<String>,
    /// Error message if status is "error"
    #[serde(skip_serializing_if = "Option::is_none")]
    pub error: Option<String>,
}

/// Serializable wrapper for EngineOption since EngineOption has private fields
#[derive(Serialize, Debug, Clone)]
struct SerializableEngineOption {
    name: String,
    value: String,
}

impl SerializableEngineOption {
    /// Convert from EngineOption by extracting name and value through Debug formatting
    /// This is a workaround since EngineOption fields are private
    fn from_engine_option(opt: &crate::chess::EngineOption) -> Self {
        // Format the EngineOption using Debug
        let debug_str = format!("{:?}", opt);

        // Parse the debug string: "EngineOption { name: \"ThreadLimit\", value: \"4\" }"
        // This is safe because we control the EngineOption type definition
        let name = debug_str
            .split("name: \"")
            .nth(1)
            .and_then(|s| s.split('"').next())
            .unwrap_or("")
            .to_string();

        let value = debug_str
            .split("value: \"")
            .nth(1)
            .and_then(|s| s.split('"').next())
            .unwrap_or("")
            .to_string();

        Self { name, value }
    }
}

/// Convert GoMode to Python format
fn convert_go_mode(mode: &GoMode) -> Value {
    match mode {
        GoMode::Depth(d) => serde_json::json!({"t": "Depth", "c": *d}),
        GoMode::Time(t) => serde_json::json!({"t": "Time", "c": *t}),
        GoMode::Nodes(n) => serde_json::json!({"t": "Nodes", "c": *n}),
        GoMode::Infinite => serde_json::json!({"t": "Infinite"}),
        GoMode::PlayersTime(_) => {
            // For PlayersTime, serialize the whole enum variant
            // We'll construct it manually since we can't access private fields
            serde_json::json!({"t": "PlayersTime", "c": {}})
        }
    }
}

/// Analyze position using Python plugin
#[tauri::command]
#[specta::specta]
pub async fn get_best_moves_python(
    id: String,
    engine_path: String,
    tab: String,
    go_mode: GoMode,
    options: EngineOptions,
    state: tauri::State<'_, crate::AppState>,
) -> Result<Vec<BestMoves>, Error> {
    // Initialize plugin if not already running
    let mut plugin_lock = state.python_plugin.lock().await;

    if plugin_lock.is_none() {
        *plugin_lock = Some(PythonPlugin::new(None).await?);
    }

    let plugin_instance = plugin_lock.as_mut().unwrap();

    // Build request parameters
    let mut engines = std::collections::HashMap::new();

    // Convert EngineOptions to HashMap using our SerializableEngineOption wrapper
    let mut options_map: std::collections::HashMap<String, String> = std::collections::HashMap::new();
    for option in &options.extra_options {
        let serializable = SerializableEngineOption::from_engine_option(option);
        options_map.insert(serializable.name, serializable.value);
    }

    let engine_config = PythonEngineConfig {
        path: engine_path.clone(),
        name: id.clone(),
        options: options_map.clone(),
    };

    engines.insert(id.clone(), engine_config);

    // Extract multipv from extra_options if present, default to 1
    let multipv = options
        .extra_options
        .iter()
        .find(|opt| {
            let serializable = SerializableEngineOption::from_engine_option(opt);
            serializable.name == "MultiPV"
        })
        .and_then(|opt| {
            let serializable = SerializableEngineOption::from_engine_option(opt);
            serializable.value.parse::<u16>().ok()
        })
        .unwrap_or(1);

    let params = serde_json::json!({
        "fen": options.fen,
        "moves": options.moves,
        "engines": engines,
        "go_mode": convert_go_mode(&go_mode),
        "multipv": multipv
    });

    let request = PythonRPCRequest {
        id: format!("analyze_{}_{}", tab, id),
        method: "analyze".to_string(),
        params,
    };

    // Send request and get response
    let response = plugin_instance.send_request(&request).await?;

    // Parse response - extract engine results
    let engine_results_value = response
        .get(&id)
        .ok_or_else(|| {
            Error::Io(std::io::Error::new(
                std::io::ErrorKind::Other,
                format!("Engine '{}' not found in response", id),
            ))
        })?;

    // Deserialize the engine results array into Vec<BestMoves>
    // Now that BestMoves implements Deserialize, this should work
    let best_moves: Vec<BestMoves> = serde_json::from_value(engine_results_value.clone())
        .map_err(|e| {
            Error::Io(std::io::Error::new(
                std::io::ErrorKind::Other,
                format!("Failed to deserialize BestMoves: {}", e),
            ))
        })?;

    Ok(best_moves)
}

/// Shutdown Python plugin
#[tauri::command]
#[specta::specta]
pub async fn shutdown_python_plugin(
    state: tauri::State<'_, crate::AppState>,
) -> Result<(), Error> {
    let mut plugin_lock = state.python_plugin.lock().await;

    if let Some(mut plugin_instance) = plugin_lock.take() {
        plugin_instance.shutdown().await?;
    }

    Ok(())
}

/// Ping Python plugin (health check)
#[tauri::command]
#[specta::specta]
pub async fn ping_python_plugin(
    state: tauri::State<'_, crate::AppState>,
) -> Result<String, Error> {
    let mut plugin_lock = state.python_plugin.lock().await;

    if plugin_lock.is_none() {
        *plugin_lock = Some(PythonPlugin::new(None).await?);
    }

    let plugin_instance = plugin_lock.as_mut().unwrap();

    let request = PythonRPCRequest {
        id: "ping".to_string(),
        method: "ping".to_string(),
        params: Value::Object(Default::default()),
    };

    let response = plugin_instance.send_request(&request).await?;

    Ok(response.to_string())
}

/// Analyze complete chess game
#[tauri::command]
#[specta::specta]
pub async fn analyze_game_python(
    pgn: String,
    engines: std::collections::HashMap<String, PythonEngineConfig>,
    mode: String,
    include_leela: bool,
    state: tauri::State<'_, crate::AppState>,
) -> Result<GameAnalysisResponse, Error> {
    // Initialize plugin if not already running
    let mut plugin_lock = state.python_plugin.lock().await;

    if plugin_lock.is_none() {
        *plugin_lock = Some(PythonPlugin::new(None).await?);
    }

    let plugin_instance = plugin_lock.as_mut().unwrap();

    // Build request parameters
    log::info!("analyze_game_python: PGN length = {} chars", pgn.len());
    log::info!("analyze_game_python: PGN first 100 chars = {}", &pgn.chars().take(100).collect::<String>());

    let params = serde_json::json!({
        "pgn": pgn,
        "engines": engines,
        "mode": mode,
        "include_leela": include_leela
    });

    let request = PythonRPCRequest {
        id: "analyze_game".to_string(),
        method: "analyze_game".to_string(),
        params,
    };

    // Send request and get response
    let response = plugin_instance.send_request(&request).await?;

    // Convert Value to JSON string for frontend parsing
    let response_str = serde_json::to_string(&response)
        .map_err(|e| Error::Io(std::io::Error::new(std::io::ErrorKind::Other, e)))?;

    // Log the response for debugging
    log::info!("analyze_game_python: Response received, size = {} bytes", response_str.len());
    log::debug!("analyze_game_python: Response first 500 chars: {}", &response_str.chars().take(500).collect::<String>());

    // Return the JSON response as a string (frontend will parse it)
    Ok(GameAnalysisResponse {
        status: "success".to_string(),
        data: Some(response_str),
        error: None,
    })
}
