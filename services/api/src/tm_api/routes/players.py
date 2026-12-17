from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query

from tm_api import db
from tm_api.schemas import PlayerHistoryResponse, PlayerSearchItem

router = APIRouter(prefix="/players", tags=["players"])


@router.get("/search", response_model=list[PlayerSearchItem])
def search_players(
    q: Annotated[str, Query(min_length=2, description="Trecho do nome do jogador")],
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
) -> list[PlayerSearchItem]:
    """Busca jogadores presentes no recorte historico Top 100."""
    return [PlayerSearchItem(**row) for row in db.search_players(q, limit=limit)]


@router.get("/{player_id}/history", response_model=PlayerHistoryResponse)
def get_player_history(player_id: int) -> PlayerHistoryResponse:
    """Retorna a trajetoria completa de um jogador nas temporadas em que esteve no Top 100."""
    return PlayerHistoryResponse(**db.get_player_history(player_id))
