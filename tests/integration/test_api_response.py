"""Agent 4 API end to end on PostgreSQL with fake LLM, FakeEmbedder and Qdrant :memory:."""

import os
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path
from typing import Any

import openpyxl  # type: ignore[import-untyped]
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from qdrant_client import AsyncQdrantClient
from sqlalchemy import create_engine
from sqlalchemy.exc import OperationalError

from api.auth import require_demo_auth
from api.db import (
    Brand,
    Job,
    Review,
    create_job,
    finish_job,
    get_engine,
    get_session,
    save_agent3_results,
)
from api.dependencies import get_graph, get_response_runtime, get_settings
from api.main import create_app
from api.services.response_jobs import ResponseRuntime
from core.agents.response_generator import ResponseDependencies, ResponseVectorStore
from core.agents.review_intelligence import build_review_intelligence_graph
from core.config import Settings
from core.embeddings import FakeEmbedder
from core.llm import FakeStructuredLLM
from core.publishing import MockGBPPublisher
from core.schemas import (
    RESPONSE_OUTPUT_COLUMNS,
    RESPONSE_SHEET_NAME,
    Agent3Output,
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

REVIEWS = [
    ("R201", "Good Staff", Sentiment.Positive, "locations/anna-nagar"),
    ("R202", "Excellent", Sentiment.Positive, None),
    ("B101", "You charged me twice. Refund now or I'm going to consumer court!",
     Sentiment.Negative, "locations/bank"),
]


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


def _review(review_id: str, text: str, location: str | None) -> ReviewInput:
    brand = "ABC Bank" if review_id.startswith("B") else "ABC Cafe"
    return ReviewInput(
        review_id=review_id,
        brand_name=brand,
        # GBP Location ID belongs to the store, so the no-location review gets its own store.
        business_name=f"{brand} - Anna Nagar" if location else f"{brand} - Adyar",
        business_category="Restaurant / Hotel",
        review_text=text,
        star_rating=1 if brand == "ABC Bank" else 5,
        gbp_location_id=location,
    )


def _analysis(review_id: str, sentiment: Sentiment) -> Agent3Output:
    return Agent3Output(
        review_id=review_id,
        status=RowStatus.Success,
        processing_date=NOW,
        analysis=ReviewAnalysis(
            overall_sentiment=sentiment,
            overall_confidence=0.9,
            customer_experience=f"{sentiment.value} visit",
            key_topics=["staff"],
            positive_aspects=["staff"] if sentiment == Sentiment.Positive else [],
            negative_aspects=[] if sentiment == Sentiment.Positive else ["double charge"],
            complaint_categories=[] if sentiment == Sentiment.Positive else ["Billing"],
            customer_intent="Feedback",
            ai_analysis="ok",
        ),
    )


def _seed_agent3_job(url: str) -> uuid.UUID:
    reviews = [_review(rid, text, loc) for rid, text, _, loc in REVIEWS]
    batch = BatchAnalysisResponse(
        results=[_analysis(rid, sentiment) for rid, _, sentiment, _ in REVIEWS],
        attribute_importance=[],
        recurring_positive=[],
        recurring_negative=[],
        total=3,
        succeeded=3,
        failed=0,
    )
    with get_session(url) as session:
        job = create_job(session, job_type="agent3", input_filename="in.xlsx", total=3)
        save_agent3_results(session, job.id, reviews, batch)
        finish_job(session, job.id, batch)
        return job.id


@pytest.fixture()
def client(db_url: str) -> Iterator[TestClient]:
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
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_response_runtime] = lambda: runtime
    app.dependency_overrides[require_demo_auth] = lambda: None
    # Never depend on the developer's .env: the startup graph is None without a Gemini key.
    app.dependency_overrides[get_graph] = lambda: build_review_intelligence_graph(
        FakeStructuredLLM()
    )
    yield TestClient(app)


def _run_job(client: TestClient, source_job_id: uuid.UUID) -> dict[str, Any]:
    created = client.post(
        "/response/jobs", json={"review_intelligence_job_id": str(source_job_id)}
    )
    assert created.status_code == 202, created.text
    job_id = created.json()["job_id"]
    status = client.get(f"/response/jobs/{job_id}").json()
    assert status["status"] == "completed", status
    results = client.get(f"/response/jobs/{job_id}/results")
    assert results.status_code == 200
    return {"job_id": job_id, **results.json()}


def _by_review(results: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {item["review_id"]: item for item in results["results"]}


def test_full_workflow(client: TestClient, db_url: str) -> None:
    voice = client.put(
        "/response/brand-voices", json={"brand_name": "ABC Cafe", "tone": "cheerful"}
    )
    assert voice.status_code == 200
    assert client.get("/response/brand-voices/ABC Cafe").json()["tone"] == "cheerful"

    source = _seed_agent3_job(db_url)
    results = _run_job(client, source)
    assert results["total"] == 3 and results["succeeded"] == 3
    rows = _by_review(results)
    assert rows["B101"]["guardrail_status"] == "Flagged"
    assert rows["B101"]["approval_required"] is True
    assert all(item["approval_status"] == "Pending" for item in rows.values())
    assert rows["R201"]["review"]["review_text"] == "Good Staff"

    queue = client.get("/response/responses", params={"approval_status": "Pending"}).json()
    assert len(queue) == 3

    excel = client.get(f"/response/jobs/{results['job_id']}/excel")
    assert excel.status_code == 200
    workbook = openpyxl.load_workbook(BytesIO(excel.content))
    header = next(workbook[RESPONSE_SHEET_NAME].iter_rows(values_only=True))
    assert list(header) == RESPONSE_OUTPUT_COLUMNS

    r201 = rows["R201"]["id"]
    approved = client.post(f"/response/responses/{r201}/approve")
    assert approved.status_code == 200 and approved.json()["approval_status"] == "Approved"
    assert client.post(f"/response/responses/{r201}/approve").status_code == 409

    published = client.post(f"/response/responses/{r201}/publish").json()
    assert published["publishing_status"] == "Published"
    assert published["published_at"] is not None
    assert client.post(f"/response/responses/{r201}/reject").status_code == 409

    # R202 has no GBP Location ID: the Mock publisher records a failure.
    r202 = rows["R202"]["id"]
    client.post(f"/response/responses/{r202}/approve")
    failed = client.post(f"/response/responses/{r202}/publish").json()
    assert failed["publishing_status"] == "Failed"
    assert "GBP Location ID" in failed["error_details"]

    b101 = rows["B101"]["id"]
    assert client.post(f"/response/responses/{b101}/publish").status_code == 409
    edited = client.patch(
        f"/response/responses/{b101}",
        json={"generated_response": "We're sorry about the duplicate charge. Please contact "
              "our branch team so they can look into it."},
    )
    assert edited.status_code == 200, edited.text
    assert edited.json()["edited"] is True and edited.json()["approval_status"] == "Pending"
    rejected = client.post(f"/response/responses/{b101}/reject", json={"reason": "tone"})
    assert rejected.json()["approval_status"] == "Rejected"
    assert rejected.json()["rejection_reason"] == "tone"

    excel = client.get(f"/response/jobs/{results['job_id']}/excel")
    sheet = openpyxl.load_workbook(BytesIO(excel.content))[RESPONSE_SHEET_NAME]
    statuses = {row[0]: row[7:10] for row in sheet.iter_rows(min_row=2, values_only=True)}
    assert statuses["R201"][0:2] == ("Approved", "Published")
    assert statuses["B101"][0] == "Rejected"

    # Re-running protects every reviewed reply (Published R201, Approved R202, Rejected B101),
    # so nothing is regenerated and the request is a 200 no-op.
    rerun = client.post("/response/jobs", json={"review_intelligence_job_id": str(source)})
    assert rerun.status_code == 200, rerun.text
    assert rerun.json()["accepted"] == 0
    assert "job_id" not in rerun.json()


def test_error_status_codes(client: TestClient, db_url: str) -> None:
    missing = uuid.uuid4()
    assert client.post(
        "/response/jobs", json={"review_intelligence_job_id": str(missing)}
    ).status_code == 404
    assert client.get(f"/response/jobs/{missing}").status_code == 404
    assert client.get(f"/response/responses/{missing}").status_code == 404
    assert client.post(f"/response/responses/{missing}/approve").status_code == 404
    assert client.get("/response/brand-voices/Nobody").status_code == 404
    assert client.patch(
        f"/response/responses/{missing}", json={"generated_response": ""}
    ).status_code == 422

    with get_session(db_url) as session:
        running = create_job(session, job_type="agent3", input_filename="x.xlsx")
        running_id = running.id
    assert client.post(
        "/response/jobs", json={"review_intelligence_job_id": str(running_id)}
    ).status_code == 409
    # An Agent 3 job id is not an Agent 4 job.
    assert client.get(f"/response/jobs/{running_id}").status_code == 404


_XLSX_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


class _LiveModelCalled(AssertionError):
    pass


class _NoLiveLLM:
    """Stands in for Gemini: any call fails the test (demo jobs must never reach it)."""

    async def generate_structured(self, *_args: object, **_kwargs: object) -> object:
        raise _LiveModelCalled("live LLM called for a demo job")


class _NoLiveEmbedder(FakeEmbedder):
    async def embed(self, texts: Any) -> list[list[float]]:
        raise _LiveModelCalled("live embedder called for a demo job")


def test_sample_data_demo_flow_never_uses_live_models(db_url: str, tmp_path: Path) -> None:
    from api.dependencies import get_graph
    from scripts.make_sample_input import build_sample_workbook

    with get_session(db_url) as session:
        session.execute(Review.__table__.delete())
        session.execute(Job.__table__.delete())
        session.execute(Brand.__table__.delete())
    settings = _settings(db_url)
    store = ResponseVectorStore(
        AsyncQdrantClient(location=":memory:"), collection_name="responses", dimensions=DIMS
    )
    live_runtime = ResponseRuntime(
        deps=ResponseDependencies(
            llm=_NoLiveLLM(),  # type: ignore[arg-type]
            embedder=_NoLiveEmbedder(DIMS),
            store=store,
        ),
        publisher=MockGBPPublisher(),
        settings=settings,
    )
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_response_runtime] = lambda: live_runtime
    app.dependency_overrides[require_demo_auth] = lambda: None
    # The "live" Agent 3 graph must not be used either.
    app.dependency_overrides[get_graph] = lambda: build_review_intelligence_graph(
        _NoLiveLLM()  # type: ignore[arg-type]
    )
    client = TestClient(app)

    rows = [
        [
            "DM-1", "loc_demo", "Demo Cafe", "Demo Cafe", "Restaurant / Hotel",
            "The staff were friendly and the coffee was great.", 5, "Asha", None, None,
        ],
        [
            "DM-2", "loc_demo", "Demo Cafe", "Demo Cafe", "Restaurant / Hotel",
            "I was charged twice. Refund it or I will go to the consumer forum.", 1, "Ravi",
            None, None,
        ],
    ]
    workbook = tmp_path / "sample_reviews.xlsx"
    build_sample_workbook(workbook, rows)
    upload = client.post(
        "/review-intelligence/jobs/excel",
        files={"file": ("sample_reviews.xlsx", workbook.read_bytes(), _XLSX_TYPE)},
        data={"demo": "true"},
    )
    assert upload.status_code == 202, upload.text
    source_id = upload.json()["job_id"]
    status = client.get(f"/review-intelligence/jobs/{source_id}").json()
    assert status["status"] == "completed" and status["is_demo"] is True

    created = client.post("/response/jobs", json={"review_intelligence_job_id": source_id})
    assert created.status_code == 202, created.text
    reply_job = client.get(f"/response/jobs/{created.json()['job_id']}").json()
    assert reply_job["status"] == "completed", reply_job
    assert reply_job["is_demo"] is True

    items = client.get(
        "/response/responses", params={"job_id": created.json()["job_id"]}
    ).json()
    assert len(items) == 2 and all(item["status"] == "Success" for item in items)
    edited = client.patch(
        f"/response/responses/{items[0]['id']}",
        json={"generated_response": "Thank you for visiting Demo Cafe, glad you enjoyed it."},
    )
    assert edited.status_code == 200, edited.text


def test_zero_eligible_reviews_returns_graceful_noop(
    client: TestClient, tmp_path: Path
) -> None:
    """When all reviews are Approved/Published, POST /response/jobs is a 200 no-op."""
    from scripts.make_sample_input import build_sample_workbook

    rows = [
        [
            "NOOP-1", "loc_demo", "Demo Cafe", "Demo Cafe", "Restaurant / Hotel",
            "Great coffee and friendly staff.", 5, "Asha", None, None,
        ],
    ]
    workbook = tmp_path / "noop.xlsx"
    build_sample_workbook(workbook, rows)
    upload = client.post(
        "/review-intelligence/jobs/excel",
        files={"file": ("noop.xlsx", workbook.read_bytes(), _XLSX_TYPE)},
        data={"demo": "true"},
    )
    assert upload.status_code == 202, upload.text
    source_id = upload.json()["job_id"]

    first = client.post("/response/jobs", json={"review_intelligence_job_id": source_id})
    assert first.status_code == 202, first.text
    first_job_id = first.json()["job_id"]
    items = client.get("/response/responses", params={"job_id": first_job_id}).json()
    assert len(items) == 1
    original_reply = items[0]["reply"]["generated_response"]

    approved = client.post(f"/response/responses/{items[0]['id']}/approve")
    assert approved.status_code == 200, approved.text

    second = client.post("/response/jobs", json={"review_intelligence_job_id": source_id})
    assert second.status_code == 200, second.text
    body = second.json()
    assert body["accepted"] == 0
    assert body["skipped_published"] == ["NOOP-1"]
    assert "job_id" not in body
    assert "no new replies were required" in body["message"].lower()

    # Approved reply remains untouched.
    after = client.get(f"/response/responses/{items[0]['id']}").json()
    assert after["approval_status"] == "Approved"
    assert after["reply"]["generated_response"] == original_reply
