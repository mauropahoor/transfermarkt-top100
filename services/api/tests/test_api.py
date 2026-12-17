from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path

import duckdb
import pytest
from fastapi.testclient import TestClient

from tm_api.config import get_settings
from tm_api.main import app


def _seed_curated_fixture(data_dir: Path) -> None:
    curated = data_dir / "curated"
    curated.mkdir(parents=True, exist_ok=True)
    pq_path = curated / "top100_by_season.parquet"
    meta_path = curated / "metadata.json"

    con = duckdb.connect(database=":memory:")
    try:
        con.execute(
            f"""
            COPY (
                SELECT * FROM (VALUES
                    (
                        '2016/17', 2016, DATE '2017-06-30', 'valuation_only', 1,
                        10, 'Lionel Messi', 'Attack', 'Right Winger', 'FWD',
                        DATE '1987-06-24', 30, 'Argentina', 131, 'FC Barcelona',
                        'ES1', 'LaLiga', 120000000, DATE '2017-05-20', 'https://tm/10',
                        FALSE, NULL::INTEGER, NULL::INTEGER, NULL::INTEGER, NULL::DOUBLE,
                        NULL::INTEGER, NULL::INTEGER, NULL::INTEGER, NULL::INTEGER,
                        NULL::DOUBLE, NULL::DOUBLE, NULL::DOUBLE, NULL::DOUBLE,
                        NULL::DOUBLE, NULL::DOUBLE, NULL::INTEGER, NULL::DOUBLE,
                        NULL::INTEGER, NULL::DOUBLE,
                        NULL::DOUBLE, NULL::DOUBLE, NULL::DOUBLE, NULL::DOUBLE, NULL::DOUBLE,
                        NULL::DOUBLE, NULL::DOUBLE, NULL::DOUBLE, NULL::DOUBLE,
                        NULL::DOUBLE
                    ),
                    (
                        '2023/24', 2023, DATE '2024-06-30', 'full_performance', 1,
                        100, 'Vinicius Junior', 'Attack', 'Left Winger', 'FWD',
                        DATE '2000-07-12', 23, 'Brazil', 418, 'Real Madrid',
                        'ES1', 'LaLiga', 180000000, DATE '2024-06-07', 'https://tm/100',
                        TRUE, 39, 3084, 36, 0.92,
                        24, 11, 8, 0,
                        0.70, 0.32, 1.02, 0.23,
                        2.51, 1.06, 28, 0.82,
                        19, 0.49,
                        0.90, 0.85, 0.91, 0.88, 0.95,
                        0.75, 0.80, 0.78, 0.60,
                        0.8920
                    ),
                    (
                        '2023/24', 2023, DATE '2024-06-30', 'full_performance', 2,
                        200, 'Harry Kane', 'Attack', 'Centre-Forward', 'FWD',
                        DATE '1993-07-28', 30, 'England', 27, 'Bayern Munich',
                        'L1', 'Bundesliga', 100000000, DATE '2024-05-29', 'https://tm/200',
                        TRUE, 45, 3934, 44, 0.98,
                        44, 12, 4, 0,
                        1.01, 0.27, 1.28, 0.09,
                        2.07, 1.04, 48, 1.10,
                        14, 0.31,
                        0.99, 0.80, 0.98, 0.95, 0.85,
                        0.55, 0.50, 0.52, 0.85,
                        0.9090
                    )
                ) AS t(
                    season, season_start_year, cutoff_date, dataset_tier, rank,
                    player_id, player_name, position, sub_position, macro_position,
                    birth_date, age_in_season, nationality, club_id, club_name,
                    competition_id, competition_name, market_value_eur, valuation_date, source_url,
                    has_performance_data, matches_played, minutes_played, starts, start_rate,
                    goals, assists, yellow_cards, red_cards,
                    goals_per90, assists_per90, goal_contrib_per90, cards_per90,
                    ppg, competition_tier_weight, goals_conceded, goals_conceded_per90,
                    clean_sheets, clean_sheet_rate,
                    subscore_goals, subscore_assists, subscore_attack, subscore_volume,
                    subscore_context, subscore_goals_conceded, subscore_clean_sheets,
                    subscore_defense, subscore_discipline,
                    performance_score
                )
            ) TO '{pq_path}' (FORMAT PARQUET)
            """
        )
    finally:
        con.close()

    meta_path.write_text(
        json.dumps(
            {
                "contract_version": "1.1.0",
                "generated_at_utc": "2026-12-14T18:00:00+00:00",
                "source": "100% Transfermarkt",
                "valuation_cutoff_rule": "Ultima avaliacao vigente ate 30/06",
                "top_n_per_season": 1,
                "min_reference_minutes": 900,
                "reference_pool_rows": 1000,
                "artifacts": {
                    "parquet_sha256": "a" * 64,
                    "csv_sha256": "b" * 64,
                    "parquet_size_bytes": 1024,
                    "csv_size_bytes": 4096,
                },
                "competition_tier_weights": [
                    {"tier": "Tier 1A", "weight": 1.15, "competitions": "UCL"}
                ],
                "nationality_overrides": [
                    {
                        "player_id": 41982,
                        "player_name": "Radja Nainggolan",
                        "nationality": "Belgium",
                        "reason": "Ausente no snapshot base",
                    }
                ],
                "default_position_weights": {
                    "FWD": {
                        "goals": 0.35,
                        "assists": 0.20,
                        "volume": 0.20,
                        "context": 0.20,
                        "discipline": 0.05,
                    }
                },
                "subscore_columns": [
                    "subscore_goals",
                    "subscore_assists",
                    "subscore_attack",
                    "subscore_volume",
                    "subscore_context",
                    "subscore_goals_conceded",
                    "subscore_clean_sheets",
                    "subscore_defense",
                    "subscore_discipline",
                ],
            }
        ),
        encoding="utf-8",
    )


@pytest.fixture()
def api_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    _seed_curated_fixture(tmp_path)
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    get_settings.cache_clear()
    try:
        yield TestClient(app)
    finally:
        get_settings.cache_clear()


def test_seasons_and_top100_filters(api_client: TestClient) -> None:
    health = api_client.get("/health")
    assert health.status_code == 200
    assert health.json()["curated_dataset_ready"] is True
    assert health.json()["total_rows"] == 3

    seasons = api_client.get("/seasons")
    assert seasons.status_code == 200
    assert [s["season"] for s in seasons.json()] == ["2016/17", "2023/24"]

    # Slug URL-friendly '2023-24' funciona sem precisar de %2F
    top = api_client.get(
        "/seasons/2023-24/top100",
        params={"macro_position": "FWD", "nationality": "Brazil", "sort_by": "market_value_eur"},
    )
    assert top.status_code == 200
    body = top.json()
    assert body["season"] == "2023/24"
    assert body["total_returned"] == 1
    assert body["players"][0]["player_name"] == "Vinicius Junior"

    # Temporada inexistente -> 404
    missing = api_client.get("/seasons/1999-00/top100")
    assert missing.status_code == 404


def test_player_search_and_history(api_client: TestClient) -> None:
    search = api_client.get("/players/search", params={"q": "kane"})
    assert search.status_code == 200
    items = search.json()
    assert len(items) == 1
    assert items[0]["player_id"] == 200

    hist = api_client.get("/players/200/history")
    assert hist.status_code == 200
    assert hist.json()["player_name"] == "Harry Kane"
    assert hist.json()["appearances_in_top100"] == 1

    not_found = api_client.get("/players/999999/history")
    assert not_found.status_code == 404


def test_analytics_summary_filters_and_weight_simulation(api_client: TestClient) -> None:
    summary = api_client.get("/analytics/summary")
    assert summary.status_code == 200
    assert summary.json()["total_rows"] == 3
    assert summary.json()["seasons_count"] == 2

    filters = api_client.get("/analytics/filters")
    assert filters.status_code == 200
    assert "Brazil" in filters.json()["nationalities"]

    weights = api_client.get("/analytics/weights")
    assert weights.status_code == 200
    assert "FWD" in weights.json()["default_position_weights"]

    audit = api_client.get("/analytics/audit")
    assert audit.status_code == 200
    audit_body = audit.json()
    assert audit_body["parquet_sha256"] == "a" * 64
    assert audit_body["reference_pool_rows"] == 1000
    assert len(audit_body["checks"]) == 6
    assert len(audit_body["nationality_overrides"]) == 1

    # Simulacao dando 100% de peso para context -> Vinicius (0.95) passa Kane (0.85)!
    sim = api_client.post(
        "/analytics/simulate-score",
        json={
            "season": "2023/24",
            "macro_position": "FWD",
            "weights": {"context": 1.0},
        },
    )
    assert sim.status_code == 200
    sim_players = sim.json()["players"]
    assert sim_players[0]["player_name"] == "Vinicius Junior"
    assert sim_players[0]["simulated_pos_rank"] == 1
    assert sim_players[0]["rank_delta"] == 1

    # Pesos que nao somam 1.0 -> 422
    bad_sim = api_client.post(
        "/analytics/simulate-score",
        json={
            "season": "2023/24",
            "macro_position": "FWD",
            "weights": {"goals": 0.5},
        },
    )
    assert bad_sim.status_code == 422


def test_returns_503_when_gold_missing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    get_settings.cache_clear()
    try:
        client = TestClient(app)
        resp = client.get("/seasons")
        assert resp.status_code == 503
    finally:
        get_settings.cache_clear()
