"""API tests for manual regeneration, version history, auth, and protection."""

import uuid
from collections.abc import Iterator
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from api.auth import create_demo_token
from api.db.agent3_repository import save_agent3_results
from api.db.job_repository import create_job, finish_job
from api.db.mappers import reconstruct_batch_response
from api.db.models import Base, JobResponse, ResponseRecord
from api.db.response_repository import save_response_results, update_response
from api.db.review_repository import upsert_reviews
from api.dependencies import get_db, get_response_runtime, get_settings
from api.main import app
from api.services.response_jobs import ResponseRuntime
from core.agents.response_generator import (
    ResponseDependencies,
    apply_edit,
    approve,
    build_response_dependencies,
    reject,
)
from core.config import Settings
from core.llm import FakeStructuredLLM, LLMError
from core.publishing import MockGBPPublisher
from core.schemas import (
    Agent3Output,
    ApprovalStatus,
    BrandVoice,
    GeneratedReply,
    GuardrailStatus,
    PublishingStatus,
    ResponseOutput,
    ResponseRequest,
    ReviewAnalysis,
    ReviewInput,
    RowStatus,
    Sentiment,
    UniquenessCheck,
    UniquenessResult,
)

NOW = datetime(2026, 12, 9, 12, 0, tzinfo=UTC)
DIMS = 16


def _test_settings() -> Settings:
    return Settings(  # type: ignore[call-arg]
        _env_file=None,
        llm_mode="fake",
        response_embedding_provider="fake",
        response_embedding_dimensions=DIMS,
        response_qdrant_path=":memory:",
        response_llm_judge_enabled=False,
        response_auto_approve_positive=False,
        demo_access_token="test-passcode",
        jwt_secret_key="test-secret-key-for-jwt-signing-32bytes",
    )


class _FailingLLM(FakeStructuredLLM):
    async def generate_structured(self, *args: object, **kwargs: object) -> object:
        raise LLMError("Simulated upstream LLM outage")


def _review(review_id: str) -> ReviewInput:
    return ReviewInput(
        review_id=review_id,
        business_name="Spice Garden",
        brand_name="Spice Garden",
        business_category="Restaurant",
        review_text=f"Great experience {review_id}",
        star_rating=5,
        reviewer_name="Guest",
        gbp_location_id="loc_spice_garden",
    )


def _agent3_output(review_id: str) -> Agent3Output:
    return Agent3Output(
        review_id=review_id,
        status=RowStatus.Success,
        processing_date=NOW,
        analysis=ReviewAnalysis(
            overall_sentiment=Sentiment.Positive,
            overall_confidence=0.95,
            customer_experience="Good",
            key_topics=["food"],
            positive_aspects=["food"],
            negative_aspects=[],
            complaint_categories=[],
            customer_intent="Praise",
            ai_analysis="ok",
        ),
    )


def _success(review_id: str, text: str) -> ResponseOutput:
    return ResponseOutput(
        review_id=review_id,
        business_name="Spice Garden",
        review_sentiment=Sentiment.Positive,
        status=RowStatus.Success,
        response_id=uuid.uuid4(),
        reply=GeneratedReply(
            generated_response=text,
            response_language="English",
            contextual_relevance=0.9,
            approval_required=False,
        ),
        uniqueness=UniquenessResult(
            uniqueness_score=0.92,
            max_similarity=0.08,
            store_max_similarity=0.05,
            threshold=0.85,
        ),
        attempts=1,
        guardrail_status=GuardrailStatus.Passed,
        guardrail_findings=[],
        approval_required=False,
        approval_status=ApprovalStatus.Pending,
        publishing_status=PublishingStatus.Pending,
        processing_date=NOW,
    )


@pytest.fixture()
def api_ctx() -> Iterator[
    tuple[TestClient, sessionmaker[Session], dict[str, str], ResponseRuntime]
]:
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _enable_fk(dbapi_conn: object, _: object) -> None:
        cursor = dbapi_conn.cursor()  # type: ignore[attr-defined]
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    settings = _test_settings()
    runtime = ResponseRuntime(
        deps=build_response_dependencies(settings),
        publisher=MockGBPPublisher(),
        settings=settings,
    )

    def _override_db() -> Iterator[Session]:
        with factory() as session:
            yield session

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_response_runtime] = lambda: runtime

    token, _, _ = create_demo_token(settings)
    headers = {"Authorization": f"Bearer {token}"}
    with TestClient(app) as client:
        yield client, factory, headers, runtime

    app.dependency_overrides.clear()
    engine.dispose()


def _seed_sg(factory: sessionmaker[Session]) -> tuple[uuid.UUID, dict[str, uuid.UUID]]:
    with factory() as session:
        reviews = [_review("SG1"), _review("SG2"), _review("SG3")]
        upsert_reviews(session, reviews)
        a3_job = create_job(session, job_type="agent3", input_filename="sg.xlsx", total=3)
        outputs = [_agent3_output("SG1"), _agent3_output("SG2"), _agent3_output("SG3")]
        batch = reconstruct_batch_response(reviews, outputs)
        save_agent3_results(session, a3_job.id, reviews, batch)
        finish_job(session, a3_job.id, batch)

        r_job = create_job(session, job_type="response", input_filename="r.xlsx", total=3)
        sg1 = _success("SG1", "Thanks SG1!")
        sg2 = _success("SG2", "Thanks SG2!")
        sg3 = _success("SG3", "Thanks SG3!")
        save_response_results(session, r_job.id, [sg1, sg2, sg3])
        assert sg1.response_id and sg2.response_id and sg3.response_id

        update_response(
            session,
            sg1.response_id,
            approve(sg1, now=NOW).model_copy(
                update={
                    "publishing_status": PublishingStatus.Published,
                    "published_at": NOW,
                    "published_reply_id": "mock-sg1",
                }
            ),
        )
        update_response(session, sg2.response_id, reject(sg2, reason="Too generic", now=NOW))
        req3 = ResponseRequest(
            review=_review("SG3"),
            analysis=_agent3_output("SG3"),
            brand_voice=BrandVoice(brand_name="Spice Garden"),
        )
        uniq3 = UniquenessCheck(
            result=UniquenessResult(
                uniqueness_score=0.9,
                max_similarity=0.1,
                store_max_similarity=0.05,
                threshold=0.85,
            ),
            vector=[0.1] * DIMS,
        )
        update_response(
            session,
            sg3.response_id,
            apply_edit(sg3, req3, text="Edited SG3 text", uniqueness=uniq3, now=NOW),
        )
        session.commit()
        return a3_job.id, {
            "SG1": sg1.response_id,
            "SG2": sg2.response_id,
            "SG3": sg3.response_id,
        }


def test_manual_regenerate_creates_v2_preserves_v1_and_tracks_history(
    api_ctx: tuple[TestClient, sessionmaker[Session], dict[str, str], ResponseRuntime],
) -> None:
    client, factory, headers, _ = api_ctx
    _, ids = _seed_sg(factory)

    # Regenerate Rejected SG2 -> creates V2.
    resp = client.post(f"/response/responses/{ids['SG2']}/regenerate", headers=headers)
    assert resp.status_code == 200
    v2 = resp.json()
    assert v2["review_id"] == "SG2"
    assert v2["id"] != str(ids["SG2"])
    assert v2["version"] == 2
    assert v2["is_current"] is True
    assert v2["approval_status"] == "Pending"

    # History returns [V2, V1] newest first, preserving V1's Rejected state & reason.
    hist_resp = client.get(f"/response/responses/{v2['id']}/history", headers=headers)
    assert hist_resp.status_code == 200
    history = hist_resp.json()
    assert [item["version"] for item in history] == [2, 1]
    assert history[0]["is_current"] is True
    assert history[1]["id"] == str(ids["SG2"])
    assert history[1]["is_current"] is False
    assert history[1]["approval_status"] == "Rejected"
    assert history[1]["rejection_reason"] == "Too generic"
    assert history[1]["superseded_by_id"] == v2["id"]

    # JobResponse tracked the regeneration job.
    with factory() as session:
        link = session.scalar(
            select(JobResponse).where(JobResponse.response_id == uuid.UUID(v2["id"]))
        )
        assert link is not None and link.disposition == "generated"

    # Cannot regenerate historical V1 (409 Conflict).
    stale_resp = client.post(f"/response/responses/{ids['SG2']}/regenerate", headers=headers)
    assert stale_resp.status_code == 409


def test_protected_responses_cannot_be_regenerated(
    api_ctx: tuple[TestClient, sessionmaker[Session], dict[str, str], ResponseRuntime],
) -> None:
    client, factory, headers, _ = api_ctx
    _, ids = _seed_sg(factory)

    # Published SG1 -> 409 Conflict.
    r1 = client.post(f"/response/responses/{ids['SG1']}/regenerate", headers=headers)
    assert r1.status_code == 409

    # Approved (unpublished) review -> 409 Conflict.
    with factory() as session:
        upsert_reviews(session, [_review("SG4")])
        a3 = create_job(session, job_type="agent3", input_filename="sg4.xlsx", total=1)
        b = reconstruct_batch_response([_review("SG4")], [_agent3_output("SG4")])
        save_agent3_results(session, a3.id, [_review("SG4")], b)
        finish_job(session, a3.id, b)
        rj = create_job(session, job_type="response", input_filename="r4.xlsx", total=1)
        sg4 = _success("SG4", "Thanks SG4!")
        save_response_results(session, rj.id, [sg4])
        assert sg4.response_id is not None
        update_response(session, sg4.response_id, approve(sg4, now=NOW))
        session.commit()
        sg4_id = sg4.response_id

    r4 = client.post(f"/response/responses/{sg4_id}/regenerate", headers=headers)
    assert r4.status_code == 409


def test_failed_regeneration_preserves_v1_as_current(
    api_ctx: tuple[TestClient, sessionmaker[Session], dict[str, str], ResponseRuntime],
) -> None:
    client, factory, headers, runtime = api_ctx
    _, ids = _seed_sg(factory)

    failing_runtime = ResponseRuntime(
        deps=ResponseDependencies(
            llm=_FailingLLM(),
            embedder=runtime.deps.embedder,
            store=runtime.deps.store,
        ),
        publisher=runtime.publisher,
        settings=runtime.settings,
    )
    app.dependency_overrides[get_response_runtime] = lambda: failing_runtime

    resp = client.post(f"/response/responses/{ids['SG3']}/regenerate", headers=headers)
    assert resp.status_code == 200
    body = resp.json()
    # V1 (Edited SG3) remains current and intact.
    assert body["id"] == str(ids["SG3"])
    assert body["is_current"] is True
    assert body["version"] == 1
    assert body["edited"] is True
    assert body["reply"]["generated_response"] == "Edited SG3 text"

    with factory() as session:
        rows = list(
            session.scalars(
                select(ResponseRecord)
                .where(ResponseRecord.review_id == "SG3")
                .order_by(ResponseRecord.version)
            )
        )
        assert len(rows) == 2
        assert rows[0].is_current is True and rows[0].status == "Success"
        assert rows[1].is_current is False and rows[1].status == "Failed"


def test_normal_upload_job_never_triggers_regeneration_and_auth_validation(
    api_ctx: tuple[TestClient, sessionmaker[Session], dict[str, str], ResponseRuntime],
) -> None:
    client, factory, headers, _ = api_ctx
    a3_job_id, _ = _seed_sg(factory)

    # Normal POST /response/jobs on SG1-SG3 returns 200 no-op (all protected).
    job_resp = client.post(
        "/response/jobs",
        json={"review_intelligence_job_id": str(a3_job_id)},
        headers=headers,
    )
    assert job_resp.status_code == 200
    assert job_resp.json()["accepted"] == 0
    assert job_resp.json()["skipped_published"] == ["SG1", "SG2", "SG3"]

    # Auth required (401), unknown id (404), invalid UUID (422).
    unauth = client.post(f"/response/responses/{uuid.uuid4()}/regenerate")
    assert unauth.status_code == 401
    unauth_hist = client.get(f"/response/responses/{uuid.uuid4()}/history")
    assert unauth_hist.status_code == 401

    not_found = client.post(f"/response/responses/{uuid.uuid4()}/regenerate", headers=headers)
    assert not_found.status_code == 404
    not_found_hist = client.get(f"/response/responses/{uuid.uuid4()}/history", headers=headers)
    assert not_found_hist.status_code == 404

    invalid_uuid = client.post("/response/responses/not-a-uuid/regenerate", headers=headers)
    assert invalid_uuid.status_code == 422
