from __future__ import annotations

import math
import os
from pathlib import Path
from typing import Any

import polars as pl

from tm_pipeline.config import DEFAULT_POSITION_WEIGHTS, MacroPosition

RATE_METRICS: tuple[str, ...] = (
    "goals_per90",
    "assists_per90",
    "goal_contrib_per90",
    "start_rate",
    "ppg",
    "competition_tier_weight",
    "goals_conceded_per90",
    "clean_sheet_rate",
    "cards_per90",
)

ALL_SCORED_METRICS: tuple[str, ...] = (*RATE_METRICS, "minutes_played")

SUBSCORE_COLUMNS: tuple[str, ...] = (
    "subscore_goals",
    "subscore_assists",
    "subscore_attack",
    "subscore_volume",
    "subscore_context",
    "subscore_goals_conceded",
    "subscore_clean_sheets",
    "subscore_defense",
    "subscore_discipline",
)


def normal_cdf(z: float) -> float:
    """CDF da distribuicao Normal Padrao Phi(z) em [0.0, 1.0]."""
    val = 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))
    return max(0.0, min(1.0, val))


def validate_position_weights(weights: dict[MacroPosition, dict[str, float]]) -> None:
    """Garante que todas as 4 macro-posicoes existam e somem 1.0."""
    expected_positions = {"GK", "DEF", "MID", "FWD"}
    if set(weights.keys()) != expected_positions:
        raise ValueError(f"Pesos devem cobrir exatamente {sorted(expected_positions)}.")
    for pos, pos_weights in weights.items():
        if any(w < 0 for w in pos_weights.values()):
            raise ValueError(f"Pesos negativos nao sao permitidos em {pos}.")
        total = sum(pos_weights.values())
        if not math.isclose(total, 1.0, abs_tol=1e-6):
            raise ValueError(f"Soma dos pesos de {pos} deve ser 1.0, obtido {total:.6f}.")


def _shrink_value(
    value: float | None,
    mean: float,
    minutes_played: int,
    min_reference_minutes: int,
) -> float:
    """Empirical Bayes: aproxima taxas de jogadores com baixa minutagem da media posicional."""
    if value is None or math.isnan(value):
        return mean
    if minutes_played >= min_reference_minutes or min_reference_minutes <= 0:
        return float(value)
    ratio = max(0.0, min(1.0, minutes_played / float(min_reference_minutes)))
    return ratio * float(value) + (1.0 - ratio) * mean


def _z_to_cdf(value: float, mean: float, std: float, *, invert: bool = False) -> float:
    if std <= 1e-12 or math.isnan(std):
        return 0.5
    z = (value - mean) / std
    if invert:
        z = -z
    return normal_cdf(z)


def compute_reference_stats(
    reference_df: pl.DataFrame,
) -> dict[tuple[int, str], dict[str, tuple[float, float]]]:
    """Calcula media e desvio-padrao por (season_start_year, macro_position) no pool."""
    stats: dict[tuple[int, str], dict[str, tuple[float, float]]] = {}
    if reference_df.is_empty():
        return stats

    agg_exprs: list[pl.Expr] = []
    for metric in ALL_SCORED_METRICS:
        agg_exprs.append(pl.col(metric).cast(pl.Float64).mean().alias(f"{metric}__mean"))
        agg_exprs.append(pl.col(metric).cast(pl.Float64).std(ddof=0).alias(f"{metric}__std"))

    grouped = reference_df.group_by("season_start_year", "macro_position").agg(agg_exprs)
    for row in grouped.to_dicts():
        key = (int(row["season_start_year"]), str(row["macro_position"]))
        metric_stats: dict[str, tuple[float, float]] = {}
        for metric in ALL_SCORED_METRICS:
            mean_val = row.get(f"{metric}__mean")
            std_val = row.get(f"{metric}__std")
            metric_stats[metric] = (
                0.0 if mean_val is None else float(mean_val),
                0.0 if std_val is None else float(std_val),
            )
        stats[key] = metric_stats

    return stats


def _compute_metric_cdf(
    row: dict[str, Any],
    group_stats: dict[str, tuple[float, float]],
    metric: str,
    minutes_played: int,
    min_reference_minutes: int,
    *,
    invert: bool = False,
    apply_shrink: bool = True,
) -> float:
    mean, std = group_stats[metric]
    raw_val = row.get(metric)
    if apply_shrink:
        effective = _shrink_value(raw_val, mean, minutes_played, min_reference_minutes)
    else:
        effective = mean if raw_val is None else float(raw_val)
    return _z_to_cdf(effective, mean, std, invert=invert)


def score_top100_performance(
    top100_perf_df: pl.DataFrame,
    reference_df: pl.DataFrame,
    output_parquet_path: Path | None = None,
    *,
    position_weights: dict[MacroPosition, dict[str, float]] = DEFAULT_POSITION_WEIGHTS,
    min_reference_minutes: int = 900,
) -> tuple[pl.DataFrame, dict[str, Any]]:
    """Calcula sub-scores e performance_score (0..1) calibrados pelo pool de referencia."""
    validate_position_weights(position_weights)
    ref_stats = compute_reference_stats(reference_df)

    subscore_lists: dict[str, list[float | None]] = {col: [] for col in SUBSCORE_COLUMNS}
    scores: list[float | None] = []

    for row in top100_perf_df.to_dicts():
        has_perf = bool(row.get("has_performance_data"))
        macro_pos = row.get("macro_position")
        season_year = int(row["season_start_year"])
        minutes_played = int(row.get("minutes_played") or 0)
        group_stats = ref_stats.get((season_year, str(macro_pos))) if macro_pos else None

        if not has_perf or minutes_played <= 0 or group_stats is None:
            for col in SUBSCORE_COLUMNS:
                subscore_lists[col].append(None)
            scores.append(None)
            continue

        sub_goals = _compute_metric_cdf(
            row, group_stats, "goals_per90", minutes_played, min_reference_minutes
        )
        sub_assists = _compute_metric_cdf(
            row, group_stats, "assists_per90", minutes_played, min_reference_minutes
        )
        sub_attack = _compute_metric_cdf(
            row, group_stats, "goal_contrib_per90", minutes_played, min_reference_minutes
        )

        sub_minutes = _compute_metric_cdf(
            row,
            group_stats,
            "minutes_played",
            minutes_played,
            min_reference_minutes,
            apply_shrink=False,
        )
        sub_starts = _compute_metric_cdf(
            row, group_stats, "start_rate", minutes_played, min_reference_minutes
        )
        sub_volume = 0.70 * sub_minutes + 0.30 * sub_starts

        sub_ppg = _compute_metric_cdf(
            row, group_stats, "ppg", minutes_played, min_reference_minutes
        )
        sub_tier = _compute_metric_cdf(
            row, group_stats, "competition_tier_weight", minutes_played, min_reference_minutes
        )
        sub_context = 0.50 * sub_ppg + 0.50 * sub_tier

        sub_gc = _compute_metric_cdf(
            row,
            group_stats,
            "goals_conceded_per90",
            minutes_played,
            min_reference_minutes,
            invert=True,
        )
        sub_cs = _compute_metric_cdf(
            row, group_stats, "clean_sheet_rate", minutes_played, min_reference_minutes
        )
        sub_defense = 0.50 * sub_gc + 0.50 * sub_cs

        sub_disc = _compute_metric_cdf(
            row,
            group_stats,
            "cards_per90",
            minutes_played,
            min_reference_minutes,
            invert=True,
        )

        row_subscores = {
            "goals": round(sub_goals, 6),
            "assists": round(sub_assists, 6),
            "attack": round(sub_attack, 6),
            "volume": round(sub_volume, 6),
            "context": round(sub_context, 6),
            "goals_conceded": round(sub_gc, 6),
            "clean_sheets": round(sub_cs, 6),
            "defense": round(sub_defense, 6),
            "discipline": round(sub_disc, 6),
        }

        for key, val in row_subscores.items():
            subscore_lists[f"subscore_{key}"].append(val)

        weights_for_pos = position_weights[macro_pos]  # type: ignore[index]
        weighted_score = sum(w * row_subscores[k] for k, w in weights_for_pos.items())
        scores.append(round(max(0.0, min(1.0, weighted_score)), 4))

    new_columns = [
        pl.Series(name=col, values=values, dtype=pl.Float64)
        for col, values in subscore_lists.items()
    ]
    new_columns.append(pl.Series(name="performance_score", values=scores, dtype=pl.Float64))
    scored_df = top100_perf_df.with_columns(new_columns)

    if output_parquet_path is not None:
        output_parquet_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = output_parquet_path.with_name(f"{output_parquet_path.name}.tmp")
        try:
            scored_df.write_parquet(tmp_path)
            os.replace(tmp_path, output_parquet_path)
        except Exception:
            if tmp_path.exists():
                tmp_path.unlink()
            raise

    scored_count = int(scored_df.filter(pl.col("performance_score").is_not_null()).height)
    missing_perf_count = scored_df.height - scored_count
    summary: dict[str, Any] = {
        "total_rows": scored_df.height,
        "scored_rows": scored_count,
        "missing_performance_rows": missing_perf_count,
        "reference_pool_rows": reference_df.height,
        "output_path": str(output_parquet_path) if output_parquet_path else None,
    }
    return scored_df, summary
