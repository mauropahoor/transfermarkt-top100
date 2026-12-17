from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query

from tm_api import db
from tm_api.schemas import MacroPosition, SeasonSummary, SeasonTop100Response

router = APIRouter(prefix="/seasons", tags=["rankings"])


@router.get("", response_model=list[SeasonSummary])
def list_seasons() -> list[SeasonSummary]:
    """Lista todas as temporadas disponiveis com metricas agregadas e dataset_tier."""
    return [SeasonSummary(**row) for row in db.list_seasons()]


@router.get("/{season}/top100", response_model=SeasonTop100Response)
def get_season_top100(
    season: str,
    macro_position: Annotated[MacroPosition | None, Query()] = None,
    nationality: Annotated[str | None, Query()] = None,
    club: Annotated[str | None, Query()] = None,
    competition: Annotated[str | None, Query()] = None,
    min_age: Annotated[int | None, Query(ge=14, le=50)] = None,
    max_age: Annotated[int | None, Query(ge=14, le=50)] = None,
    sort_by: Annotated[str, Query()] = "rank",
    sort_order: Annotated[str, Query(pattern="^(asc|desc)$")] = "asc",
    limit: Annotated[int, Query(ge=1, le=100)] = 100,
) -> SeasonTop100Response:
    """Retorna o Top 100 de uma temporada (aceita '2023-24' ou '2023%2F24') com filtros."""
    payload = db.get_season_top100(
        season,
        macro_position=macro_position,
        nationality=nationality,
        club=club,
        competition=competition,
        min_age=min_age,
        max_age=max_age,
        sort_by=sort_by,
        sort_order=sort_order,
        limit=limit,
    )
    return SeasonTop100Response(**payload)
