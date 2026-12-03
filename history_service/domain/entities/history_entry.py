"""Entidad principal del dominio de History Service."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from uuid import uuid4

from history_service.domain.exceptions.history_exceptions import (
    InvalidHistoryEntityError,
)
from history_service.domain.value_objects.history_value_objects import (
    ContentType,
    FileAttachmentRef,
    HistoryAction,
    ensure_utc,
)


@dataclass
class HistoryEntry:
    """Representa una entrada de creacion, modificacion o borrado en MESSAGE_HISTORY."""

    message_id: str
    conversation_id: str
    actor_id: str
    action: HistoryAction
    new_content: str
    occurred_at: datetime
    previous_content: str | None = None
    content_type: ContentType = ContentType.TEXT
    is_encrypted: bool = False
    version_number: int = 1
    attachments: tuple[FileAttachmentRef, ...] = field(default_factory=tuple)
    history_id: str = field(default_factory=lambda: str(uuid4()))
    recorded_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    is_deleted: bool = False
    deleted_at: datetime | None = None
    deleted_by: str | None = None

    def __post_init__(self) -> None:
        """Valida las invariantes de negocio de la entrada historica."""
        self.history_id = self._validate_id(self.history_id, "history_id")
        self.message_id = self._validate_id(self.message_id, "message_id")
        self.conversation_id = self._validate_id(
            self.conversation_id, "conversation_id"
        )
        self.actor_id = self._validate_id(self.actor_id, "actor_id")

        if isinstance(self.action, str):
            try:
                self.action = HistoryAction(self.action.upper())
            except ValueError as exc:
                raise InvalidHistoryEntityError(
                    f"Accion historica invalida: {self.action}"
                ) from exc

        if isinstance(self.content_type, str):
            try:
                self.content_type = ContentType(self.content_type.upper())
            except ValueError as exc:
                raise InvalidHistoryEntityError(
                    f"Tipo de contenido invalido: {self.content_type}"
                ) from exc

        if not self.new_content or not self.new_content.strip():
            raise InvalidHistoryEntityError("new_content no puede estar vacio.")
        if len(self.new_content) > 16384:
            raise InvalidHistoryEntityError(
                "new_content excede el limite de 16384 caracteres."
            )

        if self.action == HistoryAction.MODIFIED and (
            self.previous_content is None or not self.previous_content.strip()
        ):
            raise InvalidHistoryEntityError(
                "Una modificacion debe incluir previous_content."
            )

        if self.version_number < 1:
            raise InvalidHistoryEntityError("version_number debe ser mayor o igual a 1.")

        self.occurred_at = ensure_utc(self.occurred_at)
        self.recorded_at = ensure_utc(self.recorded_at)
        if self.deleted_at is not None:
            self.deleted_at = ensure_utc(self.deleted_at)

    @staticmethod
    def _validate_id(value: str, field_name: str) -> str:
        """Verifica que un identificador tenga entre 1 y 36 caracteres."""
        cleaned = value.strip() if isinstance(value, str) else ""
        if not cleaned or len(cleaned) > 36:
            raise InvalidHistoryEntityError(
                f"{field_name} debe tener entre 1 y 36 caracteres."
            )
        return cleaned

    def mark_deleted(self, deleted_by: str) -> None:
        """Aplica borrado logico sobre la entrada historica."""
        if self.is_deleted:
            raise InvalidHistoryEntityError(
                f"El registro historico {self.history_id} ya esta eliminado."
            )
        actor = self._validate_id(deleted_by, "deleted_by")
        self.is_deleted = True
        self.deleted_by = actor
        self.deleted_at = datetime.now(timezone.utc)
