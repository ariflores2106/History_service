"""Cliente HTTP hacia el Audit Service (VM7) existente."""

from __future__ import annotations

import httpx

from history_service.config.logging_config import get_logger
from history_service.domain.exceptions.history_exceptions import (
    ExternalServiceUnavailableError,
)
from history_service.domain.interfaces.external_clients import (
    AuditClientInterface,
    AuditEventPayload,
)

logger = get_logger(__name__)


class HttpAuditClient(AuditClientInterface):
    """Envia eventos de auditoria al Audit Service externo por HTTP."""

    def __init__(self, base_url: str, timeout_seconds: float = 3.0) -> None:
        """Inicializa el cliente HTTP con URL base y timeout configurado."""
        self._base_url = base_url.rstrip("/")
        self._client = httpx.Client(
            base_url=self._base_url,
            timeout=timeout_seconds,
        )

    def close(self) -> None:
        """Cierra las conexiones HTTP abiertas del cliente."""
        self._client.close()

    def record_event(self, event: AuditEventPayload) -> None:
        """Envia un evento de auditoria en formato JSON a VM7."""
        payload = {
            "source_service": "history-service",
            "action": event.action,
            "actor_id": event.actor_id,
            "resource_type": event.resource_type,
            "resource_id": event.resource_id,
            "outcome": event.outcome,
            "correlation_id": event.correlation_id,
            "metadata": event.metadata,
            "occurred_at": event.occurred_at.isoformat(),
        }
        headers = {"X-Correlation-ID": event.correlation_id}
        try:
            response = self._client.post(
                "/api/v1/audit/events",
                json=payload,
                headers=headers,
            )
            if response.status_code >= 500:
                raise ExternalServiceUnavailableError(
                    "Audit Service respondio con error interno."
                )
        except httpx.HTTPError as exc:
            logger.warning(
                "Error de red al enviar evento a Audit Service",
                extra={"extra_fields": {"error": str(exc)}},
            )
            raise ExternalServiceUnavailableError(
                "Audit Service no disponible en este momento."
            ) from exc
