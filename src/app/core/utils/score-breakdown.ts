import { Top100Player } from '../models/api.models';

export const COMPONENT_LABELS: Record<string, string> = {
  goals: 'Gols por 90 minutos',
  assists: 'Assistências por 90 minutos',
  attack: 'Participação ofensiva (G+A / 90)',
  volume: 'Volume (minutos e titularidade)',
  context: 'Contexto (PPG e nível competitivo)',
  defense: 'Solidez defensiva (gols sofridos + CS%)',
  goals_conceded: 'Gols sofridos por 90 (invertido)',
  clean_sheets: 'Taxa de jogos sem sofrer gol (CS%)',
  discipline: 'Disciplina (cartões / 90 invertido)',
};

export interface ScoreBreakdownRow {
  key: string;
  label: string;
  weight: number;
  weightPercent: number;
  subscore: number;
  contribution: number;
}

export interface ScoreBreakdownResult {
  rows: ScoreBreakdownRow[];
  totalContribution: number;
}

function getSubscoreValue(player: Top100Player, key: string): number {
  switch (key) {
    case 'goals':
      return player.subscore_goals ?? 0;
    case 'assists':
      return player.subscore_assists ?? 0;
    case 'attack':
      return player.subscore_attack ?? 0;
    case 'volume':
      return player.subscore_volume ?? 0;
    case 'context':
      return player.subscore_context ?? 0;
    case 'goals_conceded':
      return player.subscore_goals_conceded ?? 0;
    case 'clean_sheets':
      return player.subscore_clean_sheets ?? 0;
    case 'defense':
      return player.subscore_defense ?? 0;
    case 'discipline':
      return player.subscore_discipline ?? 0;
    default:
      return 0;
  }
}

export function computeScoreBreakdown(
  player: Top100Player,
  weightsForPosition: Record<string, number>,
): ScoreBreakdownResult {
  const rows: ScoreBreakdownRow[] = [];
  let total = 0;

  for (const [key, weight] of Object.entries(weightsForPosition)) {
    const subscore = getSubscoreValue(player, key);
    const contribution = weight * subscore;
    total += contribution;
    rows.push({
      key,
      label: COMPONENT_LABELS[key] ?? key,
      weight,
      weightPercent: Number((weight * 100).toFixed(1)),
      subscore,
      contribution,
    });
  }

  return {
    rows,
    totalContribution: Number(total.toFixed(4)),
  };
}
