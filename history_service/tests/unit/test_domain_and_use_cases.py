"""Pruebas unitarias de dominio y casos de uso de History Service."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from history_service.application.dtos.history_dtos import (
    FileAttachmentDTO,
    RecordHistoryEntryInputDTO,
    SearchHistoryInputDTO,
)
from history_service.application.use_cases.record_history_entry import (
    RecordHistoryEntryUseCase,
)
from history_service.application.use_cases.search_history import SearchHistoryUseCase
from history_service.domain.entities.history_entry import HistoryEntry
from history_service.domain.exceptions.history_exceptions import (
    DuplicateHistoryMessageError,
    ForbiddenHistoryAccessError,
    InvalidHistoryEntityError,
    InvalidHistoryQueryError,
)
from history_service.domain.value_objects.history_value_objects import (
    DateRange,
    HistoryAction,
    PaginationParams,
)
from history_service.tests.conftest import (
    FakeAuditClient,
    FakeAuthClient,
    InMemoryHistoryRepository,
)


def test_history_entry_modified_requires_previous_content() -> None:
    with pytest.raises(InvalidHistoryEntityError):
        HistoryEntry(
            message_id="msg-1",
            conversation_id="conv-1",
            actor_id="user-ari",
            action=HistoryAction.MODIFIED,
            previous_content=None,
            new_content="Mensaje editado",
            occurred_at=datetime.now(timezone.utc),
        )


def test_date_range_rejects_inverted_dates() -> None:
    now = datetime.now(timezone.utc)
    with pytest.raises(InvalidHistoryQueryError):
        DateRange(from_date=now, to_date=now - timedelta(hours=1))


def test_pagination_rejects_excessive_limit() -> None:
    with pytest.raises(InvalidHistoryQueryError):
        PaginationParams(limit=500, offset=0, max_limit=100)


def test_record_created_and_modified_increments_version_and_audits(
    fake_repo: InMemoryHistoryRepository,
    fake_auth: FakeAuthClient,
    fake_audit: FakeAuditClient,
) -> None:
    uc = RecordHistoryEntryUseCase(fake_repo, fake_auth, fake_audit)
    now = datetime.now(timezone.utc)
    attachment = FileAttachmentDTO(
        file_id="file-1",
        original_filename="reporte.pdf",
        mime_type="application/pdf",
        file_size_bytes=2048,
        sha256_hash="a" * 64,
    )

    v1 = uc.execute(
        RecordHistoryEntryInputDTO(
            message_id="msg-100",
            conversation_id="conv-1",
            actor_id="user-ari",
            action=HistoryAction.CREATED,
            new_content="Hola equipo",
            occurred_at=now,
            attachments=(attachment,),
        ),
        service_token="msg-service-token",
    )
    assert v1.version_number == 1
    assert len(v1.attachments) == 1

    v2 = uc.execute(
        RecordHistoryEntryInputDTO(
            message_id="msg-100",
            conversation_id="conv-1",
            actor_id="user-ari",
            action=HistoryAction.MODIFIED,
            previous_content="Hola equipo",
            new_content="Hola equipo, ya quedo!",
            occurred_at=now + timedelta(seconds=10),
        ),
        service_token="msg-service-token",
    )
    assert v2.version_number == 2
    assert len(fake_audit.events) == 2


def test_record_duplicate_created_raises_conflict(
    fake_repo: InMemoryHistoryRepository,
    fake_auth: FakeAuthClient,
    fake_audit: FakeAuditClient,
) -> None:
    uc = RecordHistoryEntryUseCase(fake_repo, fake_auth, fake_audit)
    dto = RecordHistoryEntryInputDTO(
        message_id="msg-dup",
        conversation_id="conv-1",
        actor_id="user-ari",
        action=HistoryAction.CREATED,
        new_content="Primer envio",
        occurred_at=datetime.now(timezone.utc),
    )
    uc.execute(dto, service_token="msg-service-token")
    with pytest.raises(DuplicateHistoryMessageError):
        uc.execute(dto, service_token="msg-service-token")


def test_record_without_write_scope_is_forbidden(
    fake_repo: InMemoryHistoryRepository,
    fake_auth: FakeAuthClient,
    fake_audit: FakeAuditClient,
) -> None:
    uc = RecordHistoryEntryUseCase(fake_repo, fake_auth, fake_audit)
    dto = RecordHistoryEntryInputDTO(
        message_id="msg-200",
        conversation_id="conv-1",
        actor_id="user-ari",
        action=HistoryAction.CREATED,
        new_content="Intento sin permiso",
        occurred_at=datetime.now(timezone.utc),
    )
    with pytest.raises(ForbiddenHistoryAccessError):
        uc.execute(dto, service_token="readonly-service-token")


def test_search_requires_at_least_one_filter(
    fake_repo: InMemoryHistoryRepository,
    fake_auth: FakeAuthClient,
    fake_audit: FakeAuditClient,
) -> None:
    uc = SearchHistoryUseCase(fake_repo, fake_auth, fake_audit)
    with pytest.raises(InvalidHistoryQueryError):
        uc.execute(
            SearchHistoryInputDTO(conversation_id="conv-1"),
            bearer_token="user-token-ari",
        )
