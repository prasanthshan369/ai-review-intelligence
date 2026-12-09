import asyncio
import logging
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any, TypeVar
from unittest.mock import MagicMock

import pytest
from fastapi import BackgroundTasks
from fastapi.testclient import TestClient
from pydantic import BaseModel, SecretStr

from api.auth import require_demo_auth
from api.db.models import JobStatus
from api.dependencies import get_base_catalog, get_db, get_graph, get_settings
from api.main import create_app
from api.services.review_intelligence_jobs import (
    JobNotCompletedError,
    JobNotFoundError,
    enqueue_agent3_job,
    run_job,
    start_job,
)
from core.agents.review_intelligence import build_review_intelligence_graph
from core.attributes import AttributeCatalog
from core.config import Settings
from core.schemas import (
    Agent3Output,
    AttributeAnalysisResult,
    BatchAnalysisResponse,
    ReviewAnalysis,
    ReviewInput,
    RowStatus,
    Sentiment,
)

T = TypeVar("T", bound=BaseModel)


class _DummyStructuredLLM:
    async def generate_structured(
        self,
        prompt: str,
        response_model: type[T],
        *,
        system_instruction: str | None = None,
        temperature: float = 0.2,
    ) -> T:
        raise AssertionError("Dummy LLM should not be invoked in job service tests")


def _dummy_db() -> Iterator[Any]:
    yield MagicMock()


def _build_service_client() -> TestClient:
    app = create_app()
    fake_graph = build_review_intelligence_graph(_DummyStructuredLLM())
    test_settings = Settings(database_url="", gemini_api_key=SecretStr(""))
    app.dependency_overrides[get_db] = _dummy_db
    app.dependency_overrides[get_graph] = lambda: fake_graph
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[require_demo_auth] = lambda: None
    return TestClient(app)


def test_run_job_failure_records_error_type_only_and_hides_pii(
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    secret_text = "SENSITIVE_PII_REVIEW_TEXT_123"
    job_id = uuid.uuid4()
    review = ReviewInput(
        review_id="R_ERR",
        brand_name="Brand",
        business_name="Store",
        business_category="Retail / Shopping",
        review_text=secret_text,
        star_rating=1,
    )

    class _MockJob:
        status = JobStatus.pending.value
        error: str | None = None
        finished_at: datetime | None = None

    mock_job = _MockJob()

    class _FakeSession:
        def __enter__(self) -> "_FakeSession":
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def get(self, model: object, key: object) -> _MockJob:
            return mock_job

        def commit(self) -> None:
            return None

        def rollback(self) -> None:
            return None

        def flush(self) -> None:
            return None

        def execute(self, *args: object, **kwargs: object) -> Any:
            return MagicMock(all=lambda: [])

    async def _boom(*args: object, **kwargs: object) -> Any:
        raise RuntimeError(f"boom while processing {secret_text}")

    monkeypatch.setattr("api.services.review_intelligence_jobs.run_agent3_batch", _boom)

    class _PassLLM:
        async def generate_structured(
            self,
            prompt: str,
            response_model: type[T],
            *,
            system_instruction: str | None = None,
            temperature: float = 0.2,
        ) -> T:
            if response_model is ReviewAnalysis:
                raise AssertionError("not called")
            if response_model is AttributeAnalysisResult:
                raise AssertionError("not called")
            raise AssertionError("not called")

    with caplog.at_level(logging.INFO, logger="api.services.review_intelligence_jobs"):
        asyncio.run(
            run_job(
                job_id,
                [review],
                build_review_intelligence_graph(_PassLLM()),
                Settings(database_url="", gemini_api_key=SecretStr("")),
                lambda: _FakeSession(),  # type: ignore[arg-type, return-value]
            )
        )

    assert mock_job.status == JobStatus.failed.value
    assert mock_job.error == "RuntimeError"
    assert mock_job.finished_at is not None
    assert mock_job.finished_at.tzinfo == UTC
    log_text = " ".join(rec.getMessage() for rec in caplog.records)
    assert str(job_id) in log_text
    assert "RuntimeError" in log_text
    assert secret_text not in log_text


def test_get_job_results_includes_reviews_aligned_with_results(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    job_id = uuid.uuid4()
    reviews = [
        ReviewInput(
            review_id="R1",
            brand_name="Spice Garden",
            business_name="Spice Garden T Nagar",
            business_category="Restaurant / Hotel",
            review_text="Great food and fast service.",
            star_rating=5,
            reviewer_name="Asha",
            review_date=datetime(2026, 12, 5, tzinfo=UTC).date(),
        ),
        ReviewInput(
            review_id="R2",
            brand_name="Spice Garden",
            business_name="Spice Garden Anna Nagar",
            business_category="Restaurant / Hotel",
            review_text="Long wait at reception.",
            star_rating=2,
        ),
    ]
    batch = BatchAnalysisResponse(
        results=[
            Agent3Output(
                review_id="R1",
                status=RowStatus.Success,
                analysis=ReviewAnalysis(
                    overall_sentiment=Sentiment.Positive,
                    overall_confidence=0.94,
                    customer_experience="Positive dining visit.",
                    key_topics=["food", "service"],
                    positive_aspects=["great food"],
                    negative_aspects=[],
                    complaint_categories=[],
                    customer_intent="Compliment",
                    ai_analysis="Satisfied guest.",
                ),
                attributes=[],
                processing_date=datetime(2026, 12, 5, 12, 0, tzinfo=UTC),
            ),
            Agent3Output(
                review_id="R2",
                status=RowStatus.Failed,
                analysis=None,
                attributes=[],
                error="LLMTimeoutError",
                processing_date=datetime(2026, 12, 5, 12, 1, tzinfo=UTC),
            ),
        ],
        attribute_importance=[],
        recurring_positive=[],
        recurring_negative=[],
        total=2,
        succeeded=1,
        failed=1,
    )

    monkeypatch.setattr(
        "api.services.review_intelligence_jobs._require_completed_job",
        lambda session, jid: MagicMock(id=jid, status=JobStatus.completed.value),
    )
    monkeypatch.setattr(
        "api.services.review_intelligence_jobs.load_batch_for_export",
        lambda session, jid, recurring_min_mentions=2: (reviews, batch),
    )

    client = _build_service_client()
    response = client.get(f"/review-intelligence/jobs/{job_id}/results")
    assert response.status_code == 200
    body = response.json()
    assert [row["review_id"] for row in body["results"]] == ["R1", "R2"]
    assert [rev["review_id"] for rev in body["reviews"]] == ["R1", "R2"]
    assert body["reviews"][0] == {
        "review_id": "R1",
        "business_name": "Spice Garden T Nagar",
        "star_rating": 5,
        "review_text": "Great food and fast service.",
        "reviewer_name": "Asha",
        "review_date": "2026-12-05",
    }
    assert body["reviews"][1] == {
        "review_id": "R2",
        "business_name": "Spice Garden Anna Nagar",
        "star_rating": 2,
        "review_text": "Long wait at reception.",
        "reviewer_name": None,
        "review_date": None,
    }


def test_get_job_results_preserves_404_and_409_status_codes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    job_id = uuid.uuid4()
    client = _build_service_client()

    def _raise_not_found(session: object, jid: uuid.UUID) -> Any:
        raise JobNotFoundError(f"Job not found: {jid}")

    monkeypatch.setattr(
        "api.services.review_intelligence_jobs._require_completed_job", _raise_not_found
    )
    assert client.get(f"/review-intelligence/jobs/{job_id}/results").status_code == 404

    def _raise_incomplete(session: object, jid: uuid.UUID) -> Any:
        raise JobNotCompletedError(JobStatus.running.value)

    monkeypatch.setattr(
        "api.services.review_intelligence_jobs._require_completed_job", _raise_incomplete
    )
    assert client.get(f"/review-intelligence/jobs/{job_id}/results").status_code == 409


def test_start_job_upserts_creates_and_commits_before_returning_job_id(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    expected_id = uuid.uuid4()
    call_order: list[str] = []
    captured: dict[str, Any] = {}
    session = MagicMock()
    session.commit.side_effect = lambda: call_order.append("commit")

    reviews = [
        ReviewInput(
            review_id="R1",
            brand_name="Spice Garden",
            business_name="Spice Garden T Nagar",
            business_category="Restaurant / Hotel",
            review_text="Great food.",
            star_rating=5,
        )
    ]

    def _fake_upsert(db: object, items: object) -> None:
        call_order.append("upsert")
        captured["upsert_args"] = (db, items)

    def _fake_create_job(db: object, *, job_type: str, input_filename: str, total: int) -> Any:
        call_order.append("create")
        captured["create_kwargs"] = {
            "db": db,
            "job_type": job_type,
            "input_filename": input_filename,
            "total": total,
        }
        return MagicMock(id=expected_id)

    monkeypatch.setattr("api.services.review_intelligence_jobs.upsert_reviews", _fake_upsert)
    monkeypatch.setattr("api.services.review_intelligence_jobs.create_job", _fake_create_job)

    returned_id = start_job(session, reviews, "reviews.xlsx")
    assert returned_id == expected_id
    assert call_order == ["upsert", "create", "commit"]
    assert captured["upsert_args"] == (session, reviews)
    assert captured["create_kwargs"] == {
        "db": session,
        "job_type": "agent3",
        "input_filename": "reviews.xlsx",
        "total": 1,
    }


def test_enqueue_agent3_job_persists_and_schedules_single_background_task(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    expected_id = uuid.uuid4()
    sentinel_factory = MagicMock()
    captured: dict[str, Any] = {}
    session = MagicMock()
    settings = Settings(
        database_url="postgresql+psycopg://postgres:postgres@localhost:5432/test",
        gemini_api_key=SecretStr(""),
    )
    graph = build_review_intelligence_graph(_DummyStructuredLLM())
    base_catalog = AttributeCatalog()
    reviews = [
        ReviewInput(
            review_id="R1",
            brand_name="Spice Garden",
            business_name="Spice Garden T Nagar",
            business_category="Restaurant / Hotel",
            review_text="Great food.",
            star_rating=5,
        )
    ]

    def _fake_factory(url: str) -> Any:
        captured["db_url"] = url
        return sentinel_factory

    def _fake_start_job(db: object, items: object, source_name: str) -> uuid.UUID:
        captured["start_job_args"] = (db, items, source_name)
        return expected_id

    monkeypatch.setattr("api.services.review_intelligence_jobs.get_session_factory", _fake_factory)
    monkeypatch.setattr("api.services.review_intelligence_jobs.start_job", _fake_start_job)

    background_tasks = BackgroundTasks()
    returned_id = asyncio.run(
        enqueue_agent3_job(
            background_tasks,
            session,
            settings,
            graph,
            base_catalog,
            reviews,
            "reviews.xlsx",
        )
    )

    assert returned_id == expected_id
    assert captured["db_url"] == settings.database_url
    assert captured["start_job_args"] == (session, reviews, "reviews.xlsx")
    assert len(background_tasks.tasks) == 1
    scheduled = background_tasks.tasks[0]
    assert scheduled.func is run_job
    assert scheduled.args == (expected_id, reviews, graph, settings, sentinel_factory)
    assert scheduled.kwargs == {"base_catalog": base_catalog}


def test_enqueue_agent3_job_does_not_schedule_task_when_start_job_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sentinel_factory = MagicMock()

    def _failing_start_job(*args: object, **kwargs: object) -> uuid.UUID:
        raise RuntimeError("db commit failed")

    monkeypatch.setattr(
        "api.services.review_intelligence_jobs.get_session_factory",
        lambda url: sentinel_factory,
    )
    monkeypatch.setattr("api.services.review_intelligence_jobs.start_job", _failing_start_job)

    background_tasks = BackgroundTasks()
    with pytest.raises(RuntimeError, match="db commit failed"):
        asyncio.run(
            enqueue_agent3_job(
                background_tasks,
                MagicMock(),
                Settings(database_url="", gemini_api_key=SecretStr("")),
                build_review_intelligence_graph(_DummyStructuredLLM()),
                AttributeCatalog(),
                [],
                "reviews.xlsx",
            )
        )

    assert background_tasks.tasks == []


def test_create_job_route_delegates_to_enqueue_agent3_job_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    expected_id = uuid.uuid4()
    calls: list[tuple[Any, ...]] = []

    async def _fake_enqueue(
        background_tasks: BackgroundTasks,
        session: object,
        settings: Settings,
        graph: object,
        base_catalog: AttributeCatalog,
        reviews: list[ReviewInput],
        source_name: str,
    ) -> uuid.UUID:
        calls.append((len(reviews), source_name, reviews[0].review_id))
        return expected_id

    monkeypatch.setattr("api.routers.review_intelligence.enqueue_agent3_job", _fake_enqueue)

    app = create_app()
    app.dependency_overrides[get_db] = _dummy_db
    app.dependency_overrides[get_graph] = lambda: build_review_intelligence_graph(
        _DummyStructuredLLM()
    )
    app.dependency_overrides[get_settings] = lambda: Settings(
        database_url="", gemini_api_key=SecretStr("")
    )
    app.dependency_overrides[get_base_catalog] = AttributeCatalog
    app.dependency_overrides[require_demo_auth] = lambda: None
    client = TestClient(app)

    resp = client.post(
        "/review-intelligence/jobs",
        json=[
            {
                "review_id": "R1",
                "brand_name": "Spice Garden",
                "business_name": "Spice Garden T Nagar",
                "business_category": "Restaurant / Hotel",
                "review_text": "Great food and friendly staff.",
                "star_rating": 5,
            }
        ],
    )
    assert resp.status_code == 202
    assert resp.json() == {
        "job_id": str(expected_id),
        "accepted": 1,
        "row_errors": [],
        "summary": None,
    }
    assert calls == [(1, "api_json", "R1")]


def test_job_status_response_includes_input_filename() -> None:
    from datetime import UTC, datetime

    from api.db.models import Job
    from api.schemas import JobStatusResponse

    job = Job(
        id=uuid.uuid4(),
        type="agent3",
        status="completed",
        total=9,
        succeeded=8,
        failed=1,
        input_filename="demo-sample:sample.xlsx",
        error=None,
        created_at=datetime(2026, 12, 9, 10, 0, tzinfo=UTC),
        finished_at=datetime(2026, 12, 9, 10, 1, tzinfo=UTC),
    )
    dto = JobStatusResponse.from_job(job)
    assert dto.input_filename == "demo-sample:sample.xlsx"
    assert dto.is_demo is True


