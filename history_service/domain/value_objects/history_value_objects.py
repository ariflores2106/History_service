"""Value Objects inmutables del subsistema History Service."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum

from history_service.domain.exceptions.history_exceptions import (
    InvalidHistoryEntityError,
    InvalidHistoryQueryError,
)


class HistoryAction(str, Enum):
    """Tipo de evento registrado en el historial de un mensaje."""

    CREATED = "CREATED"
    MODIFIED = "MODIFIED"
    DELETED = "DELETED"


class ContentType(str, Enum):
    """Tipo de contenido asociado al mensaje historico."""

    TEXT = "TEXT"
    IMAGE_REF = "IMAGE_REF"
    FILE_REF = "FILE_REF"
    AUDIO_REF = "AUDIO_REF"
    SYSTEM = "SYSTEM"


def ensure_utc(dt: datetime) -> datetime:
    """Normaliza una fecha y hora a zona horaria UTC."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


@dataclass(frozen=True)
class FileAttachmentRef:
    """Referencia inmutable de solo lectura de un archivo adjunto al mensaje."""

    file_id: str
    original_filename: str
    mime_type: str
    file_size_bytes: int
    sha256_hash: str

    def __post_init__(self) -> None:
        """Valida los metadatos basicos de la referencia del archivo."""
        if not self.file_id.strip():
            raise InvalidHistoryEntityError("file_id no puede estar vacio.")
        if not self.original_filename.strip():
            raise InvalidHistoryEntityError("original_filename no puede estar vacio.")
        if self.file_size_bytes < 0:
            raise InvalidHistoryEntityError("file_size_bytes no puede ser negativo.")
        if len(self.sha256_hash.strip()) != 64:
            raise InvalidHistoryEntityError(
                "sha256_hash debe tener exactamente 64 caracteres hexadecimales."
            )


@dataclass(frozen=True)
class PaginationParams:
    """Parametros validados de paginacion para consultas de historial."""

    limit: int = 50
    offset: int = 0
    max_limit: int = 100

    def __post_init__(self) -> None:
        """Verifica que limit y offset respeten los limites de seguridad."""
        if self.limit < 1 or self.limit > self.max_limit:
            raise InvalidHistoryQueryError(
                f"limit debe estar entre 1 y {self.max_limit}."
            )
        if self.offset < 0:
            raise InvalidHistoryQueryError("offset no puede ser negativo.")


@dataclass(frozen=True)
class DateRange:
    """Rango temporal validado en UTC para filtrar historial."""

    from_date: datetime | None = None
    to_date: datetime | None = None

    def __post_init__(self) -> None:
        """Normaliza fechas a UTC y verifica coherencia del intervalo."""
        normalized_from = ensure_utc(self.from_date) if self.from_date else None
        normalized_to = ensure_utc(self.to_date) if self.to_date else None
        object.__setattr__(self, "from_date", normalized_from)
        object.__setattr__(self, "to_date", normalized_to)
        if normalized_from and normalized_to and normalized_from > normalized_to:
            raise InvalidHistoryQueryError(
                "from_date no puede ser posterior a to_date."
            )
