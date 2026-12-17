from __future__ import annotations

from fastapi import APIRouter

from tm_api import db
from tm_api.schemas import (
    AnalyticsSummaryResponse,
    AuditReportResponse,
    FilterOptionsResponse,
    WeightSimulationRequest,
    WeightSimulationResponse,
    WeightsMetadataResponse,
)

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("/summary", response_model=AnalyticsSummaryResponse)
def analytics_summary() -> AnalyticsSummaryResponse:
    """Resumo macro de toda a serie historica (temporadas, nacionalidades, clubes e posicoes)."""
    return AnalyticsSummaryResponse(**db.get_analytics_summary())


@router.get("/filters", response_model=FilterOptionsResponse)
def filter_options() -> FilterOptionsResponse:
    """Retorna valores unicos disponiveis para popular filtros de interface."""
    return FilterOptionsResponse(**db.get_filter_options())


@router.get("/weights", response_model=WeightsMetadataResponse)
def default_weights() -> WeightsMetadataResponse:
    """Retorna os pesos padrao por macro-posicao lidos do metadata.json do contrato Gold."""
    meta = db.load_metadata()
    return WeightsMetadataResponse(
        contract_version=meta.get("contract_version"),
        default_position_weights=meta.get("default_position_weights", {}),
        subscore_columns=meta.get("subscore_columns", []),
    )


@router.get("/audit", response_model=AuditReportResponse)
def audit_report() -> AuditReportResponse:
    """Retorna proveniencia, hashes SHA-256, contratos de qualidade e excecoes do dataset."""
    return AuditReportResponse(**db.get_audit_report())


@router.post("/simulate-score", response_model=WeightSimulationResponse)
def simulate_score(request: WeightSimulationRequest) -> WeightSimulationResponse:
    """Recalcula o performance_score ao vivo com pesos customizados sobre os sub-scores Gold."""
    payload = db.simulate_performance_score(
        request.season,
        request.macro_position,
        request.weights,
    )
    return WeightSimulationResponse(**payload)
