from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import duckdb
from fastapi import HTTPException

from tm_api.config import get_settings

ALLOWED_SORT_COLUMNS: dict[str, str] = {
    "rank": "rank",
    "market_value_eur": "market_value_eur",
    "performance_score": "performance_score",
    "age_in_season": "age_in_season",
    "goals": "goals",
    "assists": "assists",
    "minutes_played": "minutes_played",
}


def normalize_season(raw_season: str) -> str:
    """Aceita tanto '2023-24' (URL-friendly) quanto '2023/24'."""
    cleaned = raw_season.strip()
    if "-" in cleaned and "/" not in cleaned:
        return cleaned.replace("-", "/", 1)
    return cleaned


def season_to_slug(season: str) -> str:
    return season.replace("/", "-")


def _require_parquet_path() -> Path:
    path = get_settings().gold_parquet_path
    if not path.exists():
        raise HTTPException(
            status_code=503,
            detail=(
                "Dataset Gold ainda nao foi publicado em /app/data/curated. "
                "Execute `docker compose --profile etl run --rm pipeline tm run-all`."
            ),
        )
    return path


def load_metadata() -> dict[str, Any]:
    path = get_settings().gold_metadata_path
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def _query_dicts(sql: str, params: list[Any] | None = None) -> list[dict[str, Any]]:
    con = duckdb.connect(database=":memory:")
    try:
        cursor = con.execute(sql, params or [])
        columns = [desc[0] for desc in cursor.description]
        return [dict(zip(columns, row, strict=True)) for row in cursor.fetchall()]
    finally:
        con.close()


def get_dataset_row_count() -> int | None:
    path = get_settings().gold_parquet_path
    if not path.exists():
        return None
    rows = _query_dicts("SELECT COUNT(*) AS n FROM read_parquet(?)", [str(path)])
    return int(rows[0]["n"]) if rows else 0


def list_seasons() -> list[dict[str, Any]]:
    path = _require_parquet_path()
    rows = _query_dicts(
        """
        SELECT
            season,
            season_start_year,
            MIN(cutoff_date) AS cutoff_date,
            ANY_VALUE(dataset_tier) AS dataset_tier,
            CAST(COUNT(*) AS INTEGER) AS players_count,
            CAST(COUNT(performance_score) AS INTEGER) AS scored_players_count,
            CAST(SUM(market_value_eur) AS BIGINT) AS total_market_value_eur,
            ROUND(AVG(market_value_eur), 2) AS avg_market_value_eur,
            ROUND(MEDIAN(market_value_eur), 2) AS median_market_value_eur,
            CAST(MAX(market_value_eur) AS BIGINT) AS max_market_value_eur,
            ROUND(AVG(age_in_season), 2) AS avg_age
        FROM read_parquet(?)
        GROUP BY season, season_start_year
        ORDER BY season_start_year ASC
        """,
        [str(path)],
    )
    for row in rows:
        row["season_slug"] = season_to_slug(row["season"])
    return rows


def get_season_top100(
    raw_season: str,
    *,
    macro_position: str | None = None,
    nationality: str | None = None,
    club: str | None = None,
    competition: str | None = None,
    min_age: int | None = None,
    max_age: int | None = None,
    sort_by: str = "rank",
    sort_order: str = "asc",
    limit: int = 100,
) -> dict[str, Any]:
    path = _require_parquet_path()
    season = normalize_season(raw_season)

    exists = _query_dicts(
        "SELECT ANY_VALUE(dataset_tier) AS tier, COUNT(*) AS n "
        "FROM read_parquet(?) WHERE season = ?",
        [str(path), season],
    )
    if not exists or int(exists[0]["n"]) == 0:
        raise HTTPException(status_code=404, detail=f"Temporada '{season}' nao encontrada.")

    if sort_by not in ALLOWED_SORT_COLUMNS:
        allowed = ", ".join(sorted(ALLOWED_SORT_COLUMNS.keys()))
        raise HTTPException(
            status_code=422,
            detail=f"sort_by invalido: '{sort_by}'. Opcoes: {allowed}.",
        )
    direction = "DESC" if sort_order.lower() == "desc" else "ASC"
    sort_col = ALLOWED_SORT_COLUMNS[sort_by]

    conditions = ["season = ?"]
    params: list[Any] = [str(path), season]

    if macro_position:
        conditions.append("macro_position = ?")
        params.append(macro_position.upper())
    if nationality:
        conditions.append("LOWER(nationality) = LOWER(?)")
        params.append(nationality.strip())
    if club:
        conditions.append("LOWER(club_name) LIKE LOWER(?)")
        params.append(f"%{club.strip()}%")
    if competition:
        conditions.append("LOWER(competition_name) LIKE LOWER(?)")
        params.append(f"%{competition.strip()}%")
    if min_age is not None:
        conditions.append("age_in_season >= ?")
        params.append(min_age)
    if max_age is not None:
        conditions.append("age_in_season <= ?")
        params.append(max_age)

    where_sql = " AND ".join(conditions)
    params.append(limit)

    players = _query_dicts(
        f"""
        SELECT *
        FROM read_parquet(?)
        WHERE {where_sql}
        ORDER BY {sort_col} {direction} NULLS LAST, rank ASC
        LIMIT ?
        """,
        params,
    )

    return {
        "season": season,
        "season_slug": season_to_slug(season),
        "dataset_tier": exists[0]["tier"],
        "total_returned": len(players),
        "players": players,
    }


def search_players(query: str, *, limit: int = 25) -> list[dict[str, Any]]:
    path = _require_parquet_path()
    cleaned = query.strip()
    if len(cleaned) < 2:
        raise HTTPException(
            status_code=422,
            detail="Parametro 'q' deve ter pelo menos 2 caracteres.",
        )

    return _query_dicts(
        """
        SELECT
            player_id,
            ARG_MAX(player_name, season_start_year) AS player_name,
            ARG_MAX(macro_position, season_start_year) AS macro_position,
            ARG_MAX(nationality, season_start_year) AS nationality,
            CAST(COUNT(*) AS INTEGER) AS appearances_in_top100,
            ARG_MIN(season, season_start_year) AS first_season,
            ARG_MAX(season, season_start_year) AS last_season,
            CAST(MAX(market_value_eur) AS BIGINT) AS peak_market_value_eur,
            ARG_MAX(club_name, season_start_year) AS latest_club_name
        FROM read_parquet(?)
        WHERE LOWER(player_name) LIKE LOWER(?)
        GROUP BY player_id
        ORDER BY peak_market_value_eur DESC, appearances_in_top100 DESC, player_name ASC
        LIMIT ?
        """,
        [str(path), f"%{cleaned}%", limit],
    )


def get_player_history(player_id: int) -> dict[str, Any]:
    path = _require_parquet_path()
    rows = _query_dicts(
        """
        SELECT *
        FROM read_parquet(?)
        WHERE player_id = ?
        ORDER BY season_start_year ASC
        """,
        [str(path), player_id],
    )
    if not rows:
        raise HTTPException(
            status_code=404,
            detail=f"Jogador player_id={player_id} nao encontrado no Top 100.",
        )

    latest = rows[-1]
    peak_mv = max(int(r["market_value_eur"]) for r in rows)
    return {
        "player_id": player_id,
        "player_name": latest["player_name"],
        "macro_position": latest["macro_position"],
        "nationality": latest["nationality"],
        "birth_date": latest["birth_date"],
        "appearances_in_top100": len(rows),
        "peak_market_value_eur": peak_mv,
        "seasons": rows,
    }


def get_filter_options() -> dict[str, Any]:
    path = _require_parquet_path()
    seasons_rows = _query_dicts(
        "SELECT DISTINCT season, season_start_year FROM read_parquet(?) "
        "ORDER BY season_start_year ASC",
        [str(path)],
    )
    seasons = [r["season"] for r in seasons_rows]

    def _distinct(col: str) -> list[str]:
        rows = _query_dicts(
            f"SELECT DISTINCT {col} AS val FROM read_parquet(?) "
            f"WHERE {col} IS NOT NULL ORDER BY val ASC",
            [str(path)],
        )
        return [str(r["val"]) for r in rows]

    return {
        "seasons": seasons,
        "season_slugs": [season_to_slug(s) for s in seasons],
        "macro_positions": ["GK", "DEF", "MID", "FWD"],
        "nationalities": _distinct("nationality"),
        "clubs": _distinct("club_name"),
        "competitions": _distinct("competition_name"),
    }


def get_analytics_summary() -> dict[str, Any]:
    path = _require_parquet_path()
    meta = load_metadata()
    seasons = list_seasons()

    top_nationalities = _query_dicts(
        """
        SELECT
            nationality AS label,
            CAST(COUNT(*) AS INTEGER) AS count,
            ROUND(AVG(market_value_eur), 2) AS avg_market_value_eur
        FROM read_parquet(?)
        WHERE nationality IS NOT NULL
        GROUP BY nationality
        ORDER BY count DESC, avg_market_value_eur DESC
        LIMIT 15
        """,
        [str(path)],
    )
    top_clubs = _query_dicts(
        """
        SELECT
            club_name AS label,
            CAST(COUNT(*) AS INTEGER) AS count,
            ROUND(AVG(market_value_eur), 2) AS avg_market_value_eur
        FROM read_parquet(?)
        WHERE club_name IS NOT NULL
        GROUP BY club_name
        ORDER BY count DESC, avg_market_value_eur DESC
        LIMIT 15
        """,
        [str(path)],
    )
    macro_positions = _query_dicts(
        """
        SELECT
            macro_position AS label,
            CAST(COUNT(*) AS INTEGER) AS count,
            ROUND(AVG(market_value_eur), 2) AS avg_market_value_eur
        FROM read_parquet(?)
        WHERE macro_position IS NOT NULL
        GROUP BY macro_position
        ORDER BY count DESC
        """,
        [str(path)],
    )

    total_rows = sum(int(s["players_count"]) for s in seasons)
    return {
        "contract_version": meta.get("contract_version"),
        "generated_at_utc": meta.get("generated_at_utc"),
        "total_rows": total_rows,
        "seasons_count": len(seasons),
        "seasons": seasons,
        "top_nationalities": top_nationalities,
        "top_clubs": top_clubs,
        "macro_positions": macro_positions,
    }


def simulate_performance_score(
    raw_season: str,
    macro_position: str,
    weights: dict[str, float],
) -> dict[str, Any]:
    path = _require_parquet_path()
    meta = load_metadata()
    season = normalize_season(raw_season)

    allowed_subscores = {
        col.removeprefix("subscore_") for col in meta.get("subscore_columns", [])
    }
    if not allowed_subscores:
        allowed_subscores = {
            "goals",
            "assists",
            "attack",
            "volume",
            "context",
            "goals_conceded",
            "clean_sheets",
            "defense",
            "discipline",
        }

    invalid_keys = [k for k in weights if k not in allowed_subscores]
    if invalid_keys:
        raise HTTPException(
            status_code=422,
            detail=(
                f"Componentes de peso invalidos: {invalid_keys}. "
                f"Validos: {sorted(allowed_subscores)}."
            ),
        )

    rows = _query_dicts(
        """
        SELECT *
        FROM read_parquet(?)
        WHERE season = ?
          AND macro_position = ?
          AND dataset_tier = 'full_performance'
          AND performance_score IS NOT NULL
        ORDER BY performance_score DESC, market_value_eur DESC
        """,
        [str(path), season, macro_position],
    )
    if not rows:
        raise HTTPException(
            status_code=404,
            detail=(
                f"Sem jogadores com performance_score para season='{season}' "
                f"e macro_position='{macro_position}'."
            ),
        )

    # Ranking original dentro da macro-posicao
    enriched: list[dict[str, Any]] = []
    for idx, row in enumerate(rows, start=1):
        sim_score = sum(
            weight * float(row[f"subscore_{key}"])
            for key, weight in weights.items()
            if row.get(f"subscore_{key}") is not None
        )
        sim_score = round(max(0.0, min(1.0, sim_score)), 4)
        orig_score = round(float(row["performance_score"]), 4)
        enriched.append(
            {
                "player_id": int(row["player_id"]),
                "player_name": row["player_name"],
                "club_name": row["club_name"],
                "nationality": row["nationality"],
                "age_in_season": row["age_in_season"],
                "market_value_eur": int(row["market_value_eur"]),
                "minutes_played": row["minutes_played"],
                "goals": row["goals"],
                "assists": row["assists"],
                "original_score": orig_score,
                "simulated_score": sim_score,
                "score_delta": round(sim_score - orig_score, 4),
                "original_pos_rank": idx,
            }
        )

    enriched.sort(key=lambda r: (-r["simulated_score"], -r["market_value_eur"], r["player_id"]))
    for sim_idx, item in enumerate(enriched, start=1):
        item["simulated_pos_rank"] = sim_idx
        item["rank_delta"] = item["original_pos_rank"] - sim_idx

    return {
        "season": season,
        "macro_position": macro_position,
        "applied_weights": weights,
        "total_players": len(enriched),
        "players": enriched,
    }


def get_audit_report() -> dict[str, Any]:
    """Retorna relatorio completo de proveniencia, integridade e excecoes do contrato Gold."""
    path = _require_parquet_path()
    meta = load_metadata()
    artifacts = meta.get("artifacts", {})

    stats = _query_dicts(
        """
        SELECT
            CAST(COUNT(*) AS INTEGER) AS total_rows,
            CAST(COUNT(DISTINCT season) AS INTEGER) AS seasons_count,
            CAST(COUNT(*) - COUNT(DISTINCT (season, player_id)) AS INTEGER) AS duplicate_keys,
            CAST(SUM(CASE WHEN valuation_date > cutoff_date THEN 1 ELSE 0 END) AS INTEGER)
                AS after_cutoff_count,
            CAST(SUM(CASE WHEN nationality IS NULL OR TRIM(nationality) = '' THEN 1 ELSE 0 END)
                AS INTEGER) AS missing_nationality_count,
            CAST(SUM(CASE WHEN macro_position NOT IN ('GK', 'DEF', 'MID', 'FWD')
                OR macro_position IS NULL THEN 1 ELSE 0 END) AS INTEGER) AS missing_position_count,
            CAST(SUM(CASE WHEN dataset_tier = 'valuation_only' THEN 1 ELSE 0 END) AS INTEGER)
                AS valuation_only_rows,
            CAST(SUM(CASE WHEN dataset_tier = 'full_performance' THEN 1 ELSE 0 END) AS INTEGER)
                AS full_performance_rows,
            CAST(SUM(CASE WHEN dataset_tier = 'full_performance'
                AND performance_score IS NOT NULL THEN 1 ELSE 0 END) AS INTEGER) AS scored_rows,
            CAST(SUM(CASE WHEN dataset_tier = 'full_performance'
                AND performance_score IS NULL THEN 1 ELSE 0 END) AS INTEGER)
                AS unscored_in_full_performance,
            CAST(SUM(CASE WHEN dataset_tier = 'valuation_only'
                AND performance_score IS NOT NULL THEN 1 ELSE 0 END) AS INTEGER)
                AS leaked_val_only_scores,
            CAST(SUM(CASE WHEN performance_score IS NOT NULL
                AND (performance_score < 0.0 OR performance_score > 1.0) THEN 1 ELSE 0 END)
                AS INTEGER) AS out_of_range_scores
        FROM read_parquet(?)
        """,
        [str(path)],
    )[0]

    per_season_bad = _query_dicts(
        """
        SELECT season, CAST(COUNT(*) AS INTEGER) AS n
        FROM read_parquet(?)
        GROUP BY season
        HAVING COUNT(*) != ?
        """,
        [str(path), int(meta.get("top_n_per_season", 100))],
    )

    unscored_players = _query_dicts(
        """
        SELECT
            season,
            season_start_year,
            rank,
            player_id,
            player_name,
            macro_position,
            nationality,
            club_name,
            market_value_eur,
            valuation_date,
            source_url
        FROM read_parquet(?)
        WHERE dataset_tier = 'full_performance'
          AND performance_score IS NULL
        ORDER BY season_start_year ASC, rank ASC
        """,
        [str(path)],
    )

    top_n = int(meta.get("top_n_per_season", 100))
    checks = [
        {
            "check_name": f"Exatamente {top_n} jogadores por temporada",
            "passed": len(per_season_bad) == 0,
            "detail": (
                f"{stats['seasons_count']} temporadas com {top_n} registros exatos cada "
                f"({stats['total_rows']:,d} total)"
                if len(per_season_bad) == 0
                else f"Temporadas fora do padrao: {per_season_bad}"
            ),
        },
        {
            "check_name": "Zero duplicatas na chave (season, player_id)",
            "passed": stats["duplicate_keys"] == 0,
            "detail": f"{stats['duplicate_keys']} duplicatas encontradas",
        },
        {
            "check_name": "100% das avaliacoes respeitam corte <= 30/06",
            "passed": stats["after_cutoff_count"] == 0,
            "detail": f"{stats['after_cutoff_count']} avaliacoes apos a data de corte",
        },
        {
            "check_name": "100% dos registros com nacionalidade preenchida",
            "passed": stats["missing_nationality_count"] == 0,
            "detail": f"{stats['missing_nationality_count']} registros sem nacionalidade",
        },
        {
            "check_name": "100% dos registros com macro-posicao valida (GK/DEF/MID/FWD)",
            "passed": stats["missing_position_count"] == 0,
            "detail": f"{stats['missing_position_count']} registros sem macro-posicao",
        },
        {
            "check_name": "performance_score nulo em valuation_only e dentro de [0, 1] em 2017/18+",
            "passed": stats["leaked_val_only_scores"] == 0 and stats["out_of_range_scores"] == 0,
            "detail": (
                f"vazamentos={stats['leaked_val_only_scores']}, "
                f"fora_de_faixa={stats['out_of_range_scores']}"
            ),
        },
    ]

    return {
        "contract_version": meta.get("contract_version"),
        "generated_at_utc": meta.get("generated_at_utc"),
        "source": meta.get("source"),
        "valuation_cutoff_rule": meta.get("valuation_cutoff_rule"),
        "min_reference_minutes": meta.get("min_reference_minutes"),
        "reference_pool_rows": meta.get("reference_pool_rows"),
        "parquet_sha256": artifacts.get("parquet_sha256"),
        "csv_sha256": artifacts.get("csv_sha256"),
        "parquet_size_bytes": artifacts.get("parquet_size_bytes"),
        "csv_size_bytes": artifacts.get("csv_size_bytes"),
        "total_rows": stats["total_rows"],
        "seasons_count": stats["seasons_count"],
        "valuation_only_rows": stats["valuation_only_rows"],
        "full_performance_rows": stats["full_performance_rows"],
        "scored_rows": stats["scored_rows"],
        "unscored_in_full_performance": stats["unscored_in_full_performance"],
        "checks": checks,
        "default_position_weights": meta.get("default_position_weights", {}),
        "competition_tier_weights": meta.get("competition_tier_weights", []),
        "nationality_overrides": meta.get("nationality_overrides", []),
        "unscored_players": unscored_players,
    }
