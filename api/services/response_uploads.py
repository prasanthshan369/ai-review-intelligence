"""Two-step Excel upload inspection and orchestration for Agent 4 (Case A & Case B)."""

import logging
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from fastapi import BackgroundTasks
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from api.db.agent3_repository import save_agent3_results
from api.db.job_repository import create_job, finish_job
from api.db.mappers import reconstruct_batch_response
from api.db.models import Job, JobStatus, ResponseRecord
from api.db.review_repository import classify_reviews_for_upload, upsert_reviews
from api.db.session import get_session_factory, session_scope
from api.schemas import (
    ResponseUploadCreated,
    ResponseUploadStartResponse,
    ResponseUploadStatusResponse,
    UploadSummary,
)
from api.services.demo import build_demo_review_graph, demo_input_name
from api.services.response_jobs import (
    NothingToRespondError,
    ResponseRuntime,
    enqueue_response_job,
    run_response_job,
    start_response_job,
)
from api.services.review_intelligence_jobs import (
    SessionFactory,
    build_upload_summary,
    enqueue_agent3_job,
)
from api.services.review_intelligence_jobs import (
    run_job as run_agent3_job,
)
from api.services.review_intelligence_jobs import (
    start_job as start_agent3_job,
)
from api.services.review_intelligence_uploads import (
    ExcelUploadTooManyRowsError,
    enforce_upload_row_limit,
)
from core.agents.review_intelligence import ReviewIntelligenceGraph
from core.attributes import AttributeCatalog
from core.config import Settings
from core.excel import (
    ExcelFormatError,
    RowError,
    detect_workbook,
    read_agent3_export,
    read_reviews_excel,
)
from core.schemas import Agent3Output, ResponseRequest, ReviewInput

logger = logging.getLogger(__name__)

UPLOAD_DIR = Path("data/uploads")
UPLOAD_TTL_SECONDS = 3600
TEMPLATE_URL = "/response/template"


class UploadNotFoundError(LookupError):
    """Raised when an upload_id does not exist or has expired."""


class UploadAlreadyStartedError(RuntimeError):
    """Raised when start is called more than once for the same upload_id."""


class InvalidResponseUploadError(ValueError):
    """Raised when an uploaded workbook fails format detection or row validation."""

    def __init__(
        self,
        reason: str,
        *,
        missing_columns: list[str] | None = None,
        row_errors: list[RowError] | None = None,
    ) -> None:
        super().__init__(reason)
        self.reason = reason
        self.missing_columns = list(missing_columns) if missing_columns else []
        self.row_errors = list(row_errors) if row_errors else []


class Agent3GraphUnavailableError(RuntimeError):
    """Raised when a raw-reviews upload starts but Gemini/Agent 3 graph is not configured."""


@dataclass
class _UploadEntry:
    upload_id: uuid.UUID
    file_path: Path
    display_name: str
    detected_kind: Literal["agent3_export", "raw_reviews"]
    format_version: str | None
    reviews: list[ReviewInput]
    outputs: list[Agent3Output]
    row_errors: list[RowError]
    warnings: list[str]
    created_at_monotonic: float
    started: bool = False
    completed: bool = False
    review_intelligence_job_id: uuid.UUID | None = None
    response_job_id: uuid.UUID | None = None
    error: str | None = None
    lock: threading.Lock = field(default_factory=threading.Lock)


_UPLOADS_LOCK = threading.Lock()
_UPLOADS: dict[uuid.UUID, _UploadEntry] = {}
_FINISHED_UPLOAD_TTL_SECONDS = 24 * 3600


def _cleanup_expired_uploads() -> None:
    now = time.monotonic()
    expired_ids: list[uuid.UUID] = []
    with _UPLOADS_LOCK:
        for uid, entry in _UPLOADS.items():
            age = now - entry.created_at_monotonic
            if (not entry.started and age > UPLOAD_TTL_SECONDS) or (
                entry.started and age > _FINISHED_UPLOAD_TTL_SECONDS
            ):
                expired_ids.append(uid)
        for uid in expired_ids:
            entry = _UPLOADS.pop(uid)
            entry.file_path.unlink(missing_ok=True)


def _get_entry(upload_id: uuid.UUID) -> _UploadEntry:
    with _UPLOADS_LOCK:
        entry = _UPLOADS.get(upload_id)
    if entry is None:
        raise UploadNotFoundError(f"Upload not found: {upload_id}")
    return entry


def _read_workbook_rows(
    file_path: Path,
    display_name: str,
    kind: Literal["agent3_export", "raw_reviews"],
) -> tuple[list[ReviewInput], list[Agent3Output], list[RowError], list[str]]:
    try:
        if kind == "agent3_export":
            export_res = read_agent3_export(file_path)
            return export_res.reviews, export_res.outputs, export_res.errors, export_res.warnings
        raw_res = read_reviews_excel(file_path)
        return raw_res.reviews, [], raw_res.errors, raw_res.warnings
    except ExcelFormatError as exc:
        sanitized = str(exc).replace(str(file_path), display_name)
        raise InvalidResponseUploadError(
            sanitized, missing_columns=exc.missing_columns
        ) from exc


def inspect_response_upload(
    content: bytes,
    display_name: str,
    *,
    max_rows: int,
    upload_dir: Path = UPLOAD_DIR,
    session: Session | None = None,
) -> ResponseUploadCreated:
    """Persist upload temporarily, detect format, validate rows, and return inspection summary."""
    _cleanup_expired_uploads()
    upload_dir.mkdir(parents=True, exist_ok=True)
    upload_id = uuid.uuid4()
    file_path = upload_dir / f"{upload_id}.xlsx"
    file_path.write_bytes(content)

    try:
        detection = detect_workbook(file_path)
        if detection.kind == "invalid":
            raise InvalidResponseUploadError(
                detection.reason or "Unsupported or invalid Excel workbook",
                missing_columns=detection.missing_columns,
            )

        reviews, outputs, row_errors, warnings = _read_workbook_rows(
            file_path, display_name, detection.kind
        )

        if not reviews:
            raise InvalidResponseUploadError(
                "No valid reviews in file",
                row_errors=row_errors,
            )

        try:
            enforce_upload_row_limit(reviews, max_rows)
        except ExcelUploadTooManyRowsError as exc:
            raise InvalidResponseUploadError(str(exc)) from exc

        entry = _UploadEntry(
            upload_id=upload_id,
            file_path=file_path,
            display_name=display_name,
            detected_kind=detection.kind,
            format_version=detection.version,
            reviews=reviews,
            outputs=outputs,
            row_errors=row_errors,
            warnings=warnings,
            created_at_monotonic=time.monotonic(),
        )
        with _UPLOADS_LOCK:
            _UPLOADS[upload_id] = entry

        summary: UploadSummary | None = None
        if session is not None and detection.kind == "raw_reviews":
            classification = classify_reviews_for_upload(session, reviews)
            summary = build_upload_summary(classification, failed_reviews=len(row_errors))

        return ResponseUploadCreated(
            upload_id=upload_id,
            detected_kind=detection.kind,
            format_version=detection.version,
            review_count=len(reviews) + len(row_errors),
            valid_count=len(reviews),
            row_errors=row_errors,
            warnings=warnings,
            summary=summary,
        )
    except Exception:
        file_path.unlink(missing_ok=True)
        raise


def _import_agent3_results_transaction(
    session: Session,
    entry: _UploadEntry,
    *,
    recurring_min_mentions: int,
) -> uuid.UUID:
    upsert_reviews(session, entry.reviews)
    job = create_job(
        session,
        job_type="agent3",
        input_filename=f"agent3-import:{entry.display_name}",
        total=len(entry.reviews),
    )
    batch = reconstruct_batch_response(
        entry.reviews,
        entry.outputs,
        recurring_min_mentions=recurring_min_mentions,
    )
    save_agent3_results(session, job.id, entry.reviews, batch)
    finish_job(session, job.id, batch)
    session.commit()
    return job.id


async def _orchestrate_raw_upload(
    entry: _UploadEntry,
    agent3_job_id: uuid.UUID,
    graph: ReviewIntelligenceGraph,
    base_catalog: AttributeCatalog,
    runtime: ResponseRuntime,
    settings: Settings,
    session_factory: SessionFactory,
) -> None:
    """Run Agent 3 in the background, then start and run Agent 4 if Agent 3 succeeded."""
    await run_agent3_job(
        agent3_job_id,
        entry.reviews,
        graph,
        settings,
        session_factory,
        base_catalog=base_catalog,
    )

    def _check_agent3_and_start_agent4() -> tuple[
        str | None, tuple[uuid.UUID, list[ResponseRequest], bool] | None, uuid.UUID | None
    ]:
        with session_scope(session_factory) as session:
            job = session.get(Job, agent3_job_id)
            if job is None or job.status != JobStatus.completed.value:
                err = job.error if job and job.error else "Review analysis failed"
                return f"Review analysis failed: {err}", None, None
            try:
                resp_job_id, requests, _, is_demo = start_response_job(
                    session, agent3_job_id, settings
                )
            except NothingToRespondError:
                existing_job_id = session.scalar(
                    select(ResponseRecord.job_id)
                    .where(
                        ResponseRecord.review_id.in_([r.review_id for r in entry.reviews]),
                        ResponseRecord.is_current.is_(True),
                        ResponseRecord.job_id.is_not(None),
                    )
                    .order_by(ResponseRecord.processed_at.desc())
                    .limit(1)
                )
                return None, None, existing_job_id
            return None, (resp_job_id, requests, is_demo), None

    try:
        err_msg, started, reused_resp_job_id = await run_in_threadpool(
            _check_agent3_and_start_agent4
        )
    except Exception as exc:
        logger.error(
            "Agent 3 -> Agent 4 orchestration failed upload_id=%s error_type=%s",
            entry.upload_id,
            type(exc).__name__,
        )
        entry.error = f"Failed to start reply generation: {type(exc).__name__}"
        return

    if err_msg is not None:
        entry.error = err_msg
        return

    if started is None:
        entry.response_job_id = reused_resp_job_id
        return

    resp_job_id, requests, is_demo = started
    entry.response_job_id = resp_job_id
    await run_response_job(
        resp_job_id,
        requests,
        runtime.simulated() if is_demo else runtime,
        session_factory,
    )


async def start_response_upload(
    upload_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    session: Session,
    settings: Settings,
    runtime: ResponseRuntime,
    graph: ReviewIntelligenceGraph | None,
    base_catalog: AttributeCatalog,
    *,
    mode: Literal["view", "replies"] = "replies",
    auto_generate_replies: bool = False,
    demo: bool = False,
) -> ResponseUploadStartResponse:
    """Start Case A (`view` or `replies`) or Case B (Agent 3 only, or Agent 3 -> Agent 4)."""
    entry = _get_entry(upload_id)

    with entry.lock:
        if entry.started:
            raise UploadAlreadyStartedError(f"Upload already started: {upload_id}")
        if entry.detected_kind == "raw_reviews" and not demo and graph is None:
            raise Agent3GraphUnavailableError(
                "Review Intelligence Agent is not configured (Gemini key unavailable)"
            )
        entry.started = True
        entry.file_path.unlink(missing_ok=True)

    if entry.detected_kind == "agent3_export":
        agent3_job_id = await run_in_threadpool(
            _import_agent3_results_transaction,
            session,
            entry,
            recurring_min_mentions=settings.recurring_min_mentions,
        )
        entry.review_intelligence_job_id = agent3_job_id
        if mode == "view":
            entry.completed = True
            return ResponseUploadStartResponse(
                upload_id=upload_id,
                detected_kind="agent3_export",
                review_intelligence_job_id=agent3_job_id,
                response_job_id=None,
            )
        response_job_id, _, _ = await enqueue_response_job(
            background_tasks, session, runtime, agent3_job_id
        )
        entry.response_job_id = response_job_id
        if response_job_id is None:
            entry.completed = True
        return ResponseUploadStartResponse(
            upload_id=upload_id,
            detected_kind="agent3_export",
            review_intelligence_job_id=agent3_job_id,
            response_job_id=response_job_id,
        )

    active_graph = build_demo_review_graph(settings) if demo else graph
    if active_graph is None:
        raise Agent3GraphUnavailableError(
            "Review Intelligence Agent is not configured (Gemini key unavailable)"
        )
    display_name = demo_input_name(entry.display_name) if demo else entry.display_name

    if not auto_generate_replies:
        agent3_job_id = await enqueue_agent3_job(
            background_tasks,
            session,
            settings,
            active_graph,
            base_catalog,
            entry.reviews,
            display_name,
        )
        entry.review_intelligence_job_id = agent3_job_id
        return ResponseUploadStartResponse(
            upload_id=upload_id,
            detected_kind="raw_reviews",
            review_intelligence_job_id=agent3_job_id,
            response_job_id=None,
        )

    agent3_job_id = await run_in_threadpool(
        start_agent3_job, session, entry.reviews, display_name
    )
    entry.review_intelligence_job_id = agent3_job_id
    session_factory = get_session_factory(settings.database_url)
    background_tasks.add_task(
        _orchestrate_raw_upload,
        entry,
        agent3_job_id,
        active_graph,
        base_catalog,
        runtime,
        settings,
        session_factory,
    )
    return ResponseUploadStartResponse(
        upload_id=upload_id,
        detected_kind="raw_reviews",
        review_intelligence_job_id=agent3_job_id,
        response_job_id=None,
    )


def get_response_upload_status(
    session: Session, upload_id: uuid.UUID
) -> ResponseUploadStatusResponse:
    """Return current orchestration status for an uploaded workbook."""
    entry = _get_entry(upload_id)

    status_value: Literal["ready", "analyzing", "generating", "completed", "failed"] = "ready"
    error = entry.error

    if error is not None:
        status_value = "failed"
    elif entry.completed:
        status_value = "completed"
    elif entry.started:
        if entry.response_job_id is not None:
            resp_job = session.get(Job, entry.response_job_id)
            if resp_job is not None and resp_job.status == JobStatus.completed.value:
                status_value = "completed"
            elif resp_job is not None and resp_job.status == JobStatus.failed.value:
                status_value = "failed"
                error = resp_job.error or "Reply generation failed"
            else:
                status_value = "generating"
        elif entry.review_intelligence_job_id is not None:
            a3_job = session.get(Job, entry.review_intelligence_job_id)
            if a3_job is not None and a3_job.status == JobStatus.failed.value:
                status_value = "failed"
                error = f"Review analysis failed: {a3_job.error or 'Unknown error'}"
            else:
                status_value = "analyzing"

    return ResponseUploadStatusResponse(
        upload_id=upload_id,
        detected_kind=entry.detected_kind,
        status=status_value,
        review_intelligence_job_id=entry.review_intelligence_job_id,
        response_job_id=entry.response_job_id,
        error=error,
        warnings=list(entry.warnings),
    )
