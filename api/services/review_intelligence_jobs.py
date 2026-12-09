import logging
import uuid
from collections.abc import Callable, Sequence
from io import BytesIO

from fastapi import BackgroundTasks
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from api.db.agent3_repository import (
    load_batch_for_export,
    load_job_dispositions,
    record_job_reviews,
    save_agent3_results,
)
from api.db.catalog_repository import load_catalog
from api.db.job_repository import (
    create_job,
    fail_job,
    finish_job_with_counts,
    increment_job_counts,
    mark_job_running,
    set_job_succeeded,
)
from api.db.models import Job, JobStatus
from api.db.review_repository import (
    ReviewClassification,
    classify_reviews_for_upload,
    upsert_reviews,
)
from api.db.session import get_session_factory, session_scope
from api.schemas import JobResultsResponse, ReviewContext, UploadSummary
from core.agents.review_intelligence import ReviewIntelligenceGraph, run_agent3_batch
from core.aggregation import not_mentioned_by_review
from core.attributes import AttributeCatalog
from core.config import Settings
from core.excel import write_agent3_excel
from core.schemas import Agent3Output, BatchAnalysisResponse, ReviewInput, RowStatus

logger = logging.getLogger(__name__)

SessionFactory = Callable[[], Session]


# Persisted `jobs.type` value for Agent 3 (frozen contract).
AGENT3_JOB_TYPE = "agent3"


class JobNotFoundError(LookupError):
    """Raised when a requested job UUID does not exist."""


class JobNotCompletedError(RuntimeError):
    """Raised when results or exports are requested before a job finishes cleanly."""

    def __init__(self, job_status: str) -> None:
        self.job_status = job_status
        super().__init__(f"Job is {job_status}, not completed")


def build_upload_summary(
    classification: ReviewClassification,
    *,
    failed_reviews: int = 0,
) -> UploadSummary:
    """Build an `UploadSummary` from a `ReviewClassification` and row-validation failures."""
    return UploadSummary(
        total_reviews=len(classification.normalized_reviews) + failed_reviews,
        new_reviews=len(classification.new_reviews),
        already_processed=len(classification.reused_reviews),
        updated_reviews=len(classification.updated_reviews),
        failed_reviews=failed_reviews,
        reviews_sent_to_gemini=len(classification.reviews_to_process),
    )


def start_job(
    session: Session,
    reviews: Sequence[ReviewInput],
    input_filename: str,
) -> uuid.UUID:
    """Classify reviews, persist new/updated rows, and create a committed Agent 3 job."""
    classification = classify_reviews_for_upload(session, reviews)
    if classification.reviews_to_process:
        upsert_reviews(session, classification.reviews_to_process)

    job = create_job(
        session,
        job_type=AGENT3_JOB_TYPE,
        input_filename=input_filename,
        total=len(classification.normalized_reviews),
    )
    dispositions: dict[str, str] = {}
    for review in classification.new_reviews:
        dispositions[review.review_id] = "new"
    for review in classification.updated_reviews:
        dispositions[review.review_id] = "updated"
    for review in classification.reused_reviews:
        dispositions[review.review_id] = "reused"
    record_job_reviews(session, job.id, dispositions)

    if not classification.reviews_to_process:
        finish_job_with_counts(
            session,
            job.id,
            total=len(classification.normalized_reviews),
            succeeded=len(classification.reused_reviews),
            failed=0,
        )

    job_id = job.id
    # Commit before scheduling background execution so the worker session sees the job
    # immediately and does not block on uncommitted review row locks.
    session.commit()
    logger.info(
        "Agent 3 job created job_id=%s total=%d new=%d updated=%d reused=%d input_filename=%s",
        job_id,
        len(classification.normalized_reviews),
        len(classification.new_reviews),
        len(classification.updated_reviews),
        len(classification.reused_reviews),
        input_filename,
    )
    return job_id


async def enqueue_agent3_job(
    background_tasks: BackgroundTasks,
    session: Session,
    settings: Settings,
    graph: ReviewIntelligenceGraph,
    base_catalog: AttributeCatalog,
    reviews: Sequence[ReviewInput],
    source_name: str,
) -> uuid.UUID:
    """Persist a pending Agent 3 job and schedule background processing."""
    session_factory = get_session_factory(settings.database_url)
    job_id = await run_in_threadpool(start_job, session, reviews, source_name)
    background_tasks.add_task(
        run_job,
        job_id,
        reviews,
        graph,
        settings,
        session_factory,
        base_catalog=base_catalog,
    )
    return job_id


def _mark_running_and_load_catalog(
    session_factory: SessionFactory,
    job_id: uuid.UUID,
    reviews: Sequence[ReviewInput],
    base_catalog: AttributeCatalog | None,
) -> tuple[bool, AttributeCatalog | None, list[ReviewInput], int]:
    with session_scope(session_factory) as session:
        job = session.get(Job, job_id)
        if job is not None and job.status == JobStatus.completed.value:
            return True, None, [], 0
        mark_job_running(session, job_id)
        dispositions = load_job_dispositions(session, job_id)
        if dispositions:
            classification = classify_reviews_for_upload(session, reviews)
            to_process = [
                r
                for r in classification.normalized_reviews
                if dispositions.get(r.review_id) in {"new", "updated"}
            ]
            reused_count = sum(1 for d in dispositions.values() if d == "reused")
            if reused_count > 0:
                set_job_succeeded(session, job_id, reused_count)
        else:
            to_process = list(reviews)
            reused_count = 0
        return False, load_catalog(session, base_catalog=base_catalog), to_process, reused_count


def _save_and_finish(
    session_factory: SessionFactory,
    job_id: uuid.UUID,
    reviews: Sequence[ReviewInput],
    batch: BatchAnalysisResponse,
    *,
    reused_count: int = 0,
) -> None:
    with session_scope(session_factory) as session:
        save_agent3_results(session, job_id, reviews, batch)
        finish_job_with_counts(
            session,
            job_id,
            total=batch.total + reused_count,
            succeeded=batch.succeeded + reused_count,
            failed=batch.failed,
        )


def _increment_progress(
    session_factory: SessionFactory,
    job_id: uuid.UUID,
    item: Agent3Output,
) -> None:
    is_success = item.status == RowStatus.Success
    with session_scope(session_factory) as session:
        increment_job_counts(
            session,
            job_id,
            succeeded_delta=1 if is_success else 0,
            failed_delta=0 if is_success else 1,
        )


def _persist_job_failure(
    session_factory: SessionFactory,
    job_id: uuid.UUID,
    error_type: str,
) -> None:
    with session_scope(session_factory) as session:
        fail_job(session, job_id, error_type)


async def run_job(
    job_id: uuid.UUID,
    reviews: Sequence[ReviewInput],
    graph: ReviewIntelligenceGraph,
    settings: Settings,
    session_factory: SessionFactory,
    *,
    base_catalog: AttributeCatalog | None = None,
) -> None:
    """Execute an Agent 3 batch job in the background and persist results atomically."""
    try:
        already_completed, catalog, to_process, reused_count = await run_in_threadpool(
            _mark_running_and_load_catalog,
            session_factory,
            job_id,
            reviews,
            base_catalog,
        )
        if already_completed or catalog is None:
            logger.info("Agent 3 job reused existing results job_id=%s", job_id)
            return
        async def _on_review_complete(item: Agent3Output) -> None:
            try:
                await run_in_threadpool(_increment_progress, session_factory, job_id, item)
            except Exception as progress_exc:
                logger.warning(
                    "Failed to record Agent 3 progress job_id=%s error_type=%s",
                    job_id,
                    type(progress_exc).__name__,
                )

        batch = await run_agent3_batch(
            to_process,
            catalog,
            graph,
            concurrency=settings.review_intelligence_concurrency,
            recurring_min_mentions=settings.recurring_min_mentions,
            on_review_complete=_on_review_complete,
        )
        await run_in_threadpool(
            _save_and_finish,
            session_factory,
            job_id,
            to_process,
            batch,
            reused_count=reused_count,
        )
        logger.info(
            "Agent 3 job completed job_id=%s total=%d succeeded=%d failed=%d reused=%d",
            job_id,
            batch.total + reused_count,
            batch.succeeded + reused_count,
            batch.failed,
            reused_count,
        )
    except Exception as exc:
        error_type = type(exc).__name__
        logger.error("Agent 3 job failed job_id=%s error_type=%s", job_id, error_type)
        try:
            await run_in_threadpool(_persist_job_failure, session_factory, job_id, error_type)
        except Exception as persist_exc:
            logger.error(
                "Failed to mark Agent 3 job failed job_id=%s error_type=%s",
                job_id,
                type(persist_exc).__name__,
            )


def get_job_status(session: Session, job_id: uuid.UUID) -> Job:
    """Fetch a persisted `Job` by ID or raise `JobNotFoundError`."""
    job = session.get(Job, job_id)
    if job is None:
        raise JobNotFoundError(f"Job not found: {job_id}")
    return job


def get_latest_completed_job(session: Session) -> Job:
    """Return the most recently finished completed Agent 3 job or raise `JobNotFoundError`.

    Backs the Results tab when the browser has no stored last-job ID (new browser, cleared storage).
    """
    job = (
        session.query(Job)
        .filter(Job.type == AGENT3_JOB_TYPE, Job.status == JobStatus.completed.value)
        .order_by(Job.finished_at.desc().nulls_last(), Job.created_at.desc())
        .first()
    )
    if job is None:
        raise JobNotFoundError("No completed analysis job found")
    return job


def _require_completed_job(session: Session, job_id: uuid.UUID) -> Job:
    job = get_job_status(session, job_id)
    if job.status != JobStatus.completed.value:
        raise JobNotCompletedError(job.status)
    return job


def get_completed_job_results(
    session: Session,
    job_id: uuid.UUID,
    *,
    recurring_min_mentions: int = 2,
) -> JobResultsResponse:
    """Return reconstructed `JobResultsResponse` for a completed Agent 3 job."""
    _require_completed_job(session, job_id)
    reviews, batch = load_batch_for_export(
        session,
        job_id,
        recurring_min_mentions=recurring_min_mentions,
    )
    return JobResultsResponse(
        results=batch.results,
        attribute_importance=batch.attribute_importance,
        recurring_positive=batch.recurring_positive,
        recurring_negative=batch.recurring_negative,
        total=batch.total,
        succeeded=batch.succeeded,
        failed=batch.failed,
        reviews=[ReviewContext.from_review_input(review) for review in reviews],
        # Uses today's catalog (defaults + brand custom attributes), not a snapshot from
        # when the job ran.
        not_mentioned_attributes=not_mentioned_by_review(
            reviews, batch.results, load_catalog(session)
        ),
    )


def build_job_excel(
    session: Session,
    job_id: uuid.UUID,
    *,
    recurring_min_mentions: int = 2,
) -> bytes:
    """Export a persisted Agent 3 job to in-memory `.xlsx` bytes."""
    reviews, batch = load_batch_for_export(
        session,
        job_id,
        recurring_min_mentions=recurring_min_mentions,
    )
    buffer = BytesIO()
    write_agent3_excel(buffer, reviews, batch)
    return buffer.getvalue()


def get_completed_job_excel(
    session: Session,
    job_id: uuid.UUID,
    *,
    recurring_min_mentions: int = 2,
) -> bytes:
    """Validate completion and build the `.xlsx` download payload for an Agent 3 job."""
    _require_completed_job(session, job_id)
    return build_job_excel(
        session,
        job_id,
        recurring_min_mentions=recurring_min_mentions,
    )

