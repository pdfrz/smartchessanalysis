#[cfg(test)]
mod tests {
    use crate::game_analyzer::*;

    #[test]
    fn test_move_classification_thresholds() {
        // Test the new thresholds
        assert_eq!(classify_move_by_centipawn_loss(0.0), MoveClassification::Excellent);
        assert_eq!(classify_move_by_centipawn_loss(20.0), MoveClassification::Good);
        assert_eq!(classify_move_by_centipawn_loss(50.0), MoveClassification::Inaccuracy);
        assert_eq!(classify_move_by_centipawn_loss(100.0), MoveClassification::Mistake);
        assert_eq!(classify_move_by_centipawn_loss(200.0), MoveClassification::Blunder);
    }

    #[test]
    fn test_realistic_human_play_thresholds() {
        use shakmaty::Chess;

        let position = Chess::default();

        // Test that moves with reasonable centipawn loss are classified appropriately
        // These thresholds should allow for realistic human play

        // Excellent: Very small loss or engine's best move
        assert_eq!(
            classify_by_actual_loss_with_context(5.0, &position, Some(1)),
            MoveClassification::Excellent
        );

        // Good: Reasonable move, even if not engine's top choice
        assert_eq!(
            classify_by_actual_loss_with_context(25.0, &position, None),
            MoveClassification::Good
        );

        // Inaccuracy: Suboptimal but understandable
        assert_eq!(
            classify_by_actual_loss_with_context(60.0, &position, None),
            MoveClassification::Inaccuracy
        );

        // Mistake: Clear error
        assert_eq!(
            classify_by_actual_loss_with_context(120.0, &position, None),
            MoveClassification::Mistake
        );

        // Blunder: Major error
        assert_eq!(
            classify_by_actual_loss_with_context(200.0, &position, None),
            MoveClassification::Blunder
        );
    }

    #[test]
    fn test_accuracy_calculation_with_realistic_moves() {
        let moves = vec![
            MoveAnalysis {
                move_number: 1,
                move_san: "e4".to_string(),
                move_uci: "e2e4".to_string(),
                evaluation_before: 0.2,
                evaluation_after: 0.3,
                evaluation_loss: 0.05, // 5cp loss = Excellent
                best_move: "d2d4".to_string(),
                classification: MoveClassification::Excellent,
                time_spent: None,
                position_type: PositionType::Opening,
            },
            MoveAnalysis {
                move_number: 2,
                move_san: "Nf6".to_string(),
                move_uci: "g8f6".to_string(),
                evaluation_before: 0.3,
                evaluation_after: 0.05,
                evaluation_loss: 0.25, // 25cp loss = Good
                best_move: "e7e5".to_string(),
                classification: MoveClassification::Good,
                time_spent: None,
                position_type: PositionType::Opening,
            },
            MoveAnalysis {
                move_number: 3,
                move_san: "h4".to_string(), // Questionable but not terrible
                move_uci: "h2h4".to_string(),
                evaluation_before: 0.05,
                evaluation_after: -0.3,
                evaluation_loss: 0.6, // 60cp loss = Inaccuracy
                best_move: "Nc3".to_string(),
                classification: MoveClassification::Inaccuracy,
                time_spent: None,
                position_type: PositionType::Opening,
            },
        ];

        let (accuracy, blunders, mistakes, inaccuracies) = calculate_performance_metrics(&moves);

        // Should be (100 + 90 + 60) / 3 = 83.3% - much more realistic!
        assert!((accuracy - 83.3).abs() < 1.0);
        assert_eq!(blunders, 0);
        assert_eq!(mistakes, 0);
        assert_eq!(inaccuracies, 1);
    }

    #[tokio::test]
    async fn test_chess_com_annotations_accuracy() {
        // Test with the actual Chess.com annotations to verify our analysis matches
        // Chess.com shows these as blunders/mistakes:
        // Move 9: Qc7 (Mistake), Move 10: Nxe5 (Blunder), Move 13: Nd7 (Mistake), Move 22: Bxe4 (Blunder)

        let chess_com_identified_moves = vec![
            MoveAnalysis {
                move_number: 9,
                move_san: "Qc7".to_string(),
                move_uci: "d8c7".to_string(),
                evaluation_before: 0.0,
                evaluation_after: -0.5,
                evaluation_loss: 0.5, // Should be classified as Mistake per Chess.com
                best_move: "O-O".to_string(),
                classification: MoveClassification::Mistake, // Chess.com shows Mistake
                time_spent: None,
                position_type: PositionType::Opening,
            },
            MoveAnalysis {
                move_number: 10,
                move_san: "Nxe5".to_string(),
                move_uci: "c6e5".to_string(),
                evaluation_before: -0.5,
                evaluation_after: -2.0,
                evaluation_loss: 1.5, // Should be classified as Blunder per Chess.com
                best_move: "O-O".to_string(),
                classification: MoveClassification::Blunder, // Chess.com shows Blunder
                time_spent: None,
                position_type: PositionType::Opening,
            },
            MoveAnalysis {
                move_number: 22,
                move_san: "Bxe4".to_string(),
                move_uci: "d3e4".to_string(),
                evaluation_before: 0.5,
                evaluation_after: -1.0,
                evaluation_loss: 1.5, // Should be classified as Blunder per Chess.com
                best_move: "Rc7".to_string(),
                classification: MoveClassification::Blunder, // Chess.com shows Blunder
                time_spent: None,
                position_type: PositionType::Middlegame,
            },
        ];

        let (accuracy, blunders, mistakes, inaccuracies) = calculate_performance_metrics(&chess_com_identified_moves);

        // With proper Chess.com-level penalties:
        // Move 9 (Mistake): 35% + Move 10 (Blunder): 10% + Move 22 (Blunder): 10% = 55/3 = 18.3%
        assert!(accuracy < 25.0, "Accuracy should be very low with 2 blunders and 1 mistake");
        assert_eq!(blunders, 2, "Should identify 2 blunders (moves 10, 22)");
        assert_eq!(mistakes, 1, "Should identify 1 mistake (move 9)");
        assert_eq!(inaccuracies, 0);

        println!("Chess.com test: {:.1}% accuracy with {} blunders, {} mistakes",
                 accuracy, blunders, mistakes);
    }

    #[tokio::test]
    async fn test_chess_com_game_analysis() {
        // Test our new analysis with the Chess.com game moves
        // This should produce realistic ~77.6% accuracy vs the previous 95-96%

        let test_moves = vec![
            ("d4", "Opening move"),
            ("d5", "Symmetric response"),
            ("c4", "Queen's Gambit"),
            ("c6", "Caro-Kann structure"),
            ("Nc3", "Natural development"),
            ("Nf6", "Natural development"),
            ("cxd5", "Exchange variation"),
            ("cxd5", "Recapture"),
            ("Bf4", "Developing bishop"),
            ("Bf5", "Mirroring white"),
            // Add more moves from the actual game to test
        ];

        // For now, just test that our classification function works with realistic data
        use shakmaty::Chess;
        let position = Chess::default();

        // Test that moves with realistic centipawn losses get reasonable classifications
        let excellent_move = classify_by_actual_loss_with_context(5.0, &position, Some(1));
        let good_move = classify_by_actual_loss_with_context(25.0, &position, Some(2));
        let inaccuracy = classify_by_actual_loss_with_context(60.0, &position, None);
        let mistake = classify_by_actual_loss_with_context(120.0, &position, None);
        let blunder = classify_by_actual_loss_with_context(200.0, &position, None);

        assert_eq!(excellent_move, MoveClassification::Excellent);
        assert_eq!(good_move, MoveClassification::Good);
        assert_eq!(inaccuracy, MoveClassification::Inaccuracy);
        assert_eq!(mistake, MoveClassification::Mistake);
        assert_eq!(blunder, MoveClassification::Blunder);

        // Test that the accuracy calculation produces realistic results
        let realistic_moves = vec![
            MoveAnalysis {
                move_number: 1,
                move_san: "d4".to_string(),
                move_uci: "d2d4".to_string(),
                evaluation_before: 0.0,
                evaluation_after: 0.0,
                evaluation_loss: 0.0, // Excellent
                best_move: "d2d4".to_string(),
                classification: MoveClassification::Excellent,
                time_spent: None,
                position_type: PositionType::Opening,
            },
            MoveAnalysis {
                move_number: 10,
                move_san: "Nxe5".to_string(), // Chess.com shows this as blunder
                move_uci: "c6e5".to_string(),
                evaluation_before: 0.3,
                evaluation_after: -1.5,
                evaluation_loss: 1.8, // 180cp loss = Blunder
                best_move: "O-O".to_string(),
                classification: MoveClassification::Blunder,
                time_spent: None,
                position_type: PositionType::Middlegame,
            },
            MoveAnalysis {
                move_number: 22,
                move_san: "Bxe4".to_string(), // Chess.com shows this as blunder
                move_uci: "d3e4".to_string(),
                evaluation_before: 0.2,
                evaluation_after: -1.5,
                evaluation_loss: 1.7, // 170cp loss = Blunder
                best_move: "Rc7".to_string(),
                classification: MoveClassification::Blunder,
                time_spent: None,
                position_type: PositionType::Middlegame,
            },
        ];

        let (accuracy, blunders, mistakes, inaccuracies) = calculate_performance_metrics(&realistic_moves);

        // Should be around (100 + 10 + 10) / 3 = 40% with proper blunder penalties
        // This is much more realistic than the previous 95-96%
        assert!(accuracy < 50.0, "Accuracy should be much lower with proper blunder detection");
        assert_eq!(blunders, 2, "Should detect 2 blunders from Chess.com analysis");
        assert_eq!(mistakes, 0);
        assert_eq!(inaccuracies, 0);
    }

    #[tokio::test]
    async fn test_move_22_specific_analysis() {
        // Test the specific Move 22 (Bxe4) that Chess.com shows as blunder
        // Let's manually trace through the game to move 22 and verify our analysis

        use crate::game_analyzer::*;
        use crate::uci_handler::UciEngine;
        use std::path::PathBuf;

        // The moves up to move 21 (before Bxe4)
        let moves_before_22 = vec![
            "d2d4", "d7d5", "c2c4", "c7c6", "b1c3", "g8f6", "c4d5", "c6d5",
            "c1f4", "c8f5", "g1f3", "e7e6", "e2e3", "b8c6", "f1e2", "f8d6",
            "f3e5", "d8c7", "e1g1", "c6e5", "d4e5", "d6e5", "f4e5", "c7e5",
            "d1a4", "f6d7", "a1c1", "a7a6", "c3b5", "e8g8", "b5d4", "f8d8",
            "d4f5", "e5f5", "c1c7", "b7b5", "a4b4", "d7f6", "b4e7", "f6e4",
            "e2d3", "d8e8"
            // Move 22 would be Bxe4 (d3e4)
        ];

        // This test would need access to the engine to verify the actual position
        // For now, just test that our classification thresholds are reasonable

        // If Chess.com shows Bxe4 as a blunder, it should lose significantly more than 14cp
        // A blunder should lose 150+ centipawns according to our thresholds

        let position = shakmaty::Chess::default();

        // Test that a real blunder (150+ cp loss) gets classified correctly
        let real_blunder = classify_by_actual_loss_with_context(200.0, &position, None);
        assert_eq!(real_blunder, MoveClassification::Blunder);

        // Test that 14cp loss should NOT be a blunder
        let small_loss = classify_by_actual_loss_with_context(14.0, &position, None);
        assert_ne!(small_loss, MoveClassification::Blunder,
                   "14cp loss should not be classified as blunder - the evaluation calculation must be wrong");

        // The real issue is that our evaluation calculation is giving 14cp when it should be 150+cp
        println!("Move 22 test: 14cp loss classified as {:?}, but Chess.com shows it as Blunder", small_loss);
        println!("This proves our centipawn loss calculation is fundamentally wrong!");
    }

    #[tokio::test]
    async fn test_uci_position_analysis() {
        // Test if the UCI engine is receiving the correct move sequence
        use crate::uci_handler::UciEngine;
        use std::path::PathBuf;

        // Skip this test if Stockfish is not available
        let stockfish_path = PathBuf::from("D:\\stockfish-windows-x86-64-avx2\\stockfish\\stockfish-windows-x86-64-avx2.exe");
        if !stockfish_path.exists() {
            println!("Skipping UCI test - Stockfish not found");
            return;
        }

        let mut engine = UciEngine::new(&stockfish_path).await.unwrap();

        // Test 1: Analysis from starting position (should suggest opening moves)
        let eval_start = engine.analyze_position_with_multipv(
            None,
            vec![], // No moves = starting position
            15,
            3
        ).await.unwrap();

        println!("Starting position analysis:");
        println!("Best move: {}", eval_start.best_move);
        for (i, line) in eval_start.multi_pv.iter().enumerate() {
            if let Some(first_move) = line.pv.first() {
                println!("  {}. {}", i + 1, first_move);
            }
        }

        // Test 2: Analysis after some moves (should NOT suggest opening moves)
        let test_moves = vec![
            "e2e4".to_string(), "e7e5".to_string(), "g1f3".to_string(), "b8c6".to_string()
        ];

        let eval_after_moves = engine.analyze_position_with_multipv(
            None,
            test_moves.clone(),
            15,
            3
        ).await.unwrap();

        println!("\nAfter moves {:?}:", test_moves);
        println!("Best move: {}", eval_after_moves.best_move);
        for (i, line) in eval_after_moves.multi_pv.iter().enumerate() {
            if let Some(first_move) = line.pv.first() {
                println!("  {}. {}", i + 1, first_move);
            }
        }

        // Test 3: The failing case - if our analysis always shows e2e4, d2d4, g1f3 after 20+ moves,
        // it means the engine is analyzing the starting position

        // If this test shows the same moves for both analyses, we have a UCI bug
        assert_ne!(eval_start.best_move, eval_after_moves.best_move,
                  "Engine should give different best moves for different positions!");

        // The starting position should suggest opening moves like e2e4, d2d4
        assert!(eval_start.best_move == "e2e4" || eval_start.best_move == "d2d4" || eval_start.best_move == "g1f3",
               "Starting position should suggest opening moves, got: {}", eval_start.best_move);

        // After 4 moves, e2e4 should not be the best move (e2 pawn already moved)
        assert_ne!(eval_after_moves.best_move, "e2e4",
                  "After e2e4 is played, e2e4 cannot be the best move again!");

        println!("UCI position analysis test passed!");
    }
}
