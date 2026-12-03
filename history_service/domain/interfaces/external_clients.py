"""Interfaces y contratos abstractos para dependencias externas."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any


@dataclass(frozen=True)
class AuthenticatedPrincipal:
    """Representacion del usuario o servicio autenticado externamente."""

    subject_id: str
    roles: tuple[str, ...] = field(default_factory=tuple)
    scopes: tuple[str, ...] = field(default_factory=tuple)
    is_service: bool = False


@dataclass(frozen=True)
class AuditEventPayload:
    """Contrato de evento saliente hacia el Audit Service (VM7)."""

    action: str
    actor_id: str
    resource_type: str
    resource_id: str
    outcome: str
    correlation_id: str
    metadata: dict[str, Any] = field(default_factory=dict)
    occurred_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


class AuthClientInterface(ABC):
    """Contrato abstracto hacia el Authentication Service (VM5)."""

    @abstractmethod
    def verify_user_token(self, token: str) -> AuthenticatedPrincipal:
        """Valida un Bearer JWT de usuario y retorna el sujeto autenticado."""

    @abstractmethod
    def verify_service_token(self, token: str) -> AuthenticatedPrincipal:
        """Valida un token interno S2S emitido para otro microservicio."""

    @abstractmethod
    def has_conversation_access(self, user_id: str, conversation_id: str) -> bool:
        """Verifica si un usuario pertenece o tiene acceso a una conversacion."""


class AuditClientInterface(ABC):
    """Contrato abstracto hacia el Audit Service (VM7)."""

    @abstractmethod
    def record_event(self, event: AuditEventPayload) -> None:
        """Registra un evento de auditoria en el subsistema externo."""
