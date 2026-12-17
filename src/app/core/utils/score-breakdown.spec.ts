import { describe, expect, it } from 'vitest';

import { Top100Player } from '../models/api.models';
import { computeScoreBreakdown } from './score-breakdown';

describe('score-breakdown', () => {
  it('reconstroi exatamente o performance_score a partir dos sub-scores e pesos', () => {
    const player = {
      subscore_goals: 0.9,
      subscore_assists: 0.8,
      subscore_volume: 0.85,
      subscore_context: 0.95,
      subscore_discipline: 0.6,
    } as Top100Player;

    const fwdWeights = {
      goals: 0.35,
      assists: 0.2,
      volume: 0.2,
      context: 0.2,
      discipline: 0.05,
    };

    const result = computeScoreBreakdown(player, fwdWeights);
    // 0.35*0.9 + 0.20*0.8 + 0.20*0.85 + 0.20*0.95 + 0.05*0.6 = 0.315 + 0.16 + 0.17 + 0.19 + 0.03 = 0.865
    expect(result.rows).toHaveLength(5);
    expect(result.totalContribution).toBe(0.865);
    expect(result.rows[0].weightPercent).toBe(35);
  });
});
