"""Caso de uso para buscar entradas historicas con filtros seguros."""

from __future__ import annotations

from history_service.application.dtos.history_dtos import (
    HistoryEntryOutputDTO,
    PaginatedHistoryOutputDTO,
    SearchHistoryInputDTO,
)
from history_service.config.logging_config import correlation_id_ctx, get_logger
from history_service.domain.exceptions.history_exceptions import (
    ForbiddenHistoryAccessError,
    InvalidHistoryQueryError,
)
from history_service.domain.interfaces.external_clients import (
    AuditClientInterface,
    AuditEventPayload,
    AuthClientInterface,
)
from history_service.domain.interfaces.history_repository import (
    HistoryRepositoryInterface,
)
from history_service.domain.value_objects.history_value_objects import (
    DateRange,
    PaginationParams,
)

logger = get_logger(__name__)


class SearchHistoryUseCase:
    """Busca entradas activas en una conversacion por texto, actor, accion o fechas."""

    def __init__(
        self,
        repository: HistoryRepositoryInterface,
        auth_client: AuthClientInterface,
        audit_client: AuditClientInterface,
        max_page_size: int = 100,
    ) -> None:
        """Inyecta repositorio, clientes externos y limite de paginacion."""
        self._repository = repository
        self._auth_client = auth_client
        self._audit_client = audit_client
        self._max_page_size = max_page_size

    def execute(
        self, dto: SearchHistoryInputDTO, bearer_token: str
    ) -> PaginatedHistoryOutputDTO:
        """Valida filtros, autoriza al usuario y ejecuta la busqueda paginada."""
        if not any([dto.keyword, dto.actor_id, dto.action, dto.from_date, dto.to_date]):
            raise InvalidHistoryQueryError(
                "Debes indicar al menos un criterio: keyword, actor_id, action, from_date o to_date."
            )

        cleaned_keyword = dto.keyword.strip() if dto.keyword else None
        if dto.keyword is not None and (not cleaned_keyword or len(cleaned_keyword) < 2):
            raise InvalidHistoryQueryError(
                "keyword debe tener al menos 2 caracteres utiles."
            )

        pagination = PaginationParams(
            limit=dto.limit,
            offset=dto.offset,
            max_limit=self._max_page_size,
        )
        date_range = DateRange(from_date=dto.from_date, to_date=dto.to_date)

        principal = self._auth_client.verify_user_token(bearer_token)
        if not self._auth_client.has_conversation_access(
            principal.subject_id, dto.conversation_id
        ):
            raise ForbiddenHistoryAccessError(
                "No tienes permiso para buscar en el historial de esta conversacion."
            )

        entries, total = self._repository.search_in_conversation(
            conversation_id=dto.conversation_id,
            pagination=pagination,
            date_range=date_range,
            keyword=cleaned_keyword,
            actor_id=dto.actor_id,
            action=dto.action,
        )

        items = [HistoryEntryOutputDTO.from_entity(entry) for entry in entries]
        has_more = (pagination.offset + len(items)) < total

        logger.info(
            "Busqueda en historial completada",
            extra={
                "extra_fields": {
                    "conversation_id": dto.conversation_id,
                    "user_id": principal.subject_id,
                    "has_keyword": bool(cleaned_keyword),
                    "has_actor_filter": bool(dto.actor_id),
                    "returned_count": len(items),
                }
            },
        )

        self._emit_audit(
            actor_id=principal.subject_id,
            conversation_id=dto.conversation_id,
            returned_count=len(items),
        )

        return PaginatedHistoryOutputDTO(
            conversation_id=dto.conversation_id,
            items=items,
            total=total,
            limit=pagination.limit,
            offset=pagination.offset,
            has_more=has_more,
        )

    def _emit_audit(
        self, actor_id: str, conversation_id: str, returned_count: int
    ) -> None:
        """Envia evento de busqueda al Audit Service."""
        try:
            self._audit_client.record_event(
                AuditEventPayload(
                    action="HISTORY_CONVERSATION_SEARCHED",
                    actor_id=actor_id,
                    resource_type="CONVERSATION_HISTORY",
                    resource_id=conversation_id,
                    outcome="SUCCESS",
                    correlation_id=correlation_id_ctx.get(),
                    metadata={"returned_count": returned_count},
                )
            )
        except Exception as exc:
            logger.warning(
                "No se pudo enviar evento de auditoria tras busqueda",
                extra={"extra_fields": {"error": str(exc)}},
            )
