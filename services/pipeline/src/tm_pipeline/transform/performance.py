from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import duckdb
import polars as pl

from tm_pipeline.ingestion.dataset_loader import resolve_table_path

PERFORMANCE_TABLES: tuple[str, ...] = (
    "players",
    "competitions",
    "games",
    "appearances",
    "game_lineups",
)


def _copy_query_to_parquet(
    con: duckdb.DuckDBPyConnection,
    query: str,
    params: list[Any],
    dest_path: Path,
    temp_table_name: str,
) -> pl.DataFrame:
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = dest_path.with_name(f"{dest_path.name}.tmp")
    escaped_tmp = str(tmp_path).replace("'", "''")
    try:
        con.execute(f"CREATE OR REPLACE TEMP TABLE {temp_table_name} AS {query}", params)
        con.execute(f"COPY {temp_table_name} TO '{escaped_tmp}' (FORMAT PARQUET)")
        os.replace(tmp_path, dest_path)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink()
        raise
    return pl.read_parquet(dest_path)


def build_performance_features(
    dataset_dir: Path,
    valuations_parquet_path: Path,
    reference_output_path: Path,
    top100_output_path: Path,
    *,
    full_performance_start_year: int = 2017,
    last_season_start_year: int = 2025,
    min_reference_minutes: int = 900,
) -> tuple[pl.DataFrame, pl.DataFrame]:
    """Agrega rendimento 100% Transfermarkt (clubes oficiais) para pool de referencia e Top 100."""
    if not valuations_parquet_path.exists():
        raise FileNotFoundError(
            f"Parquet de valorizacao nao encontrado em {valuations_parquet_path}. "
            "Execute `tm build-valuations` primeiro."
        )

    resolved: dict[str, Path] = {}
    missing: list[str] = []
    for table in PERFORMANCE_TABLES:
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

    con = duckdb.connect(database=":memory:")
    try:
        for table, path in resolved.items():
            escaped = str(path).replace("'", "''")
            con.execute(
                f"CREATE OR REPLACE VIEW {table} AS SELECT * FROM read_csv_auto('{escaped}')"
            )

        val_escaped = str(valuations_parquet_path).replace("'", "''")
        con.execute(
            "CREATE OR REPLACE VIEW top100_valuations AS "
            f"SELECT * FROM read_parquet('{val_escaped}')"
        )

        p_cols = {row[0] for row in con.execute("DESCRIBE players").fetchall()}
        p_sub_pos_expr = (
            "NULLIF(TRIM(CAST(p.sub_position AS VARCHAR)), '')"
            if "sub_position" in p_cols
            else "NULL"
        )

        # Materializa estatisticas agregadas por (season_start_year, player_id)
        # apenas em competicoes oficiais por clube (exclui national_team_competition).
        con.execute(
            f"""
            CREATE TEMP TABLE player_season_stats AS
            WITH lineups_dedup AS (
                SELECT
                    CAST(game_id AS BIGINT) AS game_id,
                    CAST(player_id AS BIGINT) AS player_id,
                    MAX(
                        CASE
                            WHEN LOWER(TRIM(CAST(type AS VARCHAR))) = 'starting_lineup' THEN 1
                            ELSE 0
                        END
                    ) AS is_start
                FROM game_lineups
                GROUP BY CAST(game_id AS BIGINT), CAST(player_id AS BIGINT)
            ),
            club_appearances AS (
                SELECT
                    CAST(g.season AS INTEGER) AS season_start_year,
                    CAST(a.player_id AS BIGINT) AS player_id,
                    CAST(a.game_id AS BIGINT) AS game_id,
                    COALESCE(TRY_CAST(a.minutes_played AS INTEGER), 0) AS minutes_played,
                    COALESCE(TRY_CAST(a.goals AS INTEGER), 0) AS goals,
                    COALESCE(TRY_CAST(a.assists AS INTEGER), 0) AS assists,
                    COALESCE(TRY_CAST(a.yellow_cards AS INTEGER), 0) AS yellow_cards,
                    COALESCE(TRY_CAST(a.red_cards AS INTEGER), 0) AS red_cards,
                    COALESCE(ld.is_start, 0) AS is_start,
                    CASE
                        WHEN UPPER(TRIM(CAST(g.competition_id AS VARCHAR))) IN ('CL', 'USC')
                            THEN 1.15
                        WHEN UPPER(TRIM(CAST(g.competition_id AS VARCHAR))) IN (
                            'GB1', 'ES1', 'IT1', 'L1', 'FR1'
                        ) THEN 1.00
                        WHEN UPPER(TRIM(CAST(g.competition_id AS VARCHAR))) IN (
                            'EL', 'UCOL', 'CLQ', 'PO1', 'NL1', 'BRA1',
                            'BE1', 'TR1', 'ARG1', 'SA1', 'MLS1', 'MEX1'
                        ) THEN 0.88
                        ELSE 0.78
                    END AS comp_weight,
                    CASE
                        WHEN TRY_CAST(a.player_club_id AS BIGINT)
                             = TRY_CAST(g.home_club_id AS BIGINT)
                            THEN TRY_CAST(g.home_club_goals AS INTEGER)
                        WHEN TRY_CAST(a.player_club_id AS BIGINT)
                             = TRY_CAST(g.away_club_id AS BIGINT)
                            THEN TRY_CAST(g.away_club_goals AS INTEGER)
                        ELSE NULL
                    END AS team_goals,
                    CASE
                        WHEN TRY_CAST(a.player_club_id AS BIGINT)
                             = TRY_CAST(g.home_club_id AS BIGINT)
                            THEN TRY_CAST(g.away_club_goals AS INTEGER)
                        WHEN TRY_CAST(a.player_club_id AS BIGINT)
                             = TRY_CAST(g.away_club_id AS BIGINT)
                            THEN TRY_CAST(g.home_club_goals AS INTEGER)
                        ELSE NULL
                    END AS opp_goals
                FROM appearances a
                JOIN games g
                  ON CAST(a.game_id AS BIGINT) = CAST(g.game_id AS BIGINT)
                LEFT JOIN competitions c
                  ON CAST(g.competition_id AS VARCHAR) = CAST(c.competition_id AS VARCHAR)
                LEFT JOIN lineups_dedup ld
                  ON ld.game_id = CAST(a.game_id AS BIGINT)
                 AND ld.player_id = CAST(a.player_id AS BIGINT)
                WHERE COALESCE(LOWER(TRIM(CAST(c.type AS VARCHAR))), '')
                      != 'national_team_competition'
                  AND TRY_CAST(g.season AS INTEGER) BETWEEN ? AND ?
                  AND COALESCE(TRY_CAST(a.minutes_played AS INTEGER), 0) > 0
            ),
            aggregated AS (
                SELECT
                    ca.season_start_year,
                    ca.player_id,
                    CAST(COUNT(*) AS INTEGER) AS matches_played,
                    CAST(SUM(ca.minutes_played) AS INTEGER) AS minutes_played,
                    CAST(SUM(ca.is_start) AS INTEGER) AS starts,
                    CAST(SUM(ca.is_start) AS DOUBLE) / NULLIF(COUNT(*), 0) AS start_rate,
                    CAST(SUM(ca.goals) AS INTEGER) AS goals,
                    CAST(SUM(ca.assists) AS INTEGER) AS assists,
                    CAST(SUM(ca.yellow_cards) AS INTEGER) AS yellow_cards,
                    CAST(SUM(ca.red_cards) AS INTEGER) AS red_cards,
                    CAST(SUM(ca.goals) AS DOUBLE) * 90.0 / NULLIF(SUM(ca.minutes_played), 0)
                        AS goals_per90,
                    CAST(SUM(ca.assists) AS DOUBLE) * 90.0 / NULLIF(SUM(ca.minutes_played), 0)
                        AS assists_per90,
                    CAST(SUM(ca.goals + ca.assists) AS DOUBLE) * 90.0
                        / NULLIF(SUM(ca.minutes_played), 0) AS goal_contrib_per90,
                    CAST(SUM(ca.yellow_cards + 2 * ca.red_cards) AS DOUBLE) * 90.0
                        / NULLIF(SUM(ca.minutes_played), 0) AS cards_per90,
                    AVG(
                        CASE
                            WHEN ca.team_goals IS NULL OR ca.opp_goals IS NULL THEN NULL
                            WHEN ca.team_goals > ca.opp_goals THEN 3.0
                            WHEN ca.team_goals = ca.opp_goals THEN 1.0
                            ELSE 0.0
                        END
                    ) AS ppg,
                    SUM(ca.comp_weight * ca.minutes_played)
                        / NULLIF(SUM(ca.minutes_played), 0) AS competition_tier_weight,
                    CAST(
                        SUM(CASE WHEN ca.opp_goals IS NOT NULL THEN ca.opp_goals ELSE 0 END)
                        AS INTEGER
                    ) AS goals_conceded,
                    CAST(
                        SUM(CASE WHEN ca.opp_goals IS NOT NULL THEN ca.opp_goals ELSE 0 END)
                        AS DOUBLE
                    ) * 90.0
                        / NULLIF(
                            SUM(
                                CASE
                                    WHEN ca.opp_goals IS NOT NULL THEN ca.minutes_played
                                    ELSE 0
                                END
                            ),
                            0
                        ) AS goals_conceded_per90,
                    CAST(
                        SUM(CASE WHEN ca.opp_goals = 0 THEN 1 ELSE 0 END)
                        AS INTEGER
                    ) AS clean_sheets,
                    CAST(
                        SUM(CASE WHEN ca.opp_goals = 0 THEN 1 ELSE 0 END)
                        AS DOUBLE
                    ) / NULLIF(
                        SUM(CASE WHEN ca.opp_goals IS NOT NULL THEN 1 ELSE 0 END),
                        0
                    ) AS clean_sheet_rate
                FROM club_appearances ca
                GROUP BY ca.season_start_year, ca.player_id
            )
            SELECT
                agg.*,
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
                END AS macro_position
            FROM aggregated agg
            LEFT JOIN players p
              ON CAST(p.player_id AS BIGINT) = agg.player_id
            """,
            [full_performance_start_year, last_season_start_year],
        )

        ref_df = _copy_query_to_parquet(
            con,
            """
            SELECT *
            FROM player_season_stats
            WHERE macro_position IS NOT NULL
              AND minutes_played >= ?
            ORDER BY season_start_year ASC, macro_position ASC, minutes_played DESC
            """,
            [min_reference_minutes],
            reference_output_path,
            "ref_pool_out",
        )

        top100_perf_df = _copy_query_to_parquet(
            con,
            """
            SELECT
                v.*,
                COALESCE(s.matches_played, 0) AS matches_played,
                COALESCE(s.minutes_played, 0) AS minutes_played,
                COALESCE(s.starts, 0) AS starts,
                s.start_rate,
                COALESCE(s.goals, 0) AS goals,
                COALESCE(s.assists, 0) AS assists,
                COALESCE(s.yellow_cards, 0) AS yellow_cards,
                COALESCE(s.red_cards, 0) AS red_cards,
                s.goals_per90,
                s.assists_per90,
                s.goal_contrib_per90,
                s.cards_per90,
                s.ppg,
                s.competition_tier_weight,
                COALESCE(s.goals_conceded, 0) AS goals_conceded,
                s.goals_conceded_per90,
                COALESCE(s.clean_sheets, 0) AS clean_sheets,
                s.clean_sheet_rate,
                CASE WHEN COALESCE(s.minutes_played, 0) > 0 THEN TRUE ELSE FALSE END
                    AS has_performance_data
            FROM top100_valuations v
            LEFT JOIN player_season_stats s
              ON s.season_start_year = v.season_start_year
             AND s.player_id = v.player_id
            WHERE v.dataset_tier = 'full_performance'
            ORDER BY v.season_start_year ASC, v.rank ASC
            """,
            [],
            top100_output_path,
            "top100_perf_out",
        )
    finally:
        con.close()

    return ref_df, top100_perf_df
