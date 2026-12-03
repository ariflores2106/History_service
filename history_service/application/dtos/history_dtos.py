"""DTOs de entrada y salida de la capa de aplicacion de History Service."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from history_service.domain.entities.history_entry import HistoryEntry
from history_service.domain.value_objects.history_value_objects import (
    ContentType,
    FileAttachmentRef,
    HistoryAction,
)


@dataclass(frozen=True)
class FileAttachmentDTO:
    """DTO de solo lectura para metadatos de archivos asociados a un mensaje."""

    file_id: str
    original_filename: str
    mime_type: str
    file_size_bytes: int
    sha256_hash: str

    @classmethod
    def from_value_object(cls, ref: FileAttachmentRef) -> "FileAttachmentDTO":
        """Convierte un FileAttachmentRef del dominio a DTO."""
        return cls(
            file_id=ref.file_id,
            original_filename=ref.original_filename,
            mime_type=ref.mime_type,
            file_size_bytes=ref.file_size_bytes,
            sha256_hash=ref.sha256_hash,
        )


@dataclass(frozen=True)
class RecordHistoryEntryInputDTO:
    """Datos requeridos para registrar la creacion o modificacion de un mensaje."""

    message_id: str
    conversation_id: str
    actor_id: str
    action: HistoryAction
    new_content: str
    occurred_at: datetime
    previous_content: str | None = None
    content_type: ContentType = ContentType.TEXT
    is_encrypted: bool = False
    attachments: tuple[FileAttachmentDTO, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class GetMessageVersionsInputDTO:
    """Datos requeridos para consultar todas las versiones de un mensaje."""

    message_id: str


@dataclass(frozen=True)
class GetConversationHistoryInputDTO:
    """Datos requeridos para obtener el historial paginado de una conversacion."""

    conversation_id: str
    limit: int = 50
    offset: int = 0
    from_date: datetime | None = None
    to_date: datetime | None = None


@dataclass(frozen=True)
class SearchHistoryInputDTO:
    """Criterios de busqueda filtrada dentro de una conversacion."""

    conversation_id: str
    keyword: str | None = None
    actor_id: str | None = None
    action: HistoryAction | None = None
    from_date: datetime | None = None
    to_date: datetime | None = None
    limit: int = 50
    offset: int = 0


@dataclass(frozen=True)
class SoftDeleteHistoryInputDTO:
    """Datos requeridos para eliminar logicamente una entrada historica."""

    history_id: str


@dataclass(frozen=True)
class HistoryEntryOutputDTO:
    """Representacion serializable de una entrada historica."""

    history_id: str
    message_id: str
    conversation_id: str
    actor_id: str
    action: str
    previous_content: str | None
    new_content: str
    content_type: str
    is_encrypted: bool
    version_number: int
    attachments: list[FileAttachmentDTO]
    occurred_at: datetime
    recorded_at: datetime
    is_deleted: bool

    @classmethod
    def from_entity(cls, entity: HistoryEntry) -> "HistoryEntryOutputDTO":
        """Transforma una entidad HistoryEntry en DTO de salida."""
        return cls(
            history_id=entity.history_id,
            message_id=entity.message_id,
            conversation_id=entity.conversation_id,
            actor_id=entity.actor_id,
            action=entity.action.value,
            previous_content=entity.previous_content,
            new_content=entity.new_content,
            content_type=entity.content_type.value,
            is_encrypted=entity.is_encrypted,
            version_number=entity.version_number,
            attachments=[
                FileAttachmentDTO.from_value_object(att)
                for att in entity.attachments
            ],
            occurred_at=entity.occurred_at,
            recorded_at=entity.recorded_at,
            is_deleted=entity.is_deleted,
        )


@dataclass(frozen=True)
class PaginatedHistoryOutputDTO:
    """Respuesta paginada de historial o busqueda en una conversacion."""

    conversation_id: str
    items: list[HistoryEntryOutputDTO]
    total: int
    limit: int
    offset: int
    has_more: bool


@dataclass(frozen=True)
class MessageVersionsOutputDTO:
    """Listado cronologico de versiones de un mensaje."""

    message_id: str
    conversation_id: str
    total_versions: int
    versions: list[HistoryEntryOutputDTO]
