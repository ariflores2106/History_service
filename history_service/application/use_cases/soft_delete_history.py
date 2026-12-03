"""Caso de uso para el borrado logico de una entrada del historial."""

from __future__ import annotations

from history_service.application.dtos.history_dtos import SoftDeleteHistoryInputDTO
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


class SoftDeleteHistoryUseCase:
    """Marca como eliminada una entrada historica verificando autorizacion."""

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

    def execute(self, dto: SoftDeleteHistoryInputDTO, bearer_token: str) -> None:
        """Valida permisos del actor, marca borrado logico y notifica auditoria."""
        principal = self._auth_client.verify_user_token(bearer_token)
        entry = self._repository.find_by_history_id(dto.history_id)

        if entry is None or entry.is_deleted:
            raise HistoryMessageNotFoundError(
                f"No se encontro la entrada historica activa {dto.history_id}."
            )

        is_admin = "ADMIN" in {role.upper() for role in principal.roles}
        if not is_admin:
            if not self._auth_client.has_conversation_access(
                principal.subject_id, entry.conversation_id
            ):
                raise ForbiddenHistoryAccessError(
                    "No tienes acceso a la conversacion de este registro."
                )
            if principal.subject_id != entry.actor_id:
                raise ForbiddenHistoryAccessError(
                    "Solo el autor original o un administrador puede eliminar este registro."
                )

        entry.mark_deleted(deleted_by=principal.subject_id)
        assert entry.deleted_at is not None
        updated = self._repository.soft_delete(
            history_id=entry.history_id,
            deleted_by=principal.subject_id,
            deleted_at=entry.deleted_at,
        )
        if not updated:
            raise HistoryMessageNotFoundError(
                f"El registro {dto.history_id} ya fue eliminado concurrentemente."
            )

        logger.info(
            "Entrada historica eliminada logicamente",
            extra={
                "extra_fields": {
                    "history_id": entry.history_id,
                    "message_id": entry.message_id,
                    "conversation_id": entry.conversation_id,
                    "deleted_by": principal.subject_id,
                }
            },
        )

        self._emit_audit(
            actor_id=principal.subject_id,
            history_id=entry.history_id,
            conversation_id=entry.conversation_id,
        )

    def _emit_audit(
        self, actor_id: str, history_id: str, conversation_id: str
    ) -> None:
        """Notifica el borrado logico al Audit Service."""
        try:
            self._audit_client.record_event(
                AuditEventPayload(
                    action="HISTORY_ENTRY_SOFT_DELETED",
                    actor_id=actor_id,
                    resource_type="MESSAGE_HISTORY",
                    resource_id=history_id,
                    outcome="SUCCESS",
                    correlation_id=correlation_id_ctx.get(),
                    metadata={"conversation_id": conversation_id},
                )
            )
        except Exception as exc:
            logger.warning(
                "No se pudo enviar evento de auditoria tras borrado logico",
                extra={"extra_fields": {"error": str(exc), "history_id": history_id}},
            )
