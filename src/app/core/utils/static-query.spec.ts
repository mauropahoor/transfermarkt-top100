import { describe, expect, it } from 'vitest';

import { Top100Player } from '../models/api.models';
import {
  buildPlayerHistory,
  querySeasonTop100,
  searchPlayersInDataset,
} from './static-query';

function makePlayer(overrides: Partial<Top100Player>): Top100Player {
  return {
    season: '2025/26',
    season_start_year: 2025,
    cutoff_date: '2026-06-30',
    dataset_tier: 'full_performance',
    rank: 1,
    player_id: 1,
    player_name: 'Player One',
    position: 'Attack',
    sub_position: 'Centre-Forward',
    macro_position: 'FWD',
    birth_date: '2000-01-01',
    age_in_season: 25,
    nationality: 'Brazil',
    club_id: 10,
    club_name: 'FC Alpha',
    competition_id: 'ES1',
    competition_name: 'laliga',
    market_value_eur: 100_000_000,
    valuation_date: '2026-06-05',
    source_url: 'https://www.transfermarkt.co.uk/player-one/profil/spieler/1',
    has_performance_data: true,
    matches_played: 40,
    minutes_played: 3200,
    starts: 36,
    start_rate: 0.9,
    goals: 25,
    assists: 10,
    yellow_cards: 4,
    red_cards: 0,
    goals_per90: 0.7,
    assists_per90: 0.28,
    goal_contrib_per90: 0.98,
    cards_per90: 0.11,
    ppg: 2.2,
    competition_tier_weight: 1.05,
    goals_conceded: 30,
    goals_conceded_per90: 0.84,
    clean_sheets: 15,
    clean_sheet_rate: 0.375,
    subscore_goals: 0.9,
    subscore_assists: 0.8,
    subscore_attack: 0.85,
    subscore_volume: 0.82,
    subscore_context: 0.84,
    subscore_goals_conceded: null,
    subscore_clean_sheets: null,
    subscore_defense: null,
    subscore_discipline: 0.7,
    performance_score: 0.86,
    ...overrides,
  };
}

describe('static-query', () => {
  const sample: Top100Player[] = [
    makePlayer({
      season: '2024/25',
      season_start_year: 2024,
      rank: 2,
      player_id: 100,
      player_name: 'Lionel Messi',
      nationality: 'Argentina',
      club_name: 'Inter Miami',
      market_value_eur: 120_000_000,
      performance_score: 0.91,
    }),
    makePlayer({
      season: '2025/26',
      season_start_year: 2025,
      rank: 1,
      player_id: 200,
      player_name: 'Lamine Yamal',
      nationality: 'Spain',
      club_name: 'FC Barcelona',
      age_in_season: 18,
      market_value_eur: 200_000_000,
      performance_score: 0.88,
    }),
    makePlayer({
      season: '2025/26',
      season_start_year: 2025,
      rank: 2,
      player_id: 201,
      player_name: 'Rodri',
      macro_position: 'MID',
      nationality: 'Spain',
      club_name: 'Manchester City',
      age_in_season: 29,
      market_value_eur: 130_000_000,
      performance_score: null,
    }),
    makePlayer({
      season: '2025/26',
      season_start_year: 2025,
      rank: 3,
      player_id: 100,
      player_name: 'Lionel Messi',
      nationality: 'Argentina',
      club_name: 'FC Barcelona',
      age_in_season: 38,
      market_value_eur: 100_000_000,
      performance_score: 0.94,
    }),
  ];

  it('filters by season slug, macro_position, club and age and sorts NULLS LAST', () => {
    const res = querySeasonTop100(sample, '2025-26', {
      sort_by: 'performance_score',
      sort_order: 'desc',
    });

    expect(res).not.toBeNull();
    expect(res?.season).toBe('2025/26');
    expect(res?.players.map((p) => p.player_id)).toEqual([100, 200, 201]);

    const filtered = querySeasonTop100(sample, '2025/26', {
      nationality: 'spain',
      max_age: 20,
    });
    expect(filtered?.total_returned).toBe(1);
    expect(filtered?.players[0].player_name).toBe('Lamine Yamal');
  });

  it('returns null for unknown season', () => {
    expect(querySeasonTop100(sample, '1999-00')).toBeNull();
  });

  it('aggregates player search across seasons and sorts by peak market value', () => {
    const found = searchPlayersInDataset(sample, 'messi');
    expect(found).toHaveLength(1);
    expect(found[0]).toMatchObject({
      player_id: 100,
      appearances_in_top100: 2,
      first_season: '2024/25',
      last_season: '2025/26',
      peak_market_value_eur: 120_000_000,
      latest_club_name: 'FC Barcelona',
    });

    expect(searchPlayersInDataset(sample, 'a')).toEqual([]);
  });

  it('builds chronological player history or returns null if absent', () => {
    const hist = buildPlayerHistory(sample, 100);
    expect(hist?.appearances_in_top100).toBe(2);
    expect(hist?.seasons.map((s) => s.season)).toEqual(['2024/25', '2025/26']);
    expect(hist?.peak_market_value_eur).toBe(120_000_000);

    expect(buildPlayerHistory(sample, 999999)).toBeNull();
  });
});
