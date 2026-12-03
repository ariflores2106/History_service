"""Caso de uso para consultar el historial paginado de una conversacion."""

from __future__ import annotations

from history_service.application.dtos.history_dtos import (
    GetConversationHistoryInputDTO,
    HistoryEntryOutputDTO,
    PaginatedHistoryOutputDTO,
)
from history_service.config.logging_config import correlation_id_ctx, get_logger
from history_service.domain.exceptions.history_exceptions import (
    ForbiddenHistoryAccessError,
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


class GetConversationHistoryUseCase:
    """Obtiene las entradas historicas activas de una conversacion."""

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
        self, dto: GetConversationHistoryInputDTO, bearer_token: str
    ) -> PaginatedHistoryOutputDTO:
        """Valida parametros y permisos del usuario antes de devolver historial."""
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
                "No tienes permiso para consultar el historial de esta conversacion."
            )

        entries, total = self._repository.get_by_conversation(
            conversation_id=dto.conversation_id,
            pagination=pagination,
            date_range=date_range,
            include_deleted=False,
        )

        items = [HistoryEntryOutputDTO.from_entity(entry) for entry in entries]
        has_more = (pagination.offset + len(items)) < total

        logger.info(
            "Historial de conversacion consultado",
            extra={
                "extra_fields": {
                    "conversation_id": dto.conversation_id,
                    "user_id": principal.subject_id,
                    "returned_count": len(items),
                    "total": total,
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
        """Envia evento de lectura al Audit Service sin bloquear la respuesta."""
        try:
            self._audit_client.record_event(
                AuditEventPayload(
                    action="HISTORY_CONVERSATION_READ",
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
                "No se pudo enviar evento de auditoria tras lectura de historial",
                extra={"extra_fields": {"error": str(exc)}},
            )
