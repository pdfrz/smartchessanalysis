import { commands } from "@/bindings";
import {
  Alert,
  Badge,
  Button,
  Card,
  Container,
  Divider,
  Group,
  Loader,
  Progress,
  Select,
  Stack,
  Switch,
  Text,
  Textarea,
  Title,
} from "@mantine/core";
import { useForm } from "@mantine/form";
import { notifications } from "@mantine/notifications";
import {
  IconAlertCircle,
  IconCheck,
  IconChess,
  IconFileUpload,
  IconPlayerPlay,
  IconTrophy,
} from "@tabler/icons-react";
import { createFileRoute } from "@tanstack/react-router";
import { useState } from "react";

export const Route = createFileRoute("/game-analysis")({
  component: GameAnalysisPage,
});

// Types for game analysis results
interface MoveAnalysis {
  move_number: number;
  player: string;
  move_san: string;
  move_uci: string;
  fen_before: string;
  fen_after: string;
  eval_before: any;
  eval_after: any;
  best_move_uci: string | null;
  best_move_san: string | null;
  epl: number;
  centipawn_loss: number;
  classification: string;
  symbol: string;
  alternative_moves: Array<{uci: string; san: string; epl: number}>;
  is_brilliant: boolean;
  brilliant_reason: string;
  is_missed: boolean;
  missed_opportunity: string;
  tactical_features: {
    is_sacrifice: boolean;
    is_forcing: boolean;
    is_quiet: boolean;
    material_delta: number;
    eval_swing: number;
  };
  analysis_depth: number;
  time_spent_ms: number;
  is_forced: boolean;
  is_theoretical: boolean;
}

interface PlayerStats {
  total_epl: number;
  avg_epl: number;
  acpl: number;
  accuracy: number;
  best: number;
  brilliant: number;
  excellent: number;
  good: number;
  inaccuracies: number;
  mistakes: number;
  blunders: number;
  missed: number;
  theoretical: number;
  total_moves: number;
}

interface GameAnalysisResult {
  headers: Record<string, string>;
  result: string;
  moves: MoveAnalysis[];
  white_stats: PlayerStats;
  black_stats: PlayerStats;
  turning_points: number[];
  critical_positions: number[];
  wdl_progression: number[][];
  strategic_summary: string;
}

// Sample PGN for testing
const SAMPLE_PGN = `[Event "Casual Game"]
[Site "?"]
[Date "2025.01.11"]
[White "Alice"]
[Black "Bob"]
[Result "1-0"]

1. e4 e5 2. Nf3 Nc6 3. Bc4 Bc5 4. c3 Nf6 5. d4 exd4
6. cxd4 Bb4+ 7. Bd2 Bxd2+ 8. Nbxd2 d5 9. exd5 Nxd5
10. Qb3 Nce7 11. O-O O-O 12. Rfe1 c6 13. a4 Kh8
14. a5 a6 15. Ne5 Ng6 16. Nxg6+ hxg6 17. Re5 Nf6
18. Rae1 Be6 19. Bxe6 fxe6 20. Rxe6 Qd5 21. Qxd5 Nxd5
22. R1e5 Nf4 23. Re7 Rf7 24. Rxf7 1-0`;

// Default engine paths from config - use absolute paths
const DEFAULT_STOCKFISH_PATH =
  "D:\\chesstest\\stockfish-windows-x86-64-avx2\\stockfish\\stockfish-windows-x86-64-avx2.exe";
const DEFAULT_LEELA_CUDA_PATH = "D:\\chesstest\\lc0-v0.32.0-windows-gpu-nvidia-cuda12\\lc0.exe";

function GameAnalysisPage() {
  const [analyzing, setAnalyzing] = useState(false);
  const [progress, setProgress] = useState(0);
  const [analysis, setAnalysis] = useState<GameAnalysisResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  const form = useForm({
    initialValues: {
      pgn: "",
      mode: "balanced",
      includeLeelaStrategic: true,  // Changed to TRUE - Leela enabled by default
      stockfishPath: DEFAULT_STOCKFISH_PATH,
      leelaPath: DEFAULT_LEELA_CUDA_PATH,
    },
    validate: {
      pgn: (value) => {
        if (!value || value.trim() === "") {
          return "PGN is required";
        }
        const trimmed = value.trim();

        // Check if it's PGN (contains PGN headers or move sequences)
        const isPGN = trimmed.includes("[Event") ||
                      trimmed.includes("[Site") ||
                      trimmed.includes("1.") ||
                      trimmed.includes("1...") ||
                      /\d+\.\s*[a-h][1-8]/.test(trimmed);

        if (!isPGN) {
          return "Invalid PGN format - no moves or headers found";
        }
        return null;
      },
      stockfishPath: (value) =>
        !value || value.trim() === "" ? "Stockfish path is required" : null,
    },
  });

  const handleLoadSample = () => {
    form.setFieldValue("pgn", SAMPLE_PGN);
    notifications.show({
      title: "Sample Loaded",
      message: "Loaded sample game (24 moves)",
      color: "blue",
      icon: <IconCheck size="1.1rem" />,
    });
  };

  const handleAnalyze = async (values: typeof form.values) => {
    setAnalyzing(true);
    setError(null);
    setAnalysis(null);
    setProgress(0);

    try {
      // Build engines config
      const engines: Record<string, any> = {
        stockfish: {
          path: values.stockfishPath,
          name: "Stockfish 17",
          options: {
            Threads: "4",
            Hash: "1024",
          },
        },
      };

      // Add Leela if strategic analysis is enabled
      if (values.includeLeelaStrategic && values.leelaPath) {
        engines.leela = {
          path: values.leelaPath,
          name: "Leela Chess Zero",
          options: {
            Backend: "cuda-auto",  // Use cuda-auto instead of cudnn
            Threads: "2",
          },
        };
      }

      setProgress(10);

      // Call analyze_game via Python plugin
      const result = await commands.analyzeGamePython(
        values.pgn,
        engines,
        values.mode,
        values.includeLeelaStrategic
      );

      setProgress(90);

      // Check for errors
      if (result.status === "error") {
        throw new Error(result.error || "Analysis failed");
      }

      if (!result.data) {
        throw new Error("No analysis data returned");
      }

      // Parse the JSON string response
      // Note: TypeScript bindings may not be up-to-date, but data is guaranteed to exist after the check above
      const dataString = result.data as any as string;
      const analysisData: GameAnalysisResult = JSON.parse(dataString);

      // === FRONTEND DEBUGGING LOGS ===
      console.log("=== Game Analysis Response Received ===");
      console.log("Full analysis data:", analysisData);
      console.log("Move count:", analysisData.moves?.length);

      console.log("White stats:", {
        accuracy: analysisData.white_stats?.accuracy,
        acpl: analysisData.white_stats?.acpl,
        total_epl: analysisData.white_stats?.total_epl,
        avg_epl: analysisData.white_stats?.avg_epl,
        total_moves: analysisData.white_stats?.total_moves,
        move_counts: {
          best: analysisData.white_stats?.best,
          brilliant: analysisData.white_stats?.brilliant,
          excellent: analysisData.white_stats?.excellent,
          good: analysisData.white_stats?.good,
          inaccuracies: analysisData.white_stats?.inaccuracies,
          mistakes: analysisData.white_stats?.mistakes,
          blunders: analysisData.white_stats?.blunders,
        }
      });

      console.log("Black stats:", {
        accuracy: analysisData.black_stats?.accuracy,
        acpl: analysisData.black_stats?.acpl,
        total_epl: analysisData.black_stats?.total_epl,
        avg_epl: analysisData.black_stats?.avg_epl,
        total_moves: analysisData.black_stats?.total_moves,
        move_counts: {
          best: analysisData.black_stats?.best,
          brilliant: analysisData.black_stats?.brilliant,
          excellent: analysisData.black_stats?.excellent,
          good: analysisData.black_stats?.good,
          inaccuracies: analysisData.black_stats?.inaccuracies,
          mistakes: analysisData.black_stats?.mistakes,
          blunders: analysisData.black_stats?.blunders,
        }
      });

      console.log("First move sample:", analysisData.moves?.[0]);
      console.log("Strategic summary:", analysisData.strategic_summary);
      console.log("Turning points:", analysisData.turning_points);

      setProgress(100);
      setAnalysis(analysisData);

      notifications.show({
        title: "Analysis Complete",
        message: `Analyzed ${analysisData.moves.length} moves`,
        color: "green",
        icon: <IconCheck size="1.1rem" />,
      });
    } catch (err) {
      const errorMsg = err instanceof Error ? err.message : String(err);
      setError(errorMsg);
      notifications.show({
        title: "Analysis Failed",
        message: errorMsg,
        color: "red",
        icon: <IconAlertCircle size="1.1rem" />,
      });
    } finally {
      setAnalyzing(false);
    }
  };

  const getClassificationColor = (classification: string) => {
    const colorMap: Record<string, string> = {
      best: "blue",
      brilliant: "violet",
      excellent: "teal",
      good: "green",
      inaccuracy: "yellow",
      mistake: "orange",
      blunder: "red",
      missed: "pink",
      theoretical: "cyan",
      forced: "gray",
    };
    return colorMap[classification] || "gray";
  };

  const getAccuracyColor = (accuracy: number) => {
    if (accuracy >= 95) return "teal";
    if (accuracy >= 85) return "green";
    if (accuracy >= 75) return "yellow";
    if (accuracy >= 60) return "orange";
    return "red";
  };

  const formatEval = (evalData: any) => {
    if (!evalData || !evalData.value) return "0.00";

    if (evalData.value.Mate !== undefined) {
      const mate = evalData.value.Mate;
      return mate > 0 ? `M${mate}` : `M${-mate}`;
    }

    if (evalData.value.Cp !== undefined) {
      const cp = evalData.value.Cp / 100;
      return cp > 0 ? `+${cp.toFixed(2)}` : cp.toFixed(2);
    }

    return "0.00";
  };

  return (
    <Container size="xl" py="xl">
      <Stack gap="lg">
        {/* Header */}
        <Group justify="space-between" align="center">
          <Group gap="md">
            <IconTrophy size={32} />
            <Title order={2}>Complete Game Analysis</Title>
          </Group>
          <Badge size="lg" color="blue">
            Stockfish + Leela Strategic Insights
          </Badge>
        </Group>

        {/* Configuration Card */}
        <Card shadow="sm" padding="lg" radius="md" withBorder>
          <form onSubmit={form.onSubmit(handleAnalyze)}>
            <Stack gap="md">
              <Title order={4}>Game Input</Title>

              <Textarea
                label="PGN Notation"
                placeholder="Paste your game in PGN format..."
                description="Include headers and moves"
                minRows={6}
                {...form.getInputProps("pgn")}
                disabled={analyzing}
              />

              <Group justify="space-between">
                <Button
                  variant="light"
                  size="xs"
                  leftSection={<IconFileUpload size="1rem" />}
                  onClick={handleLoadSample}
                  disabled={analyzing}
                >
                  Load Sample Game
                </Button>
              </Group>

              <Divider />

              <Title order={4}>Analysis Configuration</Title>

              <Select
                label="Analysis Mode"
                description="Depth and speed trade-off (times for 70-move game)"
                data={[
                  { value: "fast", label: "Fast (Depth 15, ~1-2min)" },
                  { value: "balanced", label: "Balanced (Depth 18, ~3-5min)" },
                  { value: "deep", label: "Deep (Depth 22, ~8-12min)" },
                  {
                    value: "strategic",
                    label: "Strategic Focus (Leela-heavy, Depth 18)",
                  },
                ]}
                {...form.getInputProps("mode")}
                disabled={analyzing}
              />

              <Switch
                label="Include Leela Strategic Analysis"
                description="Adds positional insights and WDL progression (enabled by default, uncheck to use Stockfish only for faster analysis)"
                {...form.getInputProps("includeLeelaStrategic")}
                disabled={analyzing}
              />

              <Divider />

              <Title order={4}>Engine Paths</Title>

              <Text size="sm" c="dimmed">
                Use absolute paths to engine executables
              </Text>

              <Group grow>
                <Button
                  variant="subtle"
                  size="xs"
                  onClick={() =>
                    form.setFieldValue("stockfishPath", DEFAULT_STOCKFISH_PATH)
                  }
                  disabled={analyzing}
                >
                  Reset Stockfish Path
                </Button>
                {form.values.includeLeelaStrategic && (
                  <Button
                    variant="subtle"
                    size="xs"
                    onClick={() =>
                      form.setFieldValue("leelaPath", DEFAULT_LEELA_CUDA_PATH)
                    }
                    disabled={analyzing}
                  >
                    Reset Leela Path
                  </Button>
                )}
              </Group>

              <Group justify="flex-end" mt="md">
                <Button
                  type="submit"
                  leftSection={
                    analyzing ? (
                      <Loader size="xs" color="white" />
                    ) : (
                      <IconPlayerPlay size="1rem" />
                    )
                  }
                  disabled={analyzing}
                  size="lg"
                >
                  {analyzing ? "Analyzing..." : "Analyze Game"}
                </Button>
              </Group>
            </Stack>
          </form>
        </Card>

        {/* Progress Bar */}
        {analyzing && (
          <Card shadow="sm" padding="lg" radius="md" withBorder>
            <Stack gap="sm">
              <Text size="sm" fw={500}>
                Analysis Progress
              </Text>
              <Progress value={progress} size="lg" animated />
              <Text size="xs" c="dimmed">
                Analyzing positions with {form.values.mode} mode...
              </Text>
            </Stack>
          </Card>
        )}

        {/* Error Display */}
        {error && (
          <Alert
            icon={<IconAlertCircle size="1rem" />}
            title="Analysis Error"
            color="red"
            variant="light"
          >
            {error}
          </Alert>
        )}

        {/* Results Display */}
        {analysis && (
          <>
            {/* Game Overview */}
            <Card shadow="sm" padding="lg" radius="md" withBorder>
              <Stack gap="md">
                <Group justify="space-between">
                  <Title order={3}>
                    {analysis.headers.White} vs {analysis.headers.Black}
                  </Title>
                  <Badge size="lg" color="blue">
                    Result: {analysis.result}
                  </Badge>
                </Group>

                <Divider />

                {/* White Statistics */}
                <div>
                  <Group justify="space-between" mb="xs">
                    <Text size="lg" fw={600}>
                      {analysis.headers.White} (White)
                    </Text>
                    <Group gap="md">
                      <Badge
                        size="lg"
                        color={getAccuracyColor(analysis.white_stats.accuracy)}
                      >
                        {analysis.white_stats.accuracy.toFixed(1)}% Accuracy
                      </Badge>
                      <Badge size="lg" variant="light">
                        ACPL: {analysis.white_stats.acpl.toFixed(1)}
                      </Badge>
                    </Group>
                  </Group>

                  <Group gap="sm">
                    <Badge color="violet" variant="light">
                      {analysis.white_stats.brilliant} Brilliant
                    </Badge>
                    <Badge color="indigo" variant="light">
                      {analysis.white_stats.great} Great
                    </Badge>
                    <Badge color="blue" variant="light">
                      {analysis.white_stats.best} Best
                    </Badge>
                    <Badge color="teal" variant="light">
                      {analysis.white_stats.excellent} Excellent
                    </Badge>
                    <Badge color="green" variant="light">
                      {analysis.white_stats.good} Good
                    </Badge>
                    <Badge color="cyan" variant="light">
                      {analysis.white_stats.theoretical} Theoretical
                    </Badge>
                    <Badge color="yellow" variant="light">
                      {analysis.white_stats.inaccuracies} Inaccuracies
                    </Badge>
                    <Badge color="orange" variant="light">
                      {analysis.white_stats.mistakes} Mistakes
                    </Badge>
                    {analysis.white_stats.missed > 0 && (
                      <Badge color="pink" variant="light">
                        {analysis.white_stats.missed} Missed
                      </Badge>
                    )}
                    <Badge color="red" variant="light">
                      {analysis.white_stats.blunders} Blunders
                    </Badge>
                  </Group>
                </div>

                <Divider />

                {/* Black Statistics */}
                <div>
                  <Group justify="space-between" mb="xs">
                    <Text size="lg" fw={600}>
                      {analysis.headers.Black} (Black)
                    </Text>
                    <Group gap="md">
                      <Badge
                        size="lg"
                        color={getAccuracyColor(analysis.black_stats.accuracy)}
                      >
                        {analysis.black_stats.accuracy.toFixed(1)}% Accuracy
                      </Badge>
                      <Badge size="lg" variant="light">
                        ACPL: {analysis.black_stats.acpl.toFixed(1)}
                      </Badge>
                    </Group>
                  </Group>

                  <Group gap="sm">
                    <Badge color="violet" variant="light">
                      {analysis.black_stats.brilliant} Brilliant
                    </Badge>
                    <Badge color="indigo" variant="light">
                      {analysis.black_stats.great} Great
                    </Badge>
                    <Badge color="blue" variant="light">
                      {analysis.black_stats.best} Best
                    </Badge>
                    <Badge color="teal" variant="light">
                      {analysis.black_stats.excellent} Excellent
                    </Badge>
                    <Badge color="green" variant="light">
                      {analysis.black_stats.good} Good
                    </Badge>
                    <Badge color="cyan" variant="light">
                      {analysis.black_stats.theoretical} Theoretical
                    </Badge>
                    <Badge color="yellow" variant="light">
                      {analysis.black_stats.inaccuracies} Inaccuracies
                    </Badge>
                    <Badge color="orange" variant="light">
                      {analysis.black_stats.mistakes} Mistakes
                    </Badge>
                    {analysis.black_stats.missed > 0 && (
                      <Badge color="pink" variant="light">
                        {analysis.black_stats.missed} Missed
                      </Badge>
                    )}
                    <Badge color="red" variant="light">
                      {analysis.black_stats.blunders} Blunders
                    </Badge>
                  </Group>
                </div>

                {/* Turning Points */}
                {analysis.turning_points.length > 0 && (
                  <>
                    <Divider />
                    <div>
                      <Text size="sm" fw={600} mb="xs">
                        Critical Turning Points:
                      </Text>
                      <Group gap="xs">
                        {analysis.turning_points.map((move) => (
                          <Badge key={move} color="red" variant="dot">
                            Move {move}
                          </Badge>
                        ))}
                      </Group>
                    </div>
                  </>
                )}

                {/* Strategic Summary */}
                {analysis.strategic_summary && (
                  <>
                    <Divider />
                    <div>
                      <Text size="sm" fw={600} mb="xs">
                        Strategic Summary:
                      </Text>
                      <Text size="sm" c="dimmed">
                        {analysis.strategic_summary}
                      </Text>
                    </div>
                  </>
                )}
              </Stack>
            </Card>

            {/* Move-by-Move Table */}
            <Card shadow="sm" padding="lg" radius="md" withBorder>
              <Title order={4} mb="md">
                Move-by-Move Analysis ({analysis.moves.length} moves)
              </Title>

              <Stack gap="xs">
                {analysis.moves.map((move, idx) => (
                  <Card key={idx} padding="sm" radius="sm" withBorder>
                    <Group justify="space-between" align="flex-start">
                      {/* Move Info */}
                      <Group gap="md">
                        <Badge size="lg" variant="filled" color={move.player === "white" ? "gray" : "dark"}>
                          {move.move_number}. {move.move_san}
                        </Badge>

                        <Badge
                          size="lg"
                          color={getClassificationColor(move.classification)}
                          variant={move.classification === "brilliant" ? "filled" : "light"}
                        >
                          {move.symbol && `${move.symbol} `}
                          {move.classification.toUpperCase()}
                        </Badge>

                        <Badge size="md" variant="outline">
                          EPL: {move.epl.toFixed(3)}
                        </Badge>
                      </Group>

                      {/* Evaluation Change */}
                      <Group gap="sm">
                        <Text size="xs" c="dimmed">
                          Eval: {formatEval(move.eval_before)} → {formatEval(move.eval_after)}
                        </Text>
                      </Group>
                    </Group>

                    {/* Brilliant Reason */}
                    {move.is_brilliant && move.brilliant_reason && (
                      <Text size="sm" c="violet" mt="xs">
                        ⭐ <strong>Brilliant!</strong> {move.brilliant_reason}
                      </Text>
                    )}

                    {/* Missed Opportunity */}
                    {move.is_missed && move.missed_opportunity && (
                      <Text size="sm" c="pink" mt="xs">
                        ⚠️ <strong>Missed:</strong> {move.missed_opportunity}
                      </Text>
                    )}

                    {/* Tactical Features */}
                    {(move.tactical_features.is_sacrifice || move.tactical_features.is_forcing) && (
                      <Group gap="xs" mt="xs">
                        {move.tactical_features.is_sacrifice && (
                          <Badge size="xs" color="red" variant="dot">
                            Sacrifice
                          </Badge>
                        )}
                        {move.tactical_features.is_forcing && (
                          <Badge size="xs" color="orange" variant="dot">
                            Forcing
                          </Badge>
                        )}
                        {move.tactical_features.is_quiet && (
                          <Badge size="xs" color="blue" variant="dot">
                            Quiet
                          </Badge>
                        )}
                      </Group>
                    )}

                    {/* Best Move (if different) */}
                    {move.best_move_san && move.best_move_san !== move.move_san && (
                      <Text size="xs" c="dimmed" mt="xs">
                        Best: {move.best_move_san}
                      </Text>
                    )}

                    {/* Alternative Moves */}
                    {move.alternative_moves && move.alternative_moves.length > 1 && (
                      <Group gap="xs" mt="xs">
                        <Text size="xs" fw={500} c="dimmed">Alternatives:</Text>
                        {move.alternative_moves.slice(0, 3).map((alt, i) => (
                          <Badge key={i} size="xs" variant="outline" color="gray">
                            {alt.san} (EPL: {alt.epl.toFixed(3)})
                          </Badge>
                        ))}
                      </Group>
                    )}
                  </Card>
                ))}
              </Stack>
            </Card>
          </>
        )}

        {/* Instructions (when no analysis) */}
        {!analysis && !analyzing && !error && (
          <Card shadow="sm" padding="lg" radius="md" withBorder>
            <Stack gap="sm">
              <Title order={4}>How to Use</Title>
              <Text size="sm">
                <strong>1.</strong> Paste your game in PGN format (or load the
                sample)
              </Text>
              <Text size="sm">
                <strong>2.</strong> Select analysis mode based on time/depth
                preference
              </Text>
              <Text size="sm">
                <strong>3.</strong> Enable Leela strategic analysis for
                positional insights (optional)
              </Text>
              <Text size="sm">
                <strong>4.</strong> Click "Analyze Game" and wait for results
              </Text>
              <Text size="sm" fw={600} mt="xs" c="blue">
                💡 Tip: Use "Strategic Focus" mode to emphasize Leela's
                positional understanding over pure tactics
              </Text>
            </Stack>
          </Card>
        )}
      </Stack>
    </Container>
  );
}
