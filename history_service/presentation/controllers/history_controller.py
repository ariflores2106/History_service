"""Controladores REST exclusivos del subsistema History Service."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Path, Query, Response, status

from history_service.application.dtos.history_dtos import (
    GetConversationHistoryInputDTO,
    GetMessageVersionsInputDTO,
    SearchHistoryInputDTO,
    SoftDeleteHistoryInputDTO,
)
from history_service.application.services.history_service import (
    HistoryApplicationService,
)
from history_service.config.settings import Settings
from history_service.domain.value_objects.history_value_objects import HistoryAction
from history_service.presentation.dependencies.container import (
    extract_bearer_token,
    extract_service_token,
    get_app_settings,
    get_history_service,
)
from history_service.presentation.schemas.history_schemas import (
    HealthCheckResponse,
    HistoryEntryResponse,
    MessageVersionsResponse,
    PaginatedHistoryResponse,
    RecordHistoryRequest,
)

router = APIRouter(tags=["History Service"])


@router.get(
    "/health",
    response_model=HealthCheckResponse,
    status_code=status.HTTP_200_OK,
    summary="Health check para Monitoring Service (VM8)",
)
def health_check(
    service: HistoryApplicationService = Depends(get_history_service),
    settings: Settings = Depends(get_app_settings),
) -> HealthCheckResponse:
    """Reporta el estado del proceso y de la conexion hacia Oracle 19c."""
    db_ok = service.check_database_health()
    return HealthCheckResponse(
        service=settings.service_name,
        version=settings.service_version,
        status="healthy" if db_ok else "degraded",
        database="connected" if db_ok else "disconnected",
        timestamp=datetime.now(timezone.utc),
    )


@router.post(
    "/api/v1/history/entries",
    response_model=HistoryEntryResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Registrar creacion o modificacion de mensaje (consumido por VM2)",
)
def record_history_entry(
    payload: RecordHistoryRequest,
    service_token: str = Depends(extract_service_token),
    service: HistoryApplicationService = Depends(get_history_service),
) -> HistoryEntryResponse:
    """Archiva un evento de creacion o modificacion proveniente de Message Service."""
    result = service.record_entry(
        dto=payload.to_input_dto(),
        service_token=service_token,
    )
    return HistoryEntryResponse.from_dto(result)


@router.get(
    "/api/v1/history/messages/{message_id}/versions",
    response_model=MessageVersionsResponse,
    status_code=status.HTTP_200_OK,
    summary="Consultar historial de versiones de un mensaje (consumido por VM1)",
)
def get_message_versions(
    message_id: str = Path(..., min_length=1, max_length=36),
    bearer_token: str = Depends(extract_bearer_token),
    service: HistoryApplicationService = Depends(get_history_service),
) -> MessageVersionsResponse:
    """Retorna todas las versiones activas registradas para un mensaje."""
    result = service.get_message_versions(
        dto=GetMessageVersionsInputDTO(message_id=message_id),
        bearer_token=bearer_token,
    )
    return MessageVersionsResponse.from_dto(result)


@router.get(
    "/api/v1/history/conversations/{conversation_id}",
    response_model=PaginatedHistoryResponse,
    status_code=status.HTTP_200_OK,
    summary="Consultar historial paginado de una conversacion (consumido por VM1)",
)
def get_conversation_history(
    conversation_id: str = Path(..., min_length=1, max_length=36),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    from_date: datetime | None = Query(default=None),
    to_date: datetime | None = Query(default=None),
    bearer_token: str = Depends(extract_bearer_token),
    service: HistoryApplicationService = Depends(get_history_service),
) -> PaginatedHistoryResponse:
    """Retorna las entradas historicas activas de una conversacion paginadas."""
    result = service.get_conversation_history(
        dto=GetConversationHistoryInputDTO(
            conversation_id=conversation_id,
            limit=limit,
            offset=offset,
            from_date=from_date,
            to_date=to_date,
        ),
        bearer_token=bearer_token,
    )
    return PaginatedHistoryResponse.from_dto(result)


@router.get(
    "/api/v1/history/conversations/{conversation_id}/search",
    response_model=PaginatedHistoryResponse,
    status_code=status.HTTP_200_OK,
    summary="Buscar en el historial de una conversacion (consumido por VM1)",
)
def search_conversation_history(
    conversation_id: str = Path(..., min_length=1, max_length=36),
    keyword: str | None = Query(default=None, max_length=200),
    actor_id: str | None = Query(default=None, max_length=36),
    action: HistoryAction | None = Query(default=None),
    from_date: datetime | None = Query(default=None),
    to_date: datetime | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    bearer_token: str = Depends(extract_bearer_token),
    service: HistoryApplicationService = Depends(get_history_service),
) -> PaginatedHistoryResponse:
    """Ejecuta una busqueda filtrada y paginada en la conversacion indicada."""
    result = service.search_history(
        dto=SearchHistoryInputDTO(
            conversation_id=conversation_id,
            keyword=keyword,
            actor_id=actor_id,
            action=action,
            from_date=from_date,
            to_date=to_date,
            limit=limit,
            offset=offset,
        ),
        bearer_token=bearer_token,
    )
    return PaginatedHistoryResponse.from_dto(result)


@router.delete(
    "/api/v1/history/entries/{history_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Borrado logico de una entrada historica (consumido por VM1)",
)
def soft_delete_history_entry(
    history_id: str = Path(..., min_length=1, max_length=36),
    bearer_token: str = Depends(extract_bearer_token),
    service: HistoryApplicationService = Depends(get_history_service),
) -> Response:
    """Marca como eliminada logicamente una entrada historica autorizada."""
    service.soft_delete_entry(
        dto=SoftDeleteHistoryInputDTO(history_id=history_id),
        bearer_token=bearer_token,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
