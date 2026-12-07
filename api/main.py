import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI
from sqlalchemy import text
from starlette.concurrency import run_in_threadpool

from api.db.session import get_session_factory
from api.dependencies import get_settings
from api.routers.brands import router as brands_router
from api.routers.review_intelligence import legacy_router as review_intelligence_legacy_router
from api.routers.review_intelligence import router as review_intelligence_router
from api.schemas import HealthResponse
from core.agents.review_intelligence import ReviewIntelligenceGraph, build_review_intelligence_graph
from core.attributes import AttributeCatalog
from core.config import Settings
from core.config import get_settings as get_core_settings
from core.llm import FakeStructuredLLM, GeminiClient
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
        )
    api_key = settings.gemini_api_key.get_secret_value().strip()
    if not api_key:
        logger.warning("GEMINI_API_KEY is not configured; Agent 3 graph disabled")
        return None
    client = GeminiClient(settings)
    return build_review_intelligence_graph(
        client,
        max_corrections=settings.evidence_correction_retries,
    )


def _check_database(database_url: str) -> str:
    try:
        factory = get_session_factory(database_url)
        with factory() as session:
            session.execute(text("SELECT 1"))
        return "ok"
    except Exception as exc:
        logger.warning("Health check database probe failed error_type=%s", type(exc).__name__)
        return "error"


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
    logger.info(
        "FastAPI application ready llm_mode=%s review_intelligence_graph_ready=%s",
        settings.llm_mode,
        fastapi_app.state.review_intelligence_graph is not None,
    )
    yield


def create_app() -> FastAPI:
    """Construct the FastAPI application with Agent 3 and Brand routes."""
    fastapi_app = FastAPI(
        title="GBP Review Intelligence API",
        version="0.1.0",
        description="Agent 3 review sentiment and attribute intelligence API",
        lifespan=lifespan,
    )
    fastapi_app.state.base_catalog = AttributeCatalog()
    fastapi_app.state.review_intelligence_graph = None

    fastapi_app.include_router(review_intelligence_router)
    fastapi_app.include_router(review_intelligence_legacy_router)
    fastapi_app.include_router(brands_router)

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

