from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import polars as pl
import pytest

from tm_pipeline.quality.checks import DataContractViolation, validate_gold_dataset
from tm_pipeline.scoring.engine import SUBSCORE_COLUMNS
from tm_pipeline.transform.gold import CONTRACT_VERSION, build_and_export_gold


def _make_valid_gold_df() -> pl.DataFrame:
    rows = [
        {
            "season": "2016/17",
            "season_start_year": 2016,
            "cutoff_date": date(2017, 6, 30),
            "dataset_tier": "valuation_only",
            "rank": 1,
            "player_id": 10,
            "player_name": "Legend One",
            "position": "Attack",
            "sub_position": "Right Winger",
            "macro_position": "FWD",
            "birth_date": date(1987, 6, 24),
            "age_in_season": 30,
            "nationality": "Argentina",
            "club_id": 131,
            "club_name": "FC Barcelona",
            "competition_id": "ES1",
            "competition_name": "LaLiga",
            "market_value_eur": 120_000_000,
            "valuation_date": date(2017, 5, 20),
            "source_url": "https://tm/10",
            "has_performance_data": False,
            "matches_played": None,
            "minutes_played": None,
            "starts": None,
            "start_rate": None,
            "goals": None,
            "assists": None,
            "yellow_cards": None,
            "red_cards": None,
            "goals_per90": None,
            "assists_per90": None,
            "goal_contrib_per90": None,
            "cards_per90": None,
            "ppg": None,
            "competition_tier_weight": None,
            "goals_conceded": None,
            "goals_conceded_per90": None,
            "clean_sheets": None,
            "clean_sheet_rate": None,
            **{col: None for col in SUBSCORE_COLUMNS},
            "performance_score": None,
        },
        {
            "season": "2017/18",
            "season_start_year": 2017,
            "cutoff_date": date(2018, 6, 30),
            "dataset_tier": "full_performance",
            "rank": 1,
            "player_id": 10,
            "player_name": "Legend One",
            "position": "Attack",
            "sub_position": "Right Winger",
            "macro_position": "FWD",
            "birth_date": date(1987, 6, 24),
            "age_in_season": 31,
            "nationality": "Argentina",
            "club_id": 131,
            "club_name": "FC Barcelona",
            "competition_id": "ES1",
            "competition_name": "LaLiga",
            "market_value_eur": 180_000_000,
            "valuation_date": date(2018, 5, 30),
            "source_url": "https://tm/10",
            "has_performance_data": True,
            "matches_played": 50,
            "minutes_played": 4000,
            "starts": 48,
            "start_rate": 0.96,
            "goals": 45,
            "assists": 18,
            "yellow_cards": 3,
            "red_cards": 0,
            "goals_per90": 1.01,
            "assists_per90": 0.40,
            "goal_contrib_per90": 1.41,
            "cards_per90": 0.07,
            "ppg": 2.40,
            "competition_tier_weight": 1.05,
            "goals_conceded": 32,
            "goals_conceded_per90": 0.72,
            "clean_sheets": 24,
            "clean_sheet_rate": 0.48,
            **{col: 0.85 for col in SUBSCORE_COLUMNS},
            "performance_score": 0.92,
        },
    ]
    return pl.DataFrame(rows)


def test_validate_gold_dataset_passes_valid_contract() -> None:
    df = _make_valid_gold_df()
    report = validate_gold_dataset(df, expected_seasons_count=2, top_n=1)
    assert report["status"] == "passed"
    assert report["valuation_only_rows"] == 1
    assert report["full_performance_rows"] == 1
    assert report["scored_rows"] == 1


def test_validate_gold_dataset_blocks_contract_violations() -> None:
    df = _make_valid_gold_df()

    # 1) Valuation apos 30/06
    bad_date = df.with_columns(
        pl.when(pl.col("season") == "2017/18")
        .then(pl.lit(date(2018, 7, 1)))
        .otherwise(pl.col("valuation_date"))
        .alias("valuation_date")
    )
    with pytest.raises(DataContractViolation, match="valuation_date > cutoff_date"):
        validate_gold_dataset(bad_date, expected_seasons_count=2, top_n=1)

    # 2) performance_score preenchido em valuation_only
    bad_tier_score = df.with_columns(pl.lit(0.75).alias("performance_score"))
    with pytest.raises(DataContractViolation, match="valuation_only"):
        validate_gold_dataset(bad_tier_score, expected_seasons_count=2, top_n=1)

    # 3) performance_score fora de [0, 1]
    bad_range = df.with_columns(
        pl.when(pl.col("season") == "2017/18")
        .then(pl.lit(1.25))
        .otherwise(pl.col("performance_score"))
        .alias("performance_score")
    )
    with pytest.raises(DataContractViolation, match="fora do intervalo"):
        validate_gold_dataset(bad_range, expected_seasons_count=2, top_n=1)

    # 4) nationality ausente bloqueia o contrato
    bad_nat = df.with_columns(pl.lit(None).cast(pl.Utf8).alias("nationality"))
    with pytest.raises(DataContractViolation, match="sem nationality"):
        validate_gold_dataset(bad_nat, expected_seasons_count=2, top_n=1)


def test_build_and_export_gold_publishes_all_contract_artifacts(tmp_path: Path) -> None:
    df = _make_valid_gold_df()
    val_cols = [
        "season",
        "season_start_year",
        "cutoff_date",
        "dataset_tier",
        "rank",
        "player_id",
        "player_name",
        "position",
        "sub_position",
        "macro_position",
        "birth_date",
        "age_in_season",
        "nationality",
        "club_id",
        "club_name",
        "competition_id",
        "competition_name",
        "market_value_eur",
        "valuation_date",
        "source_url",
    ]
    val_path = tmp_path / "processed" / "val.parquet"
    scored_path = tmp_path / "processed" / "scored.parquet"
    val_path.parent.mkdir(parents=True, exist_ok=True)
    df.select(val_cols).write_parquet(val_path)
    df.filter(pl.col("dataset_tier") == "full_performance").write_parquet(scored_path)

    gold_pq = tmp_path / "curated" / "top100_by_season.parquet"
    gold_csv = tmp_path / "curated" / "top100_by_season.csv"
    gold_meta = tmp_path / "curated" / "metadata.json"

    gold_df, metadata = build_and_export_gold(
        val_path,
        scored_path,
        gold_pq,
        gold_csv,
        gold_meta,
        expected_seasons_count=2,
        top_n=1,
    )

    assert gold_df.height == 2
    assert gold_pq.exists()
    assert gold_csv.exists()
    assert gold_meta.exists()

    persisted_meta = json.loads(gold_meta.read_text(encoding="utf-8"))
    assert persisted_meta["contract_version"] == CONTRACT_VERSION
    assert persisted_meta["validation"]["status"] == "passed"
    assert set(persisted_meta["default_position_weights"].keys()) == {"GK", "DEF", "MID", "FWD"}
    assert len(persisted_meta["artifacts"]["parquet_sha256"]) == 64
    assert len(persisted_meta["artifacts"]["csv_sha256"]) == 64
    assert len(persisted_meta["competition_tier_weights"]) == 4
    assert len(persisted_meta["nationality_overrides"]) == 2
