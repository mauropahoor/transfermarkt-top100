from __future__ import annotations

import typer

from tm_pipeline import __version__
from tm_pipeline.config import DEFAULT_POSITION_WEIGHTS, get_settings
from tm_pipeline.ingestion.dataset_loader import download_base_dataset, run_diagnostics
from tm_pipeline.quality.checks import DataContractViolation
from tm_pipeline.scoring.engine import score_top100_performance
from tm_pipeline.transform.gold import build_and_export_gold
from tm_pipeline.transform.performance import build_performance_features
from tm_pipeline.transform.valuations import build_top100_valuations

app = typer.Typer(
    name="tm",
    help="CLI do servico pipeline (100% Transfermarkt — Top 100 em 30/06).",
    no_args_is_help=True,
)


@app.command()
def status() -> None:
    """Exibe configuracoes ativas e status do contrato de dados (/app/data)."""
    settings = get_settings()
    typer.echo(f"tm-pipeline v{__version__}")
    typer.echo(f"DATA_DIR: {settings.data_dir}")
    typer.echo(f"  raw:       {settings.raw_dir} (exists={settings.raw_dir.exists()})")
    typer.echo(f"  processed: {settings.processed_dir} (exists={settings.processed_dir.exists()})")
    typer.echo(f"  curated:   {settings.curated_dir} (exists={settings.curated_dir.exists()})")
    typer.echo(
        f"Gold Parquet: {settings.gold_parquet_path} "
        f"(ready={settings.gold_parquet_path.exists()})"
    )
    typer.echo(
        f"Recortes: valuation_only ({settings.first_season_start_year}..2016) | "
        f"full_performance ({settings.full_performance_start_year}+) | "
        f"corte {settings.cutoff_day:02d}/{settings.cutoff_month:02d}"
    )


@app.command("ingest-base")
def ingest_base(
    force: bool = typer.Option(
        False,
        "--force",
        "-f",
        help="Rebaixa todos os arquivos mesmo se ja existirem em data/raw/tm_dataset/.",
    ),
) -> None:
    """[Etapa E2] Baixa os arquivos .csv.gz estruturados do transfermarkt-datasets (R2)."""
    settings = get_settings()
    typer.echo(f"Baixando base Transfermarkt de {settings.tm_dataset_base_url}")
    typer.echo(f"Destino: {settings.tm_dataset_dir}")
    results = download_base_dataset(
        settings.tm_dataset_base_url,
        settings.tm_dataset_dir,
        force=force,
    )
    for table, info in results.items():
        typer.echo(f"  - {table:18s} | {info['status']:10s} | {info['size_mb']:6.2f} MB")
    typer.echo("Ingestao base concluida.")


@app.command()
def diagnose() -> None:
    """[Etapa E2] Diagnostica cobertura de temporadas e identifica lacunas via DuckDB."""
    settings = get_settings()
    try:
        report = run_diagnostics(
            settings.tm_dataset_dir,
            settings.diagnostics_report_path,
            first_season_start_year=settings.first_season_start_year,
            last_season_start_year=settings.last_season_start_year,
            full_performance_start_year=settings.full_performance_start_year,
            top_n=settings.top_n,
        )
    except FileNotFoundError as exc:
        typer.echo(f"Erro: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    typer.echo("\n=== RESUMO DAS TABELAS ===")
    for table, meta in report["tables"].items():
        bounds = (
            f"{meta['min_date']} .. {meta['max_date']}" if meta["min_date"] else "sem coluna date"
        )
        typer.echo(f"  {table:18s} | {meta['rows']:>10,d} linhas | {bounds}")

    typer.echo("\n=== COBERTURA POR TEMPORADA (CORTE 30/06) ===")
    typer.echo(
        f"  {'Temporada':9s} | {'Tier':16s} | {'Valuados':>8s} | "
        f"{'Jogos':>7s} | {'Appear.':>9s} | Lacunas"
    )
    for row in report["seasons_coverage"]:
        flags: list[str] = []
        if row["needs_valuation_scrape"]:
            flags.append("SCRAPE_VAL")
        if row["needs_performance_scrape"]:
            flags.append("SCRAPE_PERF")
        gap_str = ", ".join(flags) if flags else "OK"
        typer.echo(
            f"  {row['season']:9s} | {row['dataset_tier']:16s} | {row['valued_players']:>8,d} | "
            f"{row['games_rows']:>7,d} | {row['appearances_rows']:>9,d} | {gap_str}"
        )

    typer.echo("\n=== TIPOS DE COMPETICAO ===")
    for comp in report["competition_types"]:
        typer.echo(f"  {str(comp['type']):20s} | {str(comp['sub_type']):28s} | {comp['count']:>4d}")

    typer.echo("\n=== LACUNAS IDENTIFICADAS PARA E4 ===")
    typer.echo(f"  Valorizacao (<{settings.top_n}): {report['gaps']['missing_valuation_seasons']}")
    typer.echo(
        f"  Rendimento (2017/18+):   {report['gaps']['missing_performance_seasons']}"
    )
    typer.echo(f"\nRelatorio salvo em: {settings.diagnostics_report_path}")


@app.command("build-valuations")
def build_valuations(
    sample_seasons: str = typer.Option(
        "2010/11,2017/18,2023/24,2025/26",
        "--sample-seasons",
        help="Temporadas separadas por virgula para imprimir Top 5 de auditoria.",
    ),
) -> None:
    """[Etapa E3] Gera o Top 100 por temporada em 30/06 sobre a base historica."""
    settings = get_settings()
    try:
        df, summary = build_top100_valuations(
            settings.tm_dataset_dir,
            settings.valuations_base_parquet_path,
            first_season_start_year=settings.first_season_start_year,
            last_season_start_year=settings.last_season_start_year,
            full_performance_start_year=settings.full_performance_start_year,
            top_n=settings.top_n,
            cutoff_month=settings.cutoff_month,
            cutoff_day=settings.cutoff_day,
        )
    except FileNotFoundError as exc:
        typer.echo(f"Erro: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    typer.echo(
        f"\n=== TOP {settings.top_n} POR TEMPORADA (CORTE 30/06) — "
        f"{summary['total_rows']} registros em {summary['seasons_count']} temporadas ==="
    )
    typer.echo(
        f"  {'Temporada':9s} | {'Tier':16s} | {'N':>3s} | "
        f"{'Top 1 (EUR)':>13s} | {'Top 100 (EUR)':>13s} | {'Idade Med':>9s} | Sem Pos"
    )
    for row in summary["per_season"]:
        typer.echo(
            f"  {row['season']:9s} | {row['dataset_tier']:16s} | {row['players_count']:>3d} | "
            f"{row['max_value_eur']:>13,d} | {row['min_value_eur']:>13,d} | "
            f"{row['avg_age']:>9.2f} | {row['missing_macro_position']:>7d}"
        )

    requested = [s.strip() for s in sample_seasons.split(",") if s.strip()]
    for season in requested:
        subset = df.filter(df["season"] == season).head(5)
        if subset.is_empty():
            continue
        typer.echo(f"\n--- Auditoria Top 5 ({season}) ---")
        for rec in subset.to_dicts():
            typer.echo(
                f"  #{rec['rank']:2d} | {rec['player_name']:22s} | "
                f"{str(rec['nationality'] or '-'):13s} | {str(rec['macro_position'] or '?'):3s} | "
                f"idade={str(rec['age_in_season']):>2s} | {str(rec['club_name'] or '-'):22s} | "
                f"EUR {rec['market_value_eur']:>11,d} ({rec['valuation_date']})"
            )

    typer.echo(f"\nParquet intermediario salvo em: {summary['output_path']}")


@app.command("scrape-gaps")
def scrape_gaps() -> None:
    """[Etapa E4 — Dispensada] Base Transfermarkt ja cobre 2010/11–2025/26."""
    typer.echo(
        "Etapa E4 dispensada (Opcao A): todas as 16 temporadas completas (2010/11–2025/26) "
        "ja estao 100% cobertas pela base Transfermarkt."
    )
    raise typer.Exit(code=0)


@app.command("build-performance")
def build_performance(
    audit_seasons: str = typer.Option(
        "2018/19,2023/24,2025/26",
        "--audit-seasons",
        help="Temporadas separadas por virgula para auditoria esportiva por macro-posicao.",
    ),
) -> None:
    """[Etapa E5] Calcula features 100% Transfermarkt e performance_score (2017/18+)."""
    settings = get_settings()
    try:
        ref_df, top100_perf_df = build_performance_features(
            settings.tm_dataset_dir,
            settings.valuations_base_parquet_path,
            settings.performance_reference_parquet_path,
            settings.performance_top100_parquet_path,
            full_performance_start_year=settings.full_performance_start_year,
            last_season_start_year=settings.last_season_start_year,
            min_reference_minutes=settings.min_reference_minutes,
        )
        scored_df, summary = score_top100_performance(
            top100_perf_df,
            ref_df,
            settings.scored_top100_parquet_path,
            position_weights=DEFAULT_POSITION_WEIGHTS,
            min_reference_minutes=settings.min_reference_minutes,
        )
    except FileNotFoundError as exc:
        typer.echo(f"Erro: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    typer.echo("\n=== MOTOR PERFORMANCE SCORE (2017/18–2025/26) ===")
    typer.echo(f"  Pool de referencia (>= {settings.min_reference_minutes} min): "
               f"{summary['reference_pool_rows']:,d} jogador-temporadas")
    typer.echo(f"  Top 100 avaliados: {summary['scored_rows']:,d} / {summary['total_rows']:,d} "
               f"(sem minutos registrados: {summary['missing_performance_rows']})")

    requested = [s.strip() for s in audit_seasons.split(",") if s.strip()]
    for season in requested:
        season_df = scored_df.filter(
            (scored_df["season"] == season) & scored_df["performance_score"].is_not_null()
        )
        if season_df.is_empty():
            continue
        typer.echo(f"\n=== AUDITORIA ESPORTIVA ({season}) ===")
        for pos in ("FWD", "MID", "DEF", "GK"):
            pos_df = season_df.filter(season_df["macro_position"] == pos).sort(
                "performance_score", descending=True
            )
            if pos_df.is_empty():
                continue
            typer.echo(f"  [{pos}] Top 5 (n={pos_df.height}):")
            for rec in pos_df.head(5).to_dicts():
                typer.echo(
                    f"    score={rec['performance_score']:.4f} | {rec['player_name']:22s} | "
                    f"min={rec['minutes_played']:4d} | G={rec['goals']:2d} A={rec['assists']:2d} | "
                    f"PPG={rec['ppg']:.2f} | CS%={(rec['clean_sheet_rate'] or 0)*100:4.1f}% | "
                    f"EUR {rec['market_value_eur']//1_000_000:3d}M"
                )
            if pos_df.height > 5:
                typer.echo(f"  [{pos}] Bottom 3:")
                for rec in pos_df.tail(3).to_dicts():
                    typer.echo(
                        f"    score={rec['performance_score']:.4f} | {rec['player_name']:22s} | "
                        f"min={rec['minutes_played']:4d} | G={rec['goals']:2d} "
                        f"A={rec['assists']:2d} | PPG={rec['ppg']:.2f} | "
                        f"EUR {rec['market_value_eur'] // 1_000_000:3d}M"
                    )

    typer.echo(f"\nParquet scored salvo em: {summary['output_path']}")


@app.command("export-gold")
def export_gold() -> None:
    """[Etapa E6] Roda contratos de qualidade e publica data/curated/top100_by_season."""
    settings = get_settings()
    expected_seasons = settings.last_season_start_year - settings.first_season_start_year + 1
    try:
        gold_df, metadata = build_and_export_gold(
            settings.valuations_base_parquet_path,
            settings.scored_top100_parquet_path,
            settings.gold_parquet_path,
            settings.gold_csv_path,
            settings.gold_metadata_path,
            reference_pool_parquet_path=settings.performance_reference_parquet_path,
            min_reference_minutes=settings.min_reference_minutes,
            expected_seasons_count=expected_seasons,
            top_n=settings.top_n,
            full_performance_start_year=settings.full_performance_start_year,
            position_weights=DEFAULT_POSITION_WEIGHTS,
        )
    except (FileNotFoundError, DataContractViolation) as exc:
        typer.echo(f"Erro na exportacao Gold: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    val = metadata["validation"]
    top_nats = (
        gold_df.group_by("nationality")
        .len()
        .sort("len", descending=True)
        .head(5)
        .to_dicts()
    )
    nat_str = ", ".join(f"{r['nationality']} ({r['len']})" for r in top_nats)
    typer.echo("\n=== CONTRATO GOLD VALIDADO E PUBLICADO (MARCO 1) ===")
    typer.echo(f"  Versao do contrato:   {metadata['contract_version']}")
    typer.echo(
        f"  Total de registros:   {val['total_rows']:,d} ({val['seasons_count']} temporadas)"
    )
    typer.echo(f"  valuation_only:       {val['valuation_only_rows']:,d} registros")
    typer.echo(
        f"  full_performance:     {val['full_performance_rows']:,d} registros "
        f"(scored={val['scored_rows']:,d}, "
        f"sem minutos={val['unscored_in_full_performance']})"
    )
    typer.echo(f"  Top 5 nacionalidades: {nat_str}")
    typer.echo(f"  Parquet:              {settings.gold_parquet_path}")
    typer.echo(f"  CSV:                  {settings.gold_csv_path}")
    typer.echo(f"  Metadata:             {settings.gold_metadata_path}")


@app.command("run-all")
def run_all(
    force_download: bool = typer.Option(
        False,
        "--force-download",
        help="Forca re-download das tabelas base mesmo se ja existirem em data/raw/.",
    ),
) -> None:
    """[Etapa E6] Executa o pipeline completo Bronze -> Silver -> Gold de forma idempotente."""
    settings = get_settings()
    expected_seasons = settings.last_season_start_year - settings.first_season_start_year + 1

    typer.echo("[1/5] Ingestao base (transfermarkt-datasets)...")
    download_base_dataset(
        settings.tm_dataset_base_url,
        settings.tm_dataset_dir,
        force=force_download,
    )

    typer.echo("[2/5] Diagnostico DuckDB...")
    run_diagnostics(
        settings.tm_dataset_dir,
        settings.diagnostics_report_path,
        first_season_start_year=settings.first_season_start_year,
        last_season_start_year=settings.last_season_start_year,
        full_performance_start_year=settings.full_performance_start_year,
        top_n=settings.top_n,
    )

    typer.echo("[3/5] Ranking Top 100 por temporada (corte 30/06)...")
    build_top100_valuations(
        settings.tm_dataset_dir,
        settings.valuations_base_parquet_path,
        first_season_start_year=settings.first_season_start_year,
        last_season_start_year=settings.last_season_start_year,
        full_performance_start_year=settings.full_performance_start_year,
        top_n=settings.top_n,
        cutoff_month=settings.cutoff_month,
        cutoff_day=settings.cutoff_day,
    )

    typer.echo("[4/5] Features de rendimento e calculo do performance_score (2017/18+)...")
    ref_df, top100_perf_df = build_performance_features(
        settings.tm_dataset_dir,
        settings.valuations_base_parquet_path,
        settings.performance_reference_parquet_path,
        settings.performance_top100_parquet_path,
        full_performance_start_year=settings.full_performance_start_year,
        last_season_start_year=settings.last_season_start_year,
        min_reference_minutes=settings.min_reference_minutes,
    )
    score_top100_performance(
        top100_perf_df,
        ref_df,
        settings.scored_top100_parquet_path,
        position_weights=DEFAULT_POSITION_WEIGHTS,
        min_reference_minutes=settings.min_reference_minutes,
    )

    typer.echo("[5/5] Validacao de contratos e publicacao atomica Gold...")
    try:
        _, metadata = build_and_export_gold(
            settings.valuations_base_parquet_path,
            settings.scored_top100_parquet_path,
            settings.gold_parquet_path,
            settings.gold_csv_path,
            settings.gold_metadata_path,
            reference_pool_parquet_path=settings.performance_reference_parquet_path,
            min_reference_minutes=settings.min_reference_minutes,
            expected_seasons_count=expected_seasons,
            top_n=settings.top_n,
            full_performance_start_year=settings.full_performance_start_year,
            position_weights=DEFAULT_POSITION_WEIGHTS,
        )
    except DataContractViolation as exc:
        typer.echo(f"Falha no contrato de qualidade: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    val = metadata["validation"]
    typer.echo(
        f"Pipeline concluido com sucesso! {val['total_rows']:,d} registros publicados em "
        f"{settings.curated_dir}"
    )
