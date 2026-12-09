"""Agent 4 Excel upload API integration tests (Case A export import & Case B raw reviews)."""

import os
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
    Review,
    ReviewAnalysisRecord,
    get_engine,
    get_session,
)
from api.dependencies import get_optional_graph, get_response_runtime, get_settings
from api.main import create_app
from api.services.response_jobs import ResponseRuntime
from core.agents.response_generator import ResponseDependencies, ResponseVectorStore
from core.agents.review_intelligence import build_review_intelligence_graph
from core.config import Settings
from core.embeddings import FakeEmbedder
from core.excel import write_agent3_excel
from core.llm import FakeStructuredLLM
from core.publishing import MockGBPPublisher
from core.schemas import (
    Agent3Output,
    AttributeSentiment,
    BatchAnalysisResponse,
    ReviewAnalysis,
    ReviewInput,
    RowStatus,
    Sentiment,
)

pytestmark = pytest.mark.db

_REPO_ROOT = Path(__file__).resolve().parents[2]
NOW = datetime(2026, 12, 8, 10, 30, tzinfo=UTC)
DIMS = 64


class _CountingAgent3LLM(FakeStructuredLLM):
    def __init__(self) -> None:
        super().__init__()
        self.calls = 0

    async def generate_structured(self, *args: Any, **kwargs: Any) -> Any:
        self.calls += 1
        return await super().generate_structured(*args, **kwargs)


@pytest.fixture(scope="module")
def db_url() -> Iterator[str]:
    url = os.environ.get("TEST_DATABASE_URL", "").strip()
    if not url:
        pytest.skip("TEST_DATABASE_URL is not configured for DB integration tests")
    engine = create_engine(url, pool_pre_ping=True)
    try:
        with engine.connect() as conn:
            conn.exec_driver_sql("SELECT 1")
    except OperationalError as exc:
        pytest.skip(f"PostgreSQL unavailable for DB tests: {type(exc).__name__}")
    finally:
        engine.dispose()
    cfg = Config(str(_REPO_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(_REPO_ROOT / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url)
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    try:
        yield url
    finally:
        get_engine.cache_clear()
        command.downgrade(cfg, "base")


def _settings(url: str) -> Settings:
    return Settings(  # type: ignore[call-arg]
        _env_file=None,
        database_url=url,
        llm_mode="fake",
        response_embedding_provider="fake",
        response_embedding_dimensions=DIMS,
        response_qdrant_path=":memory:",
        response_llm_judge_enabled=True,
        response_auto_approve_positive=False,
    )


@pytest.fixture()
def client_and_counter(db_url: str) -> Iterator[tuple[TestClient, _CountingAgent3LLM]]:
    with get_session(db_url) as session:
        session.execute(Review.__table__.delete())
        session.execute(Job.__table__.delete())
        session.execute(Brand.__table__.delete())

    settings = _settings(db_url)
    store = ResponseVectorStore(
        AsyncQdrantClient(location=":memory:"), collection_name="responses", dimensions=DIMS
    )
    runtime = ResponseRuntime(
        deps=ResponseDependencies(
            llm=FakeStructuredLLM(), embedder=FakeEmbedder(DIMS), store=store
        ),
        publisher=MockGBPPublisher(),
        settings=settings,
    )
    agent3_llm = _CountingAgent3LLM()
    agent3_graph = build_review_intelligence_graph(agent3_llm)

    app = create_app()
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_response_runtime] = lambda: runtime
    app.dependency_overrides[get_optional_graph] = lambda: agent3_graph
    app.dependency_overrides[require_demo_auth] = lambda: None
    with TestClient(app) as test_client:
        yield test_client, agent3_llm


def _make_agent3_export_bytes() -> bytes:
    review = ReviewInput(
        review_id="EX1",
        brand_name="Spice Garden",
        business_name="Spice Garden T Nagar",
        business_category="Restaurant / Hotel",
        review_text="Great dosa and quick service!",
        star_rating=5,
        gbp_location_id="loc-tnagar",
        review_date=date(2026, 12, 1),
    )
    output = Agent3Output(
        review_id="EX1",
        status=RowStatus.Success,
        analysis=ReviewAnalysis(
            overall_sentiment=Sentiment.Positive,
            overall_confidence=0.94,
            customer_experience="Great food and service.",
            key_topics=["food", "service"],
            positive_aspects=["dosa", "quick service"],
            negative_aspects=[],
            complaint_categories=[],
            customer_intent="Share praise",
            ai_analysis="Customer praised dosa and service.",
        ),
        attributes=[
            AttributeSentiment(
                attribute_id="food_quality",
                attribute="Food Quality",
                parent_attribute=None,
                attribute_category="Restaurant / Hotel",
                sentiment=Sentiment.Positive,
                confidence=0.95,
                customer_feedback="Great dosa.",
                evidence="Great dosa",
            )
        ],
        processing_date=NOW,
    )
    batch = BatchAnalysisResponse(
        results=[output], attribute_importance=[], total=1, succeeded=1, failed=0
    )
    buf = BytesIO()
    write_agent3_excel(buf, [review], batch)
    return buf.getvalue()


def _make_raw_excel_bytes() -> bytes:
    wb = openpyxl.Workbook()
    try:
        ws = wb.active
        ws.append(["Review ID", "Business Name", "Business Category", "Review Text", "Star Rating"])
        ws.append(["RAW1", "Spice Garden Adyar", "Restaurant / Hotel", "Nice biryani!", 5])
        buf = BytesIO()
        wb.save(buf)
        return buf.getvalue()
    finally:
        wb.close()


def test_template_and_validation_errors(
    client_and_counter: tuple[TestClient, _CountingAgent3LLM],
) -> None:
    client, _ = client_and_counter

    tpl = client.get("/response/template")
    assert tpl.status_code == 200
    assert tpl.content.startswith(b"PK")

    bad_ext = client.post(
        "/response/uploads",
        files={"file": ("notes.txt", b"hello", "text/plain")},
    )
    assert bad_ext.status_code == 415

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Review ID", "Business Name"])
    ws.append(["R1", "Spice Garden"])
    buf = BytesIO()
    wb.save(buf)
    wb.close()

    xlsx_mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    missing_cols = client.post(
        "/response/uploads",
        files={"file": ("bad.xlsx", buf.getvalue(), xlsx_mime)},
    )
    assert missing_cols.status_code == 422
    detail = missing_cols.json()["detail"]
    assert "Business Category" in detail["missing_columns"]
    assert detail["template_url"] == "/response/template"


def test_case_a_view_mode_imports_only_and_serves_results_and_excel(
    client_and_counter: tuple[TestClient, _CountingAgent3LLM],
) -> None:
    client, agent3_llm = client_and_counter
    payload = _make_agent3_export_bytes()
    xlsx_mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

    up = client.post(
        "/response/uploads",
        files={"file": ("agent3_report.xlsx", payload, xlsx_mime)},
    )
    assert up.status_code == 201
    upload_id = up.json()["upload_id"]

    start = client.post(f"/response/uploads/{upload_id}/start", json={"mode": "view"})
    assert start.status_code == 202
    start_body = start.json()
    a3_job_id = start_body["review_intelligence_job_id"]
    assert a3_job_id is not None
    assert start_body["response_job_id"] is None
    assert agent3_llm.calls == 0

    results = client.get(f"/review-intelligence/jobs/{a3_job_id}/results")
    assert results.status_code == 200
    assert results.json()["total"] == 1

    excel = client.get(f"/review-intelligence/jobs/{a3_job_id}/excel")
    assert excel.status_code == 200
    assert excel.content.startswith(b"PK")


def test_case_a_agent3_export_upload_skips_agent3_llm(
    client_and_counter: tuple[TestClient, _CountingAgent3LLM],
    db_url: str,
) -> None:
    client, agent3_llm = client_and_counter
    payload = _make_agent3_export_bytes()

    xlsx_mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    up = client.post(
        "/response/uploads",
        files={"file": ("agent3_report.xlsx", payload, xlsx_mime)},
    )
    assert up.status_code == 201
    up_body = up.json()
    assert up_body["detected_kind"] == "agent3_export"
    assert up_body["format_version"] == "2"
    assert up_body["valid_count"] == 1
    upload_id = up_body["upload_id"]

    start = client.post(f"/response/uploads/{upload_id}/start")
    assert start.status_code == 202
    start_body = start.json()
    response_job_id = start_body["response_job_id"]
    a3_job_id = start_body["review_intelligence_job_id"]
    assert response_job_id is not None
    assert a3_job_id is not None

    # Starting twice -> 409, unknown -> 404
    assert client.post(f"/response/uploads/{upload_id}/start").status_code == 409
    assert client.post(f"/response/uploads/{uuid.uuid4()}/start").status_code == 404

    for _ in range(30):
        st = client.get(f"/response/jobs/{response_job_id}").json()
        if st["status"] in ("completed", "failed"):
            break
        time.sleep(0.1)

    assert agent3_llm.calls == 0

    with get_session(db_url) as session:
        a3_job = session.get(Job, uuid.UUID(a3_job_id))
        assert a3_job is not None
        assert a3_job.input_filename == "agent3-import:agent3_report.xlsx"
        assert a3_job.status == "completed"
        recs = list(
            session.scalars(
                select(ReviewAnalysisRecord).where(
                    ReviewAnalysisRecord.job_id == uuid.UUID(a3_job_id)
                )
            )
        )
        assert len(recs) == 1


def test_case_b_raw_upload_flag_false_runs_agent3_only(
    client_and_counter: tuple[TestClient, _CountingAgent3LLM],
) -> None:
    client, agent3_llm = client_and_counter
    payload = _make_raw_excel_bytes()
    xlsx_mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

    up = client.post(
        "/response/uploads",
        files={"file": ("raw_only.xlsx", payload, xlsx_mime)},
    )
    assert up.status_code == 201
    upload_id = up.json()["upload_id"]

    # Omitting auto_generate_replies defaults to false (Agent 3 only).
    start = client.post(f"/response/uploads/{upload_id}/start")
    assert start.status_code == 202
    a3_job_id = start.json()["review_intelligence_job_id"]
    assert a3_job_id is not None
    assert start.json()["response_job_id"] is None

    for _ in range(40):
        st = client.get(f"/review-intelligence/jobs/{a3_job_id}").json()
        if st["status"] in ("completed", "failed"):
            break
        time.sleep(0.1)

    assert st["status"] == "completed"
    upload_status = client.get(f"/response/uploads/{upload_id}").json()
    assert upload_status["response_job_id"] is None
    assert agent3_llm.calls > 0


def test_case_b_raw_upload_runs_agent3_then_agent4(
    client_and_counter: tuple[TestClient, _CountingAgent3LLM],
) -> None:
    client, agent3_llm = client_and_counter
    payload = _make_raw_excel_bytes()

    xlsx_mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    up = client.post(
        "/response/uploads",
        files={"file": ("raw_reviews.xlsx", payload, xlsx_mime)},
    )
    assert up.status_code == 201
    up_body = up.json()
    assert up_body["detected_kind"] == "raw_reviews"
    assert up_body["valid_count"] == 1
    assert any("Brand Name" in w for w in up_body["warnings"])
    upload_id = up_body["upload_id"]

    start = client.post(
        f"/response/uploads/{upload_id}/start",
        json={"auto_generate_replies": True},
    )
    assert start.status_code == 202
    start_body = start.json()
    assert start_body["review_intelligence_job_id"] is not None
    assert start_body["response_job_id"] is None

    status_body: dict[str, Any] = {}
    for _ in range(50):
        status_body = client.get(f"/response/uploads/{upload_id}").json()
        if status_body["status"] in ("completed", "failed"):
            break
        time.sleep(0.1)

    assert status_body["status"] == "completed"
    resp_job_id = status_body["response_job_id"]
    assert resp_job_id is not None
    assert agent3_llm.calls > 0

    # Chained replies must stay Pending (human approval mandatory, never auto-published).
    items = client.get(f"/response/responses?job_id={resp_job_id}").json()
    assert len(items) == 1
    assert items[0]["approval_status"] == "Pending"
    assert items[0]["publishing_status"] == "Pending"
    assert items[0]["auto_approved"] is False

