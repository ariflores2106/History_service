"""Modelos Pydantic de request y response de la API de History Service."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from history_service.application.dtos.history_dtos import (
    FileAttachmentDTO,
    HistoryEntryOutputDTO,
    MessageVersionsOutputDTO,
    PaginatedHistoryOutputDTO,
    RecordHistoryEntryInputDTO,
)
from history_service.domain.value_objects.history_value_objects import (
    ContentType,
    HistoryAction,
)


def _sanitize_text(value: str) -> str:
    """Elimina bytes nulos y espacios sobrantes en los extremos."""
    return value.replace("\x00", "").strip()


class FileAttachmentSchema(BaseModel):
    """Metadatos de solo lectura de un archivo asociado a un mensaje."""

    model_config = ConfigDict(extra="forbid")

    file_id: str = Field(..., min_length=1, max_length=36)
    original_filename: str = Field(..., min_length=1, max_length=255)
    mime_type: str = Field(..., min_length=1, max_length=120)
    file_size_bytes: int = Field(..., ge=0)
    sha256_hash: str = Field(..., min_length=64, max_length=64)

    @field_validator("file_id", "original_filename", "mime_type", "sha256_hash")
    @classmethod
    def sanitize_fields(cls, value: str) -> str:
        """Sanitiza cadenas eliminando caracteres nulos."""
        return _sanitize_text(value)


class RecordHistoryRequest(BaseModel):
    """Payload enviado por Message Service (VM2) al crear o editar un mensaje."""

    model_config = ConfigDict(extra="forbid")

    message_id: str = Field(..., min_length=1, max_length=36)
    conversation_id: str = Field(..., min_length=1, max_length=36)
    actor_id: str = Field(..., min_length=1, max_length=36)
    action: HistoryAction = Field(default=HistoryAction.CREATED)
    previous_content: str | None = Field(default=None, max_length=16384)
    new_content: str = Field(..., min_length=1, max_length=16384)
    content_type: ContentType = Field(default=ContentType.TEXT)
    is_encrypted: bool = Field(default=False)
    occurred_at: datetime
    attachments: list[FileAttachmentSchema] = Field(default_factory=list)

    @field_validator("message_id", "conversation_id", "actor_id", "new_content")
    @classmethod
    def sanitize_required_strings(cls, value: str) -> str:
        """Limpia caracteres nulos y verifica que no quede vacio."""
        cleaned = _sanitize_text(value)
        if not cleaned:
            raise ValueError("El campo no puede estar vacio.")
        return cleaned

    @field_validator("previous_content")
    @classmethod
    def sanitize_optional_previous(cls, value: str | None) -> str | None:
        """Limpia caracteres nulos del contenido previo cuando existe."""
        if value is None:
            return None
        return _sanitize_text(value)

    def to_input_dto(self) -> RecordHistoryEntryInputDTO:
        """Convierte el request Pydantic en el DTO de la capa de aplicacion."""
        return RecordHistoryEntryInputDTO(
            message_id=self.message_id,
            conversation_id=self.conversation_id,
            actor_id=self.actor_id,
            action=self.action,
            previous_content=self.previous_content,
            new_content=self.new_content,
            content_type=self.content_type,
            is_encrypted=self.is_encrypted,
            occurred_at=self.occurred_at,
            attachments=tuple(
                FileAttachmentDTO(
                    file_id=att.file_id,
                    original_filename=att.original_filename,
                    mime_type=att.mime_type,
                    file_size_bytes=att.file_size_bytes,
                    sha256_hash=att.sha256_hash,
                )
                for att in self.attachments
            ),
        )


class HistoryEntryResponse(BaseModel):
    """Respuesta JSON de una entrada historica individual."""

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
    attachments: list[FileAttachmentSchema]
    occurred_at: datetime
    recorded_at: datetime
    is_deleted: bool

    @classmethod
    def from_dto(cls, dto: HistoryEntryOutputDTO) -> "HistoryEntryResponse":
        """Construye la respuesta HTTP desde un HistoryEntryOutputDTO."""
        return cls(
            history_id=dto.history_id,
            message_id=dto.message_id,
            conversation_id=dto.conversation_id,
            actor_id=dto.actor_id,
            action=dto.action,
            previous_content=dto.previous_content,
            new_content=dto.new_content,
            content_type=dto.content_type,
            is_encrypted=dto.is_encrypted,
            version_number=dto.version_number,
            attachments=[
                FileAttachmentSchema(
                    file_id=att.file_id,
                    original_filename=att.original_filename,
                    mime_type=att.mime_type,
                    file_size_bytes=att.file_size_bytes,
                    sha256_hash=att.sha256_hash,
                )
                for att in dto.attachments
            ],
            occurred_at=dto.occurred_at,
            recorded_at=dto.recorded_at,
            is_deleted=dto.is_deleted,
        )


class PaginatedHistoryResponse(BaseModel):
    """Respuesta paginada para consultas y busquedas en una conversacion."""

    conversation_id: str
    items: list[HistoryEntryResponse]
    total: int
    limit: int
    offset: int
    has_more: bool

    @classmethod
    def from_dto(cls, dto: PaginatedHistoryOutputDTO) -> "PaginatedHistoryResponse":
        """Construye la respuesta paginada desde PaginatedHistoryOutputDTO."""
        return cls(
            conversation_id=dto.conversation_id,
            items=[HistoryEntryResponse.from_dto(item) for item in dto.items],
            total=dto.total,
            limit=dto.limit,
            offset=dto.offset,
            has_more=dto.has_more,
        )


class MessageVersionsResponse(BaseModel):
    """Respuesta con todas las versiones historicas de un mensaje."""

    message_id: str
    conversation_id: str
    total_versions: int
    versions: list[HistoryEntryResponse]

    @classmethod
    def from_dto(cls, dto: MessageVersionsOutputDTO) -> "MessageVersionsResponse":
        """Construye la respuesta desde MessageVersionsOutputDTO."""
        return cls(
            message_id=dto.message_id,
            conversation_id=dto.conversation_id,
            total_versions=dto.total_versions,
            versions=[HistoryEntryResponse.from_dto(v) for v in dto.versions],
        )


class HealthCheckResponse(BaseModel):
    """Respuesta de estado para Monitoring Service (VM8)."""

    service: str
    version: str
    status: str
    database: str
    timestamp: datetime


class ErrorResponse(BaseModel):
    """Estructura uniforme para respuestas de error HTTP."""

    error_code: str
    message: str
    correlation_id: str
