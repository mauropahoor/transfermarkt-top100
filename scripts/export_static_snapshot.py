#!/usr/bin/env python3
"""Exporta snapshot estático em JSON para o modo GitHub Pages (zero backend).

Lê `data/curated/top100_by_season.csv` e `data/curated/metadata.json` usando apenas
a biblioteca padrão do Python e gera os arquivos JSON compatíveis com os contratos
da `tm-api` em `public/data/`.
"""

from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path
from statistics import median
from typing import Any

INT_FIELDS = {
    "season_start_year",
    "rank",
    "player_id",
    "age_in_season",
    "club_id",
    "market_value_eur",
    "matches_played",
    "minutes_played",
    "starts",
    "goals",
    "assists",
    "yellow_cards",
    "red_cards",
    "goals_conceded",
    "clean_sheets",
}

FLOAT_FIELDS = {
    "start_rate",
    "goals_per90",
    "assists_per90",
    "goal_contrib_per90",
    "cards_per90",
    "ppg",
    "competition_tier_weight",
    "goals_conceded_per90",
    "clean_sheet_rate",
    "subscore_goals",
    "subscore_assists",
    "subscore_attack",
    "subscore_volume",
    "subscore_context",
    "subscore_goals_conceded",
    "subscore_clean_sheets",
    "subscore_defense",
    "subscore_discipline",
    "performance_score",
}

BOOL_FIELDS = {"has_performance_data"}


def season_to_slug(season: str) -> str:
    return season.replace("/", "-")


def parse_row(raw: dict[str, str]) -> dict[str, Any]:
    parsed: dict[str, Any] = {}
    for key, value in raw.items():
        if value == "" or value is None:
            parsed[key] = False if key in BOOL_FIELDS else None
            continue
        if key in BOOL_FIELDS:
            parsed[key] = value.strip().lower() == "true"
        elif key in INT_FIELDS:
            parsed[key] = int(float(value))
        elif key in FLOAT_FIELDS:
            parsed[key] = round(float(value), 6)
        else:
            parsed[key] = value
    return parsed


def build_seasons(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[tuple[str, int], list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[(row["season"], row["season_start_year"])].append(row)

    seasons: list[dict[str, Any]] = []
    for (season, start_year), items in sorted(grouped.items(), key=lambda x: x[0][1]):
        mvs = [int(r["market_value_eur"]) for r in items]
        ages = [int(r["age_in_season"]) for r in items if r["age_in_season"] is not None]
        scored = sum(1 for r in items if r["performance_score"] is not None)
        seasons.append(
            {
                "season": season,
                "season_slug": season_to_slug(season),
                "season_start_year": start_year,
                "cutoff_date": min(str(r["cutoff_date"]) for r in items),
                "dataset_tier": items[0]["dataset_tier"],
                "players_count": len(items),
                "scored_players_count": scored,
                "total_market_value_eur": sum(mvs),
                "avg_market_value_eur": round(sum(mvs) / len(mvs), 2),
                "median_market_value_eur": round(float(median(mvs)), 2),
                "max_market_value_eur": max(mvs),
                "avg_age": round(sum(ages) / len(ages), 2) if ages else None,
            }
        )
    return seasons


def build_counts(rows: list[dict[str, Any]], field: str, limit: int | None = None) -> list[dict[str, Any]]:
    buckets: dict[str, list[int]] = defaultdict(list)
    for row in rows:
        val = row.get(field)
        if val is not None and str(val).strip():
            buckets[str(val)].append(int(row["market_value_eur"]))

    items = [
        {
            "label": label,
            "count": len(values),
            "avg_market_value_eur": round(sum(values) / len(values), 2),
        }
        for label, values in buckets.items()
    ]
    items.sort(key=lambda x: (-x["count"], -x["avg_market_value_eur"], x["label"]))
    return items[:limit] if limit is not None else items


def build_filters(rows: list[dict[str, Any]], seasons: list[dict[str, Any]]) -> dict[str, Any]:
    season_labels = [s["season"] for s in seasons]
    return {
        "seasons": season_labels,
        "season_slugs": [s["season_slug"] for s in seasons],
        "macro_positions": ["GK", "DEF", "MID", "FWD"],
        "nationalities": sorted({str(r["nationality"]) for r in rows if r.get("nationality")}),
        "clubs": sorted({str(r["club_name"]) for r in rows if r.get("club_name")}),
        "competitions": sorted({str(r["competition_name"]) for r in rows if r.get("competition_name")}),
    }


def build_audit(rows: list[dict[str, Any]], meta: dict[str, Any]) -> dict[str, Any]:
    artifacts = meta.get("artifacts", {})
    top_n = int(meta.get("top_n_per_season", 100))

    total_rows = len(rows)
    by_season: dict[str, int] = defaultdict(int)
    seen_keys: set[tuple[str, int]] = set()
    after_cutoff = 0
    missing_nat = 0
    missing_pos = 0
    val_only = 0
    full_perf = 0
    scored = 0
    unscored_full = 0
    leaked_val_only = 0
    out_of_range = 0
    unscored_players: list[dict[str, Any]] = []

    for row in rows:
        season = str(row["season"])
        by_season[season] += 1
        seen_keys.add((season, int(row["player_id"])))

        if str(row["valuation_date"]) > str(row["cutoff_date"]):
            after_cutoff += 1
        if not row.get("nationality") or not str(row["nationality"]).strip():
            missing_nat += 1
        if row.get("macro_position") not in {"GK", "DEF", "MID", "FWD"}:
            missing_pos += 1

        score = row.get("performance_score")
        if row["dataset_tier"] == "valuation_only":
            val_only += 1
            if score is not None:
                leaked_val_only += 1
        else:
            full_perf += 1
            if score is not None:
                scored += 1
            else:
                unscored_full += 1
                unscored_players.append(
                    {
                        "season": row["season"],
                        "season_start_year": row["season_start_year"],
                        "rank": row["rank"],
                        "player_id": row["player_id"],
                        "player_name": row["player_name"],
                        "macro_position": row["macro_position"],
                        "nationality": row["nationality"],
                        "club_name": row["club_name"],
                        "market_value_eur": row["market_value_eur"],
                        "valuation_date": row["valuation_date"],
                        "source_url": row["source_url"],
                    }
                )

        if score is not None and (score < 0.0 or score > 1.0):
            out_of_range += 1

    duplicate_keys = total_rows - len(seen_keys)
    per_season_bad = [{"season": s, "n": n} for s, n in sorted(by_season.items()) if n != top_n]
    unscored_players.sort(key=lambda r: (r["season_start_year"], r["rank"]))

    checks = [
        {
            "check_name": f"Exatamente {top_n} jogadores por temporada",
            "passed": len(per_season_bad) == 0,
            "detail": (
                f"{len(by_season)} temporadas com {top_n} registros exatos cada ({total_rows:,d} total)"
                if len(per_season_bad) == 0
                else f"Temporadas fora do padrao: {per_season_bad}"
            ),
        },
        {
            "check_name": "Zero duplicatas na chave (season, player_id)",
            "passed": duplicate_keys == 0,
            "detail": f"{duplicate_keys} duplicatas encontradas",
        },
        {
            "check_name": "100% das avaliacoes respeitam corte <= 30/06",
            "passed": after_cutoff == 0,
            "detail": f"{after_cutoff} avaliacoes apos a data de corte",
        },
        {
            "check_name": "100% dos registros com nacionalidade preenchida",
            "passed": missing_nat == 0,
            "detail": f"{missing_nat} registros sem nacionalidade",
        },
        {
            "check_name": "100% dos registros com macro-posicao valida (GK/DEF/MID/FWD)",
            "passed": missing_pos == 0,
            "detail": f"{missing_pos} registros sem macro-posicao",
        },
        {
            "check_name": "performance_score nulo em valuation_only e dentro de [0, 1] em 2017/18+",
            "passed": leaked_val_only == 0 and out_of_range == 0,
            "detail": f"vazamentos={leaked_val_only}, fora_de_faixa={out_of_range}",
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
        "total_rows": total_rows,
        "seasons_count": len(by_season),
        "valuation_only_rows": val_only,
        "full_performance_rows": full_perf,
        "scored_rows": scored,
        "unscored_in_full_performance": unscored_full,
        "checks": checks,
        "default_position_weights": meta.get("default_position_weights", {}),
        "competition_tier_weights": meta.get("competition_tier_weights", []),
        "nationality_overrides": meta.get("nationality_overrides", []),
        "unscored_players": unscored_players,
    }


def export_static_snapshot(curated_dir: Path, out_dir: Path) -> None:
    csv_path = curated_dir / "top100_by_season.csv"
    meta_path = curated_dir / "metadata.json"

    if not csv_path.exists():
        raise FileNotFoundError(f"CSV Gold não encontrado em {csv_path}")
    if not meta_path.exists():
        raise FileNotFoundError(f"Metadata Gold não encontrado em {meta_path}")

    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    with csv_path.open(encoding="utf-8", newline="") as f:
        rows = [parse_row(r) for r in csv.DictReader(f)]

    rows.sort(key=lambda r: (r["season_start_year"], r["rank"]))

    seasons = build_seasons(rows)
    filters = build_filters(rows, seasons)
    summary = {
        "contract_version": meta.get("contract_version"),
        "generated_at_utc": meta.get("generated_at_utc"),
        "total_rows": len(rows),
        "seasons_count": len(seasons),
        "seasons": seasons,
        "top_nationalities": build_counts(rows, "nationality", limit=15),
        "top_clubs": build_counts(rows, "club_name", limit=15),
        "macro_positions": build_counts(rows, "macro_position"),
    }
    audit = build_audit(rows, meta)
    health = {
        "status": "ok",
        "service": "tm-static",
        "version": "0.1.0",
        "curated_dataset_ready": True,
        "curated_path": "public/data/players.json",
        "contract_version": meta.get("contract_version"),
        "total_rows": len(rows),
    }

    out_dir.mkdir(parents=True, exist_ok=True)
    payloads = {
        "health.json": health,
        "seasons.json": seasons,
        "filters.json": filters,
        "summary.json": summary,
        "audit.json": audit,
        "players.json": rows,
    }
    for filename, payload in payloads.items():
        target = out_dir / filename
        target.write_text(
            json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
            encoding="utf-8",
        )
        size_kb = target.stat().st_size / 1024
        print(f"  - {target} ({size_kb:.1f} KB)")


def main() -> None:
    parser = argparse.ArgumentParser(description="Exporta snapshot JSON estático para GitHub Pages.")
    parser.add_argument(
        "--curated-dir",
        type=Path,
        default=Path("data/curated"),
        help="Diretório com top100_by_season.csv e metadata.json",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=Path("public/data"),
        help="Diretório de saída dos arquivos JSON estáticos",
    )
    args = parser.parse_args()
    export_static_snapshot(args.curated_dir, args.out_dir)


if __name__ == "__main__":
    main()
