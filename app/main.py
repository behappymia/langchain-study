"""FastAPI application entry point."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI

from app import __version__
from app.api.routes.health import router as health_router
from app.core.config import Settings, get_settings
from app.core.logging import configure_logging, get_logger
from app.core.middleware import RequestIdMiddleware
from app.infrastructure.resources import create_resources

logger = get_logger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the application and its process-level resources."""

    resolved_settings = settings or get_settings()
    configure_logging(resolved_settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        async with create_resources(resolved_settings) as resources:
            app.state.resources = resources
            app.state.ready = True
            logger.info("application_started", extra={"app_env": resolved_settings.app_env})
            try:
                yield
            finally:
                app.state.ready = False
                app.state.resources = None
                logger.info("application_stopped")

    app = FastAPI(
        title=resolved_settings.app_name,
        version=__version__,
        docs_url="/docs" if resolved_settings.docs_enabled else None,
        redoc_url=None,
        lifespan=lifespan,
    )
    app.state.settings = resolved_settings
    app.state.ready = False
    app.state.resources = None
    app.add_middleware(RequestIdMiddleware)
    app.include_router(health_router)
    return app


app = create_app()


def run() -> None:
    """Run the API through the installed console script."""

    settings = get_settings()
    uvicorn.run(
        "app.main:app",
        host=settings.app_host,
        port=settings.app_port,
        reload=settings.is_development,
        log_config=None,
    )


if __name__ == "__main__":
    run()
