"""Punto de entrada principal de la aplicacion FastAPI de History Service."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from history_service.config.logging_config import configure_logging
from history_service.config.settings import Settings, get_settings
from history_service.presentation.controllers.history_controller import router
from history_service.presentation.dependencies.container import ServiceContainer
from history_service.presentation.middleware.correlation_middleware import (
    CorrelationIdMiddleware,
    register_exception_handlers,
)


def create_app(
    settings: Settings | None = None,
    container: ServiceContainer | None = None,
) -> FastAPI:
    """Crea y configura la instancia principal de FastAPI para History Service."""
    active_settings = settings or get_settings()
    configure_logging(
        service_name=active_settings.service_name,
        level=active_settings.log_level,
    )
    active_container = container or ServiceContainer(settings=active_settings)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        active_container.startup()
        try:
            yield
        finally:
            active_container.shutdown()

    app = FastAPI(
        title="History Service API",
        version=active_settings.service_version,
        description="Microservicio de historial de creacion y modificaciones de mensajes.",
        lifespan=lifespan,
    )
    app.state.container = active_container
    app.add_middleware(CorrelationIdMiddleware)
    register_exception_handlers(app)
    app.include_router(router)
    return app


app = create_app()
