"""Persistence for Agent 4 responses and brand voices."""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import Select, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from api.db.job_repository import get_job_or_raise
from api.db.mappers import record_to_agent3_output, record_to_review_input
from api.db.models import (
    AttributeSentimentRecord,
    Brand,
    BrandVoiceRecord,
    JobResponse,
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
    id: uuid.UUID | None = None
    version: int = 1
    is_current: bool = True
    superseded_at: datetime | None = None
    superseded_by_id: uuid.UUID | None = None
    created_at: datetime | None = None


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
                ResponseRecord.is_current.is_(True),
                ResponseRecord.publishing_status == PublishingStatus.Published.value,
            )
        )
    )


def skippable_response_dispositions(
    session: Session,
    review_ids: Sequence[str],
    *,
    reused_review_ids: set[str] | None = None,
) -> dict[str, tuple[uuid.UUID, str]]:
    """Return `{review_id: (response_id, job_response_disposition)}` for protected/reusable rows.

    Protects Published, Approved, Rejected, and Edited replies unconditionally
    (`skipped_protected`), and reuses every existing current `Success` reply (`reused`)
    regardless of upload path (`agent3_export` or `raw_reviews`). Only `Failed` responses
    remain eligible for automatic retry.
    """
    _ = reused_review_ids  # Kept for signature compatibility; all current Success rows are reused.
    if not review_ids:
        return {}
    rows = session.execute(
        select(
            ResponseRecord.id,
            ResponseRecord.review_id,
            ResponseRecord.status,
            ResponseRecord.approval_status,
            ResponseRecord.publishing_status,
            ResponseRecord.edited,
        ).where(
            ResponseRecord.review_id.in_(review_ids),
            ResponseRecord.is_current.is_(True),
        )
    ).all()
    skipped: dict[str, tuple[uuid.UUID, str]] = {}
    for resp_id, review_id, status_val, approval_val, publishing_val, edited_val in rows:
        is_protected = (
            publishing_val == PublishingStatus.Published.value
            or approval_val in (ApprovalStatus.Approved.value, ApprovalStatus.Rejected.value)
            or bool(edited_val)
        )
        if is_protected:
            skipped[review_id] = (resp_id, "skipped_protected")
        elif status_val == RowStatus.Success.value:
            skipped[review_id] = (resp_id, "reused")
    return skipped


def skippable_response_review_ids(
    session: Session,
    review_ids: Sequence[str],
    *,
    reused_review_ids: set[str],
) -> set[str]:
    """Return review_ids whose existing Agent 4 reply must NOT be overwritten."""
    return set(
        skippable_response_dispositions(
            session, review_ids, reused_review_ids=reused_review_ids
        ).keys()
    )


def link_job_responses(
    session: Session,
    job_id: uuid.UUID,
    links: Sequence[tuple[uuid.UUID, str]],
) -> None:
    """Associate existing or newly created responses with an Agent 4 job."""
    if not links:
        return
    bind = session.get_bind()
    if bind.dialect.name == "postgresql":
        rows = [
            {"job_id": job_id, "response_id": response_id, "disposition": disposition}
            for response_id, disposition in links
        ]
        session.execute(pg_insert(JobResponse).values(rows).on_conflict_do_nothing())
        return
    for response_id, disposition in links:
        existing = session.get(JobResponse, (job_id, response_id))
        if existing is None:
            session.add(
                JobResponse(job_id=job_id, response_id=response_id, disposition=disposition)
            )
    session.flush()


def save_response_results(
    session: Session,
    job_id: uuid.UUID,
    results: Sequence[ResponseOutput],
    *,
    allow_replace: bool = False,
) -> list[uuid.UUID]:
    """Persist new current responses, superseding any replaceable prior current rows.

    Never deletes historical response rows. Protects Published and Approved responses
    unconditionally, and protects Rejected and Edited responses unless `allow_replace=True`
    (explicit regeneration). Returns superseded Success response ids for Qdrant retirement.
    """
    get_job_or_raise(session, job_id)
    review_ids = [output.review_id for output in results]
    if not review_ids:
        return []

    current_rows = list(
        session.scalars(
            select(ResponseRecord).where(
                ResponseRecord.review_id.in_(review_ids),
                ResponseRecord.is_current.is_(True),
            )
        )
    )
    by_review = {row.review_id: row for row in current_rows}

    published = sorted(
        row.review_id
        for row in current_rows
        if row.publishing_status == PublishingStatus.Published.value
    )
    if published:
        raise ValueError(f"Published responses cannot be replaced: {published}")

    approved = sorted(
        row.review_id
        for row in current_rows
        if row.approval_status == ApprovalStatus.Approved.value
    )
    if approved:
        raise ValueError(f"Approved responses cannot be replaced: {approved}")

    if not allow_replace:
        protected = sorted(
            row.review_id
            for row in current_rows
            if row.approval_status == ApprovalStatus.Rejected.value or row.edited
        )
        if protected:
            raise ValueError(
                f"Rejected or edited responses cannot be silently replaced: {protected}"
            )

    max_versions = dict(
        session.execute(
            select(ResponseRecord.review_id, func.max(ResponseRecord.version))
            .where(ResponseRecord.review_id.in_(review_ids))
            .group_by(ResponseRecord.review_id)
        ).all()
    )

    now = datetime.now(UTC)
    replaced: list[uuid.UUID] = []
    superseded_pairs: list[tuple[ResponseRecord, ResponseRecord]] = []
    new_records: list[tuple[ResponseRecord, str]] = []

    for output in results:
        prev = by_review.get(output.review_id)
        next_version = (max_versions.get(output.review_id) or 0) + 1
        max_versions[output.review_id] = next_version

        # If a review already has a current Success response and the new attempt Failed,
        # keep the prior Success response current and record the failed attempt as historical.
        if (
            prev is not None
            and prev.status == RowStatus.Success.value
            and output.status == RowStatus.Failed
        ):
            failed_record = output_to_record(output, job_id=job_id)
            failed_record.version = next_version
            failed_record.is_current = False
            failed_record.superseded_at = now
            failed_record.superseded_by_id = prev.id
            new_records.append((failed_record, "failed"))
            continue

        if prev is not None:
            if prev.status == RowStatus.Success.value and prev.id != output.response_id:
                replaced.append(prev.id)
            prev.is_current = False
            prev.superseded_at = now
        record = output_to_record(output, job_id=job_id)
        record.version = next_version
        record.is_current = True
        new_records.append(
            (
                record,
                "failed" if output.status == RowStatus.Failed else "generated",
            )
        )
        if prev is not None:
            superseded_pairs.append((prev, record))

    # Flush superseded rows (is_current=False) before inserting new is_current=True rows.
    if superseded_pairs:
        session.flush()

    for record, _ in new_records:
        session.add(record)
    session.flush()

    for prev, new_rec in superseded_pairs:
        prev.superseded_by_id = new_rec.id
    if superseded_pairs:
        session.flush()

    link_job_responses(
        session,
        job_id,
        [(record.id, disposition) for record, disposition in new_records],
    )
    return replaced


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


def _to_stored_row(
    record: ResponseRecord,
    review: Review,
    store: Store,
    brand: Brand,
    *,
    analysis: Agent3Output | None,
) -> StoredResponseRow:
    return StoredResponseRow(
        id=record.id,
        output=record_to_output(record, business_name=store.business_name),
        review=_to_review(review, store, brand),
        analysis=analysis,
        version=record.version,
        is_current=record.is_current,
        superseded_at=record.superseded_at,
        superseded_by_id=record.superseded_by_id,
        created_at=record.created_at,
    )


def load_response(session: Session, response_id: uuid.UUID) -> StoredResponseRow:
    """One response with its review and Agent 3 analysis, or `ResponseNotFoundError`."""
    row = session.execute(_response_query().where(ResponseRecord.id == response_id)).first()
    if row is None:
        raise ResponseNotFoundError(f"Response not found: {response_id}")
    record, review, store, brand = row
    return _to_stored_row(
        record,
        review,
        store,
        brand,
        analysis=_load_analysis(session, review.review_id),
    )


def load_response_history(session: Session, response_id: uuid.UUID) -> list[StoredResponseRow]:
    """All response versions for the same review, newest version first."""
    target = session.get(ResponseRecord, response_id)
    if target is None:
        raise ResponseNotFoundError(f"Response not found: {response_id}")
    rows = session.execute(
        _response_query()
        .where(ResponseRecord.review_id == target.review_id)
        .order_by(ResponseRecord.version.desc(), ResponseRecord.created_at.desc())
    ).all()
    analysis = _load_analysis(session, target.review_id)
    return [
        _to_stored_row(record, review, store, brand, analysis=analysis)
        for record, review, store, brand in rows
    ]


def update_response(session: Session, response_id: uuid.UUID, output: ResponseOutput) -> None:
    """Persist a workflow transition (approve, reject, edit, publish)."""
    record = session.get(ResponseRecord, response_id)
    if record is None:
        raise ResponseNotFoundError(f"Response not found: {response_id}")
    apply_output_to_record(record, output)
    session.flush()


def list_response_rows(
    session: Session,
    *,
    approval_status: ApprovalStatus | None = None,
    job_id: uuid.UUID | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[tuple[StoredResponseRow, str | None]]:
    """Approval queue / listing with version metadata and optional job disposition."""
    order = (ResponseRecord.processed_at, ResponseRecord.review_id)
    if job_id is not None:
        job_query = (
            select(ResponseRecord, Review, Store, Brand, JobResponse.disposition)
            .join(Review, ResponseRecord.review_id == Review.review_id)
            .join(Store, Review.store_id == Store.id)
            .join(Brand, Store.brand_id == Brand.id)
            .join(JobResponse, JobResponse.response_id == ResponseRecord.id)
            .where(JobResponse.job_id == job_id)
        )
        if approval_status is not None:
            job_query = job_query.where(ResponseRecord.approval_status == approval_status.value)
        job_rows = session.execute(job_query.order_by(*order).limit(limit).offset(offset)).all()
        return [
            (_to_stored_row(record, review, store, brand, analysis=None), disposition)
            for record, review, store, brand, disposition in job_rows
        ]

    query = (
        select(ResponseRecord, Review, Store, Brand)
        .join(Review, ResponseRecord.review_id == Review.review_id)
        .join(Store, Review.store_id == Store.id)
        .join(Brand, Store.brand_id == Brand.id)
        .where(ResponseRecord.is_current.is_(True))
    )
    if approval_status is not None:
        query = query.where(ResponseRecord.approval_status == approval_status.value)
    rows = session.execute(query.order_by(*order).limit(limit).offset(offset)).all()
    return [
        (_to_stored_row(record, review, store, brand, analysis=None), None)
        for record, review, store, brand in rows
    ]


def list_responses(
    session: Session,
    *,
    approval_status: ApprovalStatus | None = None,
    job_id: uuid.UUID | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[tuple[uuid.UUID, ResponseOutput, ReviewInput]]:
    """Approval queue / listing, oldest first. Returns (row id, output, review)."""
    rows = list_response_rows(
        session,
        approval_status=approval_status,
        job_id=job_id,
        limit=limit,
        offset=offset,
    )
    return [
        (row.id, row.output, row.review)
        for row, _ in rows
        if row.id is not None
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
