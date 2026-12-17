from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

MacroPosition = Literal["GK", "DEF", "MID", "FWD"]

DEFAULT_POSITION_WEIGHTS: dict[MacroPosition, dict[str, float]] = {
    "FWD": {
        "goals": 0.35,
        "assists": 0.20,
        "volume": 0.20,
        "context": 0.20,
        "discipline": 0.05,
    },
    "MID": {
        "assists": 0.25,
        "goals": 0.15,
        "volume": 0.25,
        "context": 0.25,
        "discipline": 0.10,
    },
    "DEF": {
        "defense": 0.30,
        "volume": 0.25,
        "context": 0.25,
        "attack": 0.10,
        "discipline": 0.10,
    },
    "GK": {
        "goals_conceded": 0.35,
        "clean_sheets": 0.30,
        "volume": 0.20,
        "context": 0.15,
    },
}


class PipelineSettings(BaseSettings):
    """Configuracoes do servico de extracao, transformacao e score."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    data_dir: Path = Field(default=Path("/app/data"))
    tm_dataset_base_url: str = Field(
        default="https://pub-e682421888d945d684bcae8890b0ec20.r2.dev/data"
    )

    top_n: int = 100
    cutoff_month: int = 6
    cutoff_day: int = 30
    first_season_start_year: int = 2010
    last_season_start_year: int = 2025
    full_performance_start_year: int = 2017
    min_reference_minutes: int = 900

    @property
    def raw_dir(self) -> Path:
        return self.data_dir / "raw"

    @property
    def tm_dataset_dir(self) -> Path:
        return self.raw_dir / "tm_dataset"

    @property
    def html_cache_dir(self) -> Path:
        return self.raw_dir / "html"

    @property
    def processed_dir(self) -> Path:
        return self.data_dir / "processed"

    @property
    def diagnostics_report_path(self) -> Path:
        return self.processed_dir / "diagnostics_report.json"

    @property
    def valuations_base_parquet_path(self) -> Path:
        return self.processed_dir / "top100_valuations_base.parquet"

    @property
    def performance_reference_parquet_path(self) -> Path:
        return self.processed_dir / "performance_reference_pool.parquet"

    @property
    def performance_top100_parquet_path(self) -> Path:
        return self.processed_dir / "performance_top100.parquet"

    @property
    def scored_top100_parquet_path(self) -> Path:
        return self.processed_dir / "top100_scored.parquet"

    @property
    def curated_dir(self) -> Path:
        return self.data_dir / "curated"

    @property
    def gold_parquet_path(self) -> Path:
        return self.curated_dir / "top100_by_season.parquet"

    @property
    def gold_csv_path(self) -> Path:
        return self.curated_dir / "top100_by_season.csv"

    @property
    def gold_metadata_path(self) -> Path:
        return self.curated_dir / "metadata.json"


@lru_cache(maxsize=1)
def get_settings() -> PipelineSettings:
    return PipelineSettings()
