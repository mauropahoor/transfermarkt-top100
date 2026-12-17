from __future__ import annotations

from datetime import date
from pathlib import Path

from tm_pipeline.schemas import map_macro_position
from tm_pipeline.transform.valuations import build_top100_valuations


def _write_csv(path: Path, content: str) -> None:
    path.write_text(content.strip() + "\n", encoding="utf-8")


def _seed_valuation_fixture(dataset_dir: Path) -> None:
    dataset_dir.mkdir(parents=True, exist_ok=True)
    _write_csv(
        dataset_dir / "players.csv",
        """
player_id,name,position,sub_position,date_of_birth,country_of_citizenship,url
1,June Birthday,Attack,Right Winger,1995-06-30 00:00:00,Brazil,https://tm/1
2,July Birthday,Defender,Centre-Back,1995-07-01 00:00:00,France,https://tm/2
3,Missing Pos Fallback,Missing,Central Midfield,1998-01-10 00:00:00,Spain,https://tm/3
4,Tied Older Date,Goalkeeper,Goalkeeper,1992-05-05 00:00:00,Germany,https://tm/4
""",
    )
    _write_csv(
        dataset_dir / "clubs.csv",
        """
club_id,name,domestic_competition_id
10,Club Alpha,ES1
20,Club Beta,GB1
""",
    )
    _write_csv(
        dataset_dir / "competitions.csv",
        """
competition_id,name,type,sub_type
ES1,LaLiga,domestic_league,first_tier
GB1,Premier League,domestic_league,first_tier
""",
    )
    # Regras testadas:
    # - Player 1: teve pico 120M em dez/2017 mas caiu para 90M em jun/2018 -> ultima vigente (90M)
    # - Player 1: avaliacao em 2018-07-01 (150M) NAO entra em 2017/18, entra apenas em 2018/19
    # - Player 2: avaliacao em 2017-06-29 (200M) entra em 2016/17, NAO entra em 2017/18
    # - Player 3 e 4: empatados em 80M em 2017/18 (desempate por data mais recente)
    _write_csv(
        dataset_dir / "player_valuations.csv",
        (
            "player_id,date,market_value_in_eur,current_club_name,"
            "current_club_id,player_club_domestic_competition_id\n"
            "2,2017-06-29,200000000,Club Beta,20,GB1\n"
            "1,2017-12-15,120000000,Club Alpha,10,ES1\n"
            "1,2018-06-10,90000000,Club Alpha,10,ES1\n"
            "1,2018-07-01,150000000,Club Beta,20,GB1\n"
            "3,2018-06-30,80000000,Club Alpha,10,ES1\n"
            "4,2018-05-01,80000000,Club Beta,20,GB1\n"
        ),
    )


def test_map_macro_position_with_fallback() -> None:
    assert map_macro_position("Attack") == "FWD"
    assert map_macro_position("Goalkeeper") == "GK"
    assert map_macro_position("Missing", "Central Midfield") == "MID"
    assert map_macro_position("Missing", "Unknown") is None


def test_build_top100_valuations_cutoff_age_tiebreak_and_tier(tmp_path: Path) -> None:
    dataset_dir = tmp_path / "tm_dataset"
    out_path = tmp_path / "processed" / "top100.parquet"
    _seed_valuation_fixture(dataset_dir)

    df, summary = build_top100_valuations(
        dataset_dir,
        out_path,
        first_season_start_year=2016,
        last_season_start_year=2018,
        full_performance_start_year=2017,
        top_n=10,
    )

    assert out_path.exists()
    assert summary["seasons_count"] == 3

    # 2016/17 -> valuation_only, apenas Player 2 (nascido 1995-07-01 -> 21 anos em 2017-06-30)
    s16 = df.filter(df["season"] == "2016/17").to_dicts()
    assert len(s16) == 1
    assert s16[0]["dataset_tier"] == "valuation_only"
    assert s16[0]["player_id"] == 2
    assert s16[0]["age_in_season"] == 21
    assert s16[0]["macro_position"] == "DEF"

    # 2017/18 -> full_performance:
    # #1 Player 1 (90M, ultima vigente em 2018-06-10, nascido 1995-06-30 -> 23 anos exatos)
    # #2 Player 3 (80M em 2018-06-30, fallback sub_position -> MID)
    # #3 Player 4 (80M em 2018-05-01, desempate por valuation_date DESC -> GK)
    # Player 2 NAO aparece pois sua avaliacao foi em 2017-06-29 (temporada anterior)
    s17 = df.filter(df["season"] == "2017/18").to_dicts()
    assert [r["player_id"] for r in s17] == [1, 3, 4]
    assert [r["rank"] for r in s17] == [1, 2, 3]
    assert s17[0]["dataset_tier"] == "full_performance"
    assert s17[0]["market_value_eur"] == 90_000_000
    assert s17[0]["valuation_date"] == date(2018, 6, 10)
    assert s17[0]["age_in_season"] == 23
    assert s17[0]["competition_name"] == "LaLiga"
    assert s17[1]["macro_position"] == "MID"
    assert s17[2]["macro_position"] == "GK"

    # 2018/19 -> recebe a avaliacao de 2018-07-01 do Player 1 (150M, Club Beta)
    s18 = df.filter(df["season"] == "2018/19").to_dicts()
    assert len(s18) == 1
    assert s18[0]["player_id"] == 1
    assert s18[0]["market_value_eur"] == 150_000_000
    assert s18[0]["club_name"] == "Club Beta"
    assert s18[0]["age_in_season"] == 24
