"""Agent 4 API services: stored replies, approvals, mock publish, regenerate, brand voices."""

import asyncio
import logging
import uuid
import weakref

from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from api.db.job_repository import (
    create_job,
    fail_job,
    finish_job_with_counts,
    mark_job_running,
)
from api.db.models import Job, ResponseRecord
from api.db.response_repository import (
    StoredResponseRow,
    get_brand_voice,
    list_response_rows,
    load_response,
    load_response_history,
    save_response_results,
    update_response,
    upsert_brand_voice,
)
from api.schemas import ResponseItem
from api.services.demo import demo_input_name, is_demo_input
from api.services.response_jobs import (
    RESPONSE_JOB_TYPE,
    ResponseRuntime,
    retire_replaced_vectors,
)
from core.agents.response_generator import (
    ApprovalTransitionError,
    ensure_editable,
    run_response_batch,
)
from core.schemas import (
    ApprovalStatus,
    BrandVoice,
    PublishingStatus,
    ResponseBatchResult,
    ResponseOutput,
    ResponseRequest,
    RowStatus,
)

logger = logging.getLogger(__name__)

# Serialize concurrent approve/reject/edit calls for the same response_id so a
# missing-vector recovery cannot race with another transition on the same row.
_RESPONSE_LOCKS: weakref.WeakValueDictionary[uuid.UUID, asyncio.Lock] = (
    weakref.WeakValueDictionary()
)


def _response_lock(response_id: uuid.UUID) -> asyncio.Lock:
    lock = _RESPONSE_LOCKS.get(response_id)
    if lock is None:
        lock = asyncio.Lock()
        _RESPONSE_LOCKS[response_id] = lock
    return lock


class MissingAnalysisError(RuntimeError):
    """Raised when a stored response has no stored Agent 3 analysis to re-check an edit."""


class BrandVoiceNotFoundError(LookupError):
    """Raised when a brand has no stored voice."""



# --- responses and approval actions ------------------------------------------------------


def _row_to_item(
    row: StoredResponseRow, *, job_disposition: str | None = None
) -> ResponseItem:
    assert row.id is not None
    return ResponseItem.build(
        row.id,
        row.output,
        row.review,
        version=row.version,
        is_current=row.is_current,
        superseded_at=row.superseded_at,
        superseded_by_id=row.superseded_by_id,
        created_at=row.created_at,
        job_disposition=job_disposition,
    )


def list_response_items(
    session: Session,
    *,
    approval_status: ApprovalStatus | None,
    job_id: uuid.UUID | None,
    limit: int,
    offset: int,
) -> list[ResponseItem]:
    rows = list_response_rows(
        session, approval_status=approval_status, job_id=job_id, limit=limit, offset=offset
    )
    return [_row_to_item(row, job_disposition=disp) for row, disp in rows]


def get_response_item(session: Session, response_id: uuid.UUID) -> ResponseItem:
    row = load_response(session, response_id)
    return _row_to_item(row)


def get_response_history(session: Session, response_id: uuid.UUID) -> list[ResponseItem]:
    rows = load_response_history(session, response_id)
    return [_row_to_item(row) for row in rows]


def _save(session: Session, response_id: uuid.UUID, output: ResponseOutput) -> ResponseItem:
    update_response(session, response_id, output)
    session.commit()
    return get_response_item(session, response_id)


async def approve_response(
    session: Session, runtime: ResponseRuntime, response_id: uuid.UUID
) -> ResponseItem:
    async with _response_lock(response_id):
        row = await run_in_threadpool(load_response, session, response_id)
        is_demo = await run_in_threadpool(_is_demo_response, session, response_id)
        active = runtime.simulated() if is_demo else runtime
        approved = await active.actions().approve(row.output, review=row.review)
        return await run_in_threadpool(_save, session, response_id, approved)


async def reject_response(
    session: Session, runtime: ResponseRuntime, response_id: uuid.UUID, reason: str | None
) -> ResponseItem:
    async with _response_lock(response_id):
        row = await run_in_threadpool(load_response, session, response_id)
        is_demo = await run_in_threadpool(_is_demo_response, session, response_id)
        active = runtime.simulated() if is_demo else runtime
        rejected = await active.actions().reject(row.output, reason=reason, review=row.review)
        return await run_in_threadpool(_save, session, response_id, rejected)


def _is_demo_response(session: Session, response_id: uuid.UUID) -> bool:
    record = session.get(ResponseRecord, response_id)
    if record is None or record.job_id is None:
        return False
    job = session.get(Job, record.job_id)
    return job is not None and is_demo_input(job.input_filename)


async def edit_response(
    session: Session, runtime: ResponseRuntime, response_id: uuid.UUID, text: str
) -> ResponseItem:
    async with _response_lock(response_id):
        row = await run_in_threadpool(load_response, session, response_id)
        ensure_editable(row.output)
        if row.analysis is None:
            raise MissingAnalysisError(f"No stored Agent 3 analysis for {row.review.review_id}")
        voice = await run_in_threadpool(get_brand_voice, session, row.review.brand_name)
        request = ResponseRequest(
            review=row.review,
            analysis=row.analysis,
            brand_voice=voice or BrandVoice(brand_name=row.review.brand_name),
        )
        # Edits to demo replies re-embed with the fake embedder, like the job that made them.
        is_demo = await run_in_threadpool(_is_demo_response, session, response_id)
        active = runtime.simulated() if is_demo else runtime
        edited = await active.actions().edit(row.output, request, text=text)
        return await run_in_threadpool(_save, session, response_id, edited)


async def publish_response(
    session: Session, runtime: ResponseRuntime, response_id: uuid.UUID
) -> ResponseItem:
    """Mock GBP publish. A failed publish is a recorded outcome (Publishing Status Failed)."""
    row = await run_in_threadpool(load_response, session, response_id)
    published = await runtime.actions().publish(
        row.output, gbp_location_id=row.review.gbp_location_id
    )
    return await run_in_threadpool(_save, session, response_id, published)


def _create_regeneration_job(
    session: Session, response_id: uuid.UUID, *, is_demo: bool
) -> uuid.UUID:
    label = f"regenerate:{response_id}"
    job = create_job(
        session,
        job_type=RESPONSE_JOB_TYPE,
        input_filename=demo_input_name(label) if is_demo else label,
        total=1,
    )
    mark_job_running(session, job.id)
    session.commit()
    return job.id


def _save_regeneration_result(
    session: Session,
    regen_job_id: uuid.UUID,
    batch: ResponseBatchResult,
    fallback_response_id: uuid.UUID,
) -> tuple[list[uuid.UUID], ResponseItem]:
    replaced = save_response_results(
        session, regen_job_id, batch.results, allow_replace=True
    )
    finish_job_with_counts(
        session,
        regen_job_id,
        total=batch.total,
        succeeded=batch.succeeded,
        failed=batch.failed,
    )
    session.commit()
    output = batch.results[0]
    if output.status == RowStatus.Success and output.response_id is not None:
        return replaced, get_response_item(session, output.response_id)
    # Row-level failure: if a prior Success row existed, it stayed is_current=True.
    current_row = load_response(session, fallback_response_id)
    if current_row.is_current:
        return replaced, _row_to_item(current_row)
    rows = load_response_history(session, fallback_response_id)
    return replaced, _row_to_item(rows[0])


async def regenerate_response(
    session: Session, runtime: ResponseRuntime, response_id: uuid.UUID
) -> ResponseItem:
    """Explicitly regenerate one non-Approved, non-Published current response."""
    async with _response_lock(response_id):
        row = await run_in_threadpool(load_response, session, response_id)
        if not row.is_current:
            raise ApprovalTransitionError("Only the current response version can be regenerated")
        if row.output.publishing_status == PublishingStatus.Published:
            raise ApprovalTransitionError("Cannot regenerate a Published response")
        if row.output.approval_status == ApprovalStatus.Approved:
            raise ApprovalTransitionError("Cannot regenerate an Approved response")
        if row.analysis is None:
            raise MissingAnalysisError(f"No stored Agent 3 analysis for {row.review.review_id}")

        voice = await run_in_threadpool(get_brand_voice, session, row.review.brand_name)
        request = ResponseRequest(
            review=row.review,
            analysis=row.analysis,
            brand_voice=voice or BrandVoice(brand_name=row.review.brand_name),
        )
        is_demo = await run_in_threadpool(_is_demo_response, session, response_id)
        active = runtime.simulated() if is_demo else runtime
        regen_job_id = await run_in_threadpool(
            _create_regeneration_job, session, response_id, is_demo=is_demo
        )
        try:
            batch = await run_response_batch(
                [request], deps=active.deps, settings=active.settings
            )
            await active.actions().sync_auto_approved(batch.results)
        except Exception as exc:
            error_name = type(exc).__name__

            def _fail() -> None:
                fail_job(session, regen_job_id, error_name)
                session.commit()

            await run_in_threadpool(_fail)
            raise

        replaced, item = await run_in_threadpool(
            _save_regeneration_result, session, regen_job_id, batch, response_id
        )
        await retire_replaced_vectors(active, replaced)
        return item


# --- brand voices ------------------------------------------------------------------------


def read_brand_voice(session: Session, brand_name: str) -> BrandVoice:
    voice = get_brand_voice(session, brand_name)
    if voice is None:
        raise BrandVoiceNotFoundError(f"No brand voice configured for: {brand_name}")
    return voice


def save_brand_voice(session: Session, voice: BrandVoice) -> BrandVoice:
    saved = upsert_brand_voice(session, voice)
    session.commit()
    return saved
