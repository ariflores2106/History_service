"""Cliente HTTP hacia el Authentication Service (VM5) existente."""

from __future__ import annotations

import httpx

from history_service.config.logging_config import correlation_id_ctx, get_logger
from history_service.domain.exceptions.history_exceptions import (
    ExternalServiceUnavailableError,
    ForbiddenHistoryAccessError,
    UnauthorizedHistoryAccessError,
)
from history_service.domain.interfaces.external_clients import (
    AuthClientInterface,
    AuthenticatedPrincipal,
)

logger = get_logger(__name__)


class HttpAuthClient(AuthClientInterface):
    """Consume los endpoints de validacion del Authentication Service externo."""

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

    def verify_user_token(self, token: str) -> AuthenticatedPrincipal:
        """Valida un JWT de usuario contra VM5 y retorna su identidad."""
        cleaned = token.strip()
        if not cleaned:
            raise UnauthorizedHistoryAccessError("Falta el token de usuario.")

        headers = {
            "Authorization": f"Bearer {cleaned}",
            "X-Correlation-ID": correlation_id_ctx.get(),
        }
        try:
            response = self._client.post("/api/v1/auth/verify", headers=headers)
        except httpx.HTTPError as exc:
            logger.error(
                "Error de red al contactar Authentication Service",
                extra={"extra_fields": {"error": str(exc)}},
            )
            raise ExternalServiceUnavailableError(
                "Authentication Service no disponible en este momento."
            ) from exc

        if response.status_code == 401:
            raise UnauthorizedHistoryAccessError("Token de usuario invalido o expirado.")
        if response.status_code == 403:
            raise ForbiddenHistoryAccessError("Usuario sin permisos suficientes.")
        if response.status_code >= 500:
            raise ExternalServiceUnavailableError(
                "Authentication Service respondio con error interno."
            )

        data = response.json()
        return AuthenticatedPrincipal(
            subject_id=str(data.get("user_id") or data.get("sub", "")),
            roles=tuple(data.get("roles", [])),
            scopes=tuple(data.get("scopes", [])),
            is_service=False,
        )

    def verify_service_token(self, token: str) -> AuthenticatedPrincipal:
        """Valida un token interno S2S de otro microservicio contra VM5."""
        cleaned = token.strip()
        if not cleaned:
            raise UnauthorizedHistoryAccessError("Falta el token de servicio.")

        headers = {
            "X-Service-Token": cleaned,
            "X-Correlation-ID": correlation_id_ctx.get(),
        }
        try:
            response = self._client.post(
                "/api/v1/auth/verify-service", headers=headers
            )
        except httpx.HTTPError as exc:
            logger.error(
                "Error de red al validar token S2S en Authentication Service",
                extra={"extra_fields": {"error": str(exc)}},
            )
            raise ExternalServiceUnavailableError(
                "Authentication Service no disponible para validar token S2S."
            ) from exc

        if response.status_code == 401:
            raise UnauthorizedHistoryAccessError("Token de servicio invalido.")
        if response.status_code == 403:
            raise ForbiddenHistoryAccessError("Servicio externo no autorizado.")
        if response.status_code >= 500:
            raise ExternalServiceUnavailableError(
                "Authentication Service respondio con error interno."
            )

        data = response.json()
        return AuthenticatedPrincipal(
            subject_id=str(data.get("service_id") or data.get("sub", "")),
            roles=tuple(data.get("roles", [])),
            scopes=tuple(data.get("scopes", [])),
            is_service=True,
        )

    def has_conversation_access(self, user_id: str, conversation_id: str) -> bool:
        """Consulta a VM5 si un usuario pertenece a una conversacion."""
        headers = {"X-Correlation-ID": correlation_id_ctx.get()}
        try:
            response = self._client.get(
                f"/api/v1/auth/conversations/{conversation_id}/access/{user_id}",
                headers=headers,
            )
        except httpx.HTTPError as exc:
            logger.error(
                "Error de red al consultar acceso a conversacion",
                extra={"extra_fields": {"error": str(exc)}},
            )
            raise ExternalServiceUnavailableError(
                "No se pudo verificar pertenencia a la conversacion."
            ) from exc

        if response.status_code == 200:
            data = response.json()
            return bool(data.get("allowed", False))
        if response.status_code in (401, 403, 404):
            return False
        raise ExternalServiceUnavailableError(
            "Error inesperado al verificar acceso a la conversacion."
        )
