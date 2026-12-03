"""Caso de uso para registrar eventos de creacion o modificacion de mensajes."""

from __future__ import annotations

from history_service.application.dtos.history_dtos import (
    HistoryEntryOutputDTO,
    RecordHistoryEntryInputDTO,
)
from history_service.config.logging_config import correlation_id_ctx, get_logger
from history_service.domain.entities.history_entry import HistoryEntry
from history_service.domain.exceptions.history_exceptions import (
    DuplicateHistoryMessageError,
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
from history_service.domain.value_objects.history_value_objects import (
    FileAttachmentRef,
    HistoryAction,
)

logger = get_logger(__name__)


class RecordHistoryEntryUseCase:
    """Archiva una creacion o modificacion proveniente de Message Service (VM2)."""

    def __init__(
        self,
        repository: HistoryRepositoryInterface,
        auth_client: AuthClientInterface,
        audit_client: AuditClientInterface,
    ) -> None:
        """Inyecta el repositorio y los clientes abstractos externos."""
        self._repository = repository
        self._auth_client = auth_client
        self._audit_client = audit_client

    def execute(
        self, dto: RecordHistoryEntryInputDTO, service_token: str
    ) -> HistoryEntryOutputDTO:
        """Valida permisos S2S, calcula version, persiste y audita el evento."""
        principal = self._auth_client.verify_service_token(service_token)
        if not principal.is_service or "history:write" not in principal.scopes:
            raise ForbiddenHistoryAccessError(
                "El servicio solicitante no posee el permiso history:write."
            )

        latest_version = self._repository.get_latest_version_number(dto.message_id)
        if dto.action == HistoryAction.CREATED and latest_version > 0:
            raise DuplicateHistoryMessageError(
                f"El mensaje {dto.message_id} ya tiene registrada su creacion."
            )
        if dto.action == HistoryAction.MODIFIED and latest_version == 0:
            raise HistoryMessageNotFoundError(
                f"No existe registro de creacion previo para modificar {dto.message_id}."
            )

        attachments = tuple(
            FileAttachmentRef(
                file_id=att.file_id,
                original_filename=att.original_filename,
                mime_type=att.mime_type,
                file_size_bytes=att.file_size_bytes,
                sha256_hash=att.sha256_hash,
            )
            for att in dto.attachments
        )

        entry = HistoryEntry(
            message_id=dto.message_id,
            conversation_id=dto.conversation_id,
            actor_id=dto.actor_id,
            action=dto.action,
            previous_content=dto.previous_content,
            new_content=dto.new_content,
            content_type=dto.content_type,
            is_encrypted=dto.is_encrypted,
            version_number=latest_version + 1,
            attachments=attachments,
            occurred_at=dto.occurred_at,
        )

        saved = self._repository.save(entry)

        logger.info(
            "Entrada historica registrada correctamente",
            extra={
                "extra_fields": {
                    "history_id": saved.history_id,
                    "message_id": saved.message_id,
                    "conversation_id": saved.conversation_id,
                    "action": saved.action.value,
                    "version_number": saved.version_number,
                    "caller_service": principal.subject_id,
                }
            },
        )

        self._emit_audit(
            actor_id=principal.subject_id,
            entry=saved,
        )
        return HistoryEntryOutputDTO.from_entity(saved)

    def _emit_audit(self, actor_id: str, entry: HistoryEntry) -> None:
        """Envía evento de auditoria de forma tolerante a fallos."""
        try:
            self._audit_client.record_event(
                AuditEventPayload(
                    action=f"HISTORY_ENTRY_{entry.action.value}",
                    actor_id=actor_id,
                    resource_type="MESSAGE_HISTORY",
                    resource_id=entry.history_id,
                    outcome="SUCCESS",
                    correlation_id=correlation_id_ctx.get(),
                    metadata={
                        "message_id": entry.message_id,
                        "conversation_id": entry.conversation_id,
                        "version_number": entry.version_number,
                    },
                )
            )
        except Exception as exc:
            logger.warning(
                "No se pudo enviar evento de auditoria tras registro historico",
                extra={"extra_fields": {"error": str(exc), "history_id": entry.history_id}},
            )
