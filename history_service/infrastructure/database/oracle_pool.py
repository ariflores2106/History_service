"""Administrador del pool de conexiones a Oracle Database 19c en modo Thin."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

import oracledb

from history_service.config.logging_config import get_logger
from history_service.config.settings import Settings
from history_service.domain.exceptions.history_exceptions import (
    HistoryPersistenceError,
)

logger = get_logger(__name__)


class OracleConnectionPool:
    """Gestiona el ciclo de vida del pool de conexiones hacia Oracle 19c."""

    def __init__(self, settings: Settings) -> None:
        """Almacena la configuracion de conexion sin abrir el pool aun."""
        self._settings = settings
        self._pool: oracledb.ConnectionPool | None = None

    def open(self) -> None:
        """Inicializa el pool de conexiones si todavia no esta abierto."""
        if self._pool is not None:
            return
        try:
            self._pool = oracledb.create_pool(
                user=self._settings.oracle_user,
                password=self._settings.oracle_password,
                dsn=self._settings.oracle_dsn,
                min=self._settings.oracle_pool_min,
                max=self._settings.oracle_pool_max,
                increment=self._settings.oracle_pool_increment,
            )
            logger.info(
                "Pool de conexiones Oracle inicializado",
                extra={
                    "extra_fields": {
                        "oracle_user": self._settings.oracle_user,
                        "oracle_dsn": self._settings.oracle_dsn,
                    }
                },
            )
        except oracledb.Error as exc:
            logger.error(
                "Error al inicializar el pool de Oracle",
                extra={"extra_fields": {"error": str(exc)}},
            )
            raise HistoryPersistenceError(
                "No se pudo conectar con Oracle Database 19c."
            ) from exc

    def close(self) -> None:
        """Cierra de forma ordenada todas las conexiones del pool."""
        if self._pool is not None:
            try:
                self._pool.close(force=True)
                logger.info("Pool de conexiones Oracle cerrado")
            except oracledb.Error as exc:
                logger.warning(
                    "Error menor al cerrar el pool de Oracle",
                    extra={"extra_fields": {"error": str(exc)}},
                )
            finally:
                self._pool = None

    @contextmanager
    def acquire(self) -> Iterator[oracledb.Connection]:
        """Entrega una conexion del pool y la devuelve al finalizar."""
        if self._pool is None:
            self.open()
        assert self._pool is not None
        connection: oracledb.Connection | None = None
        try:
            connection = self._pool.acquire()
            yield connection
        except oracledb.Error as exc:
            logger.error(
                "Error al obtener o usar conexion de Oracle",
                extra={"extra_fields": {"error": str(exc)}},
            )
            raise HistoryPersistenceError(
                "Error de comunicacion con Oracle Database 19c."
            ) from exc
        finally:
            if connection is not None:
                self._pool.release(connection)
