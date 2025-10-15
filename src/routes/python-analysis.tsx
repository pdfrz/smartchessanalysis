import { commands, type BestMoves } from "@/bindings";
import {
  Button,
  Card,
  Container,
  Grid,
  Group,
  Stack,
  Text,
  TextInput,
  Title,
  Loader,
  Alert,
  Badge,
  Divider,
} from "@mantine/core";
import { useForm } from "@mantine/form";
import { notifications } from "@mantine/notifications";
import {
  IconAlertCircle,
  IconCheck,
  IconChess,
  IconRobot,
} from "@tabler/icons-react";
import { createFileRoute } from "@tanstack/react-router";
import { useState } from "react";

export const Route = createFileRoute("/python-analysis")({
  component: PythonAnalysisPage,
});

// Extended type with engine information for display
interface BestMoveWithEngine extends BestMoves {
  engine: "Stockfish" | "Leela";
}

const DEFAULT_FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";

// Preloaded engine paths - configured to use installed engines
const DEFAULT_STOCKFISH_PATH = "D:\\chesstest\\stockfish-windows-x86-64-avx2\\stockfish\\stockfish-windows-x86-64-avx2.exe";
const DEFAULT_LEELA_PATH = "D:\\chesstest\\lc0-v0.32.0-windows-gpu-nvidia-cuda12\\lc0.exe";

function PythonAnalysisPage() {
  const [analyzing, setAnalyzing] = useState(false);
  const [results, setResults] = useState<BestMoveWithEngine[] | null>(null);
  const [gameAnalysis, setGameAnalysis] = useState<any | null>(null); // For game analysis results
  const [error, setError] = useState<string | null>(null);
  const [pluginStatus, setPluginStatus] = useState<"unknown" | "ready" | "error">("unknown");

  const form = useForm({
    initialValues: {
      fen: DEFAULT_FEN,
      depth: 20,
    },
    validate: {
      fen: (value) => {
        if (!value || value.trim() === "") {
          return "FEN or PGN is required";
        }
        // Allow either FEN or PGN format
        // PGN typically contains move notation or headers like [Event ...]
        const trimmed = value.trim();

        // Check if it's PGN (contains PGN headers or move sequences)
        const isPGN = trimmed.includes("[Event") ||
                      trimmed.includes("[Site") ||
                      trimmed.includes("1.") ||
                      /\d+\.\s*[a-h][1-8]/.test(trimmed);

        if (isPGN) {
          // Valid PGN
          return null;
        }

        // Otherwise validate as FEN
        const parts = trimmed.split(/\s+/);
        if (parts.length < 4) {
          return "Invalid FEN format (or provide complete PGN)";
        }
        return null;
      },
    },
  });

  const handleTestPlugin = async () => {
    try {
      const result = await commands.pingPythonPlugin();
      if (result.status === "ok") {
        setPluginStatus("ready");
        notifications.show({
          title: "Plugin Ready",
          message: "Python chess plugin is running",
          color: "green",
          icon: <IconCheck size="1.1rem" />,
        });
      } else {
        throw new Error(result.error || "Unknown error");
      }
    } catch (err) {
      setPluginStatus("error");
      notifications.show({
        title: "Plugin Error",
        message: `Failed to connect: ${err}`,
        color: "red",
        icon: <IconAlertCircle size="1.1rem" />,
      });
    }
  };

  const handleAnalyze = async (values: typeof form.values) => {
    setAnalyzing(true);
    setError(null);
    setResults(null);
    setGameAnalysis(null);

    try {
      const trimmed = values.fen.trim();

      console.log("=== ANALYSIS DEBUG ===");
      console.log("Input length:", trimmed.length);
      console.log("First 100 chars:", trimmed.substring(0, 100));
      console.log("Contains [Event:", trimmed.includes("[Event"));
      console.log("Contains [Site:", trimmed.includes("[Site"));
      console.log("Contains '1.':", trimmed.includes("1."));

      // Check if input is PGN - must have move notation
      const hasPGNHeaders = trimmed.includes("[Event") || trimmed.includes("[Site") || trimmed.includes("[White") || trimmed.includes("[Black");
      const hasMoveNotation = /\d+\.\s*[a-hNBRQKO]/.test(trimmed); // Matches "1. e4" or "1.e4" (space optional!)
      const moveNumbers = (trimmed.match(/\d+\./g) || []).length;
      const hasMultipleMoves = moveNumbers >= 2; // At least 2 move numbers
      const hasMoveSequence = /\d+\.\s*\S+\s+\S+/.test(trimmed); // Matches "1. e4 e5" or "1.e4 e5"

      const isPGN = hasPGNHeaders || hasMultipleMoves || hasMoveSequence;

      console.log("isPGN:", isPGN);
      console.log("  hasPGNHeaders:", hasPGNHeaders);
      console.log("  hasMoveNotation:", hasMoveNotation);
      console.log("  hasMultipleMoves:", hasMultipleMoves);

      if (isPGN) {
        console.log("=== RUNNING GAME ANALYSIS ===");
        // Detected PGN - run game analysis
        notifications.show({
          title: "PGN Detected - Running Game Analysis",
          message: "Analyzing complete game with EPL-based move classification...",
          color: "blue",
        });

        const gameEngines: Record<string, any> = {
          stockfish: {
            path: DEFAULT_STOCKFISH_PATH,
            name: "Stockfish 17",
            options: {
              Threads: "4",
              Hash: "1024",
            },
          },
        };

        const result = await commands.analyzeGamePython(
          trimmed,
          gameEngines,
          "balanced",
          false
        );

        if (result.status === "error") {
          throw new Error(result.error || "Game analysis failed");
        }

        console.log("=== GAME ANALYSIS RESPONSE ===");
        console.log("result.status:", result.status);
        console.log("result.data type:", typeof result.data);
        console.log("result.data value:", result.data);
        console.log("result.error:", result.error);

        if (!result.data) {
          throw new Error("No game analysis data returned");
        }

        // Parse JSON response - handle both string and object
        let analysisData;
        try {
          if (typeof result.data === 'string') {
            console.log("Parsing result.data as JSON string");
            analysisData = JSON.parse(result.data);
          } else if (typeof result.data === 'object') {
            console.log("result.data is already an object");
            analysisData = result.data;
          } else {
            throw new Error(`Unexpected result.data type: ${typeof result.data}`);
          }

          console.log("Parsed game analysis:", {
            moveCount: analysisData.moves?.length,
            whiteAccuracy: analysisData.white_stats?.accuracy,
            blackAccuracy: analysisData.black_stats?.accuracy,
            firstMove: analysisData.moves?.[0]
          });

          setGameAnalysis(analysisData);
        } catch (parseError) {
          console.error("Failed to parse game analysis:", parseError);
          console.error("result.data raw:", result.data);
          throw new Error(`Failed to parse game analysis: ${parseError}`);
        }

        notifications.show({
          title: "Game Analysis Complete!",
          message: `Analyzed ${analysisData.moves?.length || 0} moves with EPL classification`,
          color: "green",
          icon: <IconCheck size="1.1rem" />,
        });

        setAnalyzing(false);
        return;
      }

      console.log("=== RUNNING POSITION ANALYSIS ===");
      // Position analysis for FEN
      const leelaNodes = Number(values.depth) * 800;

      const [stockfishResult, leelaResult] = await Promise.all([
        commands.getBestMovesPython(
          "stockfish",
          DEFAULT_STOCKFISH_PATH,
          "python-analysis-tab",
          { t: "Depth", c: Number(values.depth) },
          {
            fen: values.fen,
            moves: [],
            extraOptions: [],
          }
        ),
        commands.getBestMovesPython(
          "leela",
          DEFAULT_LEELA_PATH,
          "python-analysis-tab",
          { t: "Nodes", c: leelaNodes },
          {
            fen: values.fen,
            moves: [],
            extraOptions: [],
          }
        ),
      ]);

      let allResults: BestMoveWithEngine[] = [];

      if (stockfishResult.status === "ok" && stockfishResult.data) {
        const stockfishMoves = stockfishResult.data.map(move => ({
          ...move,
          engine: "Stockfish" as const
        }));
        allResults = [...stockfishMoves];
      } else {
        const error = stockfishResult.status === "error" ? stockfishResult.error : "Stockfish analysis failed";
        throw new Error(error);
      }

      if (leelaResult.status === "ok" && leelaResult.data) {
        const leelaMoves = leelaResult.data.map(move => ({
          ...move,
          engine: "Leela" as const
        }));
        allResults = [...allResults, ...leelaMoves];
      }

      setResults(allResults);
      notifications.show({
        title: "Analysis Complete",
        message: `Found ${allResults.length} line(s) from Stockfish + Leela`,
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

  const formatScore = (score: BestMoves["score"]) => {
    if (score.value.type === "mate") {
      const mate = score.value.value;
      return mate > 0 ? `M${mate}` : `M${-mate}`;
    }
    if (score.value.type === "cp") {
      const cp = score.value.value / 100;
      return cp > 0 ? `+${cp.toFixed(2)}` : cp.toFixed(2);
    }
    return "0.00";
  };

  const getScoreColor = (score: BestMoves["score"]) => {
    if (score.value.type === "mate") {
      return score.value.value > 0 ? "green" : "red";
    }
    if (score.value.type === "cp") {
      if (score.value.value > 100) return "green";
      if (score.value.value < -100) return "red";
    }
    return "gray";
  };

  return (
    <Container size="xl" py="xl">
      <Stack gap="lg">
        {/* Header */}
        <Group justify="space-between" align="center">
          <Group gap="md">
            <IconRobot size={32} />
            <Title order={2}>Python Chess Analysis</Title>
          </Group>
          <Button
            variant="light"
            leftSection={pluginStatus === "ready" ? <IconCheck size="1rem" /> : <IconAlertCircle size="1rem" />}
            color={pluginStatus === "ready" ? "green" : "gray"}
            onClick={handleTestPlugin}
          >
            Test Plugin
          </Button>
        </Group>

        {/* Input Form */}
        <Card shadow="sm" padding="lg" radius="md" withBorder>
          <form onSubmit={form.onSubmit(handleAnalyze)}>
            <Stack gap="md">
              <TextInput
                label="FEN Position or PGN Game"
                placeholder="Enter FEN notation or paste complete PGN"
                description="Enter a FEN for position analysis, or paste a complete PGN for game analysis"
                {...form.getInputProps("fen")}
                disabled={analyzing}
              />

              <TextInput
                label="Search Depth"
                type="number"
                placeholder="20"
                description="Stockfish will search to this depth; Leela will use ~800 nodes per depth level"
                {...form.getInputProps("depth")}
                disabled={analyzing}
              />

              <Alert icon={<IconRobot size="1rem" />} title="Engines Configured" color="blue" variant="light">
                <Text size="sm">
                  <strong>Stockfish:</strong> {DEFAULT_STOCKFISH_PATH}
                </Text>
                <Text size="sm" mt="xs">
                  <strong>Leela Chess Zero:</strong> {DEFAULT_LEELA_PATH}
                </Text>
                <Text size="xs" c="dimmed" mt="xs">
                  Both engines will analyze the position concurrently (Stockfish uses depth, Leela uses nodes)
                </Text>
              </Alert>

              <Group justify="flex-end">
                <Button
                  type="button"
                  variant="light"
                  onClick={() => form.setFieldValue("fen", DEFAULT_FEN)}
                  disabled={analyzing}
                >
                  Reset to Starting Position
                </Button>
                <Button
                  type="submit"
                  leftSection={analyzing ? <Loader size="xs" color="white" /> : <IconChess size="1rem" />}
                  disabled={analyzing}
                >
                  {analyzing ? "Analyzing..." : "Analyze Position"}
                </Button>
              </Group>
            </Stack>
          </form>
        </Card>

        {/* Error Display */}
        {error && (
          <Alert icon={<IconAlertCircle size="1rem" />} title="Error" color="red" variant="light">
            {error}
          </Alert>
        )}

        {/* Results Display */}
        {results && results.length > 0 && (
          <Card shadow="sm" padding="lg" radius="md" withBorder>
            <Stack gap="md">
              <Group justify="space-between">
                <Title order={3}>Analysis Results</Title>
                <Badge color="blue" size="lg">
                  {results.length} line{results.length > 1 ? "s" : ""}
                </Badge>
              </Group>

              <Divider />

              <Grid>
                {results.map((move, idx) => (
                  <Grid.Col key={idx} span={12}>
                    <Card padding="md" radius="sm" withBorder>
                      <Stack gap="xs">
                        <Group justify="space-between">
                          <Group gap="xs">
                            <Badge
                              variant="filled"
                              color={move.engine === "Stockfish" ? "blue" : "purple"}
                              size="sm"
                            >
                              {move.engine}
                            </Badge>
                            <Badge variant="light" color={getScoreColor(move.score)} size="lg">
                              {formatScore(move.score)}
                            </Badge>
                            {move.multipv > 1 && (
                              <Badge variant="outline" size="sm">
                                PV {move.multipv}
                              </Badge>
                            )}
                          </Group>
                          <Group gap="md">
                            <Text size="sm" c="dimmed">
                              Depth: {move.depth}
                            </Text>
                            <Text size="sm" c="dimmed">
                              Nodes: {move.nodes.toLocaleString()}
                            </Text>
                            <Text size="sm" c="dimmed">
                              NPS: {move.nps.toLocaleString()}
                            </Text>
                          </Group>
                        </Group>

                        <div>
                          <Text size="sm" fw={500} mb={4}>
                            Best Line:
                          </Text>
                          <Text size="sm" c="blue" style={{ fontFamily: "monospace" }}>
                            {move.sanMoves.join(" ")}
                          </Text>
                        </div>

                        {move.score.wdl && (
                          <div>
                            <Text size="xs" c="dimmed">
                              W/D/L: {move.score.wdl[0]}/10 - {move.score.wdl[1]}/10 - {move.score.wdl[2]}/10
                            </Text>
                          </div>
                        )}
                      </Stack>
                    </Card>
                  </Grid.Col>
                ))}
              </Grid>
            </Stack>
          </Card>
        )}

        {/* Game Analysis Results */}
        {gameAnalysis && (
          <Card shadow="sm" padding="lg" radius="md" withBorder>
            <Stack gap="md">
              <Title order={3}>
                Game Analysis: {gameAnalysis.headers?.White || "White"} vs {gameAnalysis.headers?.Black || "Black"}
              </Title>

              <Divider />

              {/* Player Statistics */}
              <Group grow>
                <Card padding="md" radius="sm" withBorder>
                  <Stack gap="xs">
                    <Text fw={600}>{gameAnalysis.headers?.White || "White"}</Text>
                    <Badge size="lg" color="blue">{gameAnalysis.white_stats?.accuracy?.toFixed(1) || 0}% Accuracy</Badge>
                    <Text size="sm" c="dimmed">ACPL: {gameAnalysis.white_stats?.acpl?.toFixed(1) || 0}</Text>
                    <Text size="sm" c="dimmed">EPL: {gameAnalysis.white_stats?.avg_epl?.toFixed(3) || 0}</Text>
                    <Group gap="xs">
                      <Badge size="xs" color="violet">{gameAnalysis.white_stats?.brilliant || 0} Brilliant</Badge>
                      <Badge size="xs" color="teal">{gameAnalysis.white_stats?.excellent || 0} Excellent</Badge>
                      <Badge size="xs" color="yellow">{gameAnalysis.white_stats?.inaccuracies || 0} Inaccuracies</Badge>
                      <Badge size="xs" color="red">{gameAnalysis.white_stats?.blunders || 0} Blunders</Badge>
                    </Group>
                  </Stack>
                </Card>

                <Card padding="md" radius="sm" withBorder>
                  <Stack gap="xs">
                    <Text fw={600}>{gameAnalysis.headers?.Black || "Black"}</Text>
                    <Badge size="lg" color="gray">{gameAnalysis.black_stats?.accuracy?.toFixed(1) || 0}% Accuracy</Badge>
                    <Text size="sm" c="dimmed">ACPL: {gameAnalysis.black_stats?.acpl?.toFixed(1) || 0}</Text>
                    <Text size="sm" c="dimmed">EPL: {gameAnalysis.black_stats?.avg_epl?.toFixed(3) || 0}</Text>
                    <Group gap="xs">
                      <Badge size="xs" color="violet">{gameAnalysis.black_stats?.brilliant || 0} Brilliant</Badge>
                      <Badge size="xs" color="teal">{gameAnalysis.black_stats?.excellent || 0} Excellent</Badge>
                      <Badge size="xs" color="yellow">{gameAnalysis.black_stats?.inaccuracies || 0} Inaccuracies</Badge>
                      <Badge size="xs" color="red">{gameAnalysis.black_stats?.blunders || 0} Blunders</Badge>
                    </Group>
                  </Stack>
                </Card>
              </Group>

              <Divider />

              {/* Move-by-Move List */}
              <Title order={4}>Move-by-Move Analysis ({gameAnalysis.moves?.length || 0} moves)</Title>

              <Stack gap="xs">
                {(gameAnalysis.moves || []).map((move: any, idx: number) => (
                  <Card key={idx} padding="sm" radius="sm" withBorder>
                    <Group justify="space-between">
                      <Group gap="md">
                        <Badge size="md" color={move.player === "white" ? "gray" : "dark"}>
                          {move.move_number}. {move.move_san}
                        </Badge>
                        <Badge size="md" color={move.classification === "brilliant" ? "violet" : move.classification === "blunder" ? "red" : "blue"}>
                          {move.symbol} {move.classification?.toUpperCase()}
                        </Badge>
                        <Text size="xs" c="dimmed">EPL: {move.epl?.toFixed(3) || 0}</Text>
                      </Group>
                    </Group>
                    {move.is_brilliant && <Text size="xs" c="violet" mt="xs">⭐ Brilliant! {move.brilliant_reason}</Text>}
                    {move.is_missed && <Text size="xs" c="pink" mt="xs">⚠️ Missed: {move.missed_opportunity}</Text>}
                    {move.best_move_san && move.best_move_san !== move.move_san && (
                      <Text size="xs" c="dimmed" mt="xs">Best: {move.best_move_san}</Text>
                    )}
                  </Card>
                ))}
              </Stack>

              <Alert color="blue">
                ✅ Complete game analysis with EPL-based move classification! Each move is analyzed and classified as Best, Brilliant, Excellent, Good, Inaccuracy, Mistake, or Blunder.
              </Alert>
            </Stack>
          </Card>
        )}

        {/* Instructions */}
        {!results && !gameAnalysis && !analyzing && !error && (
          <Card shadow="sm" padding="lg" radius="md" withBorder>
            <Stack gap="sm">
              <Title order={4}>How to Use</Title>
              <Text size="sm">
                1. Make sure the Python chess plugin is installed and the virtual environment is activated
              </Text>
              <Text size="sm">2. Enter a valid FEN position or paste a complete PGN game</Text>
              <Text size="sm">3. Set the desired search depth (higher = deeper analysis, slower)</Text>
              <Text size="sm">4. Click "Analyze Position" to start the analysis</Text>
              <Text size="sm" fw={600} mt="xs">
                💡 Both Stockfish and Leela Chess Zero are preconfigured and will analyze concurrently for maximum performance!
              </Text>
              <Text size="sm" fw={600} c="blue">
                🚀 PGN Detection: Paste a complete PGN game to automatically run game analysis with EPL-based move classification!
              </Text>
              <Text size="sm" fw={600} c="violet">
                ✨ New: EPL-based move classification with Brilliant move detection!
              </Text>
            </Stack>
          </Card>
        )}
      </Stack>
    </Container>
  );
}
