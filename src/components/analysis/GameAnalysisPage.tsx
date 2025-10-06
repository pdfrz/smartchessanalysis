import { useState, useCallback } from 'react';
import {
  Container,
  Title,
  Paper,
  Group,
  Button,
  TextInput,
  Textarea,
  Select,
  NumberInput,
  Stack,
  Text,
  Badge,
  Progress,
  Card,
  Grid,
  Alert,
  Loader,
  Accordion,
  List,
  ThemeIcon,
} from '@mantine/core';
import { useForm } from '@mantine/form';
import { notifications } from '@mantine/notifications';
import { IconAnalyze, IconChess, IconTrophy, IconTarget, IconBook, IconAlertCircle } from '@tabler/icons-react';
import { invoke } from '@tauri-apps/api/core';

interface GameAnalysis {
  game_id: string;
  player_name: string;
  color: string;
  result: string;
  overall_accuracy: number;
  blunder_count: number;
  mistake_count: number;
  inaccuracy_count: number;
  weaknesses: WeaknessPattern[];
  improvement_suggestions: ImprovementSuggestion[];
  opening_performance: OpeningAnalysis;
  middlegame_performance: MiddlegameAnalysis;
  endgame_performance: EndgameAnalysis;
}

interface WeaknessPattern {
  pattern_type: string;
  frequency: number;
  severity: number;
  description: string;
  improvement_priority: number;
}

interface ImprovementSuggestion {
  category: string;
  title: string;
  description: string;
  priority: number;
  study_resources: StudyResource[];
  practice_exercises: string[];
  estimated_improvement_time: string;
}

interface StudyResource {
  resource_type: string;
  title: string;
  description: string;
  url?: string;
}

interface OpeningAnalysis {
  opening_name: string;
  accuracy: number;
  book_moves: number;
  first_inaccuracy_move?: number;
}

interface MiddlegameAnalysis {
  accuracy: number;
  tactical_awareness: number;
  positional_understanding: number;
  plan_execution: number;
}

interface EndgameAnalysis {
  accuracy: number;
  technique_score: number;
  theoretical_knowledge: number;
  conversion_efficiency: number;
}

interface PlayerProfile {
  player_name: string;
  games_analyzed: number;
  overall_rating_estimate: number;
  strengths: string[];
  weaknesses: WeaknessPattern[];
}

export function GameAnalysisPage() {
  const [analysis, setAnalysis] = useState<GameAnalysis | null>(null);
  const [profile, setProfile] = useState<PlayerProfile | null>(null);
  const [loading, setLoading] = useState(false);
  const [activeTab, setActiveTab] = useState<'analyze' | 'profile'>('analyze');

  const form = useForm({
    initialValues: {
      playerName: '',
      pgn: '',
      depth: 20,
    },
    validate: {
      playerName: (value) => (value.length < 2 ? 'Player name must be at least 2 characters' : null),
      pgn: (value) => (value.length < 10 ? 'Please enter a valid PGN' : null),
      depth: (value) => (value < 5 || value > 30 ? 'Depth must be between 5 and 30' : null),
    },
  });

  const profileForm = useForm({
    initialValues: {
      playerName: '',
    },
    validate: {
      playerName: (value) => (value.length < 2 ? 'Player name must be at least 2 characters' : null),
    },
  });

  const analyzeGame = useCallback(async (values: typeof form.values) => {
    setLoading(true);
    try {
      const result = await invoke<GameAnalysis>('analyze_game_for_improvement', {
        pgn: values.pgn,
        playerName: values.playerName,
        depth: values.depth,
      });
      
      setAnalysis(result);
      notifications.show({
        title: 'Analysis Complete!',
        message: `Game analyzed with ${result.overall_accuracy.toFixed(1)}% accuracy`,
        color: 'green',
        icon: <IconTrophy size={16} />,
      });
    } catch (error) {
      notifications.show({
        title: 'Analysis Failed',
        message: `Error: ${error}`,
        color: 'red',
        icon: <IconAlertCircle size={16} />,
      });
    } finally {
      setLoading(false);
    }
  }, []);

  const loadProfile = useCallback(async (values: typeof profileForm.values) => {
    setLoading(true);
    try {
      const result = await invoke<PlayerProfile>('get_player_improvement_profile', {
        playerName: values.playerName,
      });
      
      setProfile(result);
      notifications.show({
        title: 'Profile Loaded',
        message: `Loaded profile for ${result.player_name}`,
        color: 'blue',
        icon: <IconChess size={16} />,
      });
    } catch (error) {
      notifications.show({
        title: 'Profile Load Failed',
        message: `Error: ${error}`,
        color: 'red',
        icon: <IconAlertCircle size={16} />,
      });
    } finally {
      setLoading(false);
    }
  }, []);

  const getAccuracyColor = (accuracy: number) => {
    if (accuracy >= 90) return 'green';
    if (accuracy >= 80) return 'yellow';
    if (accuracy >= 70) return 'orange';
    return 'red';
  };

  const getPriorityColor = (priority: number) => {
    if (priority >= 8) return 'red';
    if (priority >= 6) return 'orange';
    if (priority >= 4) return 'yellow';
    return 'blue';
  };

  return (
    <Container size="xl" py="md">
      <Title order={1} mb="lg">
        <Group>
          <IconAnalyze size={32} />
          Personalized Chess Analysis
        </Group>
      </Title>

      <Group mb="lg">
        <Button
          variant={activeTab === 'analyze' ? 'filled' : 'outline'}
          onClick={() => setActiveTab('analyze')}
        >
          Analyze Game
        </Button>
        <Button
          variant={activeTab === 'profile' ? 'filled' : 'outline'}
          onClick={() => setActiveTab('profile')}
        >
          Player Profile
        </Button>
      </Group>

      {activeTab === 'analyze' && (
        <Stack>
          <Paper p="md" withBorder>
            <Title order={2} mb="md">Analyze Your Game</Title>
            <form onSubmit={form.onSubmit(analyzeGame)}>
              <Stack>
                <TextInput
                  label="Player Name"
                  placeholder="Your name"
                  {...form.getInputProps('playerName')}
                  required
                />
                
                <Textarea
                  label="PGN"
                  placeholder="Paste your game PGN here..."
                  minRows={6}
                  {...form.getInputProps('pgn')}
                  required
                />
                
                <NumberInput
                  label="Analysis Depth"
                  description="Higher depth = more accurate but slower analysis"
                  min={5}
                  max={30}
                  {...form.getInputProps('depth')}
                />
                
                <Button
                  type="submit"
                  loading={loading}
                  leftSection={<IconAnalyze size={16} />}
                >
                  Analyze Game
                </Button>
              </Stack>
            </form>
          </Paper>

          {analysis && (
            <Paper p="md" withBorder>
              <Title order={2} mb="md">Analysis Results</Title>
              
              <Grid>
                <Grid.Col span={6}>
                  <Card withBorder>
                    <Text size="sm" c="dimmed">Overall Accuracy</Text>
                    <Group>
                      <Text size="xl" fw={700} c={getAccuracyColor(analysis.overall_accuracy)}>
                        {analysis.overall_accuracy.toFixed(1)}%
                      </Text>
                      <Progress
                        value={analysis.overall_accuracy}
                        color={getAccuracyColor(analysis.overall_accuracy)}
                        size="lg"
                        style={{ flex: 1 }}
                      />
                    </Group>
                  </Card>
                </Grid.Col>
                
                <Grid.Col span={6}>
                  <Card withBorder>
                    <Text size="sm" c="dimmed">Mistakes Summary</Text>
                    <Group>
                      <Badge color="red" variant="light">
                        {analysis.blunder_count} Blunders
                      </Badge>
                      <Badge color="orange" variant="light">
                        {analysis.mistake_count} Mistakes
                      </Badge>
                      <Badge color="yellow" variant="light">
                        {analysis.inaccuracy_count} Inaccuracies
                      </Badge>
                    </Group>
                  </Card>
                </Grid.Col>
              </Grid>

              <Grid mt="md">
                <Grid.Col span={4}>
                  <Card withBorder>
                    <Text size="sm" c="dimmed" mb="xs">Opening</Text>
                    <Text fw={500}>{analysis.opening_performance.opening_name}</Text>
                    <Progress
                      value={analysis.opening_performance.accuracy}
                      color={getAccuracyColor(analysis.opening_performance.accuracy)}
                      size="sm"
                      mt="xs"
                    />
                    <Text size="xs" c="dimmed">
                      {analysis.opening_performance.accuracy.toFixed(1)}% accuracy
                    </Text>
                  </Card>
                </Grid.Col>
                
                <Grid.Col span={4}>
                  <Card withBorder>
                    <Text size="sm" c="dimmed" mb="xs">Middlegame</Text>
                    <Progress
                      value={analysis.middlegame_performance.accuracy}
                      color={getAccuracyColor(analysis.middlegame_performance.accuracy)}
                      size="sm"
                    />
                    <Text size="xs" c="dimmed" mt="xs">
                      {analysis.middlegame_performance.accuracy.toFixed(1)}% accuracy
                    </Text>
                    <Text size="xs" c="dimmed">
                      Tactical: {analysis.middlegame_performance.tactical_awareness.toFixed(1)}%
                    </Text>
                  </Card>
                </Grid.Col>
                
                <Grid.Col span={4}>
                  <Card withBorder>
                    <Text size="sm" c="dimmed" mb="xs">Endgame</Text>
                    <Progress
                      value={analysis.endgame_performance.accuracy}
                      color={getAccuracyColor(analysis.endgame_performance.accuracy)}
                      size="sm"
                    />
                    <Text size="xs" c="dimmed" mt="xs">
                      {analysis.endgame_performance.accuracy.toFixed(1)}% accuracy
                    </Text>
                    <Text size="xs" c="dimmed">
                      Technique: {analysis.endgame_performance.technique_score.toFixed(1)}%
                    </Text>
                  </Card>
                </Grid.Col>
              </Grid>

              {analysis.weaknesses.length > 0 && (
                <Card withBorder mt="md">
                  <Title order={3} mb="md">
                    <Group>
                      <IconTarget size={20} />
                      Identified Weaknesses
                    </Group>
                  </Title>
                  <Stack>
                    {analysis.weaknesses.map((weakness, index) => (
                      <Alert
                        key={index}
                        color={getPriorityColor(weakness.improvement_priority)}
                        title={`${weakness.pattern_type} (Priority: ${weakness.improvement_priority}/10)`}
                      >
                        <Text size="sm">{weakness.description}</Text>
                        <Text size="xs" c="dimmed" mt="xs">
                          Frequency: {weakness.frequency} times | Severity: {weakness.severity.toFixed(1)}/10
                        </Text>
                      </Alert>
                    ))}
                  </Stack>
                </Card>
              )}

              {analysis.improvement_suggestions.length > 0 && (
                <Card withBorder mt="md">
                  <Title order={3} mb="md">
                    <Group>
                      <IconBook size={20} />
                      Improvement Suggestions
                    </Group>
                  </Title>
                  <Accordion>
                    {analysis.improvement_suggestions.map((suggestion, index) => (
                      <Accordion.Item key={index} value={`suggestion-${index}`}>
                        <Accordion.Control>
                          <Group>
                            <Badge color={getPriorityColor(suggestion.priority)}>
                              Priority {suggestion.priority}
                            </Badge>
                            <Text fw={500}>{suggestion.title}</Text>
                            <Text size="sm" c="dimmed">
                              ({suggestion.estimated_improvement_time})
                            </Text>
                          </Group>
                        </Accordion.Control>
                        <Accordion.Panel>
                          <Stack>
                            <Text>{suggestion.description}</Text>
                            
                            {suggestion.practice_exercises.length > 0 && (
                              <div>
                                <Text fw={500} size="sm" mb="xs">Practice Exercises:</Text>
                                <List size="sm">
                                  {suggestion.practice_exercises.map((exercise, i) => (
                                    <List.Item key={i}>{exercise}</List.Item>
                                  ))}
                                </List>
                              </div>
                            )}
                            
                            {suggestion.study_resources.length > 0 && (
                              <div>
                                <Text fw={500} size="sm" mb="xs">Study Resources:</Text>
                                <Stack gap="xs">
                                  {suggestion.study_resources.map((resource, i) => (
                                    <Card key={i} withBorder p="xs">
                                      <Group>
                                        <Badge size="xs" variant="outline">
                                          {resource.resource_type}
                                        </Badge>
                                        <Text size="sm" fw={500}>{resource.title}</Text>
                                      </Group>
                                      <Text size="xs" c="dimmed">{resource.description}</Text>
                                      {resource.url && (
                                        <Button
                                          size="xs"
                                          variant="subtle"
                                          component="a"
                                          href={resource.url}
                                          target="_blank"
                                          mt="xs"
                                        >
                                          Open Resource
                                        </Button>
                                      )}
                                    </Card>
                                  ))}
                                </Stack>
                              </div>
                            )}
                          </Stack>
                        </Accordion.Panel>
                      </Accordion.Item>
                    ))}
                  </Accordion>
                </Card>
              )}
            </Paper>
          )}
        </Stack>
      )}

      {activeTab === 'profile' && (
        <Stack>
          <Paper p="md" withBorder>
            <Title order={2} mb="md">Player Profile</Title>
            <form onSubmit={profileForm.onSubmit(loadProfile)}>
              <Group>
                <TextInput
                  label="Player Name"
                  placeholder="Enter player name"
                  {...profileForm.getInputProps('playerName')}
                  required
                  style={{ flex: 1 }}
                />
                <Button
                  type="submit"
                  loading={loading}
                  leftSection={<IconChess size={16} />}
                  mt="auto"
                >
                  Load Profile
                </Button>
              </Group>
            </form>
          </Paper>

          {profile && (
            <Paper p="md" withBorder>
              <Title order={2} mb="md">Profile: {profile.player_name}</Title>
              
              <Grid>
                <Grid.Col span={6}>
                  <Card withBorder>
                    <Text size="sm" c="dimmed">Games Analyzed</Text>
                    <Text size="xl" fw={700}>{profile.games_analyzed}</Text>
                  </Card>
                </Grid.Col>
                
                <Grid.Col span={6}>
                  <Card withBorder>
                    <Text size="sm" c="dimmed">Estimated Rating</Text>
                    <Text size="xl" fw={700}>{profile.overall_rating_estimate}</Text>
                  </Card>
                </Grid.Col>
              </Grid>

              {profile.strengths.length > 0 && (
                <Card withBorder mt="md">
                  <Title order={3} mb="md">Strengths</Title>
                  <Group>
                    {profile.strengths.map((strength, index) => (
                      <Badge key={index} color="green" variant="light">
                        {strength}
                      </Badge>
                    ))}
                  </Group>
                </Card>
              )}

              {profile.weaknesses.length > 0 && (
                <Card withBorder mt="md">
                  <Title order={3} mb="md">Areas for Improvement</Title>
                  <Stack>
                    {profile.weaknesses.map((weakness, index) => (
                      <Alert
                        key={index}
                        color={getPriorityColor(weakness.improvement_priority)}
                        title={weakness.pattern_type}
                      >
                        <Text size="sm">{weakness.description}</Text>
                      </Alert>
                    ))}
                  </Stack>
                </Card>
              )}
            </Paper>
          )}
        </Stack>
      )}

      {loading && (
        <Paper p="md" withBorder mt="md">
          <Group>
            <Loader size="sm" />
            <Text>Analyzing your game with Stockfish...</Text>
          </Group>
        </Paper>
      )}
    </Container>
  );
}