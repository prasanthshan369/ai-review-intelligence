from collections.abc import Callable, Iterator
from contextlib import contextmanager
from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from core.config import get_settings


def normalize_database_url(database_url: str) -> str:
    """Ensure PostgreSQL URLs use the installed psycopg3 dialect for SQLAlchemy/Alembic."""
    url = database_url.strip()
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url[len("postgres://") :]
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url[len("postgresql://") :]
    return url


def _resolve_database_url(database_url: str | None = None) -> str:
    url = normalize_database_url(
        database_url if database_url is not None else get_settings().database_url
    )
    if not url:
        raise ValueError("DATABASE_URL is missing or blank")
    return url


@lru_cache(maxsize=4)
def get_engine(database_url: str | None = None) -> Engine:
    """Return a cached synchronous SQLAlchemy engine for the configured PostgreSQL URL."""
    url = _resolve_database_url(database_url)
    return create_engine(url, pool_pre_ping=True, pool_recycle=1800)


def get_session_factory(database_url: str | None = None) -> sessionmaker[Session]:
    """Build a SQLAlchemy sessionmaker bound to the configured PostgreSQL engine."""
    engine = get_engine(database_url)
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


@contextmanager
def session_scope(factory: Callable[[], Session]) -> Iterator[Session]:
    """Run a unit of work in `factory()`, committing on success and rolling back on error."""
    with factory() as session:
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise


@contextmanager
def get_session(database_url: str | None = None) -> Iterator[Session]:
    """Provide a transactional DB session that commits on success and rolls back on error."""
    factory = get_session_factory(database_url)
    with session_scope(factory) as session:
        yield session

