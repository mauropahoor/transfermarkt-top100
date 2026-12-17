from __future__ import annotations

import math
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, model_validator

MacroPosition = Literal["GK", "DEF", "MID", "FWD"]


class HealthResponse(BaseModel):
    status: str
    service: str
    version: str
    curated_dataset_ready: bool
    curated_path: str
    contract_version: str | None = None
    total_rows: int | None = None


class SeasonSummary(BaseModel):
    season: str
    season_slug: str
    season_start_year: int
    cutoff_date: date
    dataset_tier: str
    players_count: int
    scored_players_count: int
    total_market_value_eur: int
    avg_market_value_eur: float
    median_market_value_eur: float
    max_market_value_eur: int
    avg_age: float | None = None


class Top100Player(BaseModel):
    season: str
    season_start_year: int
    cutoff_date: date
    dataset_tier: str
    rank: int
    player_id: int
    player_name: str
    position: str | None = None
    sub_position: str | None = None
    macro_position: str | None = None
    birth_date: date | None = None
    age_in_season: int | None = None
    nationality: str | None = None
    club_id: int | None = None
    club_name: str | None = None
    competition_id: str | None = None
    competition_name: str | None = None
    market_value_eur: int
    valuation_date: date
    source_url: str | None = None
    has_performance_data: bool
    matches_played: int | None = None
    minutes_played: int | None = None
    starts: int | None = None
    start_rate: float | None = None
    goals: int | None = None
    assists: int | None = None
    yellow_cards: int | None = None
    red_cards: int | None = None
    goals_per90: float | None = None
    assists_per90: float | None = None
    goal_contrib_per90: float | None = None
    cards_per90: float | None = None
    ppg: float | None = None
    competition_tier_weight: float | None = None
    goals_conceded: int | None = None
    goals_conceded_per90: float | None = None
    clean_sheets: int | None = None
    clean_sheet_rate: float | None = None
    subscore_goals: float | None = None
    subscore_assists: float | None = None
    subscore_attack: float | None = None
    subscore_volume: float | None = None
    subscore_context: float | None = None
    subscore_goals_conceded: float | None = None
    subscore_clean_sheets: float | None = None
    subscore_defense: float | None = None
    subscore_discipline: float | None = None
    performance_score: float | None = None


class SeasonTop100Response(BaseModel):
    season: str
    season_slug: str
    dataset_tier: str
    total_returned: int
    players: list[Top100Player]


class PlayerSearchItem(BaseModel):
    player_id: int
    player_name: str
    macro_position: str | None = None
    nationality: str | None = None
    appearances_in_top100: int
    first_season: str
    last_season: str
    peak_market_value_eur: int
    latest_club_name: str | None = None


class PlayerHistoryResponse(BaseModel):
    player_id: int
    player_name: str
    macro_position: str | None = None
    nationality: str | None = None
    birth_date: date | None = None
    appearances_in_top100: int
    peak_market_value_eur: int
    seasons: list[Top100Player]


class CountItem(BaseModel):
    label: str
    count: int
    avg_market_value_eur: float


class AnalyticsSummaryResponse(BaseModel):
    contract_version: str | None = None
    generated_at_utc: str | None = None
    total_rows: int
    seasons_count: int
    seasons: list[SeasonSummary]
    top_nationalities: list[CountItem]
    top_clubs: list[CountItem]
    macro_positions: list[CountItem]


class FilterOptionsResponse(BaseModel):
    seasons: list[str]
    season_slugs: list[str]
    macro_positions: list[str]
    nationalities: list[str]
    clubs: list[str]
    competitions: list[str]


class WeightsMetadataResponse(BaseModel):
    contract_version: str | None = None
    default_position_weights: dict[str, dict[str, float]]
    subscore_columns: list[str]


class WeightSimulationRequest(BaseModel):
    season: str = Field(examples=["2023/24"])
    macro_position: MacroPosition
    weights: dict[str, float] = Field(
        description="Pesos por componente (devem ser >= 0 e somar 1.0)."
    )

    @model_validator(mode="after")
    def validate_weights_sum(self) -> WeightSimulationRequest:
        if not self.weights:
            raise ValueError("Informe ao menos um peso.")
        if any(v < 0 for v in self.weights.values()):
            raise ValueError("Pesos negativos nao sao permitidos.")
        total = sum(self.weights.values())
        if not math.isclose(total, 1.0, abs_tol=1e-3):
            raise ValueError(f"Os pesos devem somar 1.0 (recebido: {total:.4f}).")
        return self


class SimulatedPlayerScore(BaseModel):
    player_id: int
    player_name: str
    club_name: str | None = None
    nationality: str | None = None
    age_in_season: int | None = None
    market_value_eur: int
    minutes_played: int | None = None
    goals: int | None = None
    assists: int | None = None
    original_score: float
    simulated_score: float
    score_delta: float
    original_pos_rank: int
    simulated_pos_rank: int
    rank_delta: int


class WeightSimulationResponse(BaseModel):
    season: str
    macro_position: MacroPosition
    applied_weights: dict[str, float]
    total_players: int
    players: list[SimulatedPlayerScore]


class AuditCheckItem(BaseModel):
    check_name: str
    passed: bool
    detail: str


class UnscoredPlayerAuditItem(BaseModel):
    season: str
    season_start_year: int
    rank: int
    player_id: int
    player_name: str
    macro_position: str | None = None
    nationality: str | None = None
    club_name: str | None = None
    market_value_eur: int
    valuation_date: date
    source_url: str | None = None


class CompetitionTierWeightItem(BaseModel):
    tier: str
    weight: float
    competitions: str


class NationalityOverrideItem(BaseModel):
    player_id: int
    player_name: str
    nationality: str
    reason: str


class AuditReportResponse(BaseModel):
    contract_version: str | None = None
    generated_at_utc: str | None = None
    source: str | None = None
    valuation_cutoff_rule: str | None = None
    min_reference_minutes: int | None = None
    reference_pool_rows: int | None = None
    parquet_sha256: str | None = None
    csv_sha256: str | None = None
    parquet_size_bytes: int | None = None
    csv_size_bytes: int | None = None
    total_rows: int
    seasons_count: int
    valuation_only_rows: int
    full_performance_rows: int
    scored_rows: int
    unscored_in_full_performance: int
    checks: list[AuditCheckItem]
    default_position_weights: dict[str, dict[str, float]]
    competition_tier_weights: list[CompetitionTierWeightItem]
    nationality_overrides: list[NationalityOverrideItem]
    unscored_players: list[UnscoredPlayerAuditItem]
