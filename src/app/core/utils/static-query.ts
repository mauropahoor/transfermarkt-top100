import {
  PlayerHistoryResponse,
  PlayerSearchItem,
  SeasonTop100Query,
  SeasonTop100Response,
  Top100Player,
} from '../models/api.models';
import { seasonToSlug, slugToSeason } from './formatters';

type SortableColumn =
  | 'rank'
  | 'market_value_eur'
  | 'performance_score'
  | 'age_in_season'
  | 'goals'
  | 'assists'
  | 'minutes_played';

const ALLOWED_SORT_COLUMNS: ReadonlySet<string> = new Set<SortableColumn>([
  'rank',
  'market_value_eur',
  'performance_score',
  'age_in_season',
  'goals',
  'assists',
  'minutes_played',
]);

function normalizeSeason(raw: string): string {
  const cleaned = raw.trim();
  return cleaned.includes('-') && !cleaned.includes('/') ? slugToSeason(cleaned) : cleaned;
}

function getNumericSortValue(player: Top100Player, column: SortableColumn): number | null {
  switch (column) {
    case 'rank':
      return player.rank;
    case 'market_value_eur':
      return player.market_value_eur;
    case 'performance_score':
      return player.performance_score;
    case 'age_in_season':
      return player.age_in_season;
    case 'goals':
      return player.goals;
    case 'assists':
      return player.assists;
    case 'minutes_played':
      return player.minutes_played;
  }
}

export function querySeasonTop100(
  allRows: readonly Top100Player[],
  seasonOrSlug: string,
  query: SeasonTop100Query = {},
): SeasonTop100Response | null {
  const season = normalizeSeason(seasonOrSlug);
  const seasonRows = allRows.filter((row) => row.season === season);
  if (seasonRows.length === 0) {
    return null;
  }

  const macroPos = query.macro_position ? query.macro_position.toUpperCase() : null;
  const nationality = query.nationality ? query.nationality.trim().toLowerCase() : null;
  const club = query.club ? query.club.trim().toLowerCase() : null;
  const competition = query.competition ? query.competition.trim().toLowerCase() : null;
  const minAge = query.min_age ?? null;
  const maxAge = query.max_age ?? null;

  const filtered = seasonRows.filter((row) => {
    if (macroPos && row.macro_position !== macroPos) {
      return false;
    }
    if (nationality && (row.nationality ?? '').toLowerCase() !== nationality) {
      return false;
    }
    if (club && !(row.club_name ?? '').toLowerCase().includes(club)) {
      return false;
    }
    if (competition && !(row.competition_name ?? '').toLowerCase().includes(competition)) {
      return false;
    }
    if (minAge !== null && (row.age_in_season === null || row.age_in_season < minAge)) {
      return false;
    }
    if (maxAge !== null && (row.age_in_season === null || row.age_in_season > maxAge)) {
      return false;
    }
    return true;
  });

  const requestedSort = query.sort_by ?? 'rank';
  const sortCol: SortableColumn = ALLOWED_SORT_COLUMNS.has(requestedSort)
    ? (requestedSort as SortableColumn)
    : 'rank';
  const desc = (query.sort_order ?? 'asc').toLowerCase() === 'desc';

  // Ordenação equivalente a `ORDER BY sort_col ASC/DESC NULLS LAST, rank ASC`
  filtered.sort((a, b) => {
    const va = getNumericSortValue(a, sortCol);
    const vb = getNumericSortValue(b, sortCol);
    if (va === null && vb === null) {
      return a.rank - b.rank;
    }
    if (va === null) {
      return 1;
    }
    if (vb === null) {
      return -1;
    }
    if (va !== vb) {
      return desc ? vb - va : va - vb;
    }
    return a.rank - b.rank;
  });

  const limit = query.limit ?? 100;
  const players = filtered.slice(0, Math.max(0, limit));

  return {
    season,
    season_slug: seasonToSlug(season),
    dataset_tier: seasonRows[0].dataset_tier,
    total_returned: players.length,
    players,
  };
}

export function searchPlayersInDataset(
  allRows: readonly Top100Player[],
  rawQuery: string,
  limit = 25,
): PlayerSearchItem[] {
  const cleaned = rawQuery.trim().toLowerCase();
  if (cleaned.length < 2) {
    return [];
  }

  const grouped = new Map<number, Top100Player[]>();
  for (const row of allRows) {
    if (row.player_name.toLowerCase().includes(cleaned)) {
      const list = grouped.get(row.player_id);
      if (list) {
        list.push(row);
      } else {
        grouped.set(row.player_id, [row]);
      }
    }
  }

  const results: PlayerSearchItem[] = [];
  for (const [playerId, rows] of grouped.entries()) {
    rows.sort((a, b) => a.season_start_year - b.season_start_year);
    const first = rows[0];
    const latest = rows[rows.length - 1];
    let peakMv = 0;
    for (const r of rows) {
      if (r.market_value_eur > peakMv) {
        peakMv = r.market_value_eur;
      }
    }
    results.push({
      player_id: playerId,
      player_name: latest.player_name,
      macro_position: latest.macro_position,
      nationality: latest.nationality,
      appearances_in_top100: rows.length,
      first_season: first.season,
      last_season: latest.season,
      peak_market_value_eur: peakMv,
      latest_club_name: latest.club_name,
    });
  }

  results.sort(
    (a, b) =>
      b.peak_market_value_eur - a.peak_market_value_eur ||
      b.appearances_in_top100 - a.appearances_in_top100 ||
      a.player_name.localeCompare(b.player_name),
  );

  return results.slice(0, Math.max(0, limit));
}

export function buildPlayerHistory(
  allRows: readonly Top100Player[],
  playerId: number,
): PlayerHistoryResponse | null {
  const rows = allRows
    .filter((row) => row.player_id === playerId)
    .sort((a, b) => a.season_start_year - b.season_start_year);

  if (rows.length === 0) {
    return null;
  }

  const latest = rows[rows.length - 1];
  let peakMv = 0;
  for (const r of rows) {
    if (r.market_value_eur > peakMv) {
      peakMv = r.market_value_eur;
    }
  }

  return {
    player_id: playerId,
    player_name: latest.player_name,
    macro_position: latest.macro_position,
    nationality: latest.nationality,
    birth_date: latest.birth_date,
    appearances_in_top100: rows.length,
    peak_market_value_eur: peakMv,
    seasons: rows,
  };
}
