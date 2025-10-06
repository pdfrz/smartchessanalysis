use log::info;
use serde::{Deserialize, Serialize};
use shakmaty::{fen::Fen, san::San, Chess, EnPassantMode, Position, Setup};

use specta::Type;
use strsim::{jaro_winkler, sorensen_dice};
use std::sync::Arc;
use tokio::sync::OnceCell;

use crate::error::Error;

#[derive(Debug, Clone)]
struct Opening {
    #[allow(dead_code)] // ECO codes are useful for future chess opening classification
    eco: String,
    name: String,
    setup: Setup,
    pgn: Option<String>,
}

#[derive(Debug, Clone, Type, Serialize)]
pub struct OutOpening {
    name: String,
    fen: String,
}

#[derive(Deserialize)]
struct OpeningRecord {
    eco: String,
    name: String,
    pgn: String,
}

const TSV_DATA: [&[u8]; 3] = [
    include_bytes!("../data/openings_flank.tsv"),
    include_bytes!("../data/openings_open.tsv"),
    include_bytes!("../data/openings_closed.tsv"),
];

const FISCHER_RANDOM_DATA: &[u8] = include_bytes!("../data/openings_frc.tsv");

#[derive(Deserialize)]
struct FischerRandomRecord {
    name: String,
    fen: String,
}

#[tauri::command]
#[specta::specta]
pub async fn get_opening_from_fen(fen: &str) -> Result<String, Error> {
    let fen: Fen = fen.parse()?;
    get_opening_from_setup_async(fen.into_setup()).await
}

#[tauri::command]
#[specta::specta]
pub async fn get_opening_from_name(name: &str) -> Result<String, Error> {
    let openings = get_openings().await;
    openings
        .iter()
        .find(|o| o.name == name)
        .map(|o| o.pgn.clone().expect("opening without pgn"))
        .ok_or_else(|| Error::NoOpeningFound)
}

pub async fn get_opening_from_setup_async(setup: Setup) -> Result<String, Error> {
    let openings = get_openings().await;
    openings
        .iter()
        .find(|o| o.setup == setup)
        .map(|o| o.name.clone())
        .ok_or_else(|| Error::NoOpeningFound)
}

// Keep synchronous version for backward compatibility (will return error if not initialized)
pub fn get_opening_from_setup(setup: Setup) -> Result<String, Error> {
    match OPENINGS.get() {
        Some(openings) => openings
            .iter()
            .find(|o| o.setup == setup)
            .map(|o| o.name.clone())
            .ok_or_else(|| Error::NoOpeningFound),
        None => Err(Error::NoOpeningFound), // Openings not loaded yet
    }
}

#[tauri::command]
#[specta::specta]
pub async fn search_opening_name(query: String) -> Result<Vec<OutOpening>, Error> {
    let openings = get_openings().await;
    let lower_query = query.to_lowercase();
    let scores = openings
        .iter()
        .map(|opening| {
            let lower_name = opening.name.to_lowercase();
            let sorenson_score = sorensen_dice(&lower_query, &lower_name);
            let jaro_score = jaro_winkler(&lower_query, &lower_name);
            let score = sorenson_score.max(jaro_score);
            (opening.clone(), score)
        })
        .collect::<Vec<_>>();
    let mut best_matches = scores
        .into_iter()
        .filter(|(_, score)| *score > 0.8)
        .collect::<Vec<_>>();

    best_matches.sort_by(|a, b| b.1.partial_cmp(&a.1).unwrap());

    let best_matches_names = best_matches
        .iter()
        .map(|(o, _)| o.clone())
        .take(15)
        .map(|o| OutOpening {
            name: o.name,
            fen: Fen::from_setup(o.setup.clone()).to_string(),
        })
        .collect();
    Ok(best_matches_names)
}

static OPENINGS: OnceCell<Arc<Vec<Opening>>> = OnceCell::const_new();

async fn initialize_openings() -> Arc<Vec<Opening>> {
    info!("Starting async initialization of openings table...");

    let mut positions = vec![
        Opening {
            eco: "Extra".to_string(),
            name: "Starting Position".to_string(),
            setup: Setup::default(),
            pgn: None,
        },
        Opening {
            eco: "Extra".to_string(),
            name: "Empty Board".to_string(),
            setup: Setup::empty(),
            pgn: None,
        },
    ];

    // Process TSV files asynchronously with yield points
    for (i, tsv) in TSV_DATA.iter().enumerate() {
        info!("Loading opening database {}/{}...", i + 1, TSV_DATA.len());

        let mut rdr = csv::ReaderBuilder::new().delimiter(b'\t').from_reader(*tsv);
        let mut count = 0;

        for result in rdr.deserialize() {
            let record: OpeningRecord = result.expect("Failed to deserialize opening");
            let mut pos = Chess::default();

            for token in record.pgn.split_whitespace() {
                if let Ok(san) = token.parse::<San>() {
                    pos.play_unchecked(&san.to_move(&pos).expect("legal move"));
                }
            }

            positions.push(Opening {
                eco: record.eco,
                name: record.name,
                setup: pos.into_setup(EnPassantMode::Legal),
                pgn: Some(record.pgn),
            });

            count += 1;

            // Yield to the async runtime every 50 openings to prevent blocking
            if count % 50 == 0 {
                tokio::task::yield_now().await;
            }
        }

        info!("Loaded {} openings from database {}", count, i + 1);
    }

    // Process Fischer Random Chess positions
    info!("Loading Fischer Random positions...");
    let mut rdr = csv::ReaderBuilder::new()
        .delimiter(b'\t')
        .from_reader(FISCHER_RANDOM_DATA);

    let mut frc_count = 0;
    for result in rdr.deserialize() {
        let record: FischerRandomRecord = result.expect("Failed to deserialize opening");
        let fen: Fen = record.fen.parse().expect("Failed to parse fen");
        positions.push(Opening {
            eco: "FRC".to_string(),
            name: record.name,
            setup: fen.into_setup(),
            pgn: None,
        });

        frc_count += 1;
        if frc_count % 50 == 0 {
            tokio::task::yield_now().await;
        }
    }

    info!("Opening database initialized: {} total positions", positions.len());
    Arc::new(positions)
}

async fn get_openings() -> Arc<Vec<Opening>> {
    OPENINGS.get_or_init(|| initialize_openings()).await.clone()
}

/// Initialize openings database in background - call this at app startup
pub async fn initialize_openings_database() {
    tokio::spawn(async {
        let _openings = get_openings().await;
        info!("Opening database ready for use");
    });
}

/// Ensure openings database is loaded and ready for use
pub async fn ensure_openings_ready() {
    let _openings = get_openings().await;
}


#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_get_opening() {
        let opening =
            get_opening_from_fen("rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPPKPPP/RNBQ1BNR b kq - 1 2")
                .unwrap();
        assert_eq!(opening, "Bongcloud Attack");
    }
}
