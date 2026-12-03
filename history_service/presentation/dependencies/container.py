"""Contenedor de inyeccion de dependencias para History Service."""

from __future__ import annotations

from fastapi import Header, Request

from history_service.application.services.history_service import (
    HistoryApplicationService,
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
from history_service.config.logging_config import get_logger
from history_service.config.settings import Settings
from history_service.domain.exceptions.history_exceptions import (
    UnauthorizedHistoryAccessError,
)
from history_service.domain.interfaces.external_clients import (
    AuditClientInterface,
    AuthClientInterface,
)
from history_service.domain.interfaces.history_repository import (
    HistoryRepositoryInterface,
)
from history_service.infrastructure.clients.http_audit_client import HttpAuditClient
from history_service.infrastructure.clients.http_auth_client import HttpAuthClient
from history_service.infrastructure.database.oracle_pool import OracleConnectionPool
from history_service.infrastructure.repositories.oracle_history_repository import (
    OracleHistoryRepository,
)

logger = get_logger(__name__)


class ServiceContainer:
    """Construye y administra el ciclo de vida de las dependencias del servicio."""

    def __init__(
        self,
        settings: Settings,
        repository: HistoryRepositoryInterface | None = None,
        auth_client: AuthClientInterface | None = None,
        audit_client: AuditClientInterface | None = None,
    ) -> None:
        """Ensambla repositorio, clientes externos, casos de uso y servicio."""
        self.settings = settings
        self.pool: OracleConnectionPool | None = None

        if repository is not None:
            self.repository = repository
        else:
            self.pool = OracleConnectionPool(settings)
            self.repository = OracleHistoryRepository(self.pool)

        self.auth_client: AuthClientInterface = auth_client or HttpAuthClient(
            base_url=settings.auth_service_base_url,
            timeout_seconds=settings.external_http_timeout_seconds,
        )
        self.audit_client: AuditClientInterface = audit_client or HttpAuditClient(
            base_url=settings.audit_service_base_url,
            timeout_seconds=settings.external_http_timeout_seconds,
        )

        self.history_service = HistoryApplicationService(
            record_entry_uc=RecordHistoryEntryUseCase(
                repository=self.repository,
                auth_client=self.auth_client,
                audit_client=self.audit_client,
            ),
            get_versions_uc=GetMessageVersionsUseCase(
                repository=self.repository,
                auth_client=self.auth_client,
                audit_client=self.audit_client,
            ),
            get_history_uc=GetConversationHistoryUseCase(
                repository=self.repository,
                auth_client=self.auth_client,
                audit_client=self.audit_client,
                max_page_size=settings.max_page_size,
            ),
            search_history_uc=SearchHistoryUseCase(
                repository=self.repository,
                auth_client=self.auth_client,
                audit_client=self.audit_client,
                max_page_size=settings.max_page_size,
            ),
            soft_delete_uc=SoftDeleteHistoryUseCase(
                repository=self.repository,
                auth_client=self.auth_client,
                audit_client=self.audit_client,
            ),
            repository=self.repository,
        )

    def startup(self) -> None:
        """Intenta inicializar el pool de Oracle al arrancar sin tumbar el servicio."""
        if self.pool is not None:
            try:
                self.pool.open()
            except Exception as exc:
                logger.warning(
                    "El servicio arranco sin conexion inicial a Oracle; reintentara en cada solicitud",
                    extra={"extra_fields": {"error": str(exc)}},
                )

    def shutdown(self) -> None:
        """Libera el pool de Oracle y las sesiones HTTP abiertas."""
        if self.pool is not None:
            self.pool.close()
        if isinstance(self.auth_client, HttpAuthClient):
            self.auth_client.close()
        if isinstance(self.audit_client, HttpAuditClient):
            self.audit_client.close()


def get_history_service(request: Request) -> HistoryApplicationService:
    """Dependencia FastAPI que entrega la fachada de aplicacion."""
    container: ServiceContainer = request.app.state.container
    return container.history_service


def get_app_settings(request: Request) -> Settings:
    """Dependencia FastAPI que entrega la configuracion activa."""
    container: ServiceContainer = request.app.state.container
    return container.settings


def extract_bearer_token(
    authorization: str | None = Header(default=None, alias="Authorization"),
) -> str:
    """Extrae y valida la presencia del encabezado Authorization Bearer."""
    if not authorization or not authorization.lower().startswith("bearer "):
        raise UnauthorizedHistoryAccessError(
            "Se requiere encabezado Authorization con formato Bearer <token>."
        )
    token = authorization[7:].strip()
    if not token:
        raise UnauthorizedHistoryAccessError("El token Bearer esta vacio.")
    return token


def extract_service_token(
    service_token: str | None = Header(default=None, alias="X-Service-Token"),
) -> str:
    """Extrae y valida la presencia del encabezado interno X-Service-Token."""
    if not service_token or not service_token.strip():
        raise UnauthorizedHistoryAccessError(
            "Se requiere el encabezado X-Service-Token para comunicacion entre servicios."
        )
    return service_token.strip()
