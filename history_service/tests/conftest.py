"""Fixtures y dobles de prueba (mocks/fakes) exclusivos de History Service."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from history_service.config.settings import Settings
from history_service.domain.entities.history_entry import HistoryEntry
from history_service.domain.exceptions.history_exceptions import (
    UnauthorizedHistoryAccessError,
)
from history_service.domain.interfaces.external_clients import (
    AuditClientInterface,
    AuditEventPayload,
    AuthClientInterface,
    AuthenticatedPrincipal,
)
from history_service.domain.interfaces.history_repository import (
    HistoryRepositoryInterface,
)
from history_service.domain.value_objects.history_value_objects import (
    DateRange,
    HistoryAction,
    PaginationParams,
)
from history_service.main import create_app
from history_service.presentation.dependencies.container import ServiceContainer


class InMemoryHistoryRepository(HistoryRepositoryInterface):
    """Repositorio en memoria para probar casos de uso y API sin Oracle."""

    def __init__(self) -> None:
        self._entries: dict[str, HistoryEntry] = {}
        self.healthy: bool = True

    def save(self, entry: HistoryEntry) -> HistoryEntry:
        self._entries[entry.history_id] = entry
        return entry

    def find_by_history_id(self, history_id: str) -> HistoryEntry | None:
        return self._entries.get(history_id)

    def get_by_message_id(
        self, message_id: str, include_deleted: bool = False
    ) -> list[HistoryEntry]:
        items = [
            e
            for e in self._entries.values()
            if e.message_id == message_id and (include_deleted or not e.is_deleted)
        ]
        return sorted(items, key=lambda e: e.version_number)

    def get_latest_version_number(self, message_id: str) -> int:
        versions = [
            e.version_number
            for e in self._entries.values()
            if e.message_id == message_id
        ]
        return max(versions, default=0)

    def get_by_conversation(
        self,
        conversation_id: str,
        pagination: PaginationParams,
        date_range: DateRange,
        include_deleted: bool = False,
    ) -> tuple[list[HistoryEntry], int]:
        items = [
            e
            for e in self._entries.values()
            if e.conversation_id == conversation_id
            and (include_deleted or not e.is_deleted)
            and (date_range.from_date is None or e.occurred_at >= date_range.from_date)
            and (date_range.to_date is None or e.occurred_at <= date_range.to_date)
        ]
        items.sort(key=lambda e: (e.occurred_at, e.version_number), reverse=True)
        total = len(items)
        page = items[pagination.offset : pagination.offset + pagination.limit]
        return page, total

    def search_in_conversation(
        self,
        conversation_id: str,
        pagination: PaginationParams,
        date_range: DateRange,
        keyword: str | None = None,
        actor_id: str | None = None,
        action: HistoryAction | None = None,
    ) -> tuple[list[HistoryEntry], int]:
        items = [
            e
            for e in self._entries.values()
            if e.conversation_id == conversation_id
            and not e.is_deleted
            and (date_range.from_date is None or e.occurred_at >= date_range.from_date)
            and (date_range.to_date is None or e.occurred_at <= date_range.to_date)
            and (keyword is None or keyword.lower() in e.new_content.lower())
            and (actor_id is None or e.actor_id == actor_id)
            and (action is None or e.action == action)
        ]
        items.sort(key=lambda e: (e.occurred_at, e.version_number), reverse=True)
        total = len(items)
        page = items[pagination.offset : pagination.offset + pagination.limit]
        return page, total

    def soft_delete(
        self, history_id: str, deleted_by: str, deleted_at: datetime
    ) -> bool:
        entry = self._entries.get(history_id)
        if entry is None:
            return False
        entry.is_deleted = True
        entry.deleted_by = deleted_by
        entry.deleted_at = deleted_at
        return True

    def health_check(self) -> bool:
        return self.healthy


class FakeAuthClient(AuthClientInterface):
    """Simula las respuestas del Authentication Service (VM5)."""

    def __init__(self) -> None:
        self.user_tokens: dict[str, AuthenticatedPrincipal] = {
            "user-token-ari": AuthenticatedPrincipal(
                subject_id="user-ari", roles=("USER",), is_service=False
            ),
            "user-token-otro": AuthenticatedPrincipal(
                subject_id="user-otro", roles=("USER",), is_service=False
            ),
            "admin-token": AuthenticatedPrincipal(
                subject_id="admin-1", roles=("ADMIN",), is_service=False
            ),
        }
        self.service_tokens: dict[str, AuthenticatedPrincipal] = {
            "msg-service-token": AuthenticatedPrincipal(
                subject_id="message-service",
                scopes=("history:write",),
                is_service=True,
            ),
            "readonly-service-token": AuthenticatedPrincipal(
                subject_id="monitoring-service",
                scopes=("history:read",),
                is_service=True,
            ),
        }
        self.allowed_conversations: dict[str, set[str]] = {
            "user-ari": {"conv-1"},
            "user-otro": {"conv-2"},
            "admin-1": {"conv-1", "conv-2"},
        }

    def verify_user_token(self, token: str) -> AuthenticatedPrincipal:
        principal = self.user_tokens.get(token)
        if principal is None:
            raise UnauthorizedHistoryAccessError("Token de usuario invalido.")
        return principal

    def verify_service_token(self, token: str) -> AuthenticatedPrincipal:
        principal = self.service_tokens.get(token)
        if principal is None:
            raise UnauthorizedHistoryAccessError("Token de servicio invalido.")
        return principal

    def has_conversation_access(self, user_id: str, conversation_id: str) -> bool:
        return conversation_id in self.allowed_conversations.get(user_id, set())


class FakeAuditClient(AuditClientInterface):
    """Registra en memoria los eventos enviados hacia Audit Service (VM7)."""

    def __init__(self) -> None:
        self.events: list[AuditEventPayload] = []

    def record_event(self, event: AuditEventPayload) -> None:
        self.events.append(event)


@pytest.fixture()
def fake_repo() -> InMemoryHistoryRepository:
    return InMemoryHistoryRepository()


@pytest.fixture()
def fake_auth() -> FakeAuthClient:
    return FakeAuthClient()


@pytest.fixture()
def fake_audit() -> FakeAuditClient:
    return FakeAuditClient()


@pytest.fixture()
def api_client(
    fake_repo: InMemoryHistoryRepository,
    fake_auth: FakeAuthClient,
    fake_audit: FakeAuditClient,
) -> TestClient:
    settings = Settings(environment="test", log_level="WARNING")
    container = ServiceContainer(
        settings=settings,
        repository=fake_repo,
        auth_client=fake_auth,
        audit_client=fake_audit,
    )
    app = create_app(settings=settings, container=container)
    return TestClient(app)


@pytest.fixture()
def sample_timestamp() -> str:
    return datetime(2026, 12, 2, 18, 0, 0, tzinfo=timezone.utc).isoformat()
