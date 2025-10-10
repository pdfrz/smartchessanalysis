use std::path::PathBuf;
use std::process::Stdio;
use std::sync::Arc;

use serde::{Deserialize, Serialize};
use serde_json::Value;
use specta::Type;
use tauri::async_runtime::Mutex;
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
        // Determine Python executable path - use venv python if available
        let python_exe = if let Some(path) = python_path {
            path
        } else {
            // Try venv python first, fallback to system python
            let venv_python = PathBuf::from("python_chess_plugin/venv/Scripts/python.exe");
            if venv_python.exists() {
                venv_python
            } else {
                PathBuf::from("python")
            }
        };

        // Spawn Python subprocess using module syntax: python -m chess_plugin
        let mut child = tokio::process::Command::new(&python_exe)
            .arg("-m")
            .arg("chess_plugin")
            .current_dir("python_chess_plugin") // Set working directory
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::inherit()) // Inherit stderr for logging
            .spawn()?;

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
#[derive(Serialize, Deserialize, Debug, Clone)]
pub struct PythonEngineConfig {
    pub path: String,
    pub name: String,
    pub options: std::collections::HashMap<String, String>,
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
    plugin: tauri::State<'_, Arc<Mutex<Option<PythonPlugin>>>>,
) -> Result<Vec<BestMoves>, Error> {
    // Initialize plugin if not already running
    let mut plugin_lock = plugin.lock().await;

    if plugin_lock.is_none() {
        *plugin_lock = Some(PythonPlugin::new(None).await?);
    }

    let plugin_instance = plugin_lock.as_mut().unwrap();

    // Build request parameters
    let mut engines = std::collections::HashMap::new();

    // For now, send minimal engine configuration since we can't access EngineOption fields
    // The Python plugin will use default options or config from its own engines.json
    let options_map: std::collections::HashMap<String, String> = std::collections::HashMap::new();

    let engine_config = PythonEngineConfig {
        path: engine_path.clone(),
        name: id.clone(),
        options: options_map,
    };

    engines.insert(id.clone(), engine_config);

    // Use default multipv since we can't access extra_options fields
    let multipv = 1;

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
    let _engine_results = response
        .get(&id)
        .and_then(|v| v.as_array())
        .ok_or_else(|| Error::Io(std::io::Error::new(
            std::io::ErrorKind::Other,
            "Invalid response format",
        )))?;

    // Convert to BestMoves format
    // Since BestMoves doesn't implement Deserialize, we need to return the raw JSON
    // and let the frontend handle it, or construct BestMoves manually
    // For now, return empty vec as placeholder - this needs frontend integration
    let best_moves: Vec<BestMoves> = Vec::new();

    Ok(best_moves)
}

/// Shutdown Python plugin
#[tauri::command]
#[specta::specta]
pub async fn shutdown_python_plugin(
    plugin: tauri::State<'_, Arc<Mutex<Option<PythonPlugin>>>>,
) -> Result<(), Error> {
    let mut plugin_lock = plugin.lock().await;

    if let Some(mut plugin_instance) = plugin_lock.take() {
        plugin_instance.shutdown().await?;
    }

    Ok(())
}

/// Ping Python plugin (health check)
#[tauri::command]
#[specta::specta]
pub async fn ping_python_plugin(
    plugin: tauri::State<'_, Arc<Mutex<Option<PythonPlugin>>>>,
) -> Result<String, Error> {
    let mut plugin_lock = plugin.lock().await;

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
