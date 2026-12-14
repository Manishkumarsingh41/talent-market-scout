"""FastAPI application factory: `uvicorn app.api.main:create_app --factory`."""

from __future__ import annotations

import hmac
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.api.rate_limit import RunRateLimiter
from app.api.routes import router
from app.core.config import Settings, get_settings
from app.core.errors import ConfigurationError, RunNotFoundError, RunStateError, ScoutError
from app.core.logging import configure_logging
from app.database.repository import RunRepository
from app.graph.builder import build_graph
from app.graph.checkpoint import create_checkpointer, create_store
from app.graph.dependencies import ScoutDependencies, build_dependencies
from app.services.run_manager import RunManager

logger = logging.getLogger(__name__)


def create_app(settings: Settings | None = None, deps: ScoutDependencies | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)
    settings.validate_runtime()
    deps = deps or build_dependencies(settings)
    graph = build_graph(deps, create_checkpointer(settings), create_store(settings))
    repository = RunRepository(settings.database_path)
    stale = repository.mark_interrupted()
    if stale:
        logger.warning("%d runs were interrupted by a restart and can be continued", stale)
    manager = RunManager(graph, repository, settings)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        logger.info(
            "Talent Market Scout API ready (jobs=%s, llm=%s)",
            settings.resolved_jobs_mode,
            deps.llm_mode,
        )
        yield
        manager.shutdown()

    app = FastAPI(
        title="Talent Market Scout API",
        version="1.0.0",
        lifespan=lifespan,
        description="Human-in-the-loop LangGraph agent that turns a hiring request "
        "into an evidence-backed talent market brief.",
    )
    app.state.settings = settings
    app.state.graph = graph
    app.state.manager = manager
    app.state.run_rate_limiter = RunRateLimiter(settings.max_runs_per_hour)
    app.include_router(router)

    @app.middleware("http")
    async def require_api_token(request: Request, call_next):
        if not settings.require_api_auth or request.url.path == "/health":
            return await call_next(request)
        expected = settings.api_access_token.get_secret_value()
        authorization = request.headers.get("authorization", "")
        scheme, separator, supplied = authorization.partition(" ")
        valid = (
            separator
            and scheme.casefold() == "bearer"
            and hmac.compare_digest(supplied.encode("utf-8"), expected.encode("utf-8"))
        )
        if not valid:
            return JSONResponse(
                {"detail": "Authentication required."},
                status_code=401,
                headers={"WWW-Authenticate": "Bearer"},
            )
        return await call_next(request)

    @app.exception_handler(RunNotFoundError)
    async def _not_found(_: Request, exc: RunNotFoundError) -> JSONResponse:
        return JSONResponse(status_code=404, content={"detail": str(exc)})

    @app.exception_handler(RunStateError)
    async def _conflict(_: Request, exc: RunStateError) -> JSONResponse:
        return JSONResponse(status_code=409, content={"detail": str(exc)})

    @app.exception_handler(ConfigurationError)
    async def _config(_: Request, exc: ConfigurationError) -> JSONResponse:
        return JSONResponse(status_code=503, content={"detail": str(exc)})

    @app.exception_handler(ScoutError)
    async def _scout(_: Request, exc: ScoutError) -> JSONResponse:
        return JSONResponse(status_code=400, content={"detail": str(exc)})

    return app
