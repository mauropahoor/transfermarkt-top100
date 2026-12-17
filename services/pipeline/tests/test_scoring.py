from __future__ import annotations

import math
from pathlib import Path

import polars as pl
import pytest

from tm_pipeline.config import DEFAULT_POSITION_WEIGHTS
from tm_pipeline.scoring.engine import (
    normal_cdf,
    score_top100_performance,
    validate_position_weights,
)
from tm_pipeline.transform.performance import build_performance_features
from tm_pipeline.transform.valuations import build_top100_valuations


def _write_csv(path: Path, content: str) -> None:
    path.write_text(content.strip() + "\n", encoding="utf-8")


def test_normal_cdf_properties() -> None:
    assert math.isclose(normal_cdf(0.0), 0.5, abs_tol=1e-9)
    assert normal_cdf(1.96) > 0.97
    assert normal_cdf(-1.96) < 0.03
    assert 0.0 <= normal_cdf(50.0) <= 1.0
    assert 0.0 <= normal_cdf(-50.0) <= 1.0


def test_validate_position_weights_rejects_invalid() -> None:
    validate_position_weights(DEFAULT_POSITION_WEIGHTS)

    bad_sum = {**DEFAULT_POSITION_WEIGHTS, "FWD": {"goals": 0.5, "assists": 0.2}}
    with pytest.raises(ValueError, match="Soma dos pesos"):
        validate_position_weights(bad_sum)  # type: ignore[arg-type]

    bad_neg = {**DEFAULT_POSITION_WEIGHTS, "GK": {"goals_conceded": 1.2, "clean_sheets": -0.2}}
    with pytest.raises(ValueError, match="negativos"):
        validate_position_weights(bad_neg)  # type: ignore[arg-type]


def test_scoring_shrinkage_inversion_and_zero_minutes() -> None:
    # Pool de referencia com 3 atacantes e 2 goleiros em 2023
    ref_df = pl.DataFrame(
        {
            "season_start_year": [2023, 2023, 2023, 2023, 2023],
            "macro_position": ["FWD", "FWD", "FWD", "GK", "GK"],
            "goals_per90": [0.2, 0.5, 0.8, 0.0, 0.0],
            "assists_per90": [0.1, 0.2, 0.4, 0.0, 0.0],
            "goal_contrib_per90": [0.3, 0.7, 1.2, 0.0, 0.0],
            "minutes_played": [1500, 2200, 3000, 2000, 3200],
            "start_rate": [0.6, 0.8, 0.95, 0.9, 1.0],
            "ppg": [1.2, 1.8, 2.3, 1.4, 2.2],
            "competition_tier_weight": [0.85, 1.0, 1.1, 0.9, 1.05],
            "goals_conceded_per90": [1.5, 1.1, 0.8, 1.6, 0.7],
            "clean_sheet_rate": [0.2, 0.35, 0.5, 0.25, 0.55],
            "cards_per90": [0.3, 0.15, 0.05, 0.1, 0.02],
        }
    )

    # Top 100 com:
    # 1) Atacante estrela (3000 min, 0.9 G/90)
    # 2) Atacante cameo (90 min, 1.0 G/90 -> shrinkage puxa para a media!)
    # 3) Atacante lesionado (0 min -> performance_score = None)
    # 4) Goleiro solido (0.6 GC/90, 60% CS) vs Goleiro vazado (1.8 GC/90, 20% CS)
    top100_df = pl.DataFrame(
        {
            "season": ["2023/24"] * 5,
            "season_start_year": [2023] * 5,
            "player_id": [1, 2, 3, 4, 5],
            "player_name": ["Star FWD", "Cameo FWD", "Injured FWD", "Wall GK", "Leaky GK"],
            "macro_position": ["FWD", "FWD", "FWD", "GK", "GK"],
            "minutes_played": [3000, 90, 0, 3100, 2800],
            "start_rate": [0.95, 0.0, None, 1.0, 1.0],
            "goals_per90": [0.9, 1.0, None, 0.0, 0.0],
            "assists_per90": [0.35, 0.0, None, 0.0, 0.0],
            "goal_contrib_per90": [1.25, 1.0, None, 0.0, 0.0],
            "ppg": [2.4, 3.0, None, 2.3, 1.2],
            "competition_tier_weight": [1.1, 1.0, None, 1.05, 0.9],
            "goals_conceded_per90": [0.8, 0.0, None, 0.6, 1.8],
            "clean_sheet_rate": [0.5, 1.0, None, 0.6, 0.2],
            "cards_per90": [0.05, 0.0, None, 0.02, 0.15],
            "has_performance_data": [True, True, False, True, True],
        }
    )

    scored_df, summary = score_top100_performance(
        top100_df,
        ref_df,
        min_reference_minutes=900,
    )
    by_id = {r["player_id"]: r for r in scored_df.to_dicts()}

    assert summary["scored_rows"] == 4
    assert summary["missing_performance_rows"] == 1

    # Estrela (3000 min) vence cameo (90 min) mesmo com G/90 menor que 1.0
    assert by_id[1]["performance_score"] > by_id[2]["performance_score"]
    assert 0.0 <= by_id[1]["performance_score"] <= 1.0
    assert 0.0 <= by_id[2]["performance_score"] <= 1.0

    # Lesionado (0 min) fica com None
    assert by_id[3]["performance_score"] is None
    assert by_id[3]["subscore_goals"] is None

    # Inversao de gols sofridos para goleiros: Wall GK >> Leaky GK
    assert by_id[4]["subscore_goals_conceded"] > by_id[5]["subscore_goals_conceded"]
    assert by_id[4]["performance_score"] > by_id[5]["performance_score"]


def test_build_performance_features_excludes_national_teams_and_derives_defense(
    tmp_path: Path,
) -> None:
    dataset_dir = tmp_path / "tm_dataset"
    dataset_dir.mkdir(parents=True, exist_ok=True)

    _write_csv(
        dataset_dir / "players.csv",
        """
player_id,name,position,sub_position,date_of_birth,country_of_citizenship,url
1,Center Back,Defender,Centre-Back,1995-01-01 00:00:00,Brazil,https://tm/1
""",
    )
    _write_csv(
        dataset_dir / "clubs.csv",
        """
club_id,name,domestic_competition_id
10,Club Home,GB1
20,Club Away,GB1
""",
    )
    _write_csv(
        dataset_dir / "competitions.csv",
        """
competition_id,name,type,sub_type
GB1,Premier League,domestic_league,first_tier
FIWC,World Cup,national_team_competition,world_cup
""",
    )
    _write_csv(
        dataset_dir / "player_valuations.csv",
        (
            "player_id,date,market_value_in_eur,current_club_name,"
            "current_club_id,player_club_domestic_competition_id\n"
            "1,2018-06-01,70000000,Club Home,10,GB1\n"
        ),
    )
    # 2 jogos: 1 na Premier League (vitoria 2x0 -> clean sheet + 3 pts) e 1 na Copa (deve excluir!)
    _write_csv(
        dataset_dir / "games.csv",
        """
game_id,competition_id,season,date,home_club_id,away_club_id,home_club_goals,away_club_goals
100,GB1,2017,2018-03-01,10,20,2,0
101,FIWC,2017,2018-06-20,10,20,0,5
""",
    )
    _write_csv(
        dataset_dir / "appearances.csv",
        (
            "appearance_id,game_id,player_id,player_club_id,date,"
            "yellow_cards,red_cards,goals,assists,minutes_played\n"
            "100_1,100,1,10,2018-03-01,0,0,1,0,90\n"
            "101_1,101,1,10,2018-06-20,1,0,0,0,90\n"
        ),
    )
    _write_csv(
        dataset_dir / "game_lineups.csv",
        """
game_lineups_id,game_id,player_id,type
1,100,1,starting_lineup
2,101,1,starting_lineup
""",
    )

    val_path = tmp_path / "processed" / "val.parquet"
    build_top100_valuations(
        dataset_dir,
        val_path,
        first_season_start_year=2017,
        last_season_start_year=2017,
        full_performance_start_year=2017,
        top_n=10,
    )

    ref_df, top100_perf = build_performance_features(
        dataset_dir,
        val_path,
        tmp_path / "processed" / "ref.parquet",
        tmp_path / "processed" / "top100_perf.parquet",
        full_performance_start_year=2017,
        last_season_start_year=2017,
        min_reference_minutes=90,
    )

    assert ref_df.height == 1
    row = top100_perf.to_dicts()[0]
    # Apenas o jogo da GB1 entrou (FIWC foi filtrado fora!)
    assert row["matches_played"] == 1
    assert row["minutes_played"] == 90
    assert row["starts"] == 1
    assert row["goals"] == 1
    assert row["yellow_cards"] == 0
    assert row["goals_conceded"] == 0
    assert row["clean_sheets"] == 1
    assert math.isclose(row["clean_sheet_rate"], 1.0)
    assert math.isclose(row["ppg"], 3.0)
