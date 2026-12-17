from __future__ import annotations

import math
from pathlib import Path

from tm_pipeline import __version__
from tm_pipeline.config import DEFAULT_POSITION_WEIGHTS, PipelineSettings


def test_pipeline_version_is_defined() -> None:
    assert __version__ == "0.1.0"


def test_default_position_weights_sum_to_one() -> None:
    assert set(DEFAULT_POSITION_WEIGHTS.keys()) == {"GK", "DEF", "MID", "FWD"}
    for position, weights in DEFAULT_POSITION_WEIGHTS.items():
        total = sum(weights.values())
        assert math.isclose(total, 1.0, rel_tol=1e-9), (
            f"Pesos da macro-posicao {position} devem somar 1.0, obtido {total}"
        )


def test_pipeline_settings_paths(tmp_path: Path) -> None:
    settings = PipelineSettings(data_dir=tmp_path)
    assert settings.raw_dir == tmp_path / "raw"
    assert settings.processed_dir == tmp_path / "processed"
    assert settings.curated_dir == tmp_path / "curated"
    assert settings.gold_parquet_path == tmp_path / "curated" / "top100_by_season.parquet"
    assert settings.gold_metadata_path == tmp_path / "curated" / "metadata.json"
    assert settings.cutoff_month == 6
    assert settings.cutoff_day == 30
