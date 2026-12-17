export type MacroPosition = 'GK' | 'DEF' | 'MID' | 'FWD';
export type DatasetTier = 'valuation_only' | 'full_performance';

export interface HealthResponse {
  status: string;
  service: string;
  version: string;
  curated_dataset_ready: boolean;
  curated_path: string;
  contract_version: string | null;
  total_rows: number | null;
}

export interface SeasonSummary {
  season: string;
  season_slug: string;
  season_start_year: number;
  cutoff_date: string;
  dataset_tier: DatasetTier;
  players_count: number;
  scored_players_count: number;
  total_market_value_eur: number;
  avg_market_value_eur: number;
  median_market_value_eur: number;
  max_market_value_eur: number;
  avg_age: number | null;
}

export interface Top100Player {
  season: string;
  season_start_year: number;
  cutoff_date: string;
  dataset_tier: DatasetTier;
  rank: number;
  player_id: number;
  player_name: string;
  position: string | null;
  sub_position: string | null;
  macro_position: MacroPosition | null;
  birth_date: string | null;
  age_in_season: number | null;
  nationality: string | null;
  club_id: number | null;
  club_name: string | null;
  competition_id: string | null;
  competition_name: string | null;
  market_value_eur: number;
  valuation_date: string;
  source_url: string | null;
  has_performance_data: boolean;
  matches_played: number | null;
  minutes_played: number | null;
  starts: number | null;
  start_rate: number | null;
  goals: number | null;
  assists: number | null;
  yellow_cards: number | null;
  red_cards: number | null;
  goals_per90: number | null;
  assists_per90: number | null;
  goal_contrib_per90: number | null;
  cards_per90: number | null;
  ppg: number | null;
  competition_tier_weight: number | null;
  goals_conceded: number | null;
  goals_conceded_per90: number | null;
  clean_sheets: number | null;
  clean_sheet_rate: number | null;
  subscore_goals: number | null;
  subscore_assists: number | null;
  subscore_attack: number | null;
  subscore_volume: number | null;
  subscore_context: number | null;
  subscore_goals_conceded: number | null;
  subscore_clean_sheets: number | null;
  subscore_defense: number | null;
  subscore_discipline: number | null;
  performance_score: number | null;
}

export interface SeasonTop100Response {
  season: string;
  season_slug: string;
  dataset_tier: DatasetTier;
  total_returned: number;
  players: Top100Player[];
}

export interface SeasonTop100Query {
  macro_position?: MacroPosition | null;
  nationality?: string | null;
  club?: string | null;
  competition?: string | null;
  min_age?: number | null;
  max_age?: number | null;
  sort_by?: string;
  sort_order?: 'asc' | 'desc';
  limit?: number;
}

export interface PlayerSearchItem {
  player_id: number;
  player_name: string;
  macro_position: MacroPosition | null;
  nationality: string | null;
  appearances_in_top100: number;
  first_season: string;
  last_season: string;
  peak_market_value_eur: number;
  latest_club_name: string | null;
}

export interface PlayerHistoryResponse {
  player_id: number;
  player_name: string;
  macro_position: MacroPosition | null;
  nationality: string | null;
  birth_date: string | null;
  appearances_in_top100: number;
  peak_market_value_eur: number;
  seasons: Top100Player[];
}

export interface CountItem {
  label: string;
  count: number;
  avg_market_value_eur: number;
}

export interface AnalyticsSummaryResponse {
  contract_version: string | null;
  generated_at_utc: string | null;
  total_rows: number;
  seasons_count: number;
  seasons: SeasonSummary[];
  top_nationalities: CountItem[];
  top_clubs: CountItem[];
  macro_positions: CountItem[];
}

export interface FilterOptionsResponse {
  seasons: string[];
  season_slugs: string[];
  macro_positions: MacroPosition[];
  nationalities: string[];
  clubs: string[];
  competitions: string[];
}

export interface AuditCheckItem {
  check_name: string;
  passed: boolean;
  detail: string;
}

export interface UnscoredPlayerAuditItem {
  season: string;
  season_start_year: number;
  rank: number;
  player_id: number;
  player_name: string;
  macro_position: MacroPosition | null;
  nationality: string | null;
  club_name: string | null;
  market_value_eur: number;
  valuation_date: string;
  source_url: string | null;
}

export interface CompetitionTierWeightItem {
  tier: string;
  weight: number;
  competitions: string;
}

export interface NationalityOverrideItem {
  player_id: number;
  player_name: string;
  nationality: string;
  reason: string;
}

export interface AuditReportResponse {
  contract_version: string | null;
  generated_at_utc: string | null;
  source: string | null;
  valuation_cutoff_rule: string | null;
  min_reference_minutes: number | null;
  reference_pool_rows: number | null;
  parquet_sha256: string | null;
  csv_sha256: string | null;
  parquet_size_bytes: number | null;
  csv_size_bytes: number | null;
  total_rows: number;
  seasons_count: number;
  valuation_only_rows: number;
  full_performance_rows: number;
  scored_rows: number;
  unscored_in_full_performance: number;
  checks: AuditCheckItem[];
  default_position_weights: Record<string, Record<string, number>>;
  competition_tier_weights: CompetitionTierWeightItem[];
  nationality_overrides: NationalityOverrideItem[];
  unscored_players: UnscoredPlayerAuditItem[];
}
