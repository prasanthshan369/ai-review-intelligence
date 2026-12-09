from collections.abc import Iterator
from pathlib import Path
from typing import Annotated, cast

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from api.db.session import get_session
from api.services.response_jobs import ResponseRuntime
from core.agents.review_intelligence import ReviewIntelligenceGraph
from core.attributes import AttributeCatalog
from core.config import Settings, get_settings
from core.gbp import GBPReviewSourceError, MockGBPReviewSource


def get_db(settings: Annotated[Settings, Depends(get_settings)]) -> Iterator[Session]:
    """Yield a request-scoped DB session, committing on success and rolling back on error."""
    with get_session(settings.database_url) as session:
        yield session


def get_graph(request: Request) -> ReviewIntelligenceGraph:
    """Return the compiled Agent 3 graph or raise 503 if Gemini is not configured."""
    graph = get_optional_graph(request)
    if graph is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Gemini is not configured",
        )
    return graph


def get_optional_graph(request: Request) -> ReviewIntelligenceGraph | None:
    """Return the compiled Agent 3 graph if configured, else None."""
    graph = getattr(request.app.state, "review_intelligence_graph", None)
    if graph is None:
        return None
    return cast(ReviewIntelligenceGraph, graph)


def get_base_catalog(request: Request) -> AttributeCatalog:
    """Return the shared default AttributeCatalog stored on app state."""
    catalog = getattr(request.app.state, "base_catalog", None)
    if isinstance(catalog, AttributeCatalog):
        return catalog
    return AttributeCatalog()


def get_response_runtime(request: Request) -> ResponseRuntime:
    """Return Agent 4 services or raise 503 when Gemini/Qdrant are not configured."""
    runtime = getattr(request.app.state, "response_runtime", None)
    if runtime is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Agent 4 is not configured (Gemini key or Qdrant unavailable)",
        )
    return cast(ResponseRuntime, runtime)


def get_review_source(
    settings: Annotated[Settings, Depends(get_settings)],
) -> MockGBPReviewSource:
    """Mock GBP review source from RESPONSE_GBP_MOCK_FILE; 503 when the file is unusable."""
    try:
        return MockGBPReviewSource.from_file(Path(settings.response_gbp_mock_file))
    except GBPReviewSourceError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Mock GBP review source is not available",
        ) from exc


__all__ = [
    "get_base_catalog",
    "get_db",
    "get_graph",
    "get_optional_graph",
    "get_response_runtime",
    "get_review_source",
    "get_settings",
]

