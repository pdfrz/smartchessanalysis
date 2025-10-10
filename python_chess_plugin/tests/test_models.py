"""Unit tests for data models."""

from __future__ import annotations

import chess
import chess.engine
import pytest

from chess_plugin.models import (
    AnalysisResult,
    EngineConfig,
    GoMode,
    GoModeType,
    Position,
    Score,
)


class TestScore:
    """Tests for Score model."""

    def test_centipawn_score(self):
        """Test centipawn score creation."""
        score = Score(value=50)
        assert score.value == 50
        assert score.mate is None
        assert str(score) == "+0.50"

    def test_mate_score_white(self):
        """Test mate score for white."""
        score = Score(mate=5)
        assert score.mate == 5
        assert score.value is None
        assert str(score) == "M5"

    def test_mate_score_black(self):
        """Test mate score for black."""
        score = Score(mate=-3)
        assert score.mate == -3
        assert str(score) == "M-3"

    def test_from_chess_score_cp(self):
        """Test conversion from python-chess centipawn score."""
        chess_score = chess.engine.Cp(100)
        score = Score.from_chess_score(chess.engine.PovScore(chess_score, chess.WHITE), chess.WHITE)
        assert score.value == 100
        assert score.mate is None

    def test_from_chess_score_mate(self):
        """Test conversion from python-chess mate score."""
        chess_score = chess.engine.Mate(3)
        score = Score.from_chess_score(chess.engine.PovScore(chess_score, chess.WHITE), chess.WHITE)
        assert score.mate == 3
        assert score.value is None

    def test_to_dict_cp(self):
        """Test serialization of centipawn score."""
        score = Score(value=50)
        data = score.to_dict()
        assert data["value"] == {"Cp": 50}
        assert data["wdl"] is None

    def test_to_dict_mate(self):
        """Test serialization of mate score."""
        score = Score(mate=5)
        data = score.to_dict()
        assert data["value"] == {"Mate": 5}

    def test_from_dict_cp(self):
        """Test deserialization of centipawn score."""
        data = {"value": {"Cp": 50}, "wdl": None}
        score = Score.from_dict(data)
        assert score.value == 50
        assert score.mate is None

    def test_from_dict_mate(self):
        """Test deserialization of mate score."""
        data = {"value": {"Mate": 3}, "wdl": None}
        score = Score.from_dict(data)
        assert score.mate == 3
        assert score.value is None


class TestAnalysisResult:
    """Tests for AnalysisResult model."""

    def test_default_values(self):
        """Test default field values."""
        result = AnalysisResult()
        assert result.nodes == 0
        assert result.depth == 0
        assert result.multipv == 1
        assert result.nps == 0
        assert len(result.uci_moves) == 0
        assert len(result.san_moves) == 0

    def test_with_data(self):
        """Test creating result with data."""
        score = Score(value=25)
        result = AnalysisResult(
            nodes=1000000,
            depth=20,
            score=score,
            uci_moves=["e2e4", "e7e5"],
            san_moves=["e4", "e5"],
            multipv=1,
            nps=50000,
        )

        assert result.nodes == 1000000
        assert result.depth == 20
        assert result.score.value == 25
        assert result.uci_moves == ["e2e4", "e7e5"]
        assert result.san_moves == ["e4", "e5"]

    def test_to_dict(self):
        """Test serialization to dictionary."""
        result = AnalysisResult(
            nodes=1000, depth=10, score=Score(value=50), uci_moves=["e2e4"], san_moves=["e4"], multipv=1, nps=1000
        )

        data = result.to_dict()
        assert data["nodes"] == 1000
        assert data["depth"] == 10
        assert data["uciMoves"] == ["e2e4"]
        assert data["sanMoves"] == ["e4"]
        assert data["multipv"] == 1

    def test_from_dict(self):
        """Test deserialization from dictionary."""
        data = {
            "nodes": 1000,
            "depth": 10,
            "score": {"value": {"Cp": 50}, "wdl": None},
            "uciMoves": ["e2e4"],
            "sanMoves": ["e4"],
            "multipv": 1,
            "nps": 1000,
        }

        result = AnalysisResult.from_dict(data)
        assert result.nodes == 1000
        assert result.depth == 10
        assert result.score.value == 50
        assert result.uci_moves == ["e2e4"]
        assert result.san_moves == ["e4"]


class TestEngineConfig:
    """Tests for EngineConfig model."""

    def test_creation(self):
        """Test engine config creation."""
        config = EngineConfig(path="/path/to/engine", name="Test Engine", options={"Threads": 4, "Hash": 128})

        assert config.path == "/path/to/engine"
        assert config.name == "Test Engine"
        assert config.options["Threads"] == 4
        assert config.options["Hash"] == 128

    def test_to_dict(self):
        """Test serialization."""
        config = EngineConfig(path="/path/to/engine", name="Test Engine", options={"Threads": 4})

        data = config.to_dict()
        assert data["path"] == "/path/to/engine"
        assert data["name"] == "Test Engine"
        assert data["options"]["Threads"] == 4

    def test_from_dict(self):
        """Test deserialization."""
        data = {"path": "/path/to/engine", "name": "Test Engine", "options": {"Threads": 4}}

        config = EngineConfig.from_dict(data)
        assert config.path == "/path/to/engine"
        assert config.name == "Test Engine"
        assert config.options["Threads"] == 4


class TestPosition:
    """Tests for Position model."""

    def test_starting_position(self):
        """Test starting position."""
        pos = Position(fen=chess.STARTING_FEN)
        assert pos.fen == chess.STARTING_FEN
        assert len(pos.moves) == 0

    def test_with_moves(self):
        """Test position with moves."""
        pos = Position(fen=chess.STARTING_FEN, moves=["e2e4", "e7e5"])
        assert len(pos.moves) == 2
        assert pos.moves[0] == "e2e4"

    def test_to_dict(self):
        """Test serialization."""
        pos = Position(fen=chess.STARTING_FEN, moves=["e2e4"])
        data = pos.to_dict()
        assert data["fen"] == chess.STARTING_FEN
        assert data["moves"] == ["e2e4"]

    def test_from_dict(self):
        """Test deserialization."""
        data = {"fen": chess.STARTING_FEN, "moves": ["e2e4", "e7e5"]}
        pos = Position.from_dict(data)
        assert pos.fen == chess.STARTING_FEN
        assert pos.moves == ["e2e4", "e7e5"]


class TestGoMode:
    """Tests for GoMode model."""

    def test_depth_mode(self):
        """Test depth-based go mode."""
        data = {"t": "Depth", "c": 20}
        mode = GoMode.from_dict(data)

        assert mode.mode_type == GoModeType.DEPTH
        assert mode.value == 20

        limit = mode.to_limit()
        assert limit.depth == 20

    def test_time_mode(self):
        """Test time-based go mode."""
        data = {"t": "Time", "c": 5000}
        mode = GoMode.from_dict(data)

        assert mode.mode_type == GoModeType.TIME
        assert mode.value == 5000

        limit = mode.to_limit()
        assert limit.time == 5.0

    def test_nodes_mode(self):
        """Test nodes-based go mode."""
        data = {"t": "Nodes", "c": 1000000}
        mode = GoMode.from_dict(data)

        assert mode.mode_type == GoModeType.NODES
        assert mode.value == 1000000

        limit = mode.to_limit()
        assert limit.nodes == 1000000

    def test_infinite_mode(self):
        """Test infinite go mode."""
        data = {"t": "Infinite"}
        mode = GoMode.from_dict(data)

        assert mode.mode_type == GoModeType.INFINITE

        limit = mode.to_limit()
        assert limit.time is None

    def test_players_time_mode(self):
        """Test players time go mode."""
        data = {"t": "PlayersTime", "c": {"white": 60000, "black": 60000, "winc": 1000, "binc": 1000}}

        mode = GoMode.from_dict(data)

        assert mode.mode_type == GoModeType.PLAYERS_TIME
        assert mode.white_time == 60000
        assert mode.black_time == 60000

        limit = mode.to_limit()
        assert limit.white_clock == 60.0
        assert limit.black_clock == 60.0
