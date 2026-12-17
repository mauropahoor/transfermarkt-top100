from __future__ import annotations

from datetime import date
from enum import StrEnum

from pydantic import BaseModel, Field


class DatasetTier(StrEnum):
    VALUATION_ONLY = "valuation_only"
    FULL_PERFORMANCE = "full_performance"


class MacroPosition(StrEnum):
    GK = "GK"
    DEF = "DEF"
    MID = "MID"
    FWD = "FWD"


POSITION_TO_MACRO: dict[str, MacroPosition] = {
    "goalkeeper": MacroPosition.GK,
    "defender": MacroPosition.DEF,
    "midfield": MacroPosition.MID,
    "attack": MacroPosition.FWD,
}

SUB_POSITION_TO_MACRO: dict[str, MacroPosition] = {
    "goalkeeper": MacroPosition.GK,
    "centre-back": MacroPosition.DEF,
    "left-back": MacroPosition.DEF,
    "right-back": MacroPosition.DEF,
    "defensive midfield": MacroPosition.MID,
    "central midfield": MacroPosition.MID,
    "attacking midfield": MacroPosition.MID,
    "left midfield": MacroPosition.MID,
    "right midfield": MacroPosition.MID,
    "left winger": MacroPosition.FWD,
    "right winger": MacroPosition.FWD,
    "second striker": MacroPosition.FWD,
    "centre-forward": MacroPosition.FWD,
}


def map_macro_position(position: str | None, sub_position: str | None = None) -> str | None:
    """Converte position/sub_position do Transfermarkt para GK/DEF/MID/FWD."""
    if position:
        mapped = POSITION_TO_MACRO.get(position.strip().lower())
        if mapped is not None:
            return mapped.value
    if sub_position:
        mapped = SUB_POSITION_TO_MACRO.get(sub_position.strip().lower())
        if mapped is not None:
            return mapped.value
    return None


class Top100ValuationRecord(BaseModel):
    season: str
    season_start_year: int
    cutoff_date: date
    dataset_tier: DatasetTier
    rank: int = Field(ge=1, le=100)
    player_id: int
    player_name: str
    position: str | None = None
    sub_position: str | None = None
    macro_position: MacroPosition | None = None
    birth_date: date | None = None
    age_in_season: int | None = Field(default=None, ge=14, le=50)
    nationality: str | None = None
    club_id: int | None = None
    club_name: str | None = None
    competition_id: str | None = None
    competition_name: str | None = None
    market_value_eur: int = Field(gt=0)
    valuation_date: date
    source_url: str | None = None
