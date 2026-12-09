import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Annotated

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Body,
    Depends,
    File,
    Form,
    HTTPException,
    Response,
    UploadFile,
    status,
)
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from api.db.review_repository import classify_reviews_for_upload
from api.dependencies import get_base_catalog, get_db, get_graph, get_settings
from api.schemas import JobCreated, JobResultsResponse, JobStatusResponse
from api.services.demo import build_demo_review_graph, demo_input_name
from api.services.review_intelligence_jobs import (
    JobNotCompletedError,
    JobNotFoundError,
    build_upload_summary,
    enqueue_agent3_job,
    get_completed_job_excel,
    get_completed_job_results,
    get_job_status,
    get_latest_completed_job,
)
from api.services.review_intelligence_uploads import (
    MAX_EXCEL_BYTES,
    ExcelUploadTooLargeError,
    ExcelUploadTooManyRowsError,
    enforce_upload_row_limit,
    find_duplicate_review_ids,
    parse_uploaded_excel,
    read_upload_bounded,
)
from core.agents.review_intelligence import ReviewIntelligenceGraph
from core.attributes import AttributeCatalog
from core.config import Settings
from core.excel import ExcelFormatError
from core.schemas import ReviewInput

# Handlers are declared once on `_routes` and mounted under both prefixes at the bottom.
_routes = APIRouter()

_EXCEL_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

@contextmanager
def _map_job_lookup_errors() -> Iterator[None]:
    try:
        yield
    except JobNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except JobNotCompletedError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@_routes.post(
    "/jobs/excel",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=JobCreated,
)
async def create_job_from_excel(
    background_tasks: BackgroundTasks,
    session: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    graph: Annotated[ReviewIntelligenceGraph, Depends(get_graph)],
    base_catalog: Annotated[AttributeCatalog, Depends(get_base_catalog)],
    file: Annotated[UploadFile, File(...)],
    demo: Annotated[bool, Form()] = False,
) -> JobCreated:
    """Upload a `.xlsx` review file, validate rows, and start an Agent 3 job.

    `demo=true` (the UI's "Try with sample data") runs the job on simulated AI (fake LLM)
    and never calls Gemini; normal uploads are unchanged.
    """
    try:
        safe_filename = Path((file.filename or "").strip()).name
        if Path(safe_filename).suffix.lower() != ".xlsx":
            raise HTTPException(
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                detail="Only .xlsx files are supported",
            )

        try:
            content = await read_upload_bounded(file, MAX_EXCEL_BYTES)
        except ExcelUploadTooLargeError as exc:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail=str(exc),
            ) from exc
    finally:
        await file.close()

    try:
        read_result = await run_in_threadpool(parse_uploaded_excel, content, safe_filename)
    except ExcelFormatError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    if not read_result.reviews:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={
                "message": "No valid reviews found in Excel file",
                "row_errors": [err.model_dump() for err in read_result.errors],
            },
        )

    try:
        enforce_upload_row_limit(read_result.reviews, settings.max_upload_rows)
    except ExcelUploadTooManyRowsError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc

    classification = await run_in_threadpool(
        classify_reviews_for_upload, session, read_result.reviews
    )
    job_id = await enqueue_agent3_job(
        background_tasks,
        session,
        settings,
        build_demo_review_graph(settings) if demo else graph,
        base_catalog,
        read_result.reviews,
        demo_input_name(safe_filename) if demo else safe_filename,
    )
    return JobCreated(
        job_id=job_id,
        accepted=len(read_result.reviews),
        row_errors=read_result.errors,
        summary=build_upload_summary(classification, failed_reviews=len(read_result.errors)),
    )


@_routes.post(
    "/jobs",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=JobCreated,
)
async def create_job_from_json(
    reviews: Annotated[list[ReviewInput], Body(..., min_length=1, max_length=500)],
    background_tasks: BackgroundTasks,
    session: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    graph: Annotated[ReviewIntelligenceGraph, Depends(get_graph)],
    base_catalog: Annotated[AttributeCatalog, Depends(get_base_catalog)],
) -> JobCreated:
    """Validate 1..500 JSON reviews and start an Agent 3 background job."""
    duplicates = find_duplicate_review_ids(reviews)
    if duplicates:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Duplicate review_id(s): {', '.join(duplicates)}",
        )

    job_id = await enqueue_agent3_job(
        background_tasks,
        session,
        settings,
        graph,
        base_catalog,
        reviews,
        "api_json",
    )
    return JobCreated(
        job_id=job_id,
        accepted=len(reviews),
        row_errors=[],
    )


@_routes.get("/jobs/latest", response_model=JobStatusResponse)
def get_latest_job(
    session: Annotated[Session, Depends(get_db)],
) -> JobStatusResponse:
    """Return the most recent completed Agent 3 job (404 when none exists)."""
    with _map_job_lookup_errors():
        job = get_latest_completed_job(session)
    return JobStatusResponse.from_job(job)


# Declared after `/jobs/latest` so the literal path is not parsed as a job UUID.
@_routes.get("/jobs/{job_id}", response_model=JobStatusResponse)
def get_job(
    job_id: uuid.UUID,
    session: Annotated[Session, Depends(get_db)],
) -> JobStatusResponse:
    """Return status and progress counters for an Agent 3 job."""
    with _map_job_lookup_errors():
        job = get_job_status(session, job_id)
    return JobStatusResponse.from_job(job)


@_routes.get("/jobs/{job_id}/results", response_model=JobResultsResponse)
def get_job_results(
    job_id: uuid.UUID,
    session: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> JobResultsResponse:
    """Return aggregated Agent 3 results and review context for a completed job."""
    with _map_job_lookup_errors():
        return get_completed_job_results(
            session,
            job_id,
            recurring_min_mentions=settings.recurring_min_mentions,
        )


@_routes.get("/jobs/{job_id}/excel")
def download_job_excel(
    job_id: uuid.UUID,
    session: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> Response:
    """Download the 2-sheet Agent 3 `.xlsx` report for a completed job."""
    with _map_job_lookup_errors():
        content = get_completed_job_excel(
            session,
            job_id,
            recurring_min_mentions=settings.recurring_min_mentions,
        )
    return Response(
        content=content,
        media_type=_EXCEL_MEDIA_TYPE,
        headers={
            "Content-Disposition": f'attachment; filename="review_intelligence_{job_id}.xlsx"'
        },
    )


router = APIRouter(prefix="/review-intelligence", tags=["review-intelligence"])
router.include_router(_routes)

# Deprecated pre-rename alias: same handlers, so behaviour cannot drift. Hidden from
# OpenAPI so generated clients only see `/review-intelligence/...`.
legacy_router = APIRouter(prefix="/agent3", deprecated=True, include_in_schema=False)
legacy_router.include_router(_routes)
