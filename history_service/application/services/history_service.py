"""Fachada de aplicacion que coordina todos los casos de uso de History Service."""

from __future__ import annotations

from history_service.application.dtos.history_dtos import (
    GetConversationHistoryInputDTO,
    GetMessageVersionsInputDTO,
    HistoryEntryOutputDTO,
    MessageVersionsOutputDTO,
    PaginatedHistoryOutputDTO,
    RecordHistoryEntryInputDTO,
    SearchHistoryInputDTO,
    SoftDeleteHistoryInputDTO,
)
from history_service.application.use_cases.get_conversation_history import (
    GetConversationHistoryUseCase,
)
from history_service.application.use_cases.get_message_versions import (
    GetMessageVersionsUseCase,
)
from history_service.application.use_cases.record_history_entry import (
    RecordHistoryEntryUseCase,
)
from history_service.application.use_cases.search_history import SearchHistoryUseCase
from history_service.application.use_cases.soft_delete_history import (
    SoftDeleteHistoryUseCase,
)
from history_service.domain.interfaces.history_repository import (
    HistoryRepositoryInterface,
)


class HistoryApplicationService:
    """Punto de entrada unico de la capa de aplicacion para los controladores."""

    def __init__(
        self,
        record_entry_uc: RecordHistoryEntryUseCase,
        get_versions_uc: GetMessageVersionsUseCase,
        get_history_uc: GetConversationHistoryUseCase,
        search_history_uc: SearchHistoryUseCase,
        soft_delete_uc: SoftDeleteHistoryUseCase,
        repository: HistoryRepositoryInterface,
    ) -> None:
        """Recibe por inyeccion todos los casos de uso y el repositorio."""
        self._record_entry_uc = record_entry_uc
        self._get_versions_uc = get_versions_uc
        self._get_history_uc = get_history_uc
        self._search_history_uc = search_history_uc
        self._soft_delete_uc = soft_delete_uc
        self._repository = repository

    def record_entry(
        self, dto: RecordHistoryEntryInputDTO, service_token: str
    ) -> HistoryEntryOutputDTO:
        """Registra una creacion o modificacion de mensaje."""
        return self._record_entry_uc.execute(dto=dto, service_token=service_token)

    def get_message_versions(
        self, dto: GetMessageVersionsInputDTO, bearer_token: str
    ) -> MessageVersionsOutputDTO:
        """Obtiene todas las versiones historicas de un mensaje."""
        return self._get_versions_uc.execute(dto=dto, bearer_token=bearer_token)

    def get_conversation_history(
        self, dto: GetConversationHistoryInputDTO, bearer_token: str
    ) -> PaginatedHistoryOutputDTO:
        """Consulta el historial paginado de una conversacion."""
        return self._get_history_uc.execute(dto=dto, bearer_token=bearer_token)

    def search_history(
        self, dto: SearchHistoryInputDTO, bearer_token: str
    ) -> PaginatedHistoryOutputDTO:
        """Busca entradas historicas con filtros dentro de una conversacion."""
        return self._search_history_uc.execute(dto=dto, bearer_token=bearer_token)

    def soft_delete_entry(
        self, dto: SoftDeleteHistoryInputDTO, bearer_token: str
    ) -> None:
        """Aplica borrado logico a una entrada del historial."""
        self._soft_delete_uc.execute(dto=dto, bearer_token=bearer_token)

    def check_database_health(self) -> bool:
        """Verifica conectividad activa con Oracle Database 19c."""
        return self._repository.health_check()
