from __future__ import annotations

import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import duckdb
import httpx
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

REQUIRED_TABLES: tuple[str, ...] = (
    "players",
    "clubs",
    "competitions",
    "player_valuations",
    "games",
    "appearances",
    "game_lineups",
)


def resolve_table_path(dataset_dir: Path, table_name: str) -> Path | None:
    """Localiza o arquivo da tabela (.csv.gz preferencialmente, ou .csv)."""
    for suffix in (".csv.gz", ".csv"):
        candidate = dataset_dir / f"{table_name}{suffix}"
        if candidate.exists():
            return candidate
    return None


@retry(
    retry=retry_if_exception_type((httpx.TransportError, httpx.HTTPStatusError)),
    stop=stop_after_attempt(4),
    wait=wait_exponential(multiplier=1.5, min=2, max=15),
    reraise=True,
)
def _download_single_file(client: httpx.Client, url: str, dest: Path) -> int:
    """Baixa um arquivo via streaming com escrita atomica (.tmp -> destino)."""
    tmp_path = dest.with_name(f"{dest.name}.tmp")
    total_bytes = 0
    try:
        with client.stream("GET", url) as response:
            response.raise_for_status()
            with tmp_path.open("wb") as fh:
                for chunk in response.iter_bytes(chunk_size=1024 * 256):
                    fh.write(chunk)
                    total_bytes += len(chunk)
        os.replace(tmp_path, dest)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink()
        raise
    return total_bytes


def download_base_dataset(
    base_url: str,
    dest_dir: Path,
    *,
    tables: tuple[str, ...] = REQUIRED_TABLES,
    force: bool = False,
) -> dict[str, dict[str, Any]]:
    """Baixa as tabelas .csv.gz do transfermarkt-datasets para dest_dir."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    clean_base = base_url.rstrip("/")
    results: dict[str, dict[str, Any]] = {}

    with httpx.Client(timeout=httpx.Timeout(120.0, connect=20.0), follow_redirects=True) as client:
        for table in tables:
            dest = dest_dir / f"{table}.csv.gz"
            if dest.exists() and not force:
                results[table] = {
                    "status": "skipped",
                    "path": str(dest),
                    "size_mb": round(dest.stat().st_size / (1024 * 1024), 2),
                }
                continue

            url = f"{clean_base}/{table}.csv.gz"
            num_bytes = _download_single_file(client, url, dest)
            results[table] = {
                "status": "downloaded",
                "url": url,
                "path": str(dest),
                "size_mb": round(num_bytes / (1024 * 1024), 2),
            }

    return results


def _format_season(start_year: int) -> str:
    return f"{start_year}/{str(start_year + 1)[-2:]}"


def run_diagnostics(
    dataset_dir: Path,
    output_path: Path,
    *,
    first_season_start_year: int = 2010,
    last_season_start_year: int = 2026,
    full_performance_start_year: int = 2017,
    top_n: int = 100,
) -> dict[str, Any]:
    """Inspeciona tabelas locais via DuckDB e identifica cobertura/lacunas por temporada."""
    resolved: dict[str, Path] = {}
    missing_files: list[str] = []
    for table in REQUIRED_TABLES:
        path = resolve_table_path(dataset_dir, table)
        if path is None:
            missing_files.append(table)
        else:
            resolved[table] = path

    if missing_files:
        missing_str = ", ".join(missing_files)
        raise FileNotFoundError(
            f"Tabelas ausentes em {dataset_dir}: {missing_str}. "
            "Execute `tm ingest-base` primeiro."
        )

    con = duckdb.connect(database=":memory:")
    try:
        tables_summary: dict[str, dict[str, Any]] = {}

        for table, path in resolved.items():
            escaped_path = str(path).replace("'", "''")
            con.execute(
                f"CREATE OR REPLACE VIEW {table} AS SELECT * FROM read_csv_auto('{escaped_path}')"
            )
            cols_info = con.execute(f"DESCRIBE {table}").fetchall()
            columns = [row[0] for row in cols_info]
            row_count = int(con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])

            min_date: str | None = None
            max_date: str | None = None
            if "date" in columns:
                date_bounds = con.execute(
                    f"SELECT MIN(TRY_CAST(date AS DATE)), MAX(TRY_CAST(date AS DATE)) FROM {table}"
                ).fetchone()
                if date_bounds and date_bounds[0] is not None:
                    min_date = str(date_bounds[0])
                if date_bounds and date_bounds[1] is not None:
                    max_date = str(date_bounds[1])

            tables_summary[table] = {
                "path": str(path),
                "rows": row_count,
                "columns": columns,
                "min_date": min_date,
                "max_date": max_date,
            }

        seasons_coverage: list[dict[str, Any]] = []
        missing_valuation_seasons: list[str] = []
        missing_performance_seasons: list[str] = []

        for year in range(first_season_start_year, last_season_start_year + 1):
            season = _format_season(year)
            window_start = f"{year}-07-01"
            cutoff_date = f"{year + 1}-06-30"
            tier = "valuation_only" if year < full_performance_start_year else "full_performance"

            valued_players = int(
                con.execute(
                    """
                    SELECT COUNT(DISTINCT player_id)
                    FROM player_valuations
                    WHERE TRY_CAST(date AS DATE) BETWEEN CAST(? AS DATE) AND CAST(? AS DATE)
                      AND TRY_CAST(market_value_in_eur AS BIGINT) > 0
                    """,
                    [window_start, cutoff_date],
                ).fetchone()[0]
            )

            games_rows = int(
                con.execute(
                    """
                    SELECT COUNT(*)
                    FROM games
                    WHERE TRY_CAST(date AS DATE) BETWEEN CAST(? AS DATE) AND CAST(? AS DATE)
                    """,
                    [window_start, cutoff_date],
                ).fetchone()[0]
            )

            appearances_rows, appearances_players = con.execute(
                """
                SELECT COUNT(*), COUNT(DISTINCT player_id)
                FROM appearances
                WHERE TRY_CAST(date AS DATE) BETWEEN CAST(? AS DATE) AND CAST(? AS DATE)
                """,
                [window_start, cutoff_date],
            ).fetchone()
            appearances_rows = int(appearances_rows)
            appearances_players = int(appearances_players)

            needs_valuation_scrape = valued_players < top_n
            needs_performance_scrape = tier == "full_performance" and appearances_rows == 0

            if needs_valuation_scrape:
                missing_valuation_seasons.append(season)
            if needs_performance_scrape:
                missing_performance_seasons.append(season)

            seasons_coverage.append(
                {
                    "season": season,
                    "dataset_tier": tier,
                    "window_start": window_start,
                    "cutoff_date": cutoff_date,
                    "valued_players": valued_players,
                    "games_rows": games_rows,
                    "appearances_rows": appearances_rows,
                    "appearances_players": appearances_players,
                    "needs_valuation_scrape": needs_valuation_scrape,
                    "needs_performance_scrape": needs_performance_scrape,
                }
            )

        competition_types: list[dict[str, Any]] = []
        comp_cols = set(tables_summary["competitions"]["columns"])
        if {"type", "sub_type"}.issubset(comp_cols):
            comp_rows = con.execute(
                """
                SELECT type, sub_type, COUNT(*) AS total
                FROM competitions
                GROUP BY type, sub_type
                ORDER BY total DESC, type, sub_type
                """
            ).fetchall()
            competition_types = [
                {"type": r[0], "sub_type": r[1], "count": int(r[2])} for r in comp_rows
            ]

        report: dict[str, Any] = {
            "generated_at_utc": datetime.now(UTC).isoformat(),
            "dataset_dir": str(dataset_dir),
            "tables": tables_summary,
            "seasons_coverage": seasons_coverage,
            "gaps": {
                "missing_valuation_seasons": missing_valuation_seasons,
                "missing_performance_seasons": missing_performance_seasons,
            },
            "competition_types": competition_types,
        }
    finally:
        con.close()

    output_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_output = output_path.with_name(f"{output_path.name}.tmp")
    tmp_output.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp_output, output_path)
    return report
