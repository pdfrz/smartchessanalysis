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

// Default engine paths from engines.json configuration
const DEFAULT_STOCKFISH_PATH = "stockfish-windows-x86-64-avx2/stockfish/stockfish-windows-x86-64-avx2.exe";
const DEFAULT_LEELA_CUDA_PATH = "lc0-v0.32.0-windows-gpu-nvidia-cuda12/lc0.exe";
const DEFAULT_LEELA_CPU_PATH = "lc0-v0.32.0-windows-cpu-dnnl/lc0.exe";

function PythonAnalysisPage() {
  const [analyzing, setAnalyzing] = useState(false);
  const [results, setResults] = useState<BestMoveWithEngine[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pluginStatus, setPluginStatus] = useState<"unknown" | "ready" | "error">("unknown");

  const form = useForm({
    initialValues: {
      fen: DEFAULT_FEN,
      stockfishPath: DEFAULT_STOCKFISH_PATH,
      leelaPath: DEFAULT_LEELA_CUDA_PATH,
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
      stockfishPath: (value) => {
        if (!value || value.trim() === "") {
          return "Stockfish path is required";
        }
        return null;
      },
      // Leela is optional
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
      // Analyze with Stockfish first
      const stockfishResult = await commands.getBestMovesPython(
        "stockfish",
        values.stockfishPath,
        "python-analysis-tab",
        { t: "Depth", c: Number(values.depth) }, // FIX: Convert to number!
        {
          fen: values.fen,
          moves: [],
          extraOptions: [],
        }
      );

      let allResults: BestMoveWithEngine[] = [];

      if (stockfishResult.status === "ok" && stockfishResult.data) {
        // Add engine tag to each result
        const stockfishMoves = stockfishResult.data.map(move => ({
          ...move,
          engine: "Stockfish" as const
        }));
        allResults = [...stockfishMoves];
      } else {
        const error = stockfishResult.status === "error" ? stockfishResult.error : "Stockfish analysis failed";
        throw new Error(error);
      }

      // If Leela path provided, analyze with Leela too (CONCURRENT)
      if (values.leelaPath && values.leelaPath.trim() !== "") {
        const leelaResult = await commands.getBestMovesPython(
          "leela",
          values.leelaPath,
          "python-analysis-tab",
          { t: "Depth", c: Number(values.depth) },
          {
            fen: values.fen,
            moves: [],
            extraOptions: [],
          }
        );

        if (leelaResult.status === "ok" && leelaResult.data) {
          // Add engine tag to each result
          const leelaMoves = leelaResult.data.map(move => ({
            ...move,
            engine: "Leela" as const
          }));
          allResults = [...allResults, ...leelaMoves];
        }
        // Don't fail if Leela fails, just skip it
      }

      setResults(allResults);
      notifications.show({
        title: "Analysis Complete",
        message: `Found ${allResults.length} line(s) from ${values.leelaPath ? "Stockfish + Leela" : "Stockfish"}`,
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

              <Stack gap="xs">
                <TextInput
                  label="Stockfish Path"
                  placeholder="C:/path/to/stockfish.exe"
                  description="Default path from engines.json configuration"
                  {...form.getInputProps("stockfishPath")}
                  disabled={analyzing}
                />
                <Group gap="xs">
                  <Button
                    variant="subtle"
                    size="xs"
                    onClick={() => form.setFieldValue("stockfishPath", DEFAULT_STOCKFISH_PATH)}
                    disabled={analyzing}
                  >
                    Reset to Default
                  </Button>
                </Group>
              </Stack>

              <Stack gap="xs">
                <TextInput
                  label="Leela Chess Zero Path (Optional)"
                  placeholder="C:/path/to/lc0.exe"
                  description="Default: CUDA-accelerated version (switch to CPU if needed)"
                  {...form.getInputProps("leelaPath")}
                  disabled={analyzing}
                />
                <Group gap="xs">
                  <Button
                    variant="subtle"
                    size="xs"
                    onClick={() => form.setFieldValue("leelaPath", DEFAULT_LEELA_CUDA_PATH)}
                    disabled={analyzing}
                  >
                    Use CUDA Leela
                  </Button>
                  <Button
                    variant="subtle"
                    size="xs"
                    onClick={() => form.setFieldValue("leelaPath", DEFAULT_LEELA_CPU_PATH)}
                    disabled={analyzing}
                  >
                    Use CPU Leela
                  </Button>
                  <Button
                    variant="subtle"
                    size="xs"
                    onClick={() => form.setFieldValue("leelaPath", "")}
                    disabled={analyzing}
                  >
                    Clear
                  </Button>
                </Group>
              </Stack>

              <TextInput
                label="Search Depth"
                type="number"
                placeholder="20"
                {...form.getInputProps("depth")}
                disabled={analyzing}
              />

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
              <Text size="sm">3. Engine paths are pre-filled with defaults from engines.json - modify if needed</Text>
              <Text size="sm">4. For Leela, choose between CUDA (GPU-accelerated) or CPU version</Text>
              <Text size="sm">5. Set the desired search depth (higher = deeper analysis, slower)</Text>
              <Text size="sm">6. Click "Analyze Position" to start the analysis</Text>
              <Text size="sm" fw={600} mt="xs">
                💡 Tip: When both engines are configured, they will analyze concurrently for faster results!
              </Text>
              <Text size="sm" fw={600} c="blue">
                🚀 Default paths are relative to python_chess_plugin/ directory
              </Text>
            </Stack>
          </Card>
        )}
      </Stack>
    </Container>
  );
}
