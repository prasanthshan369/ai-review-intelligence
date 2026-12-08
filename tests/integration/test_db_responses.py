"""Agent 4 persistence: migration 0002, response round-trip, workflow updates, brand voices."""

import os
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect
from sqlalchemy.exc import OperationalError

from api.db import (
    Brand,
    Job,
    ResponseNotFoundError,
    Review,
    create_job,
    get_brand_voice,
    get_engine,
    get_session,
    list_responses,
    load_brand_voices,
    load_job_responses,
    load_response,
    save_agent3_results,
    save_response_results,
    update_response,
    upsert_brand_voice,
)
from core.agents.response_generator import approve, reject
from core.schemas import (
    Agent3Output,
    ApprovalStatus,
    BatchAnalysisResponse,
    BrandVoice,
    GuardrailCategory,
    GuardrailFinding,
    GuardrailStatus,
    ResponseOutput,
    ReviewAnalysis,
    ReviewInput,
    RowStatus,
    Sentiment,
    UniquenessResult,
)
from tests.unit.response_helpers import reply

pytestmark = pytest.mark.db

_REPO_ROOT = Path(__file__).resolve().parents[2]
NOW = datetime(2026, 12, 8, 10, 30, tzinfo=UTC)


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


@pytest.fixture()
def clean(db_url: str) -> str:
    with get_session(db_url) as session:
        session.execute(Review.__table__.delete())
        session.execute(Job.__table__.delete())
        session.execute(Brand.__table__.delete())
    return db_url


def _review(review_id: str, location: str | None = "locations/anna-nagar") -> ReviewInput:
    return ReviewInput(
        review_id=review_id,
        brand_name="ABC Cafe",
        business_name="ABC Cafe - Anna Nagar",
        business_category="Restaurant / Hotel",
        review_text="Good Staff",
        star_rating=5,
        gbp_location_id=location,
    )


def _analysis(review_id: str) -> Agent3Output:
    return Agent3Output(
        review_id=review_id,
        status=RowStatus.Success,
        processing_date=NOW,
        analysis=ReviewAnalysis(
            overall_sentiment=Sentiment.Positive,
            overall_confidence=0.9,
            customer_experience="Positive visit",
            key_topics=["staff"],
            positive_aspects=["staff"],
            negative_aspects=[],
            complaint_categories=[],
            customer_intent="Praise",
            ai_analysis="ok",
        ),
    )


def _success(review_id: str, **overrides: object) -> ResponseOutput:
    data: dict[str, object] = {
        "review_id": review_id,
        "business_name": "ABC Cafe - Anna Nagar",
        "review_sentiment": Sentiment.Positive,
        "status": RowStatus.Success,
        "response_id": uuid.uuid4(),
        "reply": reply(f"Thank you {review_id}!"),
        "uniqueness": UniquenessResult(
            max_similarity=0.25, store_max_similarity=0.1, uniqueness_score=0.75, threshold=0.85
        ),
        "attempts": 2,
        "store_check_skipped": True,
        "guardrail_status": GuardrailStatus.Flagged,
        "guardrail_findings": [
            GuardrailFinding(source="rule", category=GuardrailCategory.LegalComplaint, reason="x")
        ],
        "approval_required": True,
        "manual_review_reasons": ["Legal Complaint: x"],
        "processing_date": NOW,
    }
    data.update(overrides)
    return ResponseOutput.model_validate(data)


def _failed(review_id: str) -> ResponseOutput:
    return ResponseOutput(
        review_id=review_id,
        business_name="ABC Cafe - Anna Nagar",
        status=RowStatus.Failed,
        error_details="Agent 3 analysis failed: x",
        processing_date=NOW,
    )


def _seed(url: str, review_ids: list[str]) -> uuid.UUID:
    reviews = [_review(rid) for rid in review_ids]
    batch = BatchAnalysisResponse(
        results=[_analysis(rid) for rid in review_ids],
        attribute_importance=[],
        recurring_positive=[],
        recurring_negative=[],
        total=len(review_ids),
        succeeded=len(review_ids),
        failed=0,
    )
    with get_session(url) as session:
        agent3_job = create_job(session, job_type="agent3", input_filename="in.xlsx")
        save_agent3_results(session, agent3_job.id, reviews, batch)
        job = create_job(session, job_type="response", input_filename="in.xlsx")
        return job.id


def test_migration_creates_tables(db_url: str) -> None:
    tables = set(inspect(create_engine(db_url)).get_table_names())
    assert {"responses", "brand_voices"} <= tables


def test_save_and_load_round_trip(clean: str) -> None:
    job_id = _seed(clean, ["R201", "R209"])
    success, failed = _success("R201"), _failed("R209")
    with get_session(clean) as session:
        assert save_response_results(session, job_id, [success, failed]) == []

    with get_session(clean) as session:
        ids, reviews, batch = load_job_responses(session, job_id)
        assert batch.total == 2 and batch.failed == 1 and batch.flagged == 1
        loaded = next(r for r in batch.results if r.review_id == "R201")
        assert loaded == success
        assert ids[[r.review_id for r in batch.results].index("R201")] == success.response_id
        assert reviews[0].brand_name == "ABC Cafe"

        assert success.response_id is not None
        row = load_response(session, success.response_id)
        assert row.output == success
        assert row.analysis is not None and row.analysis.status == RowStatus.Success
        assert row.review.gbp_location_id == "locations/anna-nagar"


def test_rerun_replaces_and_reports_old_ids(clean: str) -> None:
    job_id = _seed(clean, ["R201"])
    first = _success("R201")
    with get_session(clean) as session:
        save_response_results(session, job_id, [first])
    second = _success("R201")
    with get_session(clean) as session:
        replaced = save_response_results(session, job_id, [second])
    assert replaced == [first.response_id]
    with get_session(clean) as session:
        assert len(list_responses(session)) == 1


def test_workflow_updates_and_queue_filter(clean: str) -> None:
    job_id = _seed(clean, ["R201", "R202"])
    a, b = _success("R201"), _success("R202")
    with get_session(clean) as session:
        save_response_results(session, job_id, [a, b])

    assert a.response_id is not None and b.response_id is not None
    with get_session(clean) as session:
        update_response(session, a.response_id, approve(a, now=NOW))
        update_response(session, b.response_id, reject(b, reason="generic", now=NOW))

    with get_session(clean) as session:
        approved = list_responses(session, approval_status=ApprovalStatus.Approved)
        rejected = list_responses(session, approval_status=ApprovalStatus.Rejected)
        pending = list_responses(session, approval_status=ApprovalStatus.Pending)
        assert [o.review_id for _, o, _ in approved] == ["R201"]
        assert rejected[0][1].rejection_reason == "generic"
        assert pending == []


def test_published_response_cannot_be_replaced(clean: str) -> None:
    job_id = _seed(clean, ["R201"])
    published = _success(
        "R201",
        approval_status=ApprovalStatus.Approved,
        publishing_status="Published",
        published_at=NOW,
        published_reply_id="mock-1",
    )
    with get_session(clean) as session:
        save_response_results(session, job_id, [published])
    with pytest.raises(ValueError, match="Published"), get_session(clean) as session:
        save_response_results(session, job_id, [_success("R201")])


def test_missing_response_raises(clean: str) -> None:
    with pytest.raises(ResponseNotFoundError), get_session(clean) as session:
        load_response(session, uuid.uuid4())


def test_brand_voice_upsert_and_load(clean: str) -> None:
    voice = BrandVoice(brand_name="ABC Cafe", tone="warm", similarity_threshold=0.8)
    with get_session(clean) as session:
        upsert_brand_voice(session, voice)
    with get_session(clean) as session:
        assert get_brand_voice(session, "ABC Cafe") == voice
        upsert_brand_voice(session, voice.model_copy(update={"tone": "playful"}))
    with get_session(clean) as session:
        voices = load_brand_voices(session, ["ABC Cafe", "Unknown"])
        assert list(voices) == ["ABC Cafe"] and voices["ABC Cafe"].tone == "playful"
        assert get_brand_voice(session, "Unknown") is None


def test_outdated_schema_is_reported_clearly(db_url: str) -> None:
    from fastapi.testclient import TestClient
    from pydantic import SecretStr

    from api.auth import require_demo_auth
    from api.db.schema_check import SCHEMA_OUTDATED_MESSAGE, schema_revision_warning
    from api.dependencies import get_settings
    from api.main import create_app
    from core.config import Settings

    cfg = Config(str(_REPO_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(_REPO_ROOT / "migrations"))
    cfg.set_main_option("sqlalchemy.url", db_url)
    assert schema_revision_warning(db_url) is None
    command.downgrade(cfg, "0001_initial_schema")
    try:
        warning = schema_revision_warning(db_url)
        assert warning is not None and "0001_initial_schema" in warning
        app = create_app()
        app.dependency_overrides[get_settings] = lambda: Settings(  # type: ignore[call-arg]
            _env_file=None, database_url=db_url, gemini_api_key=SecretStr("")
        )
        app.dependency_overrides[require_demo_auth] = lambda: None
        response = TestClient(app).get("/response/responses")
        assert response.status_code == 503
        assert response.json()["detail"] == SCHEMA_OUTDATED_MESSAGE
    finally:
        command.upgrade(cfg, "head")
