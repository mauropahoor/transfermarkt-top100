from __future__ import annotations

import os
from datetime import date
from pathlib import Path
from typing import Any

import duckdb
import polars as pl

from tm_pipeline.ingestion.dataset_loader import resolve_table_path

VALUATION_TABLES: tuple[str, ...] = (
    "players",
    "clubs",
    "competitions",
    "player_valuations",
)

# Correcoes pontuais para atletas sem country_of_citizenship/birth no snapshot base
KNOWN_NATIONALITY_OVERRIDES: dict[int, str] = {
    41982: "Belgium",  # Radja Nainggolan
    28021: "Slovenia",  # Samir Handanovic
}


def _season_label(start_year: int) -> str:
    return f"{start_year}/{str(start_year + 1)[-2:]}"


def build_top100_valuations(
    dataset_dir: Path,
    output_parquet_path: Path,
    *,
    first_season_start_year: int = 2010,
    last_season_start_year: int = 2025,
    full_performance_start_year: int = 2017,
    top_n: int = 100,
    cutoff_month: int = 6,
    cutoff_day: int = 30,
) -> tuple[pl.DataFrame, dict[str, Any]]:
    """Gera o ranking Top N por temporada com corte na ultima avaliacao vigente ate 30/06."""
    resolved: dict[str, Path] = {}
    missing: list[str] = []
    for table in VALUATION_TABLES:
        path = resolve_table_path(dataset_dir, table)
        if path is None:
            missing.append(table)
        else:
            resolved[table] = path

    if missing:
        raise FileNotFoundError(
            f"Tabelas ausentes em {dataset_dir}: {', '.join(missing)}. "
            "Execute `tm ingest-base` primeiro."
        )

    seasons_rows = [
        (
            _season_label(year),
            year,
            date(year, 7, 1),
            date(year + 1, cutoff_month, cutoff_day),
            "valuation_only" if year < full_performance_start_year else "full_performance",
        )
        for year in range(first_season_start_year, last_season_start_year + 1)
    ]

    con = duckdb.connect(database=":memory:")
    try:
        for table, path in resolved.items():
            escaped = str(path).replace("'", "''")
            con.execute(
                f"CREATE OR REPLACE VIEW {table} AS SELECT * FROM read_csv_auto('{escaped}')"
            )

        con.execute(
            """
            CREATE TEMP TABLE target_seasons (
                season VARCHAR,
                season_start_year INTEGER,
                window_start DATE,
                cutoff_date DATE,
                dataset_tier VARCHAR
            )
            """
        )
        con.executemany(
            "INSERT INTO target_seasons VALUES (?, ?, ?, ?, ?)",
            seasons_rows,
        )

        # Inspeciona colunas opcionais em player_valuations e players para manter compatibilidade
        pv_cols = {row[0] for row in con.execute("DESCRIBE player_valuations").fetchall()}
        p_cols = {row[0] for row in con.execute("DESCRIBE players").fetchall()}

        pv_club_name_expr = (
            "NULLIF(TRIM(CAST(pv.current_club_name AS VARCHAR)), '')"
            if "current_club_name" in pv_cols
            else "NULL"
        )
        pv_comp_expr = (
            "NULLIF(TRIM(CAST(pv.player_club_domestic_competition_id AS VARCHAR)), '')"
            if "player_club_domestic_competition_id" in pv_cols
            else "NULL"
        )
        p_sub_pos_expr = (
            "NULLIF(TRIM(CAST(p.sub_position AS VARCHAR)), '')"
            if "sub_position" in p_cols
            else "NULL"
        )
        p_birth_country_expr = (
            "NULLIF(TRIM(CAST(p.country_of_birth AS VARCHAR)), '')"
            if "country_of_birth" in p_cols
            else "NULL"
        )
        p_url_expr = (
            "NULLIF(TRIM(CAST(p.url AS VARCHAR)), '')" if "url" in p_cols else "NULL"
        )

        con.execute(
            """
            CREATE TEMP TABLE nationality_overrides (
                player_id BIGINT,
                nationality VARCHAR
            )
            """
        )
        con.executemany(
            "INSERT INTO nationality_overrides VALUES (?, ?)",
            list(KNOWN_NATIONALITY_OVERRIDES.items()),
        )

        query = f"""
        WITH latest_valuation AS (
            SELECT
                s.season,
                s.season_start_year,
                s.cutoff_date,
                s.dataset_tier,
                CAST(pv.player_id AS BIGINT) AS player_id,
                TRY_CAST(pv.date AS DATE) AS valuation_date,
                TRY_CAST(pv.market_value_in_eur AS BIGINT) AS market_value_eur,
                TRY_CAST(pv.current_club_id AS BIGINT) AS club_id,
                {pv_club_name_expr} AS pv_club_name,
                {pv_comp_expr} AS pv_comp_id,
                ROW_NUMBER() OVER (
                    PARTITION BY s.season, CAST(pv.player_id AS BIGINT)
                    ORDER BY
                        TRY_CAST(pv.date AS DATE) DESC,
                        TRY_CAST(pv.market_value_in_eur AS BIGINT) DESC
                ) AS rn_val
            FROM target_seasons s
            JOIN player_valuations pv
              ON TRY_CAST(pv.date AS DATE) BETWEEN s.window_start AND s.cutoff_date
            WHERE TRY_CAST(pv.market_value_in_eur AS BIGINT) > 0
        ),
        enriched AS (
            SELECT
                lv.season,
                lv.season_start_year,
                lv.cutoff_date,
                lv.dataset_tier,
                lv.player_id,
                COALESCE(NULLIF(TRIM(CAST(p.name AS VARCHAR)), ''), 'Unknown') AS player_name,
                NULLIF(TRIM(CAST(p.position AS VARCHAR)), '') AS position,
                {p_sub_pos_expr} AS sub_position,
                CASE
                    WHEN LOWER(TRIM(CAST(p.position AS VARCHAR))) = 'goalkeeper' THEN 'GK'
                    WHEN LOWER(TRIM(CAST(p.position AS VARCHAR))) = 'defender' THEN 'DEF'
                    WHEN LOWER(TRIM(CAST(p.position AS VARCHAR))) = 'midfield' THEN 'MID'
                    WHEN LOWER(TRIM(CAST(p.position AS VARCHAR))) = 'attack' THEN 'FWD'
                    WHEN LOWER(TRIM(COALESCE({p_sub_pos_expr}, ''))) = 'goalkeeper' THEN 'GK'
                    WHEN LOWER(TRIM(COALESCE({p_sub_pos_expr}, ''))) IN (
                        'centre-back', 'left-back', 'right-back'
                    ) THEN 'DEF'
                    WHEN LOWER(TRIM(COALESCE({p_sub_pos_expr}, ''))) IN (
                        'defensive midfield', 'central midfield',
                        'attacking midfield', 'left midfield', 'right midfield'
                    ) THEN 'MID'
                    WHEN LOWER(TRIM(COALESCE({p_sub_pos_expr}, ''))) IN (
                        'left winger', 'right winger', 'second striker', 'centre-forward'
                    ) THEN 'FWD'
                    ELSE NULL
                END AS macro_position,
                TRY_CAST(p.date_of_birth AS DATE) AS birth_date,
                CASE
                    WHEN TRY_CAST(p.date_of_birth AS DATE) IS NULL THEN NULL
                    ELSE CAST(
                        DATE_DIFF('year', TRY_CAST(p.date_of_birth AS DATE), lv.cutoff_date)
                        - CASE
                            WHEN MONTH(lv.cutoff_date) < MONTH(TRY_CAST(p.date_of_birth AS DATE))
                              OR (
                                MONTH(lv.cutoff_date) = MONTH(TRY_CAST(p.date_of_birth AS DATE))
                                AND DAY(lv.cutoff_date) < DAY(TRY_CAST(p.date_of_birth AS DATE))
                              )
                            THEN 1
                            ELSE 0
                          END
                    AS INTEGER)
                END AS age_in_season,
                COALESCE(
                    NULLIF(TRIM(CAST(p.country_of_citizenship AS VARCHAR)), ''),
                    {p_birth_country_expr},
                    no.nationality
                ) AS nationality,
                lv.club_id,
                COALESCE(
                    lv.pv_club_name,
                    NULLIF(TRIM(CAST(c.name AS VARCHAR)), '')
                ) AS club_name,
                COALESCE(
                    lv.pv_comp_id,
                    NULLIF(TRIM(CAST(c.domestic_competition_id AS VARCHAR)), '')
                ) AS competition_id,
                NULLIF(TRIM(CAST(comp.name AS VARCHAR)), '') AS competition_name,
                lv.market_value_eur,
                lv.valuation_date,
                {p_url_expr} AS source_url
            FROM latest_valuation lv
            LEFT JOIN players p
              ON CAST(p.player_id AS BIGINT) = lv.player_id
            LEFT JOIN nationality_overrides no
              ON no.player_id = lv.player_id
            LEFT JOIN clubs c
              ON CAST(c.club_id AS BIGINT) = lv.club_id
            LEFT JOIN competitions comp
              ON CAST(comp.competition_id AS VARCHAR) = COALESCE(
                  lv.pv_comp_id,
                  NULLIF(TRIM(CAST(c.domestic_competition_id AS VARCHAR)), '')
              )
            WHERE lv.rn_val = 1
        ),
        ranked AS (
            SELECT
                season,
                season_start_year,
                cutoff_date,
                dataset_tier,
                CAST(
                    ROW_NUMBER() OVER (
                        PARTITION BY season
                        ORDER BY market_value_eur DESC, valuation_date DESC, player_id ASC
                    ) AS INTEGER
                ) AS rank,
                player_id,
                player_name,
                position,
                sub_position,
                macro_position,
                birth_date,
                age_in_season,
                nationality,
                club_id,
                club_name,
                competition_id,
                competition_name,
                market_value_eur,
                valuation_date,
                source_url
            FROM enriched
        )
        SELECT *
        FROM ranked
        WHERE rank <= ?
        ORDER BY season_start_year ASC, rank ASC
        """

        output_parquet_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = output_parquet_path.with_name(f"{output_parquet_path.name}.tmp")
        escaped_tmp = str(tmp_path).replace("'", "''")
        try:
            con.execute("CREATE TEMP TABLE top100_result AS " + query, [top_n])
            con.execute(f"COPY top100_result TO '{escaped_tmp}' (FORMAT PARQUET)")
            os.replace(tmp_path, output_parquet_path)
        except Exception:
            if tmp_path.exists():
                tmp_path.unlink()
            raise
    finally:
        con.close()

    df = pl.read_parquet(output_parquet_path)

    per_season_counts = (
        df.group_by("season", "season_start_year", "dataset_tier")
        .agg(
            pl.len().alias("players_count"),
            pl.col("market_value_eur").max().alias("max_value_eur"),
            pl.col("market_value_eur").min().alias("min_value_eur"),
            pl.col("age_in_season").mean().round(2).alias("avg_age"),
            pl.col("macro_position").is_null().sum().alias("missing_macro_position"),
        )
        .sort("season_start_year")
        .to_dicts()
    )

    summary = {
        "total_rows": df.height,
        "seasons_count": len(per_season_counts),
        "output_path": str(output_parquet_path),
        "per_season": per_season_counts,
    }
    return df, summary
