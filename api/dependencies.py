from collections.abc import Iterator
from typing import Annotated, cast

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from api.db.session import get_session
from core.agents.review_intelligence import ReviewIntelligenceGraph
from core.attributes import AttributeCatalog
from core.config import Settings, get_settings


def get_db(settings: Annotated[Settings, Depends(get_settings)]) -> Iterator[Session]:
    """Yield a request-scoped DB session, committing on success and rolling back on error."""
    with get_session(settings.database_url) as session:
        yield session


def get_graph(request: Request) -> ReviewIntelligenceGraph:
    """Return the compiled Agent 3 graph or raise 503 if Gemini is not configured."""
    graph = getattr(request.app.state, "review_intelligence_graph", None)
    if graph is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Gemini is not configured",
        )
    return cast(ReviewIntelligenceGraph, graph)


def get_base_catalog(request: Request) -> AttributeCatalog:
    """Return the shared default AttributeCatalog stored on app state."""
    catalog = getattr(request.app.state, "base_catalog", None)
    if isinstance(catalog, AttributeCatalog):
        return catalog
    return AttributeCatalog()


__all__ = [
    "get_base_catalog",
    "get_db",
    "get_graph",
    "get_settings",
]

