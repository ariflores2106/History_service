"""Caso de uso para consultar el historial de versiones de un mensaje."""

from __future__ import annotations

from history_service.application.dtos.history_dtos import (
    GetMessageVersionsInputDTO,
    HistoryEntryOutputDTO,
    MessageVersionsOutputDTO,
)
from history_service.config.logging_config import correlation_id_ctx, get_logger
from history_service.domain.exceptions.history_exceptions import (
    ForbiddenHistoryAccessError,
    HistoryMessageNotFoundError,
)
from history_service.domain.interfaces.external_clients import (
    AuditClientInterface,
    AuditEventPayload,
    AuthClientInterface,
)
from history_service.domain.interfaces.history_repository import (
    HistoryRepositoryInterface,
)

logger = get_logger(__name__)


class GetMessageVersionsUseCase:
    """Recupera todas las versiones de creacion y modificacion de un mensaje."""

    def __init__(
        self,
        repository: HistoryRepositoryInterface,
        auth_client: AuthClientInterface,
        audit_client: AuditClientInterface,
    ) -> None:
        """Inyecta repositorio y clientes de autenticacion y auditoria."""
        self._repository = repository
        self._auth_client = auth_client
        self._audit_client = audit_client

    def execute(
        self, dto: GetMessageVersionsInputDTO, bearer_token: str
    ) -> MessageVersionsOutputDTO:
        """Valida acceso del usuario y retorna las versiones del mensaje."""
        principal = self._auth_client.verify_user_token(bearer_token)
        entries = self._repository.get_by_message_id(
            message_id=dto.message_id, include_deleted=False
        )
        if not entries:
            raise HistoryMessageNotFoundError(
                f"No existe historial activo para el mensaje {dto.message_id}."
            )

        conversation_id = entries[0].conversation_id
        if not self._auth_client.has_conversation_access(
            principal.subject_id, conversation_id
        ):
            raise ForbiddenHistoryAccessError(
                "No tienes permiso para ver el historial de este mensaje."
            )

        versions = [HistoryEntryOutputDTO.from_entity(entry) for entry in entries]

        logger.info(
            "Versiones de mensaje consultadas",
            extra={
                "extra_fields": {
                    "message_id": dto.message_id,
                    "conversation_id": conversation_id,
                    "user_id": principal.subject_id,
                    "versions_count": len(versions),
                }
            },
        )

        self._emit_audit(
            actor_id=principal.subject_id,
            message_id=dto.message_id,
            versions_count=len(versions),
        )

        return MessageVersionsOutputDTO(
            message_id=dto.message_id,
            conversation_id=conversation_id,
            total_versions=len(versions),
            versions=versions,
        )

    def _emit_audit(
        self, actor_id: str, message_id: str, versions_count: int
    ) -> None:
        """Notifica la consulta de versiones al Audit Service."""
        try:
            self._audit_client.record_event(
                AuditEventPayload(
                    action="HISTORY_MESSAGE_VERSIONS_READ",
                    actor_id=actor_id,
                    resource_type="MESSAGE_HISTORY",
                    resource_id=message_id,
                    outcome="SUCCESS",
                    correlation_id=correlation_id_ctx.get(),
                    metadata={"versions_count": versions_count},
                )
            )
        except Exception as exc:
            logger.warning(
                "No se pudo enviar evento de auditoria tras lectura de versiones",
                extra={"extra_fields": {"error": str(exc)}},
            )
