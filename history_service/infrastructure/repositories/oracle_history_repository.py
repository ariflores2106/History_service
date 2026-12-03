"""Repositorio Oracle Database 19c exclusivo para History Service."""

from __future__ import annotations

from datetime import datetime
from typing import Any

import oracledb

from history_service.config.logging_config import get_logger
from history_service.domain.entities.history_entry import HistoryEntry
from history_service.domain.exceptions.history_exceptions import (
    DuplicateHistoryMessageError,
    HistoryPersistenceError,
)
from history_service.domain.interfaces.history_repository import (
    HistoryRepositoryInterface,
)
from history_service.domain.value_objects.history_value_objects import (
    ContentType,
    DateRange,
    FileAttachmentRef,
    HistoryAction,
    PaginationParams,
)
from history_service.infrastructure.database.oracle_pool import OracleConnectionPool

logger = get_logger(__name__)

_BASE_SELECT = """
    SELECT
        HISTORY_ID,
        MESSAGE_ID,
        CONVERSATION_ID,
        ACTOR_ID,
        ACTION,
        PREVIOUS_CONTENT,
        NEW_CONTENT,
        CONTENT_TYPE,
        IS_ENCRYPTED,
        VERSION_NUMBER,
        OCCURRED_AT,
        RECORDED_AT,
        IS_DELETED,
        DELETED_AT,
        DELETED_BY
    FROM MESSAGE_HISTORY
"""


def _read_clob(value: Any) -> str | None:
    """Convierte de forma segura un objeto CLOB de Oracle a str."""
    if value is None:
        return None
    if hasattr(value, "read"):
        return str(value.read())
    return str(value)


class OracleHistoryRepository(HistoryRepositoryInterface):
    """Implementacion del repositorio de historial usando consultas parametrizadas."""

    def __init__(self, pool: OracleConnectionPool) -> None:
        """Recibe por inyeccion el pool de conexiones Oracle."""
        self._pool = pool

    def save(self, entry: HistoryEntry) -> HistoryEntry:
        """Inserta una nueva entrada en MESSAGE_HISTORY usando bind variables."""
        sql = """
            INSERT INTO MESSAGE_HISTORY (
                HISTORY_ID,
                MESSAGE_ID,
                CONVERSATION_ID,
                ACTOR_ID,
                ACTION,
                PREVIOUS_CONTENT,
                NEW_CONTENT,
                CONTENT_TYPE,
                IS_ENCRYPTED,
                VERSION_NUMBER,
                OCCURRED_AT,
                RECORDED_AT,
                IS_DELETED,
                DELETED_AT,
                DELETED_BY
            ) VALUES (
                :history_id,
                :message_id,
                :conversation_id,
                :actor_id,
                :action,
                :previous_content,
                :new_content,
                :content_type,
                :is_encrypted,
                :version_number,
                :occurred_at,
                :recorded_at,
                :is_deleted,
                :deleted_at,
                :deleted_by
            )
        """
        params = {
            "history_id": entry.history_id,
            "message_id": entry.message_id,
            "conversation_id": entry.conversation_id,
            "actor_id": entry.actor_id,
            "action": entry.action.value,
            "previous_content": entry.previous_content,
            "new_content": entry.new_content,
            "content_type": entry.content_type.value,
            "is_encrypted": 1 if entry.is_encrypted else 0,
            "version_number": entry.version_number,
            "occurred_at": entry.occurred_at,
            "recorded_at": entry.recorded_at,
            "is_deleted": 1 if entry.is_deleted else 0,
            "deleted_at": entry.deleted_at,
            "deleted_by": entry.deleted_by,
        }
        try:
            with self._pool.acquire() as conn:
                with conn.cursor() as cursor:
                    cursor.execute(sql, params)
                conn.commit()
            return entry
        except oracledb.IntegrityError as exc:
            raise DuplicateHistoryMessageError(
                f"Ya existe un registro historico duplicado para {entry.message_id}."
            ) from exc
        except oracledb.Error as exc:
            logger.error(
                "Error al insertar en MESSAGE_HISTORY",
                extra={"extra_fields": {"error": str(exc)}},
            )
            raise HistoryPersistenceError(
                "No se pudo guardar la entrada historica en Oracle."
            ) from exc

    def find_by_history_id(self, history_id: str) -> HistoryEntry | None:
        """Busca una entrada unica por HISTORY_ID."""
        sql = f"{_BASE_SELECT} WHERE HISTORY_ID = :history_id"
        try:
            with self._pool.acquire() as conn:
                with conn.cursor() as cursor:
                    cursor.execute(sql, {"history_id": history_id})
                    row = cursor.fetchone()
                    if row is None:
                        return None
                    attachments_map = self._fetch_attachments(cursor, [row[1]])
                    return self._map_row(row, attachments_map)
        except oracledb.Error as exc:
            raise HistoryPersistenceError(
                "Error al consultar registro por history_id."
            ) from exc

    def get_by_message_id(
        self, message_id: str, include_deleted: bool = False
    ) -> list[HistoryEntry]:
        """Obtiene todas las versiones de un mensaje ordenadas por VERSION_NUMBER."""
        where_clause = "WHERE MESSAGE_ID = :message_id"
        if not include_deleted:
            where_clause += " AND IS_DELETED = 0"
        sql = f"{_BASE_SELECT} {where_clause} ORDER BY VERSION_NUMBER ASC"
        try:
            with self._pool.acquire() as conn:
                with conn.cursor() as cursor:
                    cursor.execute(sql, {"message_id": message_id})
                    rows = cursor.fetchall()
                    attachments_map = self._fetch_attachments(cursor, [message_id])
                    return [self._map_row(row, attachments_map) for row in rows]
        except oracledb.Error as exc:
            raise HistoryPersistenceError(
                "Error al consultar versiones del mensaje."
            ) from exc

    def get_latest_version_number(self, message_id: str) -> int:
        """Retorna el numero de version mas alto de un mensaje o 0 si no existe."""
        sql = (
            "SELECT NVL(MAX(VERSION_NUMBER), 0) "
            "FROM MESSAGE_HISTORY WHERE MESSAGE_ID = :message_id"
        )
        try:
            with self._pool.acquire() as conn:
                with conn.cursor() as cursor:
                    cursor.execute(sql, {"message_id": message_id})
                    row = cursor.fetchone()
                    return int(row[0]) if row else 0
        except oracledb.Error as exc:
            raise HistoryPersistenceError(
                "Error al consultar la ultima version del mensaje."
            ) from exc

    def get_by_conversation(
        self,
        conversation_id: str,
        pagination: PaginationParams,
        date_range: DateRange,
        include_deleted: bool = False,
    ) -> tuple[list[HistoryEntry], int]:
        """Consulta el historial paginado de una conversacion."""
        conditions = ["CONVERSATION_ID = :conversation_id"]
        params: dict[str, Any] = {"conversation_id": conversation_id}

        if not include_deleted:
            conditions.append("IS_DELETED = 0")
        if date_range.from_date is not None:
            conditions.append("OCCURRED_AT >= :from_date")
            params["from_date"] = date_range.from_date
        if date_range.to_date is not None:
            conditions.append("OCCURRED_AT <= :to_date")
            params["to_date"] = date_range.to_date

        where_sql = " AND ".join(conditions)
        count_sql = f"SELECT COUNT(*) FROM MESSAGE_HISTORY WHERE {where_sql}"
        data_sql = (
            f"{_BASE_SELECT} WHERE {where_sql} "
            "ORDER BY OCCURRED_AT DESC, VERSION_NUMBER DESC "
            "OFFSET :offset ROWS FETCH NEXT :limit ROWS ONLY"
        )
        return self._run_paginated_query(count_sql, data_sql, params, pagination)

    def search_in_conversation(
        self,
        conversation_id: str,
        pagination: PaginationParams,
        date_range: DateRange,
        keyword: str | None = None,
        actor_id: str | None = None,
        action: HistoryAction | None = None,
    ) -> tuple[list[HistoryEntry], int]:
        """Busca entradas activas en una conversacion con filtros parametrizados."""
        conditions = ["CONVERSATION_ID = :conversation_id", "IS_DELETED = 0"]
        params: dict[str, Any] = {"conversation_id": conversation_id}

        if keyword:
            conditions.append(
                "DBMS_LOB.INSTR(LOWER(NEW_CONTENT), LOWER(:keyword)) > 0"
            )
            params["keyword"] = keyword
        if actor_id:
            conditions.append("ACTOR_ID = :actor_id")
            params["actor_id"] = actor_id
        if action:
            conditions.append("ACTION = :action")
            params["action"] = action.value
        if date_range.from_date is not None:
            conditions.append("OCCURRED_AT >= :from_date")
            params["from_date"] = date_range.from_date
        if date_range.to_date is not None:
            conditions.append("OCCURRED_AT <= :to_date")
            params["to_date"] = date_range.to_date

        where_sql = " AND ".join(conditions)
        count_sql = f"SELECT COUNT(*) FROM MESSAGE_HISTORY WHERE {where_sql}"
        data_sql = (
            f"{_BASE_SELECT} WHERE {where_sql} "
            "ORDER BY OCCURRED_AT DESC, VERSION_NUMBER DESC "
            "OFFSET :offset ROWS FETCH NEXT :limit ROWS ONLY"
        )
        return self._run_paginated_query(count_sql, data_sql, params, pagination)

    def soft_delete(
        self, history_id: str, deleted_by: str, deleted_at: datetime
    ) -> bool:
        """Aplica borrado logico sobre una entrada activa."""
        sql = """
            UPDATE MESSAGE_HISTORY
            SET IS_DELETED = 1,
                DELETED_BY = :deleted_by,
                DELETED_AT = :deleted_at
            WHERE HISTORY_ID = :history_id
              AND IS_DELETED = 0
        """
        try:
            with self._pool.acquire() as conn:
                with conn.cursor() as cursor:
                    cursor.execute(
                        sql,
                        {
                            "deleted_by": deleted_by,
                            "deleted_at": deleted_at,
                            "history_id": history_id,
                        },
                    )
                    updated = cursor.rowcount > 0
                conn.commit()
            return updated
        except oracledb.Error as exc:
            raise HistoryPersistenceError(
                "Error al ejecutar borrado logico en Oracle."
            ) from exc

    def health_check(self) -> bool:
        """Verifica conectividad activa ejecutando SELECT 1 FROM DUAL."""
        try:
            with self._pool.acquire() as conn:
                with conn.cursor() as cursor:
                    cursor.execute("SELECT 1 FROM DUAL")
                    return cursor.fetchone() is not None
        except Exception:
            return False

    def _run_paginated_query(
        self,
        count_sql: str,
        data_sql: str,
        params: dict[str, Any],
        pagination: PaginationParams,
    ) -> tuple[list[HistoryEntry], int]:
        """Ejecuta consulta de conteo y pagina actual con bind variables."""
        try:
            with self._pool.acquire() as conn:
                with conn.cursor() as cursor:
                    cursor.execute(count_sql, params)
                    total_row = cursor.fetchone()
                    total = int(total_row[0]) if total_row else 0
                    if total == 0:
                        return [], 0

                    paged_params = {
                        **params,
                        "offset": pagination.offset,
                        "limit": pagination.limit,
                    }
                    cursor.execute(data_sql, paged_params)
                    rows = cursor.fetchall()
                    message_ids = list({row[1] for row in rows})
                    attachments_map = self._fetch_attachments(cursor, message_ids)
                    entries = [self._map_row(row, attachments_map) for row in rows]
                    return entries, total
        except oracledb.Error as exc:
            raise HistoryPersistenceError(
                "Error al ejecutar consulta paginada en Oracle."
            ) from exc

    def _fetch_attachments(
        self, cursor: oracledb.Cursor, message_ids: list[str]
    ) -> dict[str, list[FileAttachmentRef]]:
        """Consulta metadatos de archivos adjuntos (solo lectura en MESSAGE_FILES/FILES)."""
        if not message_ids:
            return {}
        placeholders = ", ".join(f":id_{idx}" for idx in range(len(message_ids)))
        bind_params = {f"id_{idx}": mid for idx, mid in enumerate(message_ids)}
        sql = f"""
            SELECT
                mf.MESSAGE_ID,
                f.FILE_ID,
                f.ORIGINAL_FILENAME,
                f.MIME_TYPE,
                f.FILE_SIZE_BYTES,
                f.SHA256_HASH
            FROM MESSAGE_FILES mf
            JOIN FILES f ON mf.FILE_ID = f.FILE_ID
            WHERE mf.MESSAGE_ID IN ({placeholders})
        """
        result: dict[str, list[FileAttachmentRef]] = {}
        try:
            cursor.execute(sql, bind_params)
            for row in cursor.fetchall():
                msg_id = str(row[0])
                result.setdefault(msg_id, []).append(
                    FileAttachmentRef(
                        file_id=str(row[1]),
                        original_filename=str(row[2]),
                        mime_type=str(row[3]),
                        file_size_bytes=int(row[4]),
                        sha256_hash=str(row[5]),
                    )
                )
        except oracledb.Error as exc:
            logger.warning(
                "No se pudieron consultar adjuntos en MESSAGE_FILES/FILES",
                extra={"extra_fields": {"error": str(exc)}},
            )
        return result

    @staticmethod
    def _map_row(
        row: tuple[Any, ...],
        attachments_map: dict[str, list[FileAttachmentRef]],
    ) -> HistoryEntry:
        """Mapea una fila de MESSAGE_HISTORY hacia la entidad HistoryEntry."""
        message_id = str(row[1])
        return HistoryEntry(
            history_id=str(row[0]),
            message_id=message_id,
            conversation_id=str(row[2]),
            actor_id=str(row[3]),
            action=HistoryAction(str(row[4])),
            previous_content=_read_clob(row[5]),
            new_content=_read_clob(row[6]) or "",
            content_type=ContentType(str(row[7])),
            is_encrypted=bool(row[8]),
            version_number=int(row[9]),
            occurred_at=row[10],
            recorded_at=row[11],
            is_deleted=bool(row[12]),
            deleted_at=row[13],
            deleted_by=str(row[14]) if row[14] is not None else None,
            attachments=tuple(attachments_map.get(message_id, [])),
        )
