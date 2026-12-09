"""Persistence for Agent 4 responses and brand voices."""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy import Select, delete, select
from sqlalchemy.orm import Session

from api.db.job_repository import get_job_or_raise
from api.db.mappers import record_to_agent3_output, record_to_review_input
from api.db.models import (
    AttributeSentimentRecord,
    Brand,
    BrandVoiceRecord,
    ResponseRecord,
    Review,
    ReviewAnalysisRecord,
    Store,
)
from api.db.review_repository import get_or_create_brand
from core.schemas import (
    Agent3Output,
    ApprovalStatus,
    BrandVoice,
    GeneratedReply,
    GuardrailFinding,
    GuardrailStatus,
    PublishingStatus,
    ResponseBatchResult,
    ResponseOutput,
    ReviewInput,
    RowStatus,
    Sentiment,
    UniquenessResult,
)


class ResponseNotFoundError(LookupError):
    """Raised when no stored Agent 4 response has the requested id."""


@dataclass(frozen=True)
class StoredResponseRow:
    """A persisted response with the review and Agent 3 analysis it was generated from."""

    output: ResponseOutput
    review: ReviewInput
    analysis: Agent3Output | None


def output_to_record(output: ResponseOutput, *, job_id: uuid.UUID | None) -> ResponseRecord:
    """New ORM row; Success rows reuse `response_id` (the Qdrant point id) as primary key."""
    record = ResponseRecord(id=output.response_id or uuid.uuid4(), review_id=output.review_id)
    record.job_id = job_id
    apply_output_to_record(record, output)
    return record


def apply_output_to_record(record: ResponseRecord, output: ResponseOutput) -> None:
    """Copy every mutable `ResponseOutput` field onto an existing row."""
    if output.review_id != record.review_id:
        raise ValueError("Response review_id cannot change")
    if output.response_id is not None and output.response_id != record.id:
        raise ValueError("Response id cannot change")
    record.status = output.status.value
    record.review_sentiment = output.review_sentiment.value if output.review_sentiment else None
    record.generated_response = output.reply.generated_response if output.reply else None
    record.response_language = output.reply.response_language if output.reply else None
    record.uniqueness_score = output.uniqueness.uniqueness_score if output.uniqueness else None
    record.reply = output.reply.model_dump(mode="json") if output.reply else None
    record.uniqueness = output.uniqueness.model_dump(mode="json") if output.uniqueness else None
    record.store_check_skipped = output.store_check_skipped
    record.attempts = output.attempts
    record.guardrail_status = output.guardrail_status.value if output.guardrail_status else None
    record.guardrail_findings = [f.model_dump(mode="json") for f in output.guardrail_findings]
    record.approval_required = output.approval_required
    record.manual_review_reasons = list(output.manual_review_reasons)
    record.approval_status = output.approval_status.value
    record.auto_approved = output.auto_approved
    record.low_uniqueness = output.low_uniqueness
    record.publishing_status = output.publishing_status.value
    record.published_at = output.published_at
    record.published_reply_id = output.published_reply_id
    record.error_details = output.error_details
    record.edited = output.edited
    record.reviewed_at = output.reviewed_at
    record.rejection_reason = output.rejection_reason
    record.processed_at = output.processing_date


def record_to_output(record: ResponseRecord, *, business_name: str) -> ResponseOutput:
    """Rebuild the domain `ResponseOutput` (its validators re-check the stored state)."""
    success = record.status == RowStatus.Success.value
    return ResponseOutput(
        review_id=record.review_id,
        business_name=business_name,
        review_sentiment=Sentiment(record.review_sentiment) if record.review_sentiment else None,
        status=RowStatus(record.status),
        response_id=record.id if success else None,
        reply=GeneratedReply.model_validate(record.reply) if record.reply else None,
        uniqueness=(
            UniquenessResult.model_validate(record.uniqueness) if record.uniqueness else None
        ),
        store_check_skipped=record.store_check_skipped,
        attempts=record.attempts,
        guardrail_status=(
            GuardrailStatus(record.guardrail_status) if record.guardrail_status else None
        ),
        guardrail_findings=[GuardrailFinding.model_validate(f) for f in record.guardrail_findings],
        approval_required=record.approval_required,
        manual_review_reasons=list(record.manual_review_reasons),
        approval_status=ApprovalStatus(record.approval_status),
        auto_approved=record.auto_approved,
        low_uniqueness=record.low_uniqueness,
        publishing_status=PublishingStatus(record.publishing_status),
        published_at=record.published_at,
        published_reply_id=record.published_reply_id,
        error_details=record.error_details,
        edited=record.edited,
        reviewed_at=record.reviewed_at,
        rejection_reason=record.rejection_reason,
        processing_date=record.processed_at,
    )


def published_review_ids(session: Session, review_ids: Sequence[str]) -> set[str]:
    """Reviews whose current reply is already Published (never regenerated)."""
    if not review_ids:
        return set()
    return set(
        session.scalars(
            select(ResponseRecord.review_id).where(
                ResponseRecord.review_id.in_(review_ids),
                ResponseRecord.publishing_status == PublishingStatus.Published.value,
            )
        )
    )


def skippable_response_review_ids(
    session: Session,
    review_ids: Sequence[str],
    *,
    reused_review_ids: set[str],
) -> set[str]:
    """Return review_ids whose existing Agent 4 reply must NOT be overwritten.

    Protects all Published and Approved replies unconditionally, and reuses existing
    successful (non-Rejected) replies for unchanged (`reused`) reviews.
    """
    if not review_ids:
        return set()
    rows = session.execute(
        select(
            ResponseRecord.review_id,
            ResponseRecord.status,
            ResponseRecord.approval_status,
            ResponseRecord.publishing_status,
        ).where(ResponseRecord.review_id.in_(review_ids))
    ).all()
    skip: set[str] = set()
    for review_id, status_val, approval_val, publishing_val in rows:
        if publishing_val == PublishingStatus.Published.value:
            skip.add(review_id)
        elif approval_val == ApprovalStatus.Approved.value:
            skip.add(review_id)
        elif (
            review_id in reused_review_ids
            and status_val == RowStatus.Success.value
            and approval_val != ApprovalStatus.Rejected.value
        ):
            skip.add(review_id)
    return skip


def save_response_results(
    session: Session, job_id: uuid.UUID, results: Sequence[ResponseOutput]
) -> list[uuid.UUID]:
    """Replace the current response of each review; return replaced Success response ids.

    The caller marks the replaced ids Rejected in Qdrant so superseded drafts stop counting
    as uniqueness history.
    """
    get_job_or_raise(session, job_id)
    review_ids = [output.review_id for output in results]
    if not review_ids:
        return []
    published = published_review_ids(session, review_ids)
    if published:
        raise ValueError(f"Published responses cannot be replaced: {sorted(published)}")
    replaced = list(
        session.scalars(
            select(ResponseRecord.id).where(
                ResponseRecord.review_id.in_(review_ids),
                ResponseRecord.status == RowStatus.Success.value,
            )
        )
    )
    session.execute(delete(ResponseRecord).where(ResponseRecord.review_id.in_(review_ids)))
    session.flush()
    for output in results:
        session.add(output_to_record(output, job_id=job_id))
    session.flush()
    return [rid for rid in replaced if rid not in {o.response_id for o in results}]


def _response_query() -> Select[ResponseRecord, Review, Store, Brand]:
    return (
        select(ResponseRecord, Review, Store, Brand)
        .join(Review, ResponseRecord.review_id == Review.review_id)
        .join(Store, Review.store_id == Store.id)
        .join(Brand, Store.brand_id == Brand.id)
    )


def _to_review(review: Review, store: Store, brand: Brand) -> ReviewInput:
    return record_to_review_input(
        review,
        brand_name=brand.name,
        business_name=store.business_name,
        business_category=store.business_category,
        gbp_location_id=store.gbp_location_id,
    )


def _load_analysis(session: Session, review_id: str) -> Agent3Output | None:
    analysis = session.get(ReviewAnalysisRecord, review_id)
    if analysis is None:
        return None
    attributes = session.scalars(
        select(AttributeSentimentRecord)
        .where(AttributeSentimentRecord.review_id == review_id)
        .order_by(AttributeSentimentRecord.id)
    )
    return record_to_agent3_output(analysis, list(attributes))


def load_response(session: Session, response_id: uuid.UUID) -> StoredResponseRow:
    """One response with its review and Agent 3 analysis, or `ResponseNotFoundError`."""
    row = session.execute(_response_query().where(ResponseRecord.id == response_id)).first()
    if row is None:
        raise ResponseNotFoundError(f"Response not found: {response_id}")
    record, review, store, brand = row
    return StoredResponseRow(
        output=record_to_output(record, business_name=store.business_name),
        review=_to_review(review, store, brand),
        analysis=_load_analysis(session, review.review_id),
    )


def update_response(session: Session, response_id: uuid.UUID, output: ResponseOutput) -> None:
    """Persist a workflow transition (approve, reject, edit, publish)."""
    record = session.get(ResponseRecord, response_id)
    if record is None:
        raise ResponseNotFoundError(f"Response not found: {response_id}")
    apply_output_to_record(record, output)
    session.flush()


def list_responses(
    session: Session,
    *,
    approval_status: ApprovalStatus | None = None,
    job_id: uuid.UUID | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[tuple[uuid.UUID, ResponseOutput, ReviewInput]]:
    """Approval queue / listing, oldest first. Returns (row id, output, review)."""
    query = _response_query()
    if approval_status is not None:
        query = query.where(ResponseRecord.approval_status == approval_status.value)
    if job_id is not None:
        query = query.where(ResponseRecord.job_id == job_id)
    query = query.order_by(ResponseRecord.processed_at, ResponseRecord.review_id)
    rows = session.execute(query.limit(limit).offset(offset)).all()
    return [
        (
            record.id,
            record_to_output(record, business_name=store.business_name),
            _to_review(review, store, brand),
        )
        for record, review, store, brand in rows
    ]


def load_job_responses(
    session: Session, job_id: uuid.UUID
) -> tuple[list[uuid.UUID], list[ReviewInput], ResponseBatchResult]:
    """Every response saved by one Agent 4 job, for JSON results and the Excel download."""
    get_job_or_raise(session, job_id)
    rows = list_responses(session, job_id=job_id, limit=1_000_000)
    ids = [row_id for row_id, _, _ in rows]
    reviews = [review for _, _, review in rows]
    return ids, reviews, ResponseBatchResult.from_results([output for _, output, _ in rows])


def get_brand_voice(session: Session, brand_name: str) -> BrandVoice | None:
    """Stored voice for the brand, or None when the brand has none configured."""
    row = session.execute(
        select(BrandVoiceRecord)
        .join(Brand, BrandVoiceRecord.brand_id == Brand.id)
        .where(Brand.name == brand_name.strip())
    ).scalar_one_or_none()
    if row is None:
        return None
    return BrandVoice.model_validate({**row.config, "brand_name": brand_name.strip()})


def load_brand_voices(session: Session, brand_names: Sequence[str]) -> dict[str, BrandVoice]:
    """Voices for the given brands; brands without a stored voice are left out."""
    voices: dict[str, BrandVoice] = {}
    for name in sorted(set(brand_names)):
        voice = get_brand_voice(session, name)
        if voice is not None:
            voices[name] = voice
    return voices


def upsert_brand_voice(session: Session, voice: BrandVoice) -> BrandVoice:
    """Create the brand if needed and replace its voice config."""
    brand = get_or_create_brand(session, voice.brand_name, {})
    config = voice.model_dump(mode="json", exclude={"brand_name"})
    record = session.get(BrandVoiceRecord, brand.id)
    if record is None:
        session.add(BrandVoiceRecord(brand_id=brand.id, config=config))
    else:
        record.config = config
    session.flush()
    return voice
