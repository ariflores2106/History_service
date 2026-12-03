"""Configuracion de logging estructurado en JSON para History Service."""

from __future__ import annotations

import json
import logging
import sys
from contextvars import ContextVar
from datetime import datetime, timezone
from typing import Any

correlation_id_ctx: ContextVar[str] = ContextVar("correlation_id", default="system")

SENSITIVE_KEYS: frozenset[str] = frozenset(
    {
        "content_payload",
        "previous_content",
        "new_content",
        "authorization",
        "token",
        "password",
        "x-service-token",
    }
)


def _redact_dict(data: dict[str, Any]) -> dict[str, Any]:
    """Oculta recursivamente valores sensibles antes de escribir logs."""
    sanitized: dict[str, Any] = {}
    for key, value in data.items():
        if key.lower() in SENSITIVE_KEYS:
            sanitized[key] = "[REDACTED]"
        elif isinstance(value, dict):
            sanitized[key] = _redact_dict(value)
        else:
            sanitized[key] = value
    return sanitized


class JsonStructuredFormatter(logging.Formatter):
    """Formateador que serializa cada registro de log como JSON en una sola linea."""

    def __init__(self, service_name: str) -> None:
        """Inicializa el formateador con el nombre del microservicio."""
        super().__init__()
        self._service_name = service_name

    def format(self, record: logging.LogRecord) -> str:
        """Convierte un LogRecord en una cadena JSON sanitizada."""
        log_payload: dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "service": self._service_name,
            "logger": record.name,
            "correlation_id": correlation_id_ctx.get(),
            "message": record.getMessage(),
        }

        extra_fields = getattr(record, "extra_fields", None)
        if isinstance(extra_fields, dict):
            log_payload["context"] = _redact_dict(extra_fields)

        if record.exc_info:
            log_payload["exception"] = self.formatException(record.exc_info)

        return json.dumps(log_payload, ensure_ascii=False, default=str)


def configure_logging(
    service_name: str = "history-service", level: str = "INFO"
) -> None:
    """Configura el logger raiz para emitir salida estructurada en stdout."""
    root_logger = logging.getLogger()
    root_logger.setLevel(getattr(logging, level.upper(), logging.INFO))

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonStructuredFormatter(service_name=service_name))

    root_logger.handlers.clear()
    root_logger.addHandler(handler)


def get_logger(name: str) -> logging.Logger:
    """Obtiene un logger identificado por el nombre del modulo."""
    return logging.getLogger(name)
