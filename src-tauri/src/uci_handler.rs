use std::path::PathBuf;
use std::process::Stdio;
use std::sync::Arc;
use std::time::Duration;

use serde::{Deserialize, Serialize};
use specta::Type;
use tokio::io::{AsyncBufReadExt, AsyncWriteExt, BufReader, BufWriter};
// tokio::process types are used in the struct but not imported separately
use tokio::sync::{mpsc, Mutex};
use tokio::task::JoinHandle;
use tokio::time::{timeout, Instant};

#[derive(Debug, Clone, Serialize, Deserialize, Type)]
pub struct UciEvaluation {
    pub depth: u32,
    pub score_cp: Option<i32>,  // Centipawns (positive = white advantage)
    pub score_mate: Option<i32>, // Mate in N moves (positive = white wins)
    pub best_move: String,
    pub ponder_move: Option<String>,
    pub nodes: u64,
    pub nps: u64,
    pub time_ms: u32,
    pub multi_pv: Vec<PvLine>,
}

#[derive(Debug, Clone, Serialize, Deserialize, Type)]
pub struct PvLine {
    pub rank: u32,
    pub score_cp: Option<i32>,
    pub score_mate: Option<i32>,
    pub depth: u32,
    pub nodes: u64,
    pub pv: Vec<String>,
}

#[derive(Debug)]
pub struct UciEngine {
    process: tokio::process::Child,
    reader_handle: JoinHandle<()>,
    command_tx: mpsc::Sender<UciCommand>,
    response_rx: Arc<Mutex<mpsc::Receiver<UciResponse>>>,
}

#[derive(Debug)]
enum UciCommand {
    Raw(String),
    Position { fen: Option<String>, moves: Vec<String> },
    Go { depth: Option<u32>, movetime: Option<u32>, infinite: bool },
    Stop,
    Quit,
    SetOption { name: String, value: String },
}

#[derive(Debug, Clone)]
enum UciResponse {
    Id { name: String, author: Option<String> },
    UciOk,
    ReadyOk,
    BestMove { best: String, ponder: Option<String> },
    Info(InfoResponse),
    Option(OptionResponse),
    Error(String),
}

#[derive(Debug, Clone)]
struct InfoResponse {
    depth: Option<u32>,
    seldepth: Option<u32>,
    multipv: Option<u32>,
    score_cp: Option<i32>,
    score_mate: Option<i32>,
    nodes: Option<u64>,
    nps: Option<u64>,
    time: Option<u32>,
    pv: Vec<String>,
}

#[derive(Debug, Clone)]
struct OptionResponse {
    name: String,
    option_type: String,
    default: Option<String>,
    min: Option<i32>,
    max: Option<i32>,
    vars: Vec<String>,
}

impl UciEngine {
    /// Creates a new UCI engine instance
    pub async fn new(engine_path: &PathBuf) -> Result<Self, String> {
        log::debug!("Starting UCI engine: {}", engine_path.display());
        
        // Verify engine exists
        if !engine_path.exists() {
            return Err(format!("Engine not found at: {}", engine_path.display()));
        }
        
        // Spawn the engine process using tokio
        let mut process = tokio::process::Command::new(engine_path)
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::piped())
            .kill_on_drop(true)
            .spawn()
            .map_err(|e| format!("Failed to spawn engine process: {}", e))?;
        
        log::trace!("Engine process spawned");
        
        // Get stdin/stdout handles
        let stdin = process.stdin.take()
            .ok_or_else(|| "Failed to get stdin handle".to_string())?;
        let stdout = process.stdout.take()
            .ok_or_else(|| "Failed to get stdout handle".to_string())?;
        
        // Create channels for communication
        let (command_tx, mut command_rx) = mpsc::channel::<UciCommand>(100);
        let (response_tx, response_rx) = mpsc::channel::<UciResponse>(1000);
        let response_rx = Arc::new(Mutex::new(response_rx));
        
        // Create async reader
        let reader = BufReader::new(stdout);
        
        // Spawn stderr reader to capture any error output
        if let Some(stderr) = process.stderr.take() {
            tokio::spawn(async move {
                let mut stderr_reader = BufReader::new(stderr);
                let mut line = String::new();
                while stderr_reader.read_line(&mut line).await.is_ok() {
                    if !line.trim().is_empty() {
                        log::debug!("Engine stderr: {}", line.trim());
                    }
                    line.clear();
                }
            });
        }
        
        // Spawn reader task
        let response_tx_clone = response_tx.clone();
        let reader_handle = tokio::spawn(async move {
            let mut reader = reader;
            let mut line = String::new();
            
            loop {
                line.clear();
                match reader.read_line(&mut line).await {
                    Ok(0) => {
                        log::trace!("Engine closed stdout");
                        break;
                    }
                    Ok(_) => {
                        let line = line.trim_end();
                        if !line.is_empty() {
                            log::trace!("UCI <- {}", line);
                            if let Some(response) = parse_uci_response(line) {
                                if response_tx_clone.send(response).await.is_err() {
                                    log::error!("Failed to send response - receiver dropped");
                                    break;
                                }
                            }
                        }
                    }
                    Err(e) => {
                        log::error!("Error reading from engine: {}", e);
                        let _ = response_tx_clone.send(UciResponse::Error(format!("Read error: {}", e))).await;
                        break;
                    }
                }
            }
            log::trace!("UCI reader task finished");
        });
        
        // Spawn writer task
        tokio::spawn(async move {
            let mut writer = BufWriter::new(stdin);
            while let Some(command) = command_rx.recv().await {
                let command_str = match command {
                    UciCommand::Raw(s) => s,
                    UciCommand::Position { fen, moves } => {
                        let mut cmd = String::from("position");
                        if let Some(fen) = fen {
                            cmd.push_str(&format!(" fen {}", fen));
                        } else {
                            cmd.push_str(" startpos");
                        }
                        if !moves.is_empty() {
                            cmd.push_str(" moves");
                            for m in moves {
                                cmd.push_str(&format!(" {}", m));
                            }
                        }
                        cmd
                    }
                    UciCommand::Go { depth, movetime, infinite } => {
                        let mut cmd = String::from("go");
                        if let Some(d) = depth {
                            cmd.push_str(&format!(" depth {}", d));
                        }
                        if let Some(t) = movetime {
                            cmd.push_str(&format!(" movetime {}", t));
                        }
                        if infinite {
                            cmd.push_str(" infinite");
                        }
                        cmd
                    }
                    UciCommand::Stop => "stop".to_string(),
                    UciCommand::Quit => "quit".to_string(),
                    UciCommand::SetOption { name, value } => {
                        format!("setoption name {} value {}", name, value)
                    }
                };
                
                // Log UCI commands
                log::trace!("UCI -> {}", command_str);
                let line = format!("{}\n", command_str);
                if let Err(e) = writer.write_all(line.as_bytes()).await {
                    log::error!("Failed to write to engine: {}", e);
                    break;
                }
                if let Err(e) = writer.flush().await {
                    log::error!("Failed to flush engine input: {}", e);
                    break;
                }
            }
        });
        
        let engine = UciEngine {
            process,
            reader_handle,
            command_tx,
            response_rx,
        };
        
        // Initialize UCI with timeout
        engine.send_command(UciCommand::Raw("uci".to_string())).await?;
        
        // Wait for uciok with timeout
        match timeout(Duration::from_secs(10), engine.wait_for_uci_ok()).await {
            Ok(Ok(())) => {
                log::debug!("UCI engine ready");
                Ok(engine)
            }
            Ok(Err(e)) => Err(format!("UCI initialization failed: {}", e)),
            Err(_) => Err("UCI initialization timeout - engine not responding".to_string()),
        }
    }
    
    /// Sends a command to the engine
    async fn send_command(&self, command: UciCommand) -> Result<(), String> {
        self.command_tx.send(command).await
            .map_err(|e| format!("Failed to send command: {}", e))
    }
    
    /// Waits for "uciok" response
    async fn wait_for_uci_ok(&self) -> Result<(), String> {
        let mut rx = self.response_rx.lock().await;
        let start = Instant::now();
        
        loop {
            match timeout(Duration::from_millis(100), rx.recv()).await {
                Ok(Some(UciResponse::UciOk)) => {
                    log::debug!("Received uciok");
                    return Ok(());
                }
                Ok(Some(UciResponse::Id { name, author })) => {
                    log::debug!("Engine: {} by {:?}", name, author);
                    continue;
                }
                Ok(Some(response)) => {
                    log::debug!("Ignoring response while waiting for uciok: {:?}", response);
                    continue;
                }
                Ok(None) => return Err("Channel closed while waiting for uciok".to_string()),
                Err(_) => {
                    if start.elapsed() > Duration::from_secs(5) {
                        return Err("Timeout waiting for uciok".to_string());
                    }
                    continue;
                }
            }
        }
    }
    
    /// Waits for "readyok" response
    async fn wait_for_ready_ok(&self) -> Result<(), String> {
        let mut rx = self.response_rx.lock().await;
        let start = Instant::now();
        
        loop {
            match timeout(Duration::from_millis(100), rx.recv()).await {
                Ok(Some(UciResponse::ReadyOk)) => {
                    log::debug!("Received readyok");
                    return Ok(());
                }
                Ok(Some(_)) => continue,
                Ok(None) => return Err("Channel closed while waiting for readyok".to_string()),
                Err(_) => {
                    if start.elapsed() > Duration::from_secs(5) {
                        return Err("Timeout waiting for readyok".to_string());
                    }
                    continue;
                }
            }
        }
    }
    
    /// Sets engine options
    pub async fn set_options(&mut self, options: Vec<(String, String)>) -> Result<(), String> {
        for (name, value) in options {
            self.send_command(UciCommand::SetOption { name, value }).await?;
        }
        
        // Send isready and wait for readyok
        self.send_command(UciCommand::Raw("isready".to_string())).await?;
        self.wait_for_ready_ok().await?;
        
        Ok(())
    }
    
    /// Analyzes a position with MultiPV for comprehensive move analysis
    pub async fn analyze_position_with_multipv(
        &mut self,
        fen: Option<String>,
        moves: Vec<String>,
        depth: u32,
        multipv: u32,
    ) -> Result<UciEvaluation, String> {
        log::debug!("Analyzing position with MultiPV {} - FEN: {:?}, moves: {:?}, depth: {}", multipv, fen, moves, depth);

        // Set MultiPV option for this analysis
        self.send_command(UciCommand::SetOption {
            name: "MultiPV".to_string(),
            value: multipv.to_string()
        }).await?;

        // Set position
        self.send_command(UciCommand::Position { fen, moves }).await?;

        // Start analysis
        self.send_command(UciCommand::Go {
            depth: Some(depth),
            movetime: None,
            infinite: false
        }).await?;

        // Collect info responses
        let mut evaluation = UciEvaluation {
            depth: 0,
            score_cp: None,
            score_mate: None,
            best_move: String::new(),
            ponder_move: None,
            nodes: 0,
            nps: 0,
            time_ms: 0,
            multi_pv: Vec::new(),
        };

        let mut pv_lines: Vec<PvLine> = Vec::new();

        // Add timeout to prevent infinite waiting
        let timeout = Duration::from_secs(10); // 10 second timeout
        let start_time = std::time::Instant::now();

        loop {
            if start_time.elapsed() > timeout {
                return Err(format!("MultiPV analysis timeout after {} seconds", timeout.as_secs()));
            }

            let mut rx = self.response_rx.lock().await;
            match tokio::time::timeout(Duration::from_secs(5), rx.recv()).await {
                Ok(Some(UciResponse::Info(info))) => {
                    // Update evaluation with latest info
                    if let Some(d) = info.depth {
                        evaluation.depth = d;
                    }
                    if info.score_cp.is_some() {
                        evaluation.score_cp = info.score_cp;
                    }
                    if info.score_mate.is_some() {
                        evaluation.score_mate = info.score_mate;
                    }
                    if let Some(n) = info.nodes {
                        evaluation.nodes = n;
                    }
                    if let Some(nps) = info.nps {
                        evaluation.nps = nps;
                    }
                    if let Some(t) = info.time {
                        evaluation.time_ms = t;
                    }

                    // Handle MultiPV lines
                    if let Some(multipv) = info.multipv {
                        let pv_line = PvLine {
                            rank: multipv,
                            score_cp: info.score_cp,
                            score_mate: info.score_mate,
                            depth: info.depth.unwrap_or(0),
                            nodes: info.nodes.unwrap_or(0),
                            pv: info.pv.clone(),
                        };

                        // Update or add PV line
                        if let Some(existing) = pv_lines.iter_mut().find(|l| l.rank == multipv) {
                            *existing = pv_line;
                        } else {
                            pv_lines.push(pv_line);
                        }
                    }
                }
                Ok(Some(UciResponse::BestMove { best, ponder })) => {
                    evaluation.best_move = best;
                    evaluation.ponder_move = ponder;
                    break;
                }
                Ok(Some(UciResponse::Error(e))) => {
                    return Err(format!("Engine error: {}", e));
                }
                Ok(Some(_)) => continue,
                Ok(None) => return Err("Engine channel closed".to_string()),
                Err(_) => {
                    // Timeout on recv, continue to check overall timeout
                    continue;
                }
            }
        }

        // Sort PV lines by rank
        pv_lines.sort_by_key(|l| l.rank);
        evaluation.multi_pv = pv_lines;

        log::trace!("MultiPV analysis complete: depth {}, {} lines",
                   evaluation.depth, evaluation.multi_pv.len());

        Ok(evaluation)
    }

    /// Analyzes a position and returns evaluation
    pub async fn analyze_position(
        &mut self,
        fen: Option<String>,
        moves: Vec<String>,
        depth: u32,
    ) -> Result<UciEvaluation, String> {
        log::debug!("Analyzing position - FEN: {:?}, moves: {:?}, depth: {}", fen, moves, depth);
        
        // Set position
        self.send_command(UciCommand::Position { fen, moves }).await?;
        
        // Start analysis
        self.send_command(UciCommand::Go { 
            depth: Some(depth), 
            movetime: None, 
            infinite: false 
        }).await?;
        
        // Collect info responses
        let mut evaluation = UciEvaluation {
            depth: 0,
            score_cp: None,
            score_mate: None,
            best_move: String::new(),
            ponder_move: None,
            nodes: 0,
            nps: 0,
            time_ms: 0,
            multi_pv: Vec::new(),
        };
        
        let mut pv_lines: Vec<PvLine> = Vec::new();

        // Add timeout to prevent infinite waiting
        let timeout = Duration::from_secs(30); // 30 second timeout
        let start_time = std::time::Instant::now();

        loop {
            if start_time.elapsed() > timeout {
                return Err(format!("Analysis timeout after {} seconds", timeout.as_secs()));
            }

            let mut rx = self.response_rx.lock().await;
            match tokio::time::timeout(Duration::from_secs(5), rx.recv()).await {
                Ok(Some(UciResponse::Info(info))) => {
                    // Update evaluation with latest info
                    if let Some(d) = info.depth {
                        evaluation.depth = d;
                    }
                    if info.score_cp.is_some() {
                        evaluation.score_cp = info.score_cp;
                    }
                    if info.score_mate.is_some() {
                        evaluation.score_mate = info.score_mate;
                    }
                    if let Some(n) = info.nodes {
                        evaluation.nodes = n;
                    }
                    if let Some(nps) = info.nps {
                        evaluation.nps = nps;
                    }
                    if let Some(t) = info.time {
                        evaluation.time_ms = t;
                    }
                    
                    // Handle MultiPV lines
                    if let Some(multipv) = info.multipv {
                        let pv_line = PvLine {
                            rank: multipv,
                            score_cp: info.score_cp,
                            score_mate: info.score_mate,
                            depth: info.depth.unwrap_or(0),
                            nodes: info.nodes.unwrap_or(0),
                            pv: info.pv.clone(),
                        };
                        
                        // Update or add PV line
                        if let Some(existing) = pv_lines.iter_mut().find(|l| l.rank == multipv) {
                            *existing = pv_line;
                        } else {
                            pv_lines.push(pv_line);
                        }
                    }
                }
                Ok(Some(UciResponse::BestMove { best, ponder })) => {
                    evaluation.best_move = best;
                    evaluation.ponder_move = ponder;
                    break;
                }
                Ok(Some(UciResponse::Error(e))) => {
                    return Err(format!("Engine error: {}", e));
                }
                Ok(Some(_)) => continue,
                Ok(None) => return Err("Engine channel closed".to_string()),
                Err(_) => {
                    // Timeout on recv, continue to check overall timeout
                    continue;
                }
            }
        }

        // Sort PV lines by rank
        pv_lines.sort_by_key(|l| l.rank);
        evaluation.multi_pv = pv_lines;
        
        log::trace!("Analysis complete: depth {}, best {}",
                   evaluation.depth, evaluation.best_move);
        
        Ok(evaluation)
    }
    
    /// Shuts down the engine
    pub async fn quit(mut self) -> Result<(), String> {
        self.send_command(UciCommand::Quit).await?;
        
        // Give the engine time to shut down gracefully
        tokio::time::sleep(Duration::from_millis(500)).await;
        
        // Kill the process if still running
        let _ = self.process.kill();
        
        // Wait for the reader task to finish
        let _ = tokio::time::timeout(Duration::from_secs(2), self.reader_handle).await;
        
        Ok(())
    }
}

/// Parses a UCI response line
fn parse_uci_response(line: &str) -> Option<UciResponse> {
    log::trace!("UCI <- {}", line);
    
    let parts: Vec<&str> = line.split_whitespace().collect();
    if parts.is_empty() {
        return None;
    }
    
    match parts[0] {
        "id" => {
            if parts.len() > 1 && parts[1] == "name" {
                let name = parts[2..].join(" ");
                Some(UciResponse::Id { name, author: None })
            } else if parts.len() > 1 && parts[1] == "author" {
                let author = parts[2..].join(" ");
                Some(UciResponse::Id { name: String::new(), author: Some(author) })
            } else {
                None
            }
        }
        "uciok" => Some(UciResponse::UciOk),
        "readyok" => Some(UciResponse::ReadyOk),
        "bestmove" => {
            let best = parts.get(1)?.to_string();
            let ponder = if parts.len() > 3 && parts[2] == "ponder" {
                Some(parts[3].to_string())
            } else {
                None
            };
            Some(UciResponse::BestMove { best, ponder })
        }
        "info" => parse_info_response(&parts[1..]),
        "option" => parse_option_response(&parts[1..]),
        _ => None,
    }
}

/// Parses an info response
fn parse_info_response(parts: &[&str]) -> Option<UciResponse> {
    let mut info = InfoResponse {
        depth: None,
        seldepth: None,
        multipv: None,
        score_cp: None,
        score_mate: None,
        nodes: None,
        nps: None,
        time: None,
        pv: Vec::new(),
    };
    
    let mut i = 0;
    while i < parts.len() {
        match parts[i] {
            "depth" => {
                i += 1;
                if let Some(val) = parts.get(i) {
                    info.depth = val.parse().ok();
                }
            }
            "seldepth" => {
                i += 1;
                if let Some(val) = parts.get(i) {
                    info.seldepth = val.parse().ok();
                }
            }
            "multipv" => {
                i += 1;
                if let Some(val) = parts.get(i) {
                    info.multipv = val.parse().ok();
                }
            }
            "score" => {
                i += 1;
                if let Some(score_type) = parts.get(i) {
                    match *score_type {
                        "cp" => {
                            i += 1;
                            if let Some(val) = parts.get(i) {
                                info.score_cp = val.parse().ok();
                            }
                        }
                        "mate" => {
                            i += 1;
                            if let Some(val) = parts.get(i) {
                                info.score_mate = val.parse().ok();
                            }
                        }
                        _ => {}
                    }
                }
            }
            "nodes" => {
                i += 1;
                if let Some(val) = parts.get(i) {
                    info.nodes = val.parse().ok();
                }
            }
            "nps" => {
                i += 1;
                if let Some(val) = parts.get(i) {
                    info.nps = val.parse().ok();
                }
            }
            "time" => {
                i += 1;
                if let Some(val) = parts.get(i) {
                    info.time = val.parse().ok();
                }
            }
            "pv" => {
                i += 1;
                while i < parts.len() {
                    info.pv.push(parts[i].to_string());
                    i += 1;
                }
                break;
            }
            _ => {}
        }
        i += 1;
    }
    
    Some(UciResponse::Info(info))
}

/// Parses an option response
fn parse_option_response(parts: &[&str]) -> Option<UciResponse> {
    // Basic implementation - can be expanded if needed
    let name = parts.get(1)?.to_string();
    Some(UciResponse::Option(OptionResponse {
        name,
        option_type: String::new(),
        default: None,
        min: None,
        max: None,
        vars: Vec::new(),
    }))
}

#[cfg(test)]
mod tests {
    use super::*;
    
    #[test]
    fn test_parse_info_response() {
        let line = "info depth 20 seldepth 25 multipv 1 score cp 28 nodes 1234567 nps 925000 time 1334 pv b8c6 f1c4 g8f6";
        let response = parse_uci_response(line).unwrap();
        
        match response {
            UciResponse::Info(info) => {
                assert_eq!(info.depth, Some(20));
                assert_eq!(info.seldepth, Some(25));
                assert_eq!(info.score_cp, Some(28));
                assert_eq!(info.nodes, Some(1234567));
                assert_eq!(info.nps, Some(925000));
                assert_eq!(info.time, Some(1334));
                assert_eq!(info.pv, vec!["b8c6", "f1c4", "g8f6"]);
            }
            _ => panic!("Expected Info response"),
        }
    }
    
    #[test]
    fn test_parse_bestmove() {
        let line = "bestmove b8c6 ponder f1c4";
        let response = parse_uci_response(line).unwrap();
        
        match response {
            UciResponse::BestMove { best, ponder } => {
                assert_eq!(best, "b8c6");
                assert_eq!(ponder, Some("f1c4".to_string()));
            }
            _ => panic!("Expected BestMove response"),
        }
    }
}