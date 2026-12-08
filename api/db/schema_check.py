"""Detect a database whose schema is behind the code (migrations not applied)."""

import logging
from pathlib import Path

from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from psycopg import errors as pg_errors
from sqlalchemy import create_engine
from sqlalchemy.exc import ProgrammingError, SQLAlchemyError

from api.db.session import normalize_database_url

logger = logging.getLogger(__name__)

SCHEMA_OUTDATED_MESSAGE = (
    "Database schema is out of date: a table or column is missing. "
    "Run `.venv/bin/alembic upgrade head` and restart the API."
)

_REPO_ROOT = Path(__file__).resolve().parents[2]


def is_missing_schema_error(exc: BaseException) -> bool:
    """True for PostgreSQL 'relation/column does not exist' errors."""
    return isinstance(exc, ProgrammingError) and isinstance(
        exc.orig, (pg_errors.UndefinedTable, pg_errors.UndefinedColumn)
    )


def _head_revision() -> str | None:
    config = Config(str(_REPO_ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(_REPO_ROOT / "migrations"))
    return ScriptDirectory.from_config(config).get_current_head()


def schema_revision_warning(database_url: str) -> str | None:
    """Return a warning when the DB revision differs from the migrations head, else None.

    Called at startup so a missing `alembic upgrade head` shows up in the log before the
    first request fails. Connection problems are left to the /health check.
    """
    if not database_url.strip():
        return None
    engine = create_engine(normalize_database_url(database_url), pool_pre_ping=True)
    try:
        with engine.connect() as connection:
            current = MigrationContext.configure(connection).get_current_revision()
    except SQLAlchemyError as exc:
        logger.warning("Schema revision check skipped error_type=%s", type(exc).__name__)
        return None
    finally:
        engine.dispose()
    head = _head_revision()
    if current == head:
        return None
    return f"{SCHEMA_OUTDATED_MESSAGE} (database revision: {current or 'none'}, code: {head})"
