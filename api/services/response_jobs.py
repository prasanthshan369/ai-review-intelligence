"""Agent 4 API services: response runtime and bulk response jobs (start, run, results, Excel)."""

import logging
import uuid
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
    increment_job_counts,
    mark_job_running,
)
from api.db.models import Job, JobStatus
from api.db.response_repository import (
    link_job_responses,
    load_brand_voices,
    load_job_responses,
    save_response_results,
    skippable_response_dispositions,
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
    ResponseBatchResult,
    ResponseOutput,
    ResponseRequest,
    ReviewInput,
    RowStatus,
)

logger = logging.getLogger(__name__)

SessionFactory = Callable[[], Session]
RESPONSE_JOB_TYPE = "response"
# Frozen persisted value for Agent 3 jobs (see AGENTS.md).
REVIEW_INTELLIGENCE_JOB_TYPE = "agent3"

class NothingToRespondError(ValueError):
    """Raised when an Agent 3 job has no reviews left for Agent 4."""

    def __init__(self, message: str, *, skipped: Sequence[str] = ()) -> None:
        super().__init__(message)
        self.skipped = list(skipped)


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
) -> tuple[
    list[ReviewInput],
    BatchAnalysisResponse,
    list[str],
    list[tuple[uuid.UUID, str]],
    bool,
]:
    source = _require_completed(session, source_job_id, REVIEW_INTELLIGENCE_JOB_TYPE)
    reviews, analysis = load_batch_for_export(
        session, source_job_id, recurring_min_mentions=settings.recurring_min_mentions
    )
    dispositions = load_job_dispositions(session, source_job_id)
    reused_ids = {rid for rid, disp in dispositions.items() if disp == "reused"}
    skipped_map = skippable_response_dispositions(
        session,
        [review.review_id for review in reviews],
        reused_review_ids=reused_ids,
    )
    keep = [review for review in reviews if review.review_id not in skipped_map]
    if not keep:
        raise NothingToRespondError(
            "No reviews to respond to (all replies already exist or are protected)",
            skipped=sorted(skipped_map),
        )
    skipped_links = list(skipped_map.values())
    return (
        keep,
        analysis,
        sorted(skipped_map),
        skipped_links,
        is_demo_input(source.input_filename),
    )


def start_response_job(
    session: Session, source_job_id: uuid.UUID, settings: Settings
) -> tuple[uuid.UUID, list[ResponseRequest], list[str], bool]:
    """Create a committed pending Agent 4 job.

    Returns (job id, requests, skipped review ids, is_demo); a demo source job makes a demo
    reply job.
    """
    reviews, analysis, skipped, skipped_links, is_demo = _select_source(
        session, source_job_id, settings
    )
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
    link_job_responses(session, job_id, skipped_links)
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


def _increment_progress(
    session_factory: SessionFactory,
    job_id: uuid.UUID,
    item: ResponseOutput,
) -> None:
    is_success = item.status == RowStatus.Success
    with session_scope(session_factory) as session:
        increment_job_counts(
            session,
            job_id,
            succeeded_delta=1 if is_success else 0,
            failed_delta=0 if is_success else 1,
        )


def _persist_failure(session_factory: SessionFactory, job_id: uuid.UUID, error: str) -> None:
    with session_scope(session_factory) as session:
        fail_job(session, job_id, error)


async def retire_replaced_vectors(runtime: ResponseRuntime, replaced: Sequence[uuid.UUID]) -> None:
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
        async def _on_response_complete(item: ResponseOutput) -> None:
            try:
                await run_in_threadpool(_increment_progress, session_factory, job_id, item)
            except Exception as progress_exc:
                logger.warning(
                    "Failed to record Agent 4 progress job_id=%s error_type=%s",
                    job_id,
                    type(progress_exc).__name__,
                )

        result = await run_response_batch(
            requests,
            deps=runtime.deps,
            settings=runtime.settings,
            on_response_complete=_on_response_complete,
        )
        await runtime.actions().sync_auto_approved(result.results)
        replaced = await run_in_threadpool(_save_and_finish, session_factory, job_id, result)
        await retire_replaced_vectors(runtime, replaced)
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
