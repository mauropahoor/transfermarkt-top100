from __future__ import annotations

import json
from pathlib import Path

import pytest

from tm_pipeline.ingestion.dataset_loader import (
    REQUIRED_TABLES,
    resolve_table_path,
    run_diagnostics,
)


def _write_csv(path: Path, content: str) -> None:
    path.write_text(content.strip() + "\n", encoding="utf-8")


def _seed_minimal_dataset(dataset_dir: Path) -> None:
    dataset_dir.mkdir(parents=True, exist_ok=True)
    _write_csv(
        dataset_dir / "players.csv",
        """
player_id,name,position,date_of_birth,country_of_citizenship
1,Player One,Attack,1995-05-01,Brazil
2,Player Two,Defender,1994-03-10,France
3,Player Three,Goalkeeper,1992-01-15,Germany
""",
    )
    _write_csv(
        dataset_dir / "clubs.csv",
        """
club_id,name,domestic_competition_id
10,Club A,ES1
20,Club B,GB1
""",
    )
    _write_csv(
        dataset_dir / "competitions.csv",
        """
competition_id,name,type,sub_type
ES1,LaLiga,domestic_league,first_tier
CL,Champions League,international_cup,uefa_champions_league
""",
    )
    _write_csv(
        dataset_dir / "player_valuations.csv",
        """
player_id,date,market_value_in_eur,current_club_id
1,2017-05-15,50000000,10
2,2017-06-30,40000000,20
1,2018-06-01,80000000,10
2,2018-06-20,60000000,20
3,2018-06-30,30000000,20
""",
    )
    _write_csv(
        dataset_dir / "games.csv",
        """
game_id,competition_id,season,date,home_club_id,away_club_id,home_club_goals,away_club_goals
100,ES1,2017,2018-02-10,10,20,2,0
""",
    )
    _write_csv(
        dataset_dir / "appearances.csv",
        """
appearance_id,game_id,player_id,player_club_id,date,goals,assists,minutes_played
100_1,100,1,10,2018-02-10,1,0,90
100_2,100,2,20,2018-02-10,0,0,90
""",
    )
    _write_csv(
        dataset_dir / "game_lineups.csv",
        """
game_lineups_id,game_id,player_id,type,position
1,100,1,starting_lineup,Centre-Forward
2,100,2,starting_lineup,Centre-Back
""",
    )


def test_resolve_table_path_prefers_csv_gz(tmp_path: Path) -> None:
    (tmp_path / "players.csv").write_text("player_id\n1\n", encoding="utf-8")
    assert resolve_table_path(tmp_path, "players") == tmp_path / "players.csv"

    (tmp_path / "players.csv.gz").write_bytes(b"fake")
    assert resolve_table_path(tmp_path, "players") == tmp_path / "players.csv.gz"


def test_run_diagnostics_raises_when_tables_missing(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="Tabelas ausentes"):
        run_diagnostics(tmp_path, tmp_path / "report.json")


def test_run_diagnostics_generates_report_and_detects_gaps(tmp_path: Path) -> None:
    dataset_dir = tmp_path / "tm_dataset"
    report_path = tmp_path / "processed" / "diagnostics_report.json"
    _seed_minimal_dataset(dataset_dir)

    report = run_diagnostics(
        dataset_dir,
        report_path,
        first_season_start_year=2016,
        last_season_start_year=2018,
        full_performance_start_year=2017,
        top_n=2,
    )

    assert report_path.exists()
    persisted = json.loads(report_path.read_text(encoding="utf-8"))
    assert set(persisted["tables"].keys()) == set(REQUIRED_TABLES)
    assert persisted["tables"]["player_valuations"]["rows"] == 5

    by_season = {row["season"]: row for row in report["seasons_coverage"]}
    assert by_season["2016/17"]["dataset_tier"] == "valuation_only"
    assert by_season["2016/17"]["valued_players"] == 2
    assert by_season["2016/17"]["needs_valuation_scrape"] is False
    assert by_season["2016/17"]["needs_performance_scrape"] is False

    assert by_season["2017/18"]["dataset_tier"] == "full_performance"
    assert by_season["2017/18"]["valued_players"] == 3
    assert by_season["2017/18"]["appearances_rows"] == 2
    assert by_season["2017/18"]["needs_valuation_scrape"] is False
    assert by_season["2017/18"]["needs_performance_scrape"] is False

    assert by_season["2018/19"]["dataset_tier"] == "full_performance"
    assert by_season["2018/19"]["valued_players"] == 0
    assert by_season["2018/19"]["needs_valuation_scrape"] is True
    assert by_season["2018/19"]["needs_performance_scrape"] is True

    assert report["gaps"]["missing_valuation_seasons"] == ["2018/19"]
    assert report["gaps"]["missing_performance_seasons"] == ["2018/19"]
    assert len(report["competition_types"]) == 2
