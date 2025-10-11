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
          return "FEN is required";
        }
        // Basic FEN validation (should have 6 parts)
        const parts = value.trim().split(/\s+/);
        if (parts.length < 4) {
          return "Invalid FEN format";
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

    try {
      // Analyze with both Stockfish and Leela concurrently
      // Stockfish uses depth, Leela uses nodes (better for neural network engines)
      const leelaNodes = Number(values.depth) * 800; // Approximate conversion: depth 20 = 16000 nodes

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

      // Process Stockfish results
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

      // Process Leela results
      if (leelaResult.status === "ok" && leelaResult.data) {
        const leelaMoves = leelaResult.data.map(move => ({
          ...move,
          engine: "Leela" as const
        }));
        allResults = [...allResults, ...leelaMoves];
      }
      // Don't fail if Leela fails, just continue with Stockfish results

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
                label="FEN Position"
                placeholder="Enter FEN notation"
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

        {/* Instructions */}
        {!results && !analyzing && !error && (
          <Card shadow="sm" padding="lg" radius="md" withBorder>
            <Stack gap="sm">
              <Title order={4}>How to Use</Title>
              <Text size="sm">
                1. Make sure the Python chess plugin is installed and the virtual environment is activated
              </Text>
              <Text size="sm">2. Enter a valid FEN position or use the starting position</Text>
              <Text size="sm">3. Set the desired search depth (higher = deeper analysis, slower)</Text>
              <Text size="sm">4. Click "Analyze Position" to start the analysis</Text>
              <Text size="sm" fw={600} mt="xs">
                💡 Both Stockfish and Leela Chess Zero are preconfigured and will analyze concurrently for maximum performance!
              </Text>
              <Text size="sm" fw={600} c="blue">
                🚀 No manual engine configuration needed - everything is ready to go!
              </Text>
            </Stack>
          </Card>
        )}
      </Stack>
    </Container>
  );
}
