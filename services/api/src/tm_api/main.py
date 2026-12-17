from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from tm_api import __version__, db
from tm_api.config import get_settings
from tm_api.routes import analytics, players, rankings
from tm_api.schemas import HealthResponse

app = FastAPI(
    title="Transfermarkt Top 100 API",
    version=__version__,
    description=(
        "API somente leitura sobre o contrato de dados /data/curated/top100_by_season.parquet "
        "(100% Transfermarkt, corte 30/06)."
    ),
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

app.include_router(rankings.router)
app.include_router(players.router)
app.include_router(analytics.router)


@app.get("/health", response_model=HealthResponse, tags=["system"])
def health() -> HealthResponse:
    """Verifica saude da API e disponibilidade do dataset Gold."""
    settings = get_settings()
    parquet_path = settings.gold_parquet_path
    ready = parquet_path.exists()
    meta = db.load_metadata() if ready else {}
    return HealthResponse(
        status="ok",
        service="tm-api",
        version=__version__,
        curated_dataset_ready=ready,
        curated_path=str(parquet_path),
        contract_version=meta.get("contract_version"),
        total_rows=db.get_dataset_row_count() if ready else None,
    )
