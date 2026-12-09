import uuid
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from api.db.models import Job, JobStatus
from core.schemas import BatchAnalysisResponse


def get_job_or_raise(session: Session, job_id: uuid.UUID) -> Job:
    """Fetch a persisted `Job` by UUID or raise `ValueError`."""
    job = session.get(Job, job_id)
    if job is None:
        raise ValueError(f"Job not found: {job_id}")
    return job


def create_job(
    session: Session,
    *,
    job_type: str,
    input_filename: str,
    total: int = 0,
) -> Job:
    """Create a pending batch processing job."""
    job = Job(
        type=job_type,
        status=JobStatus.pending.value,
        total=total,
        succeeded=0,
        failed=0,
        input_filename=input_filename,
        error=None,
        finished_at=None,
    )
    session.add(job)
    session.flush()
    return job


def mark_job_running(session: Session, job_id: uuid.UUID) -> Job:
    """Transition an existing job to `running`."""
    job = get_job_or_raise(session, job_id)
    job.status = JobStatus.running.value
    session.flush()
    return job


def set_job_succeeded(session: Session, job_id: uuid.UUID, succeeded: int) -> None:
    """Initialize succeeded count on a job (e.g., reused reviews before processing)."""
    session.query(Job).filter(Job.id == job_id).update(
        {Job.succeeded: succeeded}, synchronize_session=False
    )
    session.flush()


def increment_job_counts(
    session: Session,
    job_id: uuid.UUID,
    *,
    succeeded_delta: int = 0,
    failed_delta: int = 0,
) -> None:
    """Atomically increment job progress counters without overwriting concurrent updates."""
    if succeeded_delta == 0 and failed_delta == 0:
        return
    session.query(Job).filter(Job.id == job_id).update(
        {
            Job.succeeded: Job.succeeded + succeeded_delta,
            Job.failed: Job.failed + failed_delta,
        },
        synchronize_session=False,
    )
    session.flush()


def finish_job(
    session: Session,
    job_id: uuid.UUID,
    batch: BatchAnalysisResponse,
    *,
    finished_at: datetime | None = None,
) -> Job:
    """Mark a job `completed` with final `BatchAnalysisResponse` counts."""
    return finish_job_with_counts(
        session,
        job_id,
        total=batch.total,
        succeeded=batch.succeeded,
        failed=batch.failed,
        finished_at=finished_at,
    )


def finish_job_with_counts(
    session: Session,
    job_id: uuid.UUID,
    *,
    total: int,
    succeeded: int,
    failed: int,
    finished_at: datetime | None = None,
) -> Job:
    """Mark a job `completed` with final counts (shared by Agent 3 and Agent 4 jobs)."""
    job = get_job_or_raise(session, job_id)
    job.status = JobStatus.completed.value
    job.total = total
    job.succeeded = succeeded
    job.failed = failed
    job.error = None
    job.finished_at = finished_at or datetime.now(UTC)
    session.flush()
    return job


def fail_job(
    session: Session,
    job_id: uuid.UUID,
    error: str,
    *,
    finished_at: datetime | None = None,
) -> Job:
    """Mark a job `failed` with an error summary."""
    job = get_job_or_raise(session, job_id)
    job.status = JobStatus.failed.value
    job.error = error
    job.finished_at = finished_at or datetime.now(UTC)
    session.flush()
    return job


def mark_stale_jobs_failed(
    session: Session,
    *,
    error: str = "Interrupted by server restart",
    finished_at: datetime | None = None,
) -> int:
    """Mark orphaned pending/running jobs failed after an in-process server restart."""
    stale = list(
        session.query(Job).filter(
            Job.status.in_([JobStatus.pending.value, JobStatus.running.value])
        )
    )
    now = finished_at or datetime.now(UTC)
    for job in stale:
        job.status = JobStatus.failed.value
        job.error = error
        job.finished_at = now
    if stale:
        session.flush()
    return len(stale)

