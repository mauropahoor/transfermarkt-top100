from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class ApiSettings(BaseSettings):
    """Configuracoes da API (consumidora do contrato de dados /data/curated)."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    data_dir: Path = Field(default=Path("/app/data"))

    @property
    def curated_dir(self) -> Path:
        return self.data_dir / "curated"

    @property
    def gold_parquet_path(self) -> Path:
        return self.curated_dir / "top100_by_season.parquet"

    @property
    def gold_metadata_path(self) -> Path:
        return self.curated_dir / "metadata.json"


@lru_cache(maxsize=1)
def get_settings() -> ApiSettings:
    return ApiSettings()
