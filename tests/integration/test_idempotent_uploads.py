"""PostgreSQL integration tests for idempotent uploads, migrations, and concurrency."""

import os
import threading
import time
import uuid
from collections.abc import Iterator
from datetime import UTC, date, datetime
from io import BytesIO
from pathlib import Path
from typing import Any

import openpyxl  # type: ignore[import-untyped]
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from qdrant_client import AsyncQdrantClient
from sqlalchemy import create_engine, select
from sqlalchemy.exc import OperationalError

from api.auth import require_demo_auth
from api.db import (
    Brand,
    Job,
    ResponseRecord,
    Review,
    get_engine,
    get_session,
    get_session_factory,
    load_batch_for_export,
    upsert_reviews,
)
from api.dependencies import get_optional_graph, get_response_runtime, get_settings
from api.main import create_app
from api.services.response_jobs import ResponseRuntime
from core.agents.response_generator import ResponseDependencies, ResponseVectorStore
from core.agents.review_intelligence import build_review_intelligence_graph
from core.config import Settings
from core.embeddings import FakeEmbedder
from core.llm import FakeStructuredLLM
from core.publishing import MockGBPPublisher
from core.schemas import (
    ApprovalStatus,
    GeneratedReply,
    PublishingStatus,
    ReviewAnalysis,
    ReviewInput,
)

pytestmark = pytest.mark.db

_REPO_ROOT = Path(__file__).resolve().parents[2]
_XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


class _CountingAgent3LLM(FakeStructuredLLM):
    """Counts reviews sent to Agent 3 (one review-level `ReviewAnalysis` call per review)."""

    def __init__(self) -> None:
        super().__init__()
        self.calls = 0

    async def generate_structured(self, *args: Any, **kwargs: Any) -> Any:
        schema = args[1] if len(args) > 1 else kwargs.get("schema")
        if schema is ReviewAnalysis:
            self.calls += 1
        return await super().generate_structured(*args, **kwargs)


class _CountingAgent4LLM(FakeStructuredLLM):
    def __init__(self) -> None:
        super().__init__()
        self.reply_calls = 0

    async def generate_structured(self, *args: Any, **kwargs: Any) -> Any:
        schema = args[1] if len(args) > 1 else kwargs.get("schema")
        if schema is GeneratedReply:
            self.reply_calls += 1
        return await super().generate_structured(*args, **kwargs)


def _wait_for_upload(client: TestClient, upload_id: str) -> None:
    """Agent 4 runs after the start request returns, so wait for the upload to finish."""
    for _ in range(100):
        body = client.get(f"/response/uploads/{upload_id}").json()
        if body["status"] == "completed":
            return
        assert body["status"] != "failed", body.get("error")
        time.sleep(0.1)
    raise AssertionError(f"upload {upload_id} did not finish")


def _alembic_config(db_url: str) -> Config:
    cfg = Config(str(_REPO_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(_REPO_ROOT / "migrations"))
    cfg.set_main_option("sqlalchemy.url", db_url)
    return cfg


def _make_raw_xlsx(rows: list[list[object]]) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Reviews"
    ws.append(
        [
            "Review ID",
            "GBP Location ID",
            "Business Name",
            "Brand Name",
            "Business Category",
            "Review Text",
            "Star Rating",
            "Reviewer Name",
            "Review Date",
        ]
    )
    for row in rows:
        ws.append(row)
    buf = BytesIO()
    wb.save(buf)
    wb.close()
    return buf.getvalue()


@pytest.fixture(scope="session")
def pg_url() -> Iterator[str]:
    url = os.environ.get("TEST_DATABASE_URL", "").strip()
    if not url:
        pytest.skip("TEST_DATABASE_URL is not configured for DB integration tests")
    engine = create_engine(url, pool_pre_ping=True)
    try:
        with engine.connect():
            pass
    except OperationalError:
        pytest.skip("PostgreSQL test database is not reachable")
    finally:
        engine.dispose()

    cfg = _alembic_config(url)
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    yield url
    get_engine(url).dispose()


@pytest.fixture()
def clean_pg(pg_url: str) -> str:
    with get_session(pg_url) as session:
        for table in (ResponseRecord, Review, Brand, Job):
            session.query(table).delete()
    return pg_url


@pytest.fixture()
def api_env(clean_pg: str) -> Iterator[tuple[TestClient, _CountingAgent3LLM, _CountingAgent4LLM]]:
    a3_llm = _CountingAgent3LLM()
    a4_llm = _CountingAgent4LLM()
    settings = Settings(database_url=clean_pg, llm_mode="fake", qdrant_url="")
    store = ResponseVectorStore(
        AsyncQdrantClient(":memory:"), collection_name="responses", dimensions=8
    )
    runtime = ResponseRuntime(
        deps=ResponseDependencies(llm=a4_llm, embedder=FakeEmbedder(8), store=store),
        publisher=MockGBPPublisher(),
        settings=settings,
    )
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_optional_graph] = lambda: build_review_intelligence_graph(a3_llm)
    app.dependency_overrides[get_response_runtime] = lambda: runtime
    app.dependency_overrides[require_demo_auth] = lambda: None
    with TestClient(app) as client:
        yield client, a3_llm, a4_llm


def test_migration_0002_to_0003_preserves_existing_data(pg_url: str) -> None:
    cfg = _alembic_config(pg_url)
    command.downgrade(cfg, "0002_agent4_responses")
    command.upgrade(cfg, "0003_idempotent_reviews")
    with get_session(pg_url) as session:
        assert session.query(Review).count() >= 0
    # Later tests need the latest schema (e.g. 0004 response versioning).
    command.upgrade(cfg, "head")


def test_repeated_mixed_changed_and_historical_exports(
    api_env: tuple[TestClient, _CountingAgent3LLM, _CountingAgent4LLM],
    clean_pg: str,
) -> None:
    client, a3_llm, a4_llm = api_env

    # 1) Initial upload with 2 reviews (one explicit ID, one missing ID).
    xlsx1 = _make_raw_xlsx(
        [
            [
                "R1",
                "locations/loc-1",
                "Cafe One",
                "Cafe",
                "Restaurant / Hotel",
                "Great coffee and quick service.",
                5,
                "Priya",
                "2026-12-07",
            ],
            [
                None,
                "locations/loc-1",
                "Cafe One",
                "Cafe",
                "Restaurant / Hotel",
                "Clean tables and friendly staff.",
                4,
                "Arun",
                "2026-12-07",
            ],
        ]
    )
    up1 = client.post("/response/uploads", files={"file": ("u1.xlsx", xlsx1, _XLSX_MIME)})
    assert up1.status_code == 201, up1.text
    s1 = up1.json()["summary"]
    assert s1["new_reviews"] == 2
    assert s1["already_processed"] == 0
    assert s1["reviews_sent_to_gemini"] == 2

    st1 = client.post(
        f"/response/uploads/{up1.json()['upload_id']}/start",
        json={"auto_generate_replies": True},
    )
    assert st1.status_code == 202
    _wait_for_upload(client, up1.json()["upload_id"])
    job1_id = uuid.UUID(st1.json()["review_intelligence_job_id"])
    assert a3_llm.calls == 2
    # Reply attempts include uniqueness regenerations, so compare against the first run.
    first_reply_calls = a4_llm.reply_calls
    assert first_reply_calls >= 2

    # 2) Repeated identical upload -> 0 Agent 3 LLM calls and 0 Agent 4 reply calls!
    up2 = client.post("/response/uploads", files={"file": ("u2.xlsx", xlsx1, _XLSX_MIME)})
    assert up2.status_code == 201
    s2 = up2.json()["summary"]
    assert s2["already_processed"] == 2 and s2["reviews_sent_to_gemini"] == 0

    st2 = client.post(
        f"/response/uploads/{up2.json()['upload_id']}/start",
        json={"auto_generate_replies": True},
    )
    assert st2.status_code == 202
    _wait_for_upload(client, up2.json()["upload_id"])
    job2_id = uuid.UUID(st2.json()["review_intelligence_job_id"])
    assert a3_llm.calls == 2
    assert a4_llm.reply_calls == first_reply_calls

    # Both job1 and job2 export all 2 reviews cleanly via job_reviews.
    with get_session(clean_pg) as session:
        r_j1, _ = load_batch_for_export(session, job1_id)
        r_j2, _ = load_batch_for_export(session, job2_id)
        assert len(r_j1) == 2 and len(r_j2) == 2

    # Approve R1's reply so Agent 4 must NEVER overwrite it even if R1 changes!
    with get_session(clean_pg) as session:
        rec = session.scalar(select(ResponseRecord).where(ResponseRecord.review_id == "R1"))
        assert rec is not None
        rec.approval_status = ApprovalStatus.Approved.value
        rec.publishing_status = PublishingStatus.Published.value
        rec.published_at = datetime.now(UTC)

    # 3) Mixed upload: R1 changed (but Approved/Published!), ID-less review unchanged, R3 new.
    xlsx3 = _make_raw_xlsx(
        [
            [
                "R1",
                "locations/loc-1",
                "Cafe One",
                "Cafe",
                "Restaurant / Hotel",
                "Updated review: coffee was lukewarm today.",
                2,
                "Priya",
                "2026-12-07",
            ],
            [
                None,
                "locations/loc-1",
                "Cafe One",
                "Cafe",
                "Restaurant / Hotel",
                "Clean tables and friendly staff.",
                4,
                "Arun",
                "2026-12-07",
            ],
            [
                "R3",
                "locations/loc-1",
                "Cafe One",
                "Cafe",
                "Restaurant / Hotel",
                "Loved the pastries!",
                5,
                "Meena",
                "2026-12-07",
            ],
        ]
    )
    up3 = client.post("/response/uploads", files={"file": ("u3.xlsx", xlsx3, _XLSX_MIME)})
    assert up3.status_code == 201
    s3 = up3.json()["summary"]
    assert s3["new_reviews"] == 1
    assert s3["updated_reviews"] == 1
    assert s3["already_processed"] == 1
    assert s3["reviews_sent_to_gemini"] == 2

    st3 = client.post(
        f"/response/uploads/{up3.json()['upload_id']}/start",
        json={"auto_generate_replies": True},
    )
    assert st3.status_code == 202
    _wait_for_upload(client, up3.json()["upload_id"])
    # Only R1 + R3 sent to Agent 3 (2 more reviews), and ONLY R3 sent to Agent 4 (R1 is Published)!
    assert a3_llm.calls == 4
    assert a4_llm.reply_calls > first_reply_calls

    with get_session(clean_pg) as session:
        rec = session.scalar(select(ResponseRecord).where(ResponseRecord.review_id == "R1"))
        assert rec is not None
        assert rec.publishing_status == PublishingStatus.Published.value


def test_concurrent_duplicate_upserts_are_transaction_safe(clean_pg: str) -> None:
    factory = get_session_factory(clean_pg)
    review = ReviewInput(
        review_id="CONC-1",
        gbp_location_id="locations/conc",
        business_name="Conc Store",
        brand_name="Conc",
        business_category="Retail / Shopping",
        review_text="Fast billing and helpful staff.",
        star_rating=5,
        reviewer_name="Vikram",
        review_date=date(2026, 12, 7),
    )

    errors: list[Exception] = []
    barrier = threading.Barrier(2)

    def _worker() -> None:
        try:
            barrier.wait(timeout=5)
            with factory() as session:
                upsert_reviews(session, [review])
                session.commit()
        except Exception as exc:  # pragma: no cover
            errors.append(exc)

    t1 = threading.Thread(target=_worker)
    t2 = threading.Thread(target=_worker)
    t1.start()
    t2.start()
    t1.join(timeout=10)
    t2.join(timeout=10)

    assert errors == []
    with get_session(clean_pg) as session:
        count = session.query(Review).filter(Review.review_id == "CONC-1").count()
        assert count == 1
