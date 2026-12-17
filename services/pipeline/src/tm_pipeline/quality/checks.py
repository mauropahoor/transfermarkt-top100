from __future__ import annotations

from typing import Any

import polars as pl

from tm_pipeline.scoring.engine import SUBSCORE_COLUMNS

REQUIRED_GOLD_COLUMNS: tuple[str, ...] = (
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


class DataContractViolation(Exception):
    """Lancada quando o dataset Gold viola qualquer regra bloqueante do contrato."""

    def __init__(self, violations: list[str]) -> None:
        self.violations = violations
        formatted = "\n  - ".join(violations)
        super().__init__(f"Violacoes do contrato de dados Gold:\n  - {formatted}")


def validate_gold_dataset(
    df: pl.DataFrame,
    *,
    expected_seasons_count: int | None = None,
    top_n: int = 100,
    full_performance_start_year: int = 2017,
) -> dict[str, Any]:
    """Executa bateria bloqueante de contratos de qualidade sobre o dataset Gold."""
    violations: list[str] = []

    missing_cols = [c for c in REQUIRED_GOLD_COLUMNS if c not in df.columns]
    if missing_cols:
        raise DataContractViolation([f"Colunas obrigatorias ausentes: {missing_cols}"])

    if df.is_empty():
        raise DataContractViolation(["Dataset Gold esta vazio."])

    seasons_counts = (
        df.group_by("season", "season_start_year")
        .agg(
            pl.len().alias("n"),
            pl.col("rank").min().alias("min_rank"),
            pl.col("rank").max().alias("max_rank"),
            pl.col("rank").n_unique().alias("unique_ranks"),
        )
        .sort("season_start_year")
        .to_dicts()
    )

    if expected_seasons_count is not None and len(seasons_counts) != expected_seasons_count:
        violations.append(
            f"Esperadas {expected_seasons_count} temporadas, encontradas {len(seasons_counts)}."
        )

    for row in seasons_counts:
        s = row["season"]
        if row["n"] != top_n:
            violations.append(
                f"Temporada {s}: esperados {top_n} registros, encontrados {row['n']}."
            )
        if row["min_rank"] != 1 or row["max_rank"] != top_n or row["unique_ranks"] != top_n:
            violations.append(
                f"Temporada {s}: ranks invalidos (min={row['min_rank']}, "
                f"max={row['max_rank']}, unicos={row['unique_ranks']})."
            )

    dup_count = df.height - df.select("season", "player_id").unique().height
    if dup_count > 0:
        violations.append(f"Encontradas {dup_count} duplicatas na chave (season, player_id).")

    after_cutoff = df.filter(pl.col("valuation_date") > pl.col("cutoff_date")).height
    if after_cutoff > 0:
        violations.append(f"{after_cutoff} registros possuem valuation_date > cutoff_date (30/06).")

    invalid_mv = df.filter(
        pl.col("market_value_eur").is_null() | (pl.col("market_value_eur") <= 0)
    ).height
    if invalid_mv > 0:
        violations.append(f"{invalid_mv} registros com market_value_eur nulo ou <= 0.")

    invalid_age = df.filter(
        pl.col("age_in_season").is_not_null()
        & ((pl.col("age_in_season") < 14) | (pl.col("age_in_season") > 50))
    ).height
    if invalid_age > 0:
        violations.append(f"{invalid_age} registros com age_in_season fora da faixa [14, 50].")

    invalid_pos = df.filter(
        ~pl.col("macro_position").is_in(["GK", "DEF", "MID", "FWD"])
    ).height
    if invalid_pos > 0:
        violations.append(f"{invalid_pos} registros com macro_position invalida ou nula.")

    missing_nat = df.filter(
        pl.col("nationality").is_null() | (pl.col("nationality").str.strip_chars() == "")
    )
    if missing_nat.height > 0:
        sample_ids = missing_nat.select("player_id", "player_name").unique().head(5).to_dicts()
        violations.append(
            f"{missing_nat.height} registros sem nationality preenchida (ex.: {sample_ids})."
        )

    # Regras de tier: valuation_only vs full_performance
    wrong_val_tier = df.filter(
        (pl.col("season_start_year") < full_performance_start_year)
        & (pl.col("dataset_tier") != "valuation_only")
    ).height
    wrong_perf_tier = df.filter(
        (pl.col("season_start_year") >= full_performance_start_year)
        & (pl.col("dataset_tier") != "full_performance")
    ).height
    if wrong_val_tier > 0 or wrong_perf_tier > 0:
        violations.append(
            "Inconsistencia em dataset_tier "
            f"(val_err={wrong_val_tier}, perf_err={wrong_perf_tier})."
        )

    val_only_scored = df.filter(
        (pl.col("dataset_tier") == "valuation_only") & pl.col("performance_score").is_not_null()
    ).height
    if val_only_scored > 0:
        violations.append(
            f"{val_only_scored} registros em valuation_only possuem performance_score nao nulo."
        )

    perf_tier = df.filter(pl.col("dataset_tier") == "full_performance")
    perf_missing_score = perf_tier.filter(
        pl.col("has_performance_data") & pl.col("performance_score").is_null()
    ).height
    if perf_missing_score > 0:
        violations.append(
            f"{perf_missing_score} registros em full_performance com minutos mas sem score."
        )

    perf_unexpected_score = perf_tier.filter(
        (~pl.col("has_performance_data")) & pl.col("performance_score").is_not_null()
    ).height
    if perf_unexpected_score > 0:
        violations.append(
            f"{perf_unexpected_score} registros sem minutos possuem performance_score preenchido."
        )

    out_of_bounds_score = perf_tier.filter(
        pl.col("performance_score").is_not_null()
        & ((pl.col("performance_score") < 0.0) | (pl.col("performance_score") > 1.0))
    ).height
    if out_of_bounds_score > 0:
        violations.append(
            f"{out_of_bounds_score} registros com performance_score fora do intervalo [0, 1]."
        )

    for col in SUBSCORE_COLUMNS:
        bad_sub = perf_tier.filter(
            pl.col(col).is_not_null() & ((pl.col(col) < 0.0) | (pl.col(col) > 1.0))
        ).height
        if bad_sub > 0:
            violations.append(f"{bad_sub} registros com {col} fora de [0, 1].")

    if violations:
        raise DataContractViolation(violations)

    return {
        "status": "passed",
        "total_rows": df.height,
        "seasons_count": len(seasons_counts),
        "valuation_only_rows": int(df.filter(pl.col("dataset_tier") == "valuation_only").height),
        "full_performance_rows": int(perf_tier.height),
        "scored_rows": int(perf_tier.filter(pl.col("performance_score").is_not_null()).height),
        "unscored_in_full_performance": int(
            perf_tier.filter(pl.col("performance_score").is_null()).height
        ),
    }
