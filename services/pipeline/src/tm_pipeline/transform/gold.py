from __future__ import annotations

import hashlib
import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import polars as pl

from tm_pipeline.config import DEFAULT_POSITION_WEIGHTS, MacroPosition
from tm_pipeline.quality.checks import REQUIRED_GOLD_COLUMNS, validate_gold_dataset
from tm_pipeline.scoring.engine import SUBSCORE_COLUMNS
from tm_pipeline.transform.valuations import KNOWN_NATIONALITY_OVERRIDES

CONTRACT_VERSION = "1.1.0"

COMPETITION_TIER_WEIGHTS: list[dict[str, Any]] = [
    {
        "tier": "Tier 1A",
        "weight": 1.15,
        "competitions": "UEFA Champions League (CL), UEFA Super Cup (USC)",
    },
    {
        "tier": "Tier 1B",
        "weight": 1.00,
        "competitions": "Top 5 Ligas Europeias (GB1, ES1, IT1, L1, FR1)",
    },
    {
        "tier": "Tier 2",
        "weight": 0.88,
        "competitions": (
            "Europa League (EL), Conference League (UCOL), CLQ e ligas fortes "
            "(PO1, NL1, BRA1, BE1, TR1, ARG1, SA1, MLS1, MEX1)"
        ),
    },
    {
        "tier": "Tier 3",
        "weight": 0.78,
        "competitions": "Copas nacionais, supercopas e demais 1as divisoes oficiais",
    },
]

NATIONALITY_OVERRIDE_NOTES: dict[int, str] = {
    41982: "Radja Nainggolan",
    28021: "Samir Handanovic",
}


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 256), b""):
            digest.update(chunk)
    return digest.hexdigest()

PERFORMANCE_ATTACH_COLUMNS: tuple[str, ...] = (
    "has_performance_data",
    "matches_played",
    "minutes_played",
    "starts",
    "start_rate",
    "goals",
    "assists",
    "yellow_cards",
    "red_cards",
    "goals_per90",
    "assists_per90",
    "goal_contrib_per90",
    "cards_per90",
    "ppg",
    "competition_tier_weight",
    "goals_conceded",
    "goals_conceded_per90",
    "clean_sheets",
    "clean_sheet_rate",
    *SUBSCORE_COLUMNS,
    "performance_score",
)


def _atomic_write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.tmp")
    try:
        tmp.write_bytes(data)
        os.replace(tmp, path)
    except Exception:
        if tmp.exists():
            tmp.unlink()
        raise


def build_and_export_gold(
    valuations_parquet_path: Path,
    scored_parquet_path: Path,
    gold_parquet_path: Path,
    gold_csv_path: Path,
    gold_metadata_path: Path,
    *,
    reference_pool_parquet_path: Path | None = None,
    min_reference_minutes: int = 900,
    expected_seasons_count: int | None = None,
    top_n: int = 100,
    full_performance_start_year: int = 2017,
    position_weights: dict[MacroPosition, dict[str, float]] = DEFAULT_POSITION_WEIGHTS,
) -> tuple[pl.DataFrame, dict[str, Any]]:
    """Unifica valuation_only + full_performance, valida contratos e exporta Gold atomicamente."""
    if not valuations_parquet_path.exists():
        raise FileNotFoundError(
            f"Arquivo ausente: {valuations_parquet_path}. Execute `tm build-valuations` primeiro."
        )
    if not scored_parquet_path.exists():
        raise FileNotFoundError(
            f"Arquivo ausente: {scored_parquet_path}. Execute `tm build-performance` primeiro."
        )

    val_df = pl.read_parquet(valuations_parquet_path)
    scored_df = pl.read_parquet(scored_parquet_path).select(
        ["season", "player_id", *PERFORMANCE_ATTACH_COLUMNS]
    )

    gold_df = (
        val_df.join(scored_df, on=["season", "player_id"], how="left")
        .with_columns(
            pl.when(pl.col("dataset_tier") == "valuation_only")
            .then(pl.lit(False))
            .otherwise(pl.col("has_performance_data").fill_null(False))
            .alias("has_performance_data")
        )
        .select(list(REQUIRED_GOLD_COLUMNS))
        .sort(["season_start_year", "rank"])
    )

    validation_report = validate_gold_dataset(
        gold_df,
        expected_seasons_count=expected_seasons_count,
        top_n=top_n,
        full_performance_start_year=full_performance_start_year,
    )

    # Escrita atomica do Parquet e do CSV
    gold_parquet_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_parquet = gold_parquet_path.with_name(f"{gold_parquet_path.name}.tmp")
    tmp_csv = gold_csv_path.with_name(f"{gold_csv_path.name}.tmp")
    try:
        gold_df.write_parquet(tmp_parquet)
        gold_df.write_csv(tmp_csv)
        os.replace(tmp_parquet, gold_parquet_path)
        os.replace(tmp_csv, gold_csv_path)
    except Exception:
        for p in (tmp_parquet, tmp_csv):
            if p.exists():
                p.unlink()
        raise

    seasons_meta = (
        gold_df.group_by("season", "season_start_year", "cutoff_date", "dataset_tier")
        .agg(
            pl.len().alias("players_count"),
            pl.col("performance_score").is_not_null().sum().alias("scored_players_count"),
        )
        .sort("season_start_year")
        .to_dicts()
    )
    for item in seasons_meta:
        item["cutoff_date"] = str(item["cutoff_date"])

    reference_pool_rows: int | None = None
    if reference_pool_parquet_path is not None and reference_pool_parquet_path.exists():
        reference_pool_rows = pl.read_parquet(reference_pool_parquet_path).height

    nationality_overrides_audit = [
        {
            "player_id": pid,
            "player_name": NATIONALITY_OVERRIDE_NOTES.get(pid, str(pid)),
            "nationality": nat,
            "reason": "Ausente em country_of_citizenship e country_of_birth no snapshot base",
        }
        for pid, nat in sorted(KNOWN_NATIONALITY_OVERRIDES.items())
    ]

    metadata: dict[str, Any] = {
        "contract_version": CONTRACT_VERSION,
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "source": "100% Transfermarkt (transfermarkt-datasets)",
        "valuation_cutoff_rule": "Ultima avaliacao vigente ate 30/06",
        "top_n_per_season": top_n,
        "min_reference_minutes": min_reference_minutes,
        "reference_pool_rows": reference_pool_rows,
        "validation": validation_report,
        "default_position_weights": position_weights,
        "competition_tier_weights": COMPETITION_TIER_WEIGHTS,
        "nationality_overrides": nationality_overrides_audit,
        "subscore_columns": list(SUBSCORE_COLUMNS),
        "seasons": seasons_meta,
        "artifacts": {
            "parquet": str(gold_parquet_path),
            "parquet_sha256": _sha256_file(gold_parquet_path),
            "parquet_size_bytes": gold_parquet_path.stat().st_size,
            "csv": str(gold_csv_path),
            "csv_sha256": _sha256_file(gold_csv_path),
            "csv_size_bytes": gold_csv_path.stat().st_size,
        },
    }

    _atomic_write_bytes(
        gold_metadata_path,
        json.dumps(metadata, indent=2, ensure_ascii=False).encode("utf-8"),
    )

    return gold_df, metadata
