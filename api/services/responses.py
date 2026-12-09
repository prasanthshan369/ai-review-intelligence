"""Agent 4 API services: bulk response jobs, approval actions, mock publishing, brand voices."""

import asyncio
import logging
import uuid
import weakref
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from io import BytesIO

from fastapi import BackgroundTasks
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from api.db.agent3_repository import load_batch_for_export, load_job_dispositions
from api.db.job_repository import (
    create_job,
    fail_job,
    finish_job_with_counts,
    mark_job_running,
)
from api.db.models import Job, JobStatus, ResponseRecord
from api.db.response_repository import (
    get_brand_voice,
    list_responses,
    load_brand_voices,
    load_job_responses,
    load_response,
    save_response_results,
    skippable_response_review_ids,
    update_response,
    upsert_brand_voice,
)
from api.db.session import get_session_factory, session_scope
from api.schemas import ResponseItem, ResponseJobResults
from api.services.demo import demo_input_name, is_demo_input
from api.services.review_intelligence_jobs import JobNotCompletedError, JobNotFoundError
from core.agents.response_generator import (
    ResponseApprovalActions,
    ResponseDependencies,
    ResponseNotStoredError,
    build_response_dependencies,
    build_response_requests,
    ensure_editable,
    run_response_batch,
)
from core.config import Settings
from core.embeddings import FakeEmbedder
from core.excel import write_response_excel
from core.llm import FakeStructuredLLM
from core.publishing import MockGBPPublisher, Publisher
from core.schemas import (
    ApprovalStatus,
    BatchAnalysisResponse,
    BrandVoice,
    ResponseBatchResult,
    ResponseOutput,
    ResponseRequest,
    ReviewInput,
)

logger = logging.getLogger(__name__)

SessionFactory = Callable[[], Session]
RESPONSE_JOB_TYPE = "response"
# Frozen persisted value for Agent 3 jobs (see AGENTS.md).
REVIEW_INTELLIGENCE_JOB_TYPE = "agent3"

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


class NothingToRespondError(ValueError):
    """Raised when an Agent 3 job has no reviews left for Agent 4."""

    def __init__(self, message: str, *, skipped: Sequence[str] = ()) -> None:
        super().__init__(message)
        self.skipped = list(skipped)


class MissingAnalysisError(RuntimeError):
    """Raised when a stored response has no stored Agent 3 analysis to re-check an edit."""


class BrandVoiceNotFoundError(LookupError):
    """Raised when a brand has no stored voice."""


@dataclass(frozen=True)
class ResponseRuntime:
    """Long-lived Agent 4 services held on app state (one Qdrant client per process)."""

    deps: ResponseDependencies
    publisher: Publisher
    settings: Settings

    def simulated(self) -> "ResponseRuntime":
        """Same store and publisher, but fake LLM and fake embeddings (demo jobs only).

        Fake vectors share the collection's dimensions; demo data uses its own fictional
        brand, and history search is brand-scoped, so they never meet real replies.
        """
        return ResponseRuntime(
            deps=ResponseDependencies(
                llm=FakeStructuredLLM(),
                embedder=FakeEmbedder(self.settings.response_embedding_dimensions),
                store=self.deps.store,
            ),
            publisher=self.publisher,
            settings=self.settings,
        )

    def actions(self) -> ResponseApprovalActions:
        return ResponseApprovalActions(
            store=self.deps.store,
            embedder=self.deps.embedder,
            publisher=self.publisher,
            settings=self.settings,
        )

    async def close(self) -> None:
        await self.deps.close()


def build_response_runtime(settings: Settings) -> ResponseRuntime:
    """LLM/embedder/Qdrant from settings; publishing is always the Mock GBP publisher."""
    return ResponseRuntime(
        deps=build_response_dependencies(settings),
        publisher=MockGBPPublisher(),
        settings=settings,
    )


# --- jobs ----------------------------------------------------------------------------------


def _get_job(session: Session, job_id: uuid.UUID, job_type: str) -> Job:
    job = session.get(Job, job_id)
    if job is None or job.type != job_type:
        raise JobNotFoundError(f"Job not found: {job_id}")
    return job


def _require_completed(session: Session, job_id: uuid.UUID, job_type: str) -> Job:
    job = _get_job(session, job_id, job_type)
    if job.status != JobStatus.completed.value:
        raise JobNotCompletedError(job.status)
    return job


def _select_source(
    session: Session, source_job_id: uuid.UUID, settings: Settings
) -> tuple[list[ReviewInput], BatchAnalysisResponse, list[str], bool]:
    source = _require_completed(session, source_job_id, REVIEW_INTELLIGENCE_JOB_TYPE)
    reviews, analysis = load_batch_for_export(
        session, source_job_id, recurring_min_mentions=settings.recurring_min_mentions
    )
    dispositions = load_job_dispositions(session, source_job_id)
    reused_ids = {rid for rid, disp in dispositions.items() if disp == "reused"}
    skipped = skippable_response_review_ids(
        session,
        [review.review_id for review in reviews],
        reused_review_ids=reused_ids,
    )
    keep = [review for review in reviews if review.review_id not in skipped]
    if not keep:
        raise NothingToRespondError(
            "No reviews to respond to (all replies already exist or are Approved/Published)",
            skipped=sorted(skipped),
        )
    return keep, analysis, sorted(skipped), is_demo_input(source.input_filename)


def start_response_job(
    session: Session, source_job_id: uuid.UUID, settings: Settings
) -> tuple[uuid.UUID, list[ResponseRequest], list[str], bool]:
    """Create a committed pending Agent 4 job.

    Returns (job id, requests, skipped review ids, is_demo); a demo source job makes a demo
    reply job.
    """
    reviews, analysis, skipped, is_demo = _select_source(session, source_job_id, settings)
    voices = load_brand_voices(session, [review.brand_name for review in reviews])
    requests = build_response_requests(reviews, analysis, voices)
    job = create_job(
        session,
        job_type=RESPONSE_JOB_TYPE,
        input_filename=(
            demo_input_name(f"review_intelligence_job:{source_job_id}")
            if is_demo
            else f"review_intelligence_job:{source_job_id}"
        ),
        total=len(requests),
    )
    job_id = job.id
    # Commit before scheduling so the background session sees the job row.
    session.commit()
    logger.info(
        "Agent 4 job created job_id=%s source_job_id=%s total=%d skipped_published=%d",
        job_id,
        source_job_id,
        len(requests),
        len(skipped),
    )
    return job_id, requests, skipped, is_demo


async def enqueue_response_job(
    background_tasks: BackgroundTasks,
    session: Session,
    runtime: ResponseRuntime,
    source_job_id: uuid.UUID,
) -> tuple[uuid.UUID | None, int, list[str]]:
    """Persist a pending Agent 4 job and schedule it, or no-op if all reviews are skipped."""
    settings = runtime.settings
    try:
        job_id, requests, skipped, is_demo = await run_in_threadpool(
            start_response_job, session, source_job_id, settings
        )
    except NothingToRespondError as exc:
        logger.info(
            "Agent 4 job skipped (no eligible reviews) source_job_id=%s skipped=%d",
            source_job_id,
            len(exc.skipped),
        )
        return None, 0, exc.skipped
    background_tasks.add_task(
        run_response_job,
        job_id,
        requests,
        runtime.simulated() if is_demo else runtime,
        get_session_factory(settings.database_url),
    )
    return job_id, len(requests), skipped


def _mark_running(session_factory: SessionFactory, job_id: uuid.UUID) -> None:
    with session_scope(session_factory) as session:
        mark_job_running(session, job_id)


def _save_and_finish(
    session_factory: SessionFactory, job_id: uuid.UUID, result: ResponseBatchResult
) -> list[uuid.UUID]:
    with session_scope(session_factory) as session:
        replaced = save_response_results(session, job_id, result.results)
        finish_job_with_counts(
            session,
            job_id,
            total=result.total,
            succeeded=result.succeeded,
            failed=result.failed,
        )
        return replaced


def _persist_failure(session_factory: SessionFactory, job_id: uuid.UUID, error: str) -> None:
    with session_scope(session_factory) as session:
        fail_job(session, job_id, error)


async def _retire_replaced(runtime: ResponseRuntime, replaced: Sequence[uuid.UUID]) -> None:
    """Superseded replies of re-run reviews stop counting as uniqueness history."""
    for response_id in replaced:
        try:
            await runtime.deps.store.set_approval_status(response_id, ApprovalStatus.Rejected)
        except ResponseNotStoredError:
            # The old point may predate this Qdrant store (e.g. local data reset); nothing
            # is left to retire, so this is not a job failure.
            logger.warning("Replaced response not in Qdrant response_id=%s", response_id)


async def run_response_job(
    job_id: uuid.UUID,
    requests: Sequence[ResponseRequest],
    runtime: ResponseRuntime,
    session_factory: SessionFactory,
) -> None:
    """Background Agent 4 job: generate, sync auto-approvals to Qdrant, persist, finish."""
    try:
        await run_in_threadpool(_mark_running, session_factory, job_id)
        result = await run_response_batch(requests, deps=runtime.deps, settings=runtime.settings)
        await runtime.actions().sync_auto_approved(result.results)
        replaced = await run_in_threadpool(_save_and_finish, session_factory, job_id, result)
        await _retire_replaced(runtime, replaced)
        logger.info(
            "Agent 4 job completed job_id=%s total=%d succeeded=%d failed=%d",
            job_id,
            result.total,
            result.succeeded,
            result.failed,
        )
    except Exception as exc:
        error_type = type(exc).__name__
        logger.error("Agent 4 job failed job_id=%s error_type=%s", job_id, error_type)
        try:
            await run_in_threadpool(_persist_failure, session_factory, job_id, error_type)
        except Exception as persist_exc:
            logger.error(
                "Failed to mark Agent 4 job failed job_id=%s error_type=%s",
                job_id,
                type(persist_exc).__name__,
            )


def get_response_job(session: Session, job_id: uuid.UUID) -> Job:
    return _get_job(session, job_id, RESPONSE_JOB_TYPE)


def get_response_job_results(session: Session, job_id: uuid.UUID) -> ResponseJobResults:
    _require_completed(session, job_id, RESPONSE_JOB_TYPE)
    ids, reviews, batch = load_job_responses(session, job_id)
    items = [
        ResponseItem.build(row_id, output, review)
        for row_id, output, review in zip(ids, batch.results, reviews, strict=True)
    ]
    return ResponseJobResults(
        results=items,
        total=batch.total,
        succeeded=batch.succeeded,
        failed=batch.failed,
        flagged=batch.flagged,
        approval_required=batch.approval_required,
        auto_approved=batch.auto_approved,
        low_uniqueness=batch.low_uniqueness,
    )


def get_response_job_excel(session: Session, job_id: uuid.UUID) -> bytes:
    """PDF Agent 4 output workbook with current approval/publishing statuses."""
    _require_completed(session, job_id, RESPONSE_JOB_TYPE)
    _, reviews, batch = load_job_responses(session, job_id)
    buffer = BytesIO()
    write_response_excel(buffer, batch, reviews)
    return buffer.getvalue()


# --- responses and approval actions ------------------------------------------------------


def list_response_items(
    session: Session,
    *,
    approval_status: ApprovalStatus | None,
    job_id: uuid.UUID | None,
    limit: int,
    offset: int,
) -> list[ResponseItem]:
    rows = list_responses(
        session, approval_status=approval_status, job_id=job_id, limit=limit, offset=offset
    )
    return [ResponseItem.build(row_id, output, review) for row_id, output, review in rows]


def get_response_item(session: Session, response_id: uuid.UUID) -> ResponseItem:
    row = load_response(session, response_id)
    return ResponseItem.build(response_id, row.output, row.review)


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
