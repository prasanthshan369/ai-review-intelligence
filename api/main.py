import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import ProgrammingError, SQLAlchemyError
from starlette.concurrency import run_in_threadpool

from api.auth import require_demo_auth
from api.db.job_repository import mark_stale_jobs_failed
from api.db.schema_check import (
    SCHEMA_OUTDATED_MESSAGE,
    is_missing_schema_error,
    schema_revision_warning,
)
from api.db.session import get_session_factory, session_scope
from api.dependencies import get_settings
from api.routers.auth import router as auth_router
from api.routers.brands import router as brands_router
from api.routers.response import router as response_router
from api.routers.review_intelligence import legacy_router as review_intelligence_legacy_router
from api.routers.review_intelligence import router as review_intelligence_router
from api.schemas import HealthResponse
from api.services.response_jobs import ResponseRuntime, build_response_runtime
from core.agents.response_generator import VectorStoreError
from core.agents.review_intelligence import ReviewIntelligenceGraph, build_review_intelligence_graph
from core.attributes import AttributeCatalog
from core.config import Settings
from core.config import get_settings as get_core_settings
from core.llm import FakeStructuredLLM, GeminiClient, LLMConfigError
from core.logging_config import configure_logging

logger = logging.getLogger(__name__)


def _build_review_intelligence_graph_if_configured(
    settings: Settings,
) -> ReviewIntelligenceGraph | None:
    if settings.llm_mode == "fake":
        logger.warning("LLM_MODE=fake: results are mock")
        return build_review_intelligence_graph(
            FakeStructuredLLM(),
            max_corrections=settings.evidence_correction_retries,
            supported_languages=settings.review_intelligence_supported_languages,
        )
    api_key = settings.gemini_api_key.get_secret_value().strip()
    if not api_key:
        logger.warning("GEMINI_API_KEY is not configured; Agent 3 graph disabled")
        return None
    client = GeminiClient(settings)
    return build_review_intelligence_graph(
        client,
        max_corrections=settings.evidence_correction_retries,
        supported_languages=settings.review_intelligence_supported_languages,
    )


def _build_response_runtime_if_configured(settings: Settings) -> ResponseRuntime | None:
    try:
        return build_response_runtime(settings)
    except (LLMConfigError, VectorStoreError, RuntimeError) as exc:
        # Agent 4 routes answer 503 instead of the whole API failing to start; Agent 3
        # keeps working. RuntimeError covers a local Qdrant folder locked by another process.
        logger.warning("Agent 4 runtime disabled error_type=%s", type(exc).__name__)
        return None


def _check_database(database_url: str) -> str:
    try:
        factory = get_session_factory(database_url)
        with factory() as session:
            session.execute(text("SELECT 1"))
        return "ok"
    except Exception as exc:
        logger.warning("Health check database probe failed error_type=%s", type(exc).__name__)
        return "error"


def _recover_stale_jobs(database_url: str) -> int:
    if not database_url.strip():
        return 0
    try:
        factory = get_session_factory(database_url)
        with session_scope(factory) as session:
            return mark_stale_jobs_failed(session)
    except SQLAlchemyError as exc:
        logger.warning("Stale job recovery skipped error_type=%s", type(exc).__name__)
        return 0


@asynccontextmanager
async def lifespan(fastapi_app: FastAPI) -> AsyncIterator[None]:
    """Configure logging, attribute defaults, and optional Gemini graph on startup."""
    settings = get_core_settings()
    configure_logging(settings.log_level)
    fastapi_app.state.settings = settings
    fastapi_app.state.base_catalog = AttributeCatalog()
    fastapi_app.state.review_intelligence_graph = _build_review_intelligence_graph_if_configured(
        settings
    )
    schema_warning = await run_in_threadpool(schema_revision_warning, settings.database_url)
    if schema_warning:
        logger.warning(schema_warning)
    recovered = await run_in_threadpool(_recover_stale_jobs, settings.database_url)
    if recovered:
        logger.warning("Marked %d stale job(s) failed after server restart", recovered)
    response_runtime = _build_response_runtime_if_configured(settings)
    fastapi_app.state.response_runtime = response_runtime
    logger.info(
        "FastAPI application ready llm_mode=%s review_intelligence_graph_ready=%s "
        "response_runtime_ready=%s",
        settings.llm_mode,
        fastapi_app.state.review_intelligence_graph is not None,
        response_runtime is not None,
    )
    try:
        yield
    finally:
        if response_runtime is not None:
            await response_runtime.close()


def create_app(settings: Settings | None = None) -> FastAPI:
    """Construct the FastAPI application with auth, Agent 3, Agent 4, and Brand routes."""
    fastapi_app = FastAPI(
        title="GBP Review Intelligence API",
        version="0.1.0",
        description=(
            "Agent 3 review sentiment and attribute intelligence API, and Agent 4 review "
            "response intelligence API (GBP publishing is Mock)"
        ),
        lifespan=lifespan,
    )
    fastapi_app.state.base_catalog = AttributeCatalog()
    fastapi_app.state.review_intelligence_graph = None
    fastapi_app.state.response_runtime = None

    active_settings = settings if settings is not None else get_core_settings()
    cors_origins = active_settings.cors_origin_list()
    if cors_origins:
        fastapi_app.add_middleware(
            CORSMiddleware,
            allow_origins=cors_origins,
            allow_credentials=False,
            allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
            allow_headers=["Authorization", "Content-Type"],
            # Required so browser clients on Vercel can read .xlsx download filenames.
            expose_headers=["Content-Disposition"],
        )

    protected = [Depends(require_demo_auth)]
    fastapi_app.include_router(auth_router)
    fastapi_app.include_router(review_intelligence_router, dependencies=protected)
    fastapi_app.include_router(review_intelligence_legacy_router, dependencies=protected)
    fastapi_app.include_router(brands_router, dependencies=protected)
    fastapi_app.include_router(response_router, dependencies=protected)

    @fastapi_app.exception_handler(ProgrammingError)
    async def schema_error_handler(_request: Request, exc: ProgrammingError) -> JSONResponse:
        # A missing table/column means migrations were not applied; say how to fix it
        # instead of a bare 500. Other SQL errors stay a generic 500 without SQL text.
        if is_missing_schema_error(exc):
            logger.error("Database schema out of date error_type=%s", type(exc.orig).__name__)
            return JSONResponse(status_code=503, content={"detail": SCHEMA_OUTDATED_MESSAGE})
        logger.error("Database error error_type=%s", type(exc.orig).__name__)
        return JSONResponse(status_code=500, content={"detail": "Internal Server Error"})

    @fastapi_app.get("/health", response_model=HealthResponse, tags=["health"])
    async def health(
        settings: Annotated[Settings, Depends(get_settings)],
    ) -> HealthResponse:
        """Return service status and PostgreSQL connectivity via SELECT 1."""
        db_status = await run_in_threadpool(_check_database, settings.database_url)
        return HealthResponse(
            status="ok",
            database="ok" if db_status == "ok" else "error",
        )

    return fastapi_app


app = create_app()

