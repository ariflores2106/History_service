"""Middleware de correlacion y manejadores globales de excepciones HTTP."""

from __future__ import annotations

import time
from uuid import uuid4

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import Response

from history_service.config.logging_config import correlation_id_ctx, get_logger
from history_service.domain.exceptions.history_exceptions import (
    DuplicateHistoryMessageError,
    ExternalServiceUnavailableError,
    ForbiddenHistoryAccessError,
    HistoryDomainError,
    HistoryMessageNotFoundError,
    HistoryPersistenceError,
    InvalidHistoryEntityError,
    InvalidHistoryQueryError,
    UnauthorizedHistoryAccessError,
)
from history_service.presentation.schemas.history_schemas import ErrorResponse

logger = get_logger(__name__)

_EXCEPTION_STATUS_MAP: dict[type[HistoryDomainError], int] = {
    InvalidHistoryEntityError: status.HTTP_400_BAD_REQUEST,
    InvalidHistoryQueryError: status.HTTP_400_BAD_REQUEST,
    UnauthorizedHistoryAccessError: status.HTTP_401_UNAUTHORIZED,
    ForbiddenHistoryAccessError: status.HTTP_403_FORBIDDEN,
    HistoryMessageNotFoundError: status.HTTP_404_NOT_FOUND,
    DuplicateHistoryMessageError: status.HTTP_409_CONFLICT,
    ExternalServiceUnavailableError: status.HTTP_503_SERVICE_UNAVAILABLE,
    HistoryPersistenceError: status.HTTP_503_SERVICE_UNAVAILABLE,
}


class CorrelationIdMiddleware(BaseHTTPMiddleware):
    """Propaga o genera X-Correlation-ID y registra metricas basicas por request."""

    async def dispatch(
        self, request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        """Ejecuta la peticion dentro de un contexto de correlacion aislado."""
        correlation_id = request.headers.get("X-Correlation-ID") or str(uuid4())
        token = correlation_id_ctx.set(correlation_id)
        start = time.perf_counter()
        try:
            response = await call_next(request)
            elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
            response.headers["X-Correlation-ID"] = correlation_id
            logger.info(
                "Peticion HTTP atendida",
                extra={
                    "extra_fields": {
                        "method": request.method,
                        "path": request.url.path,
                        "status_code": response.status_code,
                        "duration_ms": elapsed_ms,
                    }
                },
            )
            return response
        finally:
            correlation_id_ctx.reset(token)


def register_exception_handlers(app: FastAPI) -> None:
    """Registra traductores de excepciones de dominio a respuestas JSON."""

    @app.exception_handler(HistoryDomainError)
    async def handle_domain_error(
        _request: Request, exc: HistoryDomainError
    ) -> JSONResponse:
        status_code = _EXCEPTION_STATUS_MAP.get(
            type(exc), status.HTTP_400_BAD_REQUEST
        )
        payload = ErrorResponse(
            error_code=exc.error_code,
            message=exc.message,
            correlation_id=correlation_id_ctx.get(),
        )
        return JSONResponse(status_code=status_code, content=payload.model_dump())

    @app.exception_handler(Exception)
    async def handle_unexpected_error(
        _request: Request, exc: Exception
    ) -> JSONResponse:
        logger.error(
            "Error interno no controlado",
            extra={"extra_fields": {"error": str(exc)}},
        )
        payload = ErrorResponse(
            error_code="INTERNAL_SERVER_ERROR",
            message="Ocurrio un error interno al procesar la solicitud.",
            correlation_id=correlation_id_ctx.get(),
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=payload.model_dump(),
        )
