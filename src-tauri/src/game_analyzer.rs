use std::collections::HashMap;
use std::path::PathBuf;
use std::process::Command;

use serde::{Deserialize, Serialize};
use specta::Type;
use tauri::{AppHandle, Manager};
use shakmaty::{Chess, Position, san::San, EnPassantMode};

use crate::uci_handler::{UciEngine, PvLine};
use crate::stockfish::get_stockfish_version;

#[derive(Debug, Clone, Serialize, Deserialize, Type, PartialEq)]
pub struct GameAnalysis {
    pub game_id: String,
    pub player_name: String,
    pub color: String, // "white" or "black"
    pub result: String, // "1-0", "0-1", "1/2-1/2"
    pub moves: Vec<MoveAnalysis>,
    pub weaknesses: Vec<WeaknessPattern>,
    pub improvement_suggestions: Vec<ImprovementSuggestion>,
    pub overall_accuracy: f64,
    pub blunder_count: u32,
    pub mistake_count: u32,
    pub inaccuracy_count: u32,
    pub opening_performance: OpeningAnalysis,
    pub middlegame_performance: MiddlegameAnalysis,
    pub endgame_performance: EndgameAnalysis,
}

#[derive(Debug, Clone, Serialize, Deserialize, Type, PartialEq)]
pub struct MoveAnalysis {
    pub move_number: u32,
    pub move_san: String,
    pub move_uci: String,
    pub evaluation_before: f64,
    pub evaluation_after: f64,
    pub evaluation_loss: f64,
    pub best_move: String,
    pub classification: MoveClassification,
    pub time_spent: Option<u32>, // seconds
    pub position_type: PositionType,
}

#[derive(Debug, Clone, Serialize, Deserialize, Type, PartialEq, Eq, Hash)]
pub enum MoveClassification {
    Brilliant,    // Best move that's exceptionally hard to find
    Best,         // Engine's #1 choice
    Excellent,    // Almost as good as best (rank #2 with <10cp loss)
    Good,         // Acceptable move (rank #2-3 with <50cp loss)
    Theoretical,  // Standard opening theory move
    Inaccuracy,   // Suboptimal but not harmful (50-150cp loss)
    Mistake,      // Clear error (150-300cp loss)
    Missed,       // Failed to capitalize on opponent's error
    Blunder,      // Game-losing error (300+cp loss)
    Forced,       // Only legal move or clearly best
}

#[derive(Debug, Clone, Serialize, Deserialize, Type, PartialEq)]
pub enum PositionType {
    Opening,
    Middlegame,
    Endgame,
    Tactical,
    Positional,
    TimeScramble,
}

#[derive(Debug, Clone, Serialize, Deserialize, Type, PartialEq)]
pub struct WeaknessPattern {
    pub pattern_type: WeaknessType,
    pub frequency: u32,
    pub severity: f64,
    pub examples: Vec<String>, // FEN positions where this weakness occurred
    pub description: String,
    pub improvement_priority: u32, // 1-10, 10 being highest priority
}

#[derive(Debug, Clone, Serialize, Deserialize, Type, PartialEq)]
pub enum WeaknessType {
    // Tactical weaknesses
    MissedTactics,
    HangingPieces,
    BackRankWeakness,
    PinAndSkewer,
    ForkVulnerability,
    
    // Positional weaknesses
    PoorPawnStructure,
    WeakSquares,
    BadBishop,
    PassivePieces,
    KingSafety,
    
    // Opening weaknesses
    OpeningPrinciples,
    DevelopmentLag,
    CenterControl,
    CastlingDelay,
    
    // Endgame weaknesses
    EndgameTechnique,
    PawnEndgames,
    RookEndgames,
    OppositionErrors,
    
    // Time management
    TimeManagement,
    TimeScrambleMistakes,
    
    // Psychological patterns
    ComplexPositionAvoidance,
    OverlyAggressive,
    OverlyPassive,
}

#[derive(Debug, Clone, Serialize, Deserialize, Type, PartialEq)]
pub struct ImprovementSuggestion {
    pub category: ImprovementCategory,
    pub title: String,
    pub description: String,
    pub priority: u32,
    pub study_resources: Vec<StudyResource>,
    pub practice_exercises: Vec<String>,
    pub estimated_improvement_time: String, // e.g., "2-4 weeks"
}

#[derive(Debug, Clone, Serialize, Deserialize, Type, PartialEq)]
pub enum ImprovementCategory {
    Tactics,
    Strategy,
    Openings,
    Endgames,
    TimeManagement,
    Psychology,
}

#[derive(Debug, Clone, Serialize, Deserialize, Type, PartialEq)]
pub struct StudyResource {
    pub resource_type: ResourceType,
    pub title: String,
    pub description: String,
    pub url: Option<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize, Type, PartialEq)]
pub enum ResourceType {
    Book,
    Video,
    Course,
    Website,
    Software,
    Exercise,
}

#[derive(Debug, Clone, Serialize, Deserialize, Type, PartialEq)]
pub struct OpeningAnalysis {
    pub opening_name: String,
    pub accuracy: f64,
    pub book_moves: u32,
    pub first_inaccuracy_move: Option<u32>,
    pub common_mistakes: Vec<String>,
    pub suggested_improvements: Vec<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize, Type, PartialEq)]
pub struct MiddlegameAnalysis {
    pub accuracy: f64,
    pub tactical_awareness: f64,
    pub positional_understanding: f64,
    pub plan_execution: f64,
    pub key_moments_handled: u32,
    pub key_moments_missed: u32,
}

#[derive(Debug, Clone, Serialize, Deserialize, Type, PartialEq)]
pub struct EndgameAnalysis {
    pub accuracy: f64,
    pub technique_score: f64,
    pub theoretical_knowledge: f64,
    pub conversion_efficiency: f64,
    pub defensive_skills: f64,
}

#[derive(Debug, Clone, Serialize, Deserialize, Type, PartialEq)]
pub struct PlayerProfile {
    pub player_name: String,
    pub games_analyzed: u32,
    pub overall_rating_estimate: u32,
    pub strengths: Vec<String>,
    pub weaknesses: Vec<WeaknessPattern>,
    pub improvement_trajectory: Vec<PerformancePoint>,
    pub opening_repertoire: HashMap<String, OpeningStats>,
    pub time_management_profile: TimeProfile,
}

#[derive(Debug, Clone, Serialize, Deserialize, Type, PartialEq)]
pub struct PerformancePoint {
    pub date: String,
    pub accuracy: f64,
    pub rating_estimate: u32,
    pub games_count: u32,
}

#[derive(Debug, Clone, Serialize, Deserialize, Type, PartialEq)]
pub struct OpeningStats {
    pub games_played: u32,
    pub win_rate: f64,
    pub average_accuracy: f64,
    pub common_continuations: Vec<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize, Type, PartialEq)]
pub struct TimeProfile {
    pub average_time_per_move: f64,
    pub time_distribution: HashMap<String, f64>, // opening, middlegame, endgame percentages
    pub time_trouble_frequency: f64,
    pub time_management_score: f64,
}

/// Analyzes a single game and provides detailed feedback
#[tauri::command]
#[specta::specta]
pub async fn analyze_game_for_improvement(
    app: AppHandle,
    pgn: String,
    player_name: String,
    depth: Option<u32>,
) -> Result<GameAnalysis, String> {
    let analysis_depth = depth.unwrap_or(25); // Increased depth for more accurate analysis

    // Get Stockfish path (prefer system installation, fallback to bundled)
    let stockfish_path = get_best_stockfish_path(&app).await?;

    // Parse PGN and extract moves
    let (all_moves, game_info) = parse_pgn_for_analysis(&pgn)?;

    // Determine player color
    let player_color = determine_player_color(&game_info, &player_name);

    log::info!("🔍 Analyzing {} as {} • {} moves • depth {}",
              player_name, player_color, all_moves.len(), analysis_depth);

    // Ensure opening database is loaded before analysis
    log::debug!("🔧 Ensuring opening database is ready...");
    crate::opening::ensure_openings_ready().await;
    log::debug!("✅ Opening database ready");

    // Analyze all positions but only return analyses for the specified player
    let move_analyses = analyze_moves_with_engine(&stockfish_path, &all_moves, &player_color, analysis_depth).await?;
    
    // Detect patterns and weaknesses
    let weaknesses = detect_weakness_patterns(&move_analyses, &player_name);
    
    // Generate improvement suggestions
    let suggestions = generate_improvement_suggestions(&weaknesses, &move_analyses);
    
    // Calculate performance metrics
    let (overall_accuracy, blunder_count, mistake_count, inaccuracy_count) = 
        calculate_performance_metrics(&move_analyses);
    
    // Analyze different game phases
    let opening_analysis = analyze_opening_phase(&move_analyses, &game_info);
    let middlegame_analysis = analyze_middlegame_phase(&move_analyses);
    let endgame_analysis = analyze_endgame_phase(&move_analyses);
    
    let analysis = GameAnalysis {
        game_id: generate_game_id(&game_info),
        player_name: player_name.clone(),
        color: determine_player_color(&game_info, &player_name),
        result: game_info.get("Result").unwrap_or(&"*".to_string()).clone(),
        moves: move_analyses,
        weaknesses,
        improvement_suggestions: suggestions,
        overall_accuracy,
        blunder_count,
        mistake_count,
        inaccuracy_count,
        opening_performance: opening_analysis,
        middlegame_performance: middlegame_analysis,
        endgame_performance: endgame_analysis,
    };
    
    // Save analysis for future reference and pattern tracking
    save_analysis_to_profile(&analysis).await?;
    
    log::info!("✅ Analysis complete: {:.1}% accuracy for {}", overall_accuracy, player_name);
    
    Ok(analysis)
}

/// Auto-reloads and analyzes games from a directory
#[tauri::command]
#[specta::specta]
pub async fn setup_auto_game_analysis(
    _app: AppHandle,
    watch_directory: String,
    player_name: String,
    _analysis_settings: AnalysisSettings,
) -> Result<String, String> {
    log::info!("Setting up auto-analysis for directory: {}", watch_directory);
    
    // TODO: Implement file watcher for PGN files
    // This would monitor the directory for new .pgn files and automatically analyze them
    
    Ok(format!("Auto-analysis setup for {} watching {}", player_name, watch_directory))
}

#[derive(Debug, Clone, Serialize, Deserialize, Type, PartialEq)]
pub struct AnalysisSettings {
    pub depth: u32,
    pub analyze_all_moves: bool,
    pub focus_on_mistakes: bool,
    pub generate_report: bool,
    pub save_to_database: bool,
}

/// Gets the player's improvement profile and trends
#[tauri::command]
#[specta::specta]
pub async fn get_player_improvement_profile(
    player_name: String,
) -> Result<PlayerProfile, String> {
    log::info!("Retrieving improvement profile for: {}", player_name);
    
    // Load player's historical analysis data
    let profile = load_player_profile(&player_name).await?;
    
    Ok(profile)
}

/// Finds the best available Stockfish installation
async fn get_best_stockfish_path(app: &AppHandle) -> Result<PathBuf, String> {
    // Priority order:
    // 1. User's system Stockfish 17.1 (preferred)
    // 2. Other system locations
    // 3. Bundled Stockfish 16.1
    
    // Check for user's system Stockfish first
    let system_paths = vec![
        "D:\\stockfish-windows-x86-64-avx2\\stockfish\\stockfish-windows-x86-64-avx2.exe",
        "D:\\stockfish-windows-x86-64-avx2\\stockfish.exe",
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
        
        // Also try as command for PATH-based installations
        if Command::new(path_str).arg("--help").output().is_ok() {
            let path = PathBuf::from(path_str);
            if let Ok(version) = get_stockfish_version(&path).await {
                log::info!("Found system Stockfish command: {} ({})", path_str, version);
                return Ok(path);
            }
        }
    }
    
    // Fallback to bundled version
    let resource_dir = app.path().resource_dir().map_err(|e| e.to_string())?;
    let bundled_path = resource_dir.join("stockfish.exe");
    
    if bundled_path.exists() {
        log::info!("Using bundled Stockfish: {}", bundled_path.display());
        Ok(bundled_path)
    } else {
        Err("No Stockfish installation found. Please ensure Stockfish is installed at D:\\stockfish-windows-x86-64-avx2\\stockfish\\stockfish-windows-x86-64-avx2.exe or in your system PATH.".to_string())
    }
}


// Helper functions for analysis (implementations would be more complex)

fn parse_pgn_for_analysis(pgn: &str) -> Result<(Vec<String>, HashMap<String, String>), String> {
    // Parse PGN format and extract moves and game information
    log::info!("Parsing PGN for analysis: {} characters", pgn.len());
    
    let mut game_info = HashMap::new();
    let mut moves = Vec::new();
    
    // Parse headers
    let lines: Vec<&str> = pgn.lines().collect();
    let mut move_section_started = false;
    let mut move_text = String::new();
    
    for line in lines {
        let line = line.trim();
        
        // Parse headers [Key "Value"]
        if line.starts_with('[') && line.ends_with(']') {
            if let Some(header_content) = line.strip_prefix('[').and_then(|s| s.strip_suffix(']')) {
                if let Some((key, value)) = header_content.split_once(' ') {
                    let clean_value = value.trim_matches('"');
                    game_info.insert(key.to_string(), clean_value.to_string());
                }
            }
        }
        // Parse moves
        else if !line.is_empty() && !line.starts_with('[') {
            move_section_started = true;
            move_text.push_str(line);
            move_text.push(' ');
        }
    }
    
    if move_section_started {
        // Extract moves from move text (remove move numbers, comments, etc.)
        let move_text = move_text.replace('{', " {").replace('}', "} ");
        let tokens: Vec<&str> = move_text.split_whitespace().collect();
        
        for token in tokens {
            // Skip move numbers (1., 2., etc.)
            if token.ends_with('.') && token.chars().all(|c| c.is_ascii_digit() || c == '.') {
                continue;
            }
            // Skip comments
            if token.starts_with('{') || token.ends_with('}') {
                continue;
            }
            // Skip result
            if token == "1-0" || token == "0-1" || token == "1/2-1/2" || token == "*" {
                continue;
            }
            // Valid move - strip Chess.com annotations (?!, ?, ??, !, !!)
            if !token.is_empty() && token.chars().any(|c| c.is_ascii_alphabetic()) {
                let clean_move = token
                    .trim_end_matches("??")
                    .trim_end_matches("?!")
                    .trim_end_matches('?')
                    .trim_end_matches("!!")
                    .trim_end_matches('!')
                    .to_string();

                // Verify it's still a valid move after stripping annotations
                if !clean_move.is_empty() && clean_move.chars().any(|c| c.is_ascii_alphabetic()) {
                    moves.push(clean_move);
                }
            }
        }
    }
    
    // Set defaults if not found
    if !game_info.contains_key("White") {
        game_info.insert("White".to_string(), "Unknown".to_string());
    }
    if !game_info.contains_key("Black") {
        game_info.insert("Black".to_string(), "Unknown".to_string());
    }
    if !game_info.contains_key("Result") {
        game_info.insert("Result".to_string(), "*".to_string());
    }
    
    log::info!("Parsed {} moves from PGN", moves.len());
    Ok((moves, game_info))
}

async fn analyze_moves_with_engine(
    stockfish_path: &PathBuf,
    all_moves: &[String],
    player_color: &str,
    depth: u32,
) -> Result<Vec<MoveAnalysis>, String> {
    log::debug!("Starting engine analysis (depth {}, {} moves)", depth, all_moves.len());
    
    // Start UCI engine
    let mut engine = match UciEngine::new(stockfish_path).await {
        Ok(e) => {
            log::debug!("Engine started successfully");
            e
        }
        Err(e) => {
            log::error!("Failed to start engine: {}", e);
            return Err(format!("Failed to start Stockfish: {}", e));
        }
    };
    
    // Configure engine for analysis
    let options = vec![
        ("Threads".to_string(), "4".to_string()),
        ("Hash".to_string(), "256".to_string()),
        ("UCI_AnalyseMode".to_string(), "true".to_string()),
        ("MultiPV".to_string(), "3".to_string()), // Get top 3 moves for better analysis
    ];
    
    log::debug!("Configuring engine options");
    if let Err(e) = engine.set_options(options).await {
        log::error!("Failed to configure engine: {}", e);
        return Err(format!("Failed to configure Stockfish: {}", e));
    }
    
    let mut analyses = Vec::new();
    let mut moves_uci = Vec::new();
    let mut position = Chess::default(); // Start from initial position
    let _opponent_last_move_was_bad = false; // Track opponent mistakes for missed opportunities (TODO: implement)

    log::info!("Analyzing game for {} player ({} total moves)", player_color, all_moves.len());

    // Analyze positions after each move
    for (move_idx, move_san) in all_moves.iter().enumerate() {
        let is_player_move = (player_color == "white" && move_idx % 2 == 0) ||
                            (player_color == "black" && move_idx % 2 == 1);

        log::debug!("🔍 Processing move {}/{}: {} (player={}, is_player_move={})",
                   move_idx + 1, all_moves.len(), move_san, player_color, is_player_move);

        // CRITICAL FIX: Store position BEFORE move for proper analysis
        let position_before_move = position.clone();

        // For player moves, analyze position with MultiPV to get top engine choices
        // This analyzes the position BEFORE the player's move
        let multipv_analysis = if is_player_move {
            log::debug!("🎯 Starting MultiPV analysis for move {} (position after {} moves)",
                       move_idx + 1, moves_uci.len());

            // Get MultiPV analysis (top 5 moves) for the current position BEFORE this move
            let evaluation = engine.analyze_position_with_multipv(
                None, // Start from initial position
                moves_uci.clone(), // All moves up to (but not including) this move
                depth,
                5 // Get top 5 moves for comprehensive analysis
            ).await?;

            log::debug!("✅ MultiPV analysis complete for move {}", move_idx + 1);
            Some(evaluation)
        } else {
            log::debug!("⏭️  Skipping opponent move {}", move_idx + 1);
            None
        };

        // Convert SAN to UCI using position BEFORE move
        let move_uci = san_to_uci_with_position(move_san, &position_before_move)?;

        // Trace move conversion for debugging
        log::trace!("Move {}: {} -> {}", move_idx + 1, move_san, move_uci);

        // Store moves before this move (needed for classify_move_advanced)
        let moves_before_current = moves_uci.clone();

        moves_uci.push(move_uci.clone());

        // Apply the move to update position for next iteration
        let san: San = move_san.parse()
            .map_err(|e| format!("Failed to parse SAN '{}': {}", move_san, e))?;
        let chess_move = san.to_move(&position_before_move)
            .map_err(|e| format!("Failed to convert SAN '{}' to move: {}", move_san, e))?;
        position.play_unchecked(&chess_move);
        
        // Show progress for longer games
        if move_idx % 20 == 0 && all_moves.len() > 40 {
            log::info!("⏳ Progress: {}/{} moves analyzed", move_idx + 1, all_moves.len());
        }
        
        // Analyze position after the move
        let evaluation = match engine.analyze_position(
            None, // Start from initial position
            moves_uci.clone(),
            depth
        ).await {
            Ok(eval) => eval,
            Err(e) => {
                log::error!("Analysis failed at move {}: {}", move_idx + 1, e);
                return Err(format!("Analysis failed at move {}: {}", move_idx + 1, e));
            }
        };
        
        // Convert evaluation to centipawns (Stockfish always reports from White's perspective)
        let eval_after_from_white_pov = evaluation.score_cp
            .or(evaluation.score_mate.map(|m| if m > 0 { 10000 } else { -10000 }))
            .ok_or_else(|| {
                format!("No evaluation score available for move {}", move_idx + 1)
            })? as f64 / 100.0;

        // Stockfish evaluations are always from White's perspective - no need to flip
        let _eval_after = eval_after_from_white_pov;
        
        // Only analyze player's moves using advanced MultiPV analysis
        if is_player_move {
            let move_number = (analyses.len() + 1) as u32;

            // CRITICAL FIX: Check if resulting position (after move) is in opening theory
            // We want to know if the position REACHED is known opening theory
            let opening_classification = if move_idx < 20 {
                check_opening_theory_async(&position, move_san).await  // position is now AFTER move
            } else {
                None
            };

            if let Some(theory_name) = opening_classification {
                // Opening theory move - classify as Theoretical
                let analysis = MoveAnalysis {
                    move_number,
                    move_san: move_san.clone(),
                    move_uci: move_uci.clone(),
                    evaluation_before: 0.0,
                    evaluation_after: 0.0,
                    evaluation_loss: 0.0,
                    best_move: move_uci.clone(),
                    classification: MoveClassification::Theoretical,
                    time_spent: None,
                    position_type: PositionType::Opening,
                };

                log::info!("📖 Opening theory: {} (move {})", theory_name, move_number);

                analyses.push(analysis);
            } else if let Some(multipv_eval) = &multipv_analysis {
                log::debug!("🧮 Starting move classification for move {}: {}", move_number, move_san);

                // CRITICAL FIX: Pass position BEFORE move to classifier
                // This is correct because MultiPV was analyzed on position_before_move
                let (classification, eval_loss, _explanation) = classify_move_advanced(
                    &move_uci,
                    &multipv_eval.multi_pv,
                    &position_before_move,  // Use position BEFORE move for proper classification
                    player_color,
                    &mut engine,
                    &moves_before_current,  // Pass moves WITHOUT current move (CRITICAL FIX)
                    depth
                ).await?;

                log::info!("📊 Move {} ({}) classified as {:?} with {:.1}cp loss",
                          move_number, move_san, classification, eval_loss);

                // Get the best move from MultiPV line (not UCI BestMove response)
                let best_move = multipv_eval.multi_pv.first()
                    .and_then(|line| line.pv.first())
                    .unwrap_or(&"unknown".to_string())
                    .clone();
                let eval_before = multipv_eval.score_cp
                    .or(multipv_eval.score_mate.map(|m| if m > 0 { 10000 } else { -10000 }))
                    .unwrap_or(0) as f64 / 100.0;

                // Determine position type based on move number and position characteristics
                // Use position BEFORE move since that's what we analyzed
                let position_type = if move_idx < 15 {
                    PositionType::Opening
                } else if is_endgame(&position_before_move) {
                    PositionType::Endgame
                } else if is_tactical_position(&position_before_move) {
                    PositionType::Tactical
                } else {
                    PositionType::Middlegame
                };

                let analysis = MoveAnalysis {
                    move_number,
                    move_san: move_san.clone(),
                    move_uci: move_uci.clone(),
                    evaluation_before: eval_before,
                    evaluation_after: eval_before - (eval_loss / 100.0), // Approximate after eval
                    evaluation_loss: eval_loss.abs() / 100.0, // Store in pawns
                    best_move: best_move.clone(),
                    classification: classification.clone(),
                    time_spent: None,
                    position_type,
                };

                // Log ALL move classifications for debugging (INFO level to see everything)
                match classification {
                    MoveClassification::Brilliant => {
                        log::info!("✨ Brilliant! Move {}: {}", move_number, move_san);
                    }
                    MoveClassification::Blunder => {
                        log::warn!("💥 Blunder on move {}: {} ({:.0}cp loss)", move_number, move_san, eval_loss);
                    }
                    MoveClassification::Mistake => {
                        log::warn!("❌ Mistake on move {}: {} ({:.0}cp loss)", move_number, move_san, eval_loss);
                    }
                    MoveClassification::Missed => {
                        log::info!("⭐ Missed opportunity on move {}: {}", move_number, move_san);
                    }
                    MoveClassification::Best => {
                        log::info!("🔥 Best move {}: {} (0cp loss)", move_number, move_san);
                    }
                    MoveClassification::Excellent => {
                        log::info!("✅ Excellent move {}: {} ({:.0}cp loss)", move_number, move_san, eval_loss);
                    }
                    MoveClassification::Good => {
                        log::info!("👍 Good move {}: {} ({:.0}cp loss)", move_number, move_san, eval_loss);
                    }
                    MoveClassification::Inaccuracy => {
                        log::warn!("⚠️ Inaccuracy on move {}: {} ({:.0}cp loss)", move_number, move_san, eval_loss);
                    }
                    MoveClassification::Theoretical => {
                        log::info!("📚 Theory move {}: {}", move_number, move_san);
                    }
                    MoveClassification::Forced => {
                        log::info!("⚡ Forced move {}: {}", move_number, move_san);
                    }
                }

                analyses.push(analysis);
            } else {
                // Fallback if MultiPV analysis failed - mark as error, don't classify as Good
                log::warn!("Move {}: Analysis failed, using conservative classification", move_idx + 1);

                let analysis = MoveAnalysis {
                    move_number,
                    move_san: move_san.clone(),
                    move_uci: move_uci.clone(),
                    evaluation_before: 0.0,
                    evaluation_after: 0.0,
                    evaluation_loss: 0.0,
                    best_move: "unknown".to_string(),
                    classification: MoveClassification::Inaccuracy, // Conservative fallback
                    time_spent: None,
                    position_type: PositionType::Middlegame,
                };
                analyses.push(analysis);
            }
        }
    }
    
    // Shutdown engine
    log::debug!("Shutting down analysis engine");
    if let Err(e) = engine.quit().await {
        log::debug!("Engine shutdown: {}", e);
    }
    
    let expected_analyses = if player_color == "white" {
        all_moves.len().div_ceil(2)
    } else {
        all_moves.len() / 2
    };

    // Calculate summary statistics
    let mut classification_counts = std::collections::HashMap::new();
    for analysis in &analyses {
        *classification_counts.entry(&analysis.classification).or_insert(0) += 1;
    }

    // Show summary of significant moves only
    if !analyses.is_empty() {
        let blunders = classification_counts.get(&MoveClassification::Blunder).unwrap_or(&0);
        let mistakes = classification_counts.get(&MoveClassification::Mistake).unwrap_or(&0);
        let missed = classification_counts.get(&MoveClassification::Missed).unwrap_or(&0);
        let inaccuracies = classification_counts.get(&MoveClassification::Inaccuracy).unwrap_or(&0);
        let brilliant = classification_counts.get(&MoveClassification::Brilliant).unwrap_or(&0);

        log::info!("📊 {} moves analyzed • {} brilliant • {} blunders • {} mistakes • {} inaccuracies • {} missed opportunities",
                  analyses.len(), brilliant, blunders, mistakes, inaccuracies, missed);
    }

    if analyses.len() != expected_analyses {
        log::debug!("Note: Expected {} player moves, analyzed {}", expected_analyses, analyses.len());
    }

    Ok(analyses)
}

/// Check if move matches opening theory (now using async opening book)
async fn check_opening_theory_async(position: &Chess, move_san: &str) -> Option<String> {
    // Use async opening book lookup
    match crate::opening::get_opening_from_setup_async(position.clone().into_setup(EnPassantMode::Legal)).await {
        Ok(opening_name) => {
            if opening_name != "Starting Position" && opening_name != "Empty Board" {
                log::debug!("🔍 Opening detected: {} after move {}", opening_name, move_san);
                Some(opening_name)
            } else {
                log::debug!("🔍 No opening match found for move {} (got: {})", move_san, opening_name);
                None
            }
        }
        Err(e) => {
            log::debug!("🔍 Opening lookup failed for move {}: {:?}", move_san, e);
            None
        }
    }
}

/// Fallback synchronous check (returns None if openings not loaded yet)

/// Advanced move classification using MultiPV analysis and actual centipawn loss
pub async fn classify_move_advanced(
    played_move_uci: &str,
    multipv_lines: &[PvLine],
    position: &Chess,
    player_color: &str,
    engine: &mut UciEngine,
    current_moves: &[String],
    depth: u32,
) -> Result<(MoveClassification, f64, String), String> {
    if multipv_lines.is_empty() {
        log::warn!("🔍 No MultiPV lines available for move {}", played_move_uci);
        return Ok((MoveClassification::Inaccuracy, 0.0, "No engine analysis available - conservative classification".to_string()));
    }

    log::info!("🔍 MultiPV analysis for {}: {} lines available", played_move_uci, multipv_lines.len());
    for (_i, line) in multipv_lines.iter().enumerate() {
        if let Some(mv) = line.pv.first() {
            log::info!("🔍   Rank {}: {} (score: {:?}cp)", line.rank, mv, line.score_cp);
        }
    }

    let best_line = &multipv_lines[0];

    // CRITICAL: Best eval is the evaluation AFTER the best move (from OPPONENT's perspective after player moves)
    // For Black, best_line.score_cp is positive when White is better (bad for Black)
    // For White, best_line.score_cp is positive when White is better (good for White)
    let best_eval_raw = best_line.score_cp
        .or(best_line.score_mate.map(|m| if m > 0 { 10000 } else { -10000 }))
        .unwrap_or(0) as f64;

    // Check if played move is in engine's top choices
    let played_move_rank = multipv_lines.iter()
        .find(|line| line.pv.first().map_or(false, |mv| mv == played_move_uci))
        .map(|line| line.rank);

    let (played_eval_raw, explanation_detail) = if let Some(rank) = played_move_rank {
        // Move is in top choices - use its evaluation from MultiPV
        log::debug!("✅ Move {} found in top choices at rank {}", played_move_uci, rank);
        let played_line = multipv_lines.iter()
            .find(|line| line.rank == rank)
            .unwrap();
        let eval = played_line.score_cp
            .or(played_line.score_mate.map(|m| if m > 0 { 10000 } else { -10000 }))
            .unwrap_or(0) as f64;
        (eval, format!("Ranked #{} by engine", rank))
    } else {
        // Move not in top choices - need to analyze position after this move
        log::debug!("⚠️ Move {} NOT in top 5 choices - analyzing position after move", played_move_uci);

        let mut moves_with_played = current_moves.to_vec();
        moves_with_played.push(played_move_uci.to_string());

        log::debug!("   🔍 Starting engine analysis for played move position ({} total moves)", moves_with_played.len());

        // CRITICAL FIX: Reset MultiPV to 1 for single-line analysis
        let single_line_eval = engine.analyze_position_with_multipv(
            None,
            moves_with_played,
            depth,
            1  // Only need single best line for played move evaluation
        ).await?;
        log::debug!("   ✅ Engine analysis complete for played move");

        let eval_cp = single_line_eval.score_cp
            .or(single_line_eval.score_mate.map(|m| if m > 0 { 10000 } else { -10000 }))
            .unwrap_or(0) as f64;

        (eval_cp, "Not in engine's top choices".to_string())
    };

    // CRITICAL FIX: Calculate centipawn loss correctly
    // Both evals are from White's perspective (Stockfish's raw output)
    // For Black: lower (more negative) is better, so loss = played_eval - best_eval
    // For White: higher (more positive) is better, so loss = best_eval - played_eval
    let eval_loss = if player_color == "black" {
        played_eval_raw - best_eval_raw  // If played is less negative than best, that's a loss
    } else {
        best_eval_raw - played_eval_raw  // If played is less positive than best, that's a loss
    };

    // Debug evaluation details
    log::info!("🔍 Move {}: rank={:?}, eval_loss={:.1}cp, best_eval={:.1}, played_eval={:.1}",
               played_move_uci, played_move_rank, eval_loss, best_eval_raw, played_eval_raw);

    // Chess.com-style classification: much stricter even for top engine moves
    let classification = if let Some(rank) = played_move_rank {
        match rank {
            1 => MoveClassification::Best,
            2 => if eval_loss.abs() <= 15.0 {
                MoveClassification::Excellent
            } else if eval_loss.abs() <= 50.0 {
                MoveClassification::Good
            } else {
                classify_by_actual_loss_with_context(eval_loss, position, played_move_rank)
            },
            3 => if eval_loss.abs() <= 25.0 {
                MoveClassification::Good
            } else {
                classify_by_actual_loss_with_context(eval_loss, position, played_move_rank)
            },
            4..=5 => if eval_loss.abs() <= 35.0 {
                MoveClassification::Inaccuracy
            } else {
                classify_by_actual_loss_with_context(eval_loss, position, played_move_rank)
            },
            _ => classify_by_actual_loss_with_context(eval_loss, position, played_move_rank)
        }
    } else {
        // Move not in top choices - likely mistake or blunder
        classify_by_actual_loss_with_context(eval_loss, position, played_move_rank)
    };

    // TODO: Add missed opportunity detection when opponent_last_move_was_bad tracking is implemented
    // This would require analyzing previous move to determine if opponent made a mistake

    let explanation = format!("{} (loss: {:.0}cp from best)", explanation_detail, eval_loss);
    Ok((classification, eval_loss, explanation))
}

/// Classify move based on actual centipawn loss with Chess.com-like thresholds
pub fn classify_by_actual_loss_with_context(
    eval_loss: f64,
    position: &Chess,
    engine_rank: Option<u32>
) -> MoveClassification {
    let abs_loss = eval_loss.abs();

    // Chess.com's position-based adjustment (moderately stricter in critical positions)
    let position_factor = if is_tactical_position(position) {
        0.85 // Slightly stricter in tactical positions
    } else if is_endgame(position) {
        0.90 // Slightly stricter in endgame
    } else {
        1.0 // Normal position
    };

    // CORRECTED thresholds based on Chess.com's actual annotations
    // Reference: Game with 93% accuracy had: 2 inaccuracies (?!), 2 mistakes (?), 1 blunder (??)
    // Chess.com uses: ?! ~30-100cp, ? ~100-200cp, ?? ~200+cp
    if abs_loss <= 20.0 * position_factor {
        if engine_rank == Some(1) {
            MoveClassification::Best
        } else {
            MoveClassification::Excellent
        }
    } else if abs_loss <= 60.0 * position_factor {  // Good moves tolerate up to 60cp loss
        MoveClassification::Good
    } else if abs_loss <= 120.0 * position_factor {  // Inaccuracy (?!) - dubious but playable
        MoveClassification::Inaccuracy
    } else if abs_loss <= 250.0 * position_factor {  // Mistake (?) - clear error
        MoveClassification::Mistake
    } else {
        MoveClassification::Blunder  // Blunder (??) - game-changing error at 250+cp
    }
}

// Removed: extract_evaluation_from_pv - no longer used after fixing evaluation calculation

// Removed old helper functions - now using classify_by_actual_loss_with_context

fn is_tactical_position(position: &Chess) -> bool {
    // Simple heuristic: if in check or many pieces can be captured
    position.is_check() || count_hanging_pieces(position) > 0
}

fn is_endgame(position: &Chess) -> bool {
    // Count total pieces - endgame if few pieces left
    let piece_count = position.board().occupied().count();
    piece_count <= 12 // Kings + 10 other pieces = likely endgame
}

fn count_hanging_pieces(_position: &Chess) -> u32 {
    // TODO: Implement hanging piece detection
    // For now, return 0 - this would need proper attack/defense analysis
    0
}


/// Convert SAN move to UCI using proper position tracking
fn san_to_uci_with_position(san_str: &str, position: &Chess) -> Result<String, String> {
    // Parse SAN move
    let san: San = san_str.parse()
        .map_err(|e| format!("Failed to parse SAN '{}': {}", san_str, e))?;

    // Convert to UCI move
    let uci_move = san.to_move(position)
        .map_err(|e| format!("Failed to convert SAN '{}' to move: {}", san_str, e))?;

    Ok(uci_move.to_string())
}


fn detect_weakness_patterns(
    move_analyses: &[MoveAnalysis],
    _player_name: &str,
) -> Vec<WeaknessPattern> {
    // Analyze patterns in the moves to detect recurring weaknesses
    let mut weaknesses = Vec::new();
    
    // Example: Detect tactical blindness
    let tactical_mistakes = move_analyses.iter()
        .filter(|m| matches!(m.classification, MoveClassification::Blunder | MoveClassification::Mistake))
        .filter(|m| matches!(m.position_type, PositionType::Tactical))
        .count();
    
    if tactical_mistakes > 2 {
        weaknesses.push(WeaknessPattern {
            pattern_type: WeaknessType::MissedTactics,
            frequency: tactical_mistakes as u32,
            severity: 8.0,
            examples: vec!["rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1".to_string()],
            description: "Frequently missing tactical opportunities and falling into tactical traps".to_string(),
            improvement_priority: 9,
        });
    }
    
    weaknesses
}

fn generate_improvement_suggestions(
    weaknesses: &[WeaknessPattern],
    _move_analyses: &[MoveAnalysis],
) -> Vec<ImprovementSuggestion> {
    let mut suggestions = Vec::new();
    
    for weakness in weaknesses {
        match weakness.pattern_type {
            WeaknessType::MissedTactics => {
                suggestions.push(ImprovementSuggestion {
                    category: ImprovementCategory::Tactics,
                    title: "Improve Tactical Vision".to_string(),
                    description: "Focus on solving tactical puzzles daily to improve pattern recognition".to_string(),
                    priority: weakness.improvement_priority,
                    study_resources: vec![
                        StudyResource {
                            resource_type: ResourceType::Website,
                            title: "Chess.com Tactics Trainer".to_string(),
                            description: "Daily tactical puzzles with spaced repetition".to_string(),
                            url: Some("https://chess.com/puzzles".to_string()),
                        },
                        StudyResource {
                            resource_type: ResourceType::Book,
                            title: "1001 Chess Exercises for Beginners".to_string(),
                            description: "Systematic tactical training".to_string(),
                            url: None,
                        },
                    ],
                    practice_exercises: vec![
                        "Solve 20 tactical puzzles daily".to_string(),
                        "Focus on pin, fork, and skewer patterns".to_string(),
                        "Practice visualization without moving pieces".to_string(),
                    ],
                    estimated_improvement_time: "3-6 weeks".to_string(),
                });
            }
            _ => {} // Handle other weakness types
        }
    }
    
    suggestions
}

pub fn calculate_performance_metrics(move_analyses: &[MoveAnalysis]) -> (f64, u32, u32, u32) {
    let total_moves = move_analyses.len() as f64;
    let mut blunders = 0;
    let mut mistakes = 0;
    let mut inaccuracies = 0;
    let mut accuracy_sum = 0.0;
    
    for analysis in move_analyses {
        match analysis.classification {
            MoveClassification::Blunder => blunders += 1,
            MoveClassification::Mistake => mistakes += 1,
            MoveClassification::Inaccuracy => inaccuracies += 1,
            _ => {}
        }
        
        // Calculate move accuracy using Chess.com-style scoring
        // Reference: Game with 2 inaccuracies, 2 mistakes, 1 blunder = 93% accuracy
        let move_accuracy = match analysis.classification {
            MoveClassification::Brilliant => 100.0,  // Exceptional computer-like move
            MoveClassification::Best => 99.0,        // Engine's #1 choice
            MoveClassification::Excellent => 97.0,   // Very close to best move
            MoveClassification::Good => 96.0,        // Solid, reasonable move
            MoveClassification::Theoretical => 98.0, // Opening theory (book move)
            MoveClassification::Inaccuracy => 85.0,  // Dubious (?!) but playable
            MoveClassification::Mistake => 70.0,     // Clear error (?)
            MoveClassification::Missed => 75.0,      // Failed to capitalize on opportunity
            MoveClassification::Blunder => 30.0,     // Game-changing error (??)
            MoveClassification::Forced => 97.0,      // Only reasonable choice
        };
        accuracy_sum += move_accuracy;
    }
    
    let overall_accuracy = if total_moves > 0.0 { accuracy_sum / total_moves } else { 0.0 };
    
    (overall_accuracy, blunders, mistakes, inaccuracies)
}

fn analyze_opening_phase(
    move_analyses: &[MoveAnalysis],
    _game_info: &HashMap<String, String>,
) -> OpeningAnalysis {
    // Analyze the opening phase (first ~15 moves)
    let opening_moves: Vec<_> = move_analyses.iter()
        .take(15)
        .filter(|m| matches!(m.position_type, PositionType::Opening))
        .collect();
    
    let accuracy = if !opening_moves.is_empty() {
        opening_moves.iter()
            .map(|m| match m.classification {
                MoveClassification::Brilliant => 100.0,
                MoveClassification::Best => 100.0,
                MoveClassification::Excellent => 95.0,
                MoveClassification::Good => 85.0,
                MoveClassification::Theoretical => 95.0,
                MoveClassification::Inaccuracy => 60.0,
                MoveClassification::Mistake => 30.0,
                MoveClassification::Missed => 40.0,
                MoveClassification::Blunder => 5.0,
                MoveClassification::Forced => 95.0,
            })
            .sum::<f64>() / opening_moves.len() as f64
    } else {
        0.0
    };
    
    OpeningAnalysis {
        opening_name: "Unknown Opening".to_string(), // Would be detected from moves
        accuracy,
        book_moves: opening_moves.len() as u32,
        first_inaccuracy_move: opening_moves.iter()
            .position(|m| !matches!(m.classification,
                MoveClassification::Brilliant | MoveClassification::Best |
                MoveClassification::Excellent | MoveClassification::Good |
                MoveClassification::Theoretical))
            .map(|pos| pos as u32 + 1),
        common_mistakes: vec![], // Would be populated based on analysis
        suggested_improvements: vec![], // Would be populated based on analysis
    }
}

fn analyze_middlegame_phase(move_analyses: &[MoveAnalysis]) -> MiddlegameAnalysis {
    // Analyze middlegame moves (roughly moves 15-40)
    let middlegame_moves: Vec<_> = move_analyses.iter()
        .skip(15)
        .take(25)
        .filter(|m| matches!(m.position_type, PositionType::Middlegame))
        .collect();
    
    let accuracy = if !middlegame_moves.is_empty() {
        middlegame_moves.iter()
            .map(|m| match m.classification {
                MoveClassification::Brilliant => 100.0,
                MoveClassification::Best => 100.0,
                MoveClassification::Excellent => 95.0,
                MoveClassification::Good => 85.0,
                MoveClassification::Theoretical => 95.0,
                MoveClassification::Inaccuracy => 60.0,
                MoveClassification::Mistake => 30.0,
                MoveClassification::Missed => 40.0,
                MoveClassification::Blunder => 5.0,
                MoveClassification::Forced => 95.0,
            })
            .sum::<f64>() / middlegame_moves.len() as f64
    } else {
        0.0
    };
    
    MiddlegameAnalysis {
        accuracy,
        tactical_awareness: 75.0, // Would be calculated based on tactical positions
        positional_understanding: 70.0, // Would be calculated based on positional moves
        plan_execution: 65.0, // Would be calculated based on move consistency
        key_moments_handled: 2, // Would be detected from critical positions
        key_moments_missed: 1, // Would be detected from missed opportunities
    }
}

fn analyze_endgame_phase(move_analyses: &[MoveAnalysis]) -> EndgameAnalysis {
    // Analyze endgame moves (after move 40 or when material is low)
    let endgame_moves: Vec<_> = move_analyses.iter()
        .skip(40)
        .filter(|m| matches!(m.position_type, PositionType::Endgame))
        .collect();
    
    let accuracy = if !endgame_moves.is_empty() {
        endgame_moves.iter()
            .map(|m| match m.classification {
                MoveClassification::Brilliant => 100.0,
                MoveClassification::Best => 100.0,
                MoveClassification::Excellent => 95.0,
                MoveClassification::Good => 85.0,
                MoveClassification::Theoretical => 95.0,
                MoveClassification::Inaccuracy => 60.0,
                MoveClassification::Mistake => 30.0,
                MoveClassification::Missed => 40.0,
                MoveClassification::Blunder => 5.0,
                MoveClassification::Forced => 95.0,
            })
            .sum::<f64>() / endgame_moves.len() as f64
    } else {
        0.0
    };
    
    EndgameAnalysis {
        accuracy,
        technique_score: 70.0, // Would be calculated based on endgame principles
        theoretical_knowledge: 65.0, // Would be calculated based on known endgames
        conversion_efficiency: 75.0, // Would be calculated based on winning positions
        defensive_skills: 60.0, // Would be calculated based on defensive positions
    }
}

// Utility functions

fn generate_game_id(game_info: &HashMap<String, String>) -> String {
    format!("{}_{}_{}_{}", 
        game_info.get("White").unwrap_or(&"Unknown".to_string()),
        game_info.get("Black").unwrap_or(&"Unknown".to_string()),
        game_info.get("Date").unwrap_or(&"Unknown".to_string()),
        chrono::Utc::now().timestamp()
    )
}

fn determine_player_color(game_info: &HashMap<String, String>, player_name: &str) -> String {
    if game_info.get("White").map_or(false, |w| w.to_lowercase() == player_name.to_lowercase()) {
        "white".to_string()
    } else {
        "black".to_string()
    }
}

async fn save_analysis_to_profile(analysis: &GameAnalysis) -> Result<(), String> {
    // Save the analysis to a local database or file for tracking improvement over time
    // This would maintain a history of all analyzed games for the player
    log::info!("Saving analysis for game {} to player profile", analysis.game_id);
    Ok(())
}

async fn load_player_profile(player_name: &str) -> Result<PlayerProfile, String> {
    // Load the player's historical data and calculate improvement metrics
    // This would aggregate data from all previously analyzed games
    
    Ok(PlayerProfile {
        player_name: player_name.to_string(),
        games_analyzed: 0,
        overall_rating_estimate: 1500,
        strengths: vec!["Tactical awareness".to_string()],
        weaknesses: vec![],
        improvement_trajectory: vec![],
        opening_repertoire: HashMap::new(),
        time_management_profile: TimeProfile {
            average_time_per_move: 30.0,
            time_distribution: HashMap::new(),
            time_trouble_frequency: 0.2,
            time_management_score: 75.0,
        },
    })
}