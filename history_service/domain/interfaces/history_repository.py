"""Contrato abstracto del repositorio de persistencia de History Service."""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime

from history_service.domain.entities.history_entry import HistoryEntry
from history_service.domain.value_objects.history_value_objects import (
    DateRange,
    HistoryAction,
    PaginationParams,
)


class HistoryRepositoryInterface(ABC):
    """Define las operaciones de persistencia sobre MESSAGE_HISTORY en Oracle."""

    @abstractmethod
    def save(self, entry: HistoryEntry) -> HistoryEntry:
        """Persiste una nueva entrada historica de creacion o modificacion."""

    @abstractmethod
    def find_by_history_id(self, history_id: str) -> HistoryEntry | None:
        """Busca una entrada historica especifica por su history_id."""

    @abstractmethod
    def get_by_message_id(
        self, message_id: str, include_deleted: bool = False
    ) -> list[HistoryEntry]:
        """Retorna todas las versiones historicas de un mensaje ordenadas."""

    @abstractmethod
    def get_latest_version_number(self, message_id: str) -> int:
        """Obtiene el numero de version mas reciente registrado para un mensaje."""

    @abstractmethod
    def get_by_conversation(
        self,
        conversation_id: str,
        pagination: PaginationParams,
        date_range: DateRange,
        include_deleted: bool = False,
    ) -> tuple[list[HistoryEntry], int]:
        """Retorna una tupla (entradas_paginadas, total_registros)."""

    @abstractmethod
    def search_in_conversation(
        self,
        conversation_id: str,
        pagination: PaginationParams,
        date_range: DateRange,
        keyword: str | None = None,
        actor_id: str | None = None,
        action: HistoryAction | None = None,
    ) -> tuple[list[HistoryEntry], int]:
        """Busca entradas activas en una conversacion aplicando filtros."""

    @abstractmethod
    def soft_delete(
        self, history_id: str, deleted_by: str, deleted_at: datetime
    ) -> bool:
        """Marca una entrada historica como eliminada logicamente."""

    @abstractmethod
    def health_check(self) -> bool:
        """Verifica conectividad activa contra Oracle Database 19c."""
