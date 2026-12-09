"""Unit tests for Step 2 response protection, non-destructive superseding, and job_responses."""

import uuid
from collections.abc import Iterator
from datetime import UTC, datetime

import pytest
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session, sessionmaker

from api.db.agent3_repository import save_agent3_results
from api.db.job_repository import create_job, finish_job
from api.db.mappers import reconstruct_batch_response
from api.db.models import Base, JobResponse, JobReview, ResponseRecord
from api.db.response_repository import (
    list_responses,
    save_response_results,
    skippable_response_dispositions,
    skippable_response_review_ids,
    update_response,
)
from api.db.review_repository import upsert_reviews
from api.services.response_jobs import NothingToRespondError, start_response_job
from core.agents.response_generator import apply_edit, approve, reject
from core.config import Settings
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


@pytest.fixture()
def sqlite_session() -> Iterator[Session]:
    engine = create_engine("sqlite:///:memory:")

    @event.listens_for(engine, "connect")
    def _enable_fk(dbapi_conn: object, _: object) -> None:
        cursor = dbapi_conn.cursor()  # type: ignore[attr-defined]
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory() as session:
        yield session
    engine.dispose()


def _review(review_id: str, rating: int = 5) -> ReviewInput:
    return ReviewInput(
        review_id=review_id,
        business_name="Spice Garden",
        brand_name="Spice Garden",
        business_category="Restaurant",
        review_text=f"Review text for {review_id}",
        star_rating=rating,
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


def _success(review_id: str, text: str = "Thank you for visiting!") -> ResponseOutput:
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


def _failed(review_id: str, error: str = "LLM timeout") -> ResponseOutput:
    return ResponseOutput(
        review_id=review_id,
        business_name="Spice Garden",
        review_sentiment=Sentiment.Positive,
        status=RowStatus.Failed,
        error_details=error,
        processing_date=NOW,
    )


def _seed_agent3_job(
    session: Session, review_ids: list[str], *, disposition: str = "new"
) -> uuid.UUID:
    reviews = [_review(rid) for rid in review_ids]
    upsert_reviews(session, reviews)
    job = create_job(session, job_type="agent3", input_filename="sg.xlsx", total=len(reviews))
    outputs = [_agent3_output(rid) for rid in review_ids]
    batch = reconstruct_batch_response(reviews, outputs)
    save_agent3_results(session, job.id, reviews, batch)
    if disposition != "new":
        for jr in session.scalars(select(JobReview).where(JobReview.job_id == job.id)):
            jr.disposition = disposition
    finish_job(session, job.id, batch)
    session.flush()
    return job.id


def _seed_sg_states(session: Session) -> tuple[uuid.UUID, dict[str, ResponseOutput]]:
    """Seed SG1 (Approved+Published), SG2 (Rejected), SG3 (Edited+Pending)."""
    _seed_agent3_job(session, ["SG1", "SG2", "SG3"])
    job1 = create_job(session, job_type="response", input_filename="job1.xlsx", total=3)
    sg1 = _success("SG1", "Thanks SG1!")
    sg2 = _success("SG2", "Thanks SG2!")
    sg3 = _success("SG3", "Thanks SG3!")
    save_response_results(session, job1.id, [sg1, sg2, sg3])

    assert sg1.response_id and sg2.response_id and sg3.response_id

    sg1_pub = approve(sg1, now=NOW).model_copy(
        update={
            "publishing_status": PublishingStatus.Published,
            "published_at": NOW,
            "published_reply_id": "mock-sg1",
        }
    )
    update_response(session, sg1.response_id, sg1_pub)

    sg2_rej = reject(sg2, reason="Too generic", now=NOW)
    update_response(session, sg2.response_id, sg2_rej)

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
        vector=[0.1, 0.2],
    )
    sg3_edit = apply_edit(
        sg3, req3, text="Custom edited reply for SG3", uniqueness=uniq3, now=NOW
    )
    update_response(session, sg3.response_id, sg3_edit)
    session.flush()
    return job1.id, {"SG1": sg1_pub, "SG2": sg2_rej, "SG3": sg3_edit}


def test_sg1_sg2_sg3_protected_from_reupload_and_silent_overwrite(sqlite_session: Session) -> None:
    _seed_sg_states(sqlite_session)

    # Even with reused_review_ids=set() (e.g. fresh agent3-import), SG1/SG2/SG3 are skipped.
    dispositions = skippable_response_dispositions(
        sqlite_session, ["SG1", "SG2", "SG3"], reused_review_ids=set()
    )
    assert set(dispositions) == {"SG1", "SG2", "SG3"}
    assert all(disp == "skipped_protected" for _, disp in dispositions.values())
    assert skippable_response_review_ids(
        sqlite_session, ["SG1", "SG2", "SG3"], reused_review_ids=set()
    ) == {"SG1", "SG2", "SG3"}

    # All-skipped upload triggers NothingToRespondError (no Gemini generation).
    reupload_agent3 = _seed_agent3_job(sqlite_session, ["SG1", "SG2", "SG3"])
    with pytest.raises(NothingToRespondError) as exc_info:
        start_response_job(sqlite_session, reupload_agent3, Settings(_env_file=None))
    assert exc_info.value.skipped == ["SG1", "SG2", "SG3"]

    # Direct save_response_results refuses silent overwrite of Published, Rejected, or Edited.
    job2 = create_job(sqlite_session, job_type="response", input_filename="job2.xlsx", total=1)
    with pytest.raises(ValueError, match="Published"):
        save_response_results(sqlite_session, job2.id, [_success("SG1")])
    with pytest.raises(ValueError, match="Rejected or edited"):
        save_response_results(sqlite_session, job2.id, [_success("SG2")])
    with pytest.raises(ValueError, match="Rejected or edited"):
        save_response_results(sqlite_session, job2.id, [_success("SG3")])


@pytest.mark.parametrize("disposition", ["new", "reused"])
def test_pending_success_reused_on_both_export_and_raw_reupload(
    sqlite_session: Session, disposition: str
) -> None:
    _seed_agent3_job(sqlite_session, ["SG4"], disposition=disposition)
    job1 = create_job(sqlite_session, job_type="response", input_filename="j1.xlsx", total=1)
    sg4_v1 = _success("SG4", "Pending success reply")
    save_response_results(sqlite_session, job1.id, [sg4_v1])

    dispositions = skippable_response_dispositions(
        sqlite_session, ["SG4"], reused_review_ids={"SG4"} if disposition == "reused" else set()
    )
    assert dispositions == {"SG4": (sg4_v1.response_id, "reused")}

    reupload_job = _seed_agent3_job(sqlite_session, ["SG4"], disposition=disposition)
    with pytest.raises(NothingToRespondError) as exc_info:
        start_response_job(sqlite_session, reupload_job, Settings(_env_file=None))
    assert exc_info.value.skipped == ["SG4"]


def test_partial_reupload_reuses_success_and_retries_failed_non_destructively(
    sqlite_session: Session,
) -> None:
    _, seeded = _seed_sg_states(sqlite_session)
    # Seed SG4 as unedited Pending Success, and SG5 as Failed.
    _seed_agent3_job(sqlite_session, ["SG4", "SG5"])
    job_extra = create_job(
        sqlite_session, job_type="response", input_filename="extra.xlsx", total=2
    )
    sg4_v1 = _success("SG4", "Initial SG4")
    sg5_v1 = _failed("SG5", "Transient error")
    save_response_results(sqlite_session, job_extra.id, [sg4_v1, sg5_v1])

    # New Agent 3 import with SG1..SG5: only Failed SG5 should be queued.
    agent3_v2 = _seed_agent3_job(sqlite_session, ["SG1", "SG2", "SG3", "SG4", "SG5"])
    job2_id, requests, skipped, _ = start_response_job(
        sqlite_session, agent3_v2, Settings(_env_file=None)
    )
    assert skipped == ["SG1", "SG2", "SG3", "SG4"]
    assert [req.review.review_id for req in requests] == ["SG5"]

    # Complete job2 for SG5.
    sg5_v2 = _success("SG5", "Retried SG5")
    replaced = save_response_results(sqlite_session, job2_id, [sg5_v2])
    assert replaced == []

    # Job 2 includes all 5 reviews via job_responses.
    job2_items = list_responses(sqlite_session, job_id=job2_id)
    assert [out.review_id for _, out, _ in job2_items] == ["SG1", "SG2", "SG3", "SG4", "SG5"]
    links = {
        row.response_id: row.disposition
        for row in sqlite_session.scalars(
            select(JobResponse).where(JobResponse.job_id == job2_id)
        )
    }
    assert links[seeded["SG1"].response_id] == "skipped_protected"  # type: ignore[index]
    assert links[seeded["SG2"].response_id] == "skipped_protected"  # type: ignore[index]
    assert links[seeded["SG3"].response_id] == "skipped_protected"  # type: ignore[index]
    assert links[sg4_v1.response_id] == "reused"  # type: ignore[index]
    assert links[sg5_v2.response_id] == "generated"  # type: ignore[index]

    # Active queue (job_id=None) returns only the 5 is_current=True rows.
    active = list_responses(sqlite_session)
    assert len(active) == 5

    # Failed SG5 v1 is preserved with is_current=False and superseded_by_id=v2.id.
    v1_rec = sqlite_session.scalar(
        select(ResponseRecord).where(
            ResponseRecord.review_id == "SG5", ResponseRecord.version == 1
        )
    )
    v2_rec = sqlite_session.get(ResponseRecord, sg5_v2.response_id)
    assert v1_rec is not None and v2_rec is not None
    assert v1_rec.is_current is False
    assert v1_rec.status == "Failed"
    assert v1_rec.superseded_by_id == v2_rec.id
    assert v2_rec.is_current is True
    assert v2_rec.version == 2


def test_failed_regeneration_preserves_existing_success_as_current(
    sqlite_session: Session,
) -> None:
    _, seeded = _seed_sg_states(sqlite_session)
    sg2_v1_id = seeded["SG2"].response_id
    assert sg2_v1_id is not None

    # Attempt regeneration for SG2 (Rejected) that returns RowStatus.Failed.
    job_fail = create_job(
        sqlite_session, job_type="response", input_filename="regen_fail.xlsx", total=1
    )
    sg2_failed = _failed("SG2", "Gemini 503")
    replaced = save_response_results(
        sqlite_session, job_fail.id, [sg2_failed], allow_replace=True
    )
    assert replaced == []

    # V1 remains is_current=True with Rejected status and rejection_reason intact.
    v1_rec = sqlite_session.get(ResponseRecord, sg2_v1_id)
    assert v1_rec is not None
    assert v1_rec.is_current is True
    assert v1_rec.version == 1
    assert v1_rec.approval_status == "Rejected"
    assert v1_rec.rejection_reason == "Too generic"

    # Failed attempt is recorded as version=2, is_current=False, and linked in job_responses.
    v2_fail = sqlite_session.scalar(
        select(ResponseRecord).where(
            ResponseRecord.review_id == "SG2", ResponseRecord.version == 2
        )
    )
    assert v2_fail is not None
    assert v2_fail.is_current is False
    assert v2_fail.status == "Failed"
    fail_link = sqlite_session.get(JobResponse, (job_fail.id, v2_fail.id))
    assert fail_link is not None and fail_link.disposition == "failed"

    # Subsequent successful regeneration becomes version=3, is_current=True.
    job_ok = create_job(
        sqlite_session, job_type="response", input_filename="regen_ok.xlsx", total=1
    )
    sg2_v3 = _success("SG2", "Recovered SG2")
    replaced_ok = save_response_results(
        sqlite_session, job_ok.id, [sg2_v3], allow_replace=True
    )
    assert replaced_ok == [sg2_v1_id]
    v1_after = sqlite_session.get(ResponseRecord, sg2_v1_id)
    v3_rec = sqlite_session.get(ResponseRecord, sg2_v3.response_id)
    assert v1_after is not None and v3_rec is not None
    assert v1_after.is_current is False
    assert v1_after.superseded_by_id == v3_rec.id
    assert v3_rec.is_current is True
    assert v3_rec.version == 3


def test_explicit_allow_replace_preserves_rejected_and_edited_history(
    sqlite_session: Session,
) -> None:
    _, seeded = _seed_sg_states(sqlite_session)
    job_regen = create_job(
        sqlite_session, job_type="response", input_filename="regen.xlsx", total=2
    )
    sg2_v2 = _success("SG2", "Fresh SG2")
    sg3_v2 = _success("SG3", "Fresh SG3")
    replaced = save_response_results(
        sqlite_session, job_regen.id, [sg2_v2, sg3_v2], allow_replace=True
    )
    assert set(replaced) == {seeded["SG2"].response_id, seeded["SG3"].response_id}

    sg2_v1_rec = sqlite_session.get(ResponseRecord, seeded["SG2"].response_id)
    sg3_v1_rec = sqlite_session.get(ResponseRecord, seeded["SG3"].response_id)
    assert sg2_v1_rec is not None and sg3_v1_rec is not None
    assert sg2_v1_rec.is_current is False
    assert sg2_v1_rec.approval_status == "Rejected"
    assert sg2_v1_rec.rejection_reason == "Too generic"
    assert sg2_v1_rec.superseded_by_id == sg2_v2.response_id

    assert sg3_v1_rec.is_current is False
    assert sg3_v1_rec.edited is True
    assert sg3_v1_rec.generated_response == "Custom edited reply for SG3"
    assert sg3_v1_rec.superseded_by_id == sg3_v2.response_id
