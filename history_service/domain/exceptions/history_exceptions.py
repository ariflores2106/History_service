"""Excepciones de dominio exclusivas del subsistema History Service."""

from __future__ import annotations


class HistoryDomainError(Exception):
    """Excepcion base para errores controlados del dominio de historial."""

    error_code: str = "HISTORY_DOMAIN_ERROR"

    def __init__(self, message: str, error_code: str | None = None) -> None:
        """Inicializa la excepcion con mensaje descriptivo y codigo."""
        super().__init__(message)
        self.message = message
        if error_code:
            self.error_code = error_code


class InvalidHistoryEntityError(HistoryDomainError):
    """Error cuando una entidad o Value Object viola una regla de negocio."""

    error_code = "INVALID_HISTORY_ENTITY"


class InvalidHistoryQueryError(HistoryDomainError):
    """Error cuando los filtros o paginacion de consulta son invalidos."""

    error_code = "INVALID_HISTORY_QUERY"


class HistoryMessageNotFoundError(HistoryDomainError):
    """Error cuando no existe un registro historico activo para el ID dado."""

    error_code = "HISTORY_MESSAGE_NOT_FOUND"


class DuplicateHistoryMessageError(HistoryDomainError):
    """Error al intentar registrar una entrada historica ya existente."""

    error_code = "DUPLICATE_HISTORY_MESSAGE"


class UnauthorizedHistoryAccessError(HistoryDomainError):
    """Error cuando el token de usuario o servicio falta o es invalido."""

    error_code = "UNAUTHORIZED_ACCESS"


class ForbiddenHistoryAccessError(HistoryDomainError):
    """Error cuando el actor autenticado no tiene permisos sobre el recurso."""

    error_code = "FORBIDDEN_ACCESS"


class ExternalServiceUnavailableError(HistoryDomainError):
    """Error cuando un servicio externo requerido no responde."""

    error_code = "EXTERNAL_SERVICE_UNAVAILABLE"


class HistoryPersistenceError(HistoryDomainError):
    """Error de comunicacion o ejecucion contra Oracle Database 19c."""

    error_code = "PERSISTENCE_ERROR"
