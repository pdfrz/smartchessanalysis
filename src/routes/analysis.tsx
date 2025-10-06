import { createFileRoute } from '@tanstack/react-router';
import { GameAnalysisPage } from '@/components/analysis/GameAnalysisPage';

export const Route = createFileRoute('/analysis')({
  component: GameAnalysisPage,
});