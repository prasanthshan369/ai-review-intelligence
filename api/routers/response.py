"""Agent 4 (Review Response Intelligence) routes: bulk jobs, approval queue, Mock publishing."""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Annotated, Any

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    HTTPException,
    Query,
    Response,
    UploadFile,
    status,
)
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from api.db.response_repository import ResponseNotFoundError
from api.dependencies import (
    get_base_catalog,
    get_db,
    get_graph,
    get_optional_graph,
    get_response_runtime,
    get_review_source,
    get_settings,
)
from api.schemas import (
    GBPImportRequest,
    GBPLocations,
    JobCreated,
    JobStatusResponse,
    ResponseEdit,
    ResponseItem,
    ResponseJobCreate,
    ResponseJobCreated,
    ResponseJobResults,
    ResponseReject,
    ResponseUploadCreated,
    ResponseUploadStartRequest,
    ResponseUploadStartResponse,
    ResponseUploadStatusResponse,
)
from api.services.response_actions import (
    BrandVoiceNotFoundError,
    MissingAnalysisError,
    approve_response,
    edit_response,
    get_response_history,
    get_response_item,
    list_response_items,
    publish_response,
    read_brand_voice,
    regenerate_response,
    reject_response,
    save_brand_voice,
)
from api.services.response_jobs import (
    ResponseRuntime,
    enqueue_response_job,
    get_response_job,
    get_response_job_excel,
    get_response_job_results,
)
from api.services.response_uploads import (
    TEMPLATE_URL,
    Agent3GraphUnavailableError,
    InvalidResponseUploadError,
    UploadAlreadyStartedError,
    UploadNotFoundError,
    get_response_upload_status,
    inspect_response_upload,
    start_response_upload,
)
from api.services.review_intelligence_jobs import (
    JobNotCompletedError,
    JobNotFoundError,
    enqueue_agent3_job,
)
from api.services.review_intelligence_uploads import (
    MAX_EXCEL_BYTES,
    ExcelUploadTooLargeError,
    find_duplicate_review_ids,
    read_upload_bounded,
)
from core.agents.response_generator import ApprovalTransitionError, VectorStoreError
from core.agents.review_intelligence import ReviewIntelligenceGraph
from core.attributes import AttributeCatalog
from core.config import Settings
from core.gbp import GBPReviewSourceError, MockGBPReviewSource, UnknownLocationError
from core.llm import LLMError
from core.schemas import ApprovalStatus, BrandVoice

router = APIRouter(prefix="/response", tags=["response"])

_EXCEL_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
_ERRORS: dict[int | str, dict[str, Any]] = {
    404: {"description": "Job, response or brand voice not found"},
    409: {"description": "Job not finished, or action not allowed in the current state"},
    503: {"description": "Agent 4, Qdrant or the embedding service is unavailable"},
}

DbSession = Annotated[Session, Depends(get_db)]
Runtime = Annotated[ResponseRuntime, Depends(get_response_runtime)]


@contextmanager
def _map_errors() -> Iterator[None]:
    try:
        yield
    except (
        JobNotFoundError,
        ResponseNotFoundError,
        BrandVoiceNotFoundError,
        UnknownLocationError,
        UploadNotFoundError,
    ) as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except (
        JobNotCompletedError,
        ApprovalTransitionError,
        MissingAnalysisError,
        UploadAlreadyStartedError,
    ) as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except InvalidResponseUploadError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={
                "message": exc.reason,
                "missing_columns": exc.missing_columns,
                "row_errors": [err.model_dump() for err in exc.row_errors],
                "template_url": TEMPLATE_URL,
            },
        ) from exc
    except GBPReviewSourceError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc
    except Agent3GraphUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except (VectorStoreError, LLMError) as exc:
        # Error type only: upstream messages can echo request content.
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Upstream service unavailable: {type(exc).__name__}",
        ) from exc


@router.post(
    "/jobs",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=ResponseJobCreated,
    response_model_exclude_none=True,
    responses={
        **_ERRORS,
        200: {
            "model": ResponseJobCreated,
            "description": "No new replies required; all reviews already have replies",
        },
    },
)
async def create_response_job(
    body: ResponseJobCreate,
    background_tasks: BackgroundTasks,
    session: DbSession,
    runtime: Runtime,
) -> ResponseJobCreated | JSONResponse:
    """Generate replies for a completed review-intelligence job, reusing its stored analysis.

    Reviews whose reply is already Approved, Published, or reused with an existing successful
    reply are skipped. If no reviews remain, returns 200 OK as a graceful no-op.
    """
    with _map_errors():
        job_id, accepted, skipped = await enqueue_response_job(
            background_tasks, session, runtime, body.review_intelligence_job_id
        )
    if job_id is None:
        payload = ResponseJobCreated(
            job_id=None,
            accepted=0,
            skipped_published=skipped,
            message="All reviews already have AI responses; no new replies were required.",
        )
        return JSONResponse(
            status_code=status.HTTP_200_OK,
            content=payload.model_dump(mode="json", exclude_none=True),
        )
    return ResponseJobCreated(job_id=job_id, accepted=accepted, skipped_published=skipped)


_TEMPLATE_PATH = (
    Path(__file__).resolve().parents[2] / "data" / "samples" / "response_sample_input.xlsx"
)


@router.get(
    "/template",
    responses={200: {"content": {_EXCEL_MEDIA_TYPE: {}}}},
    response_class=FileResponse,
)
def download_template() -> FileResponse:
    """Download the sample raw-review Excel template for Agent 4 uploads."""
    if not _TEMPLATE_PATH.exists():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Sample template not found"
        )
    return FileResponse(
        path=_TEMPLATE_PATH,
        media_type=_EXCEL_MEDIA_TYPE,
        filename="response_sample_input.xlsx",
    )


@router.post(
    "/uploads",
    status_code=status.HTTP_201_CREATED,
    response_model=ResponseUploadCreated,
    responses={
        413: {"description": "Excel file exceeds 5 MB limit"},
        415: {"description": "Only .xlsx files are supported"},
        422: {"description": "Invalid workbook format or missing required columns"},
    },
)
async def upload_response_workbook(
    settings: Annotated[Settings, Depends(get_settings)],
    session: DbSession,
    file: Annotated[UploadFile, File(...)],
) -> ResponseUploadCreated:
    """Upload a `.xlsx` file, detect Agent 3 export vs raw reviews, and validate rows."""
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

    with _map_errors():
        return await run_in_threadpool(
            inspect_response_upload,
            content,
            safe_filename,
            max_rows=settings.max_upload_rows,
            session=session,
        )


@router.post(
    "/uploads/{upload_id}/start",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=ResponseUploadStartResponse,
    responses=_ERRORS,
)
async def start_uploaded_response_job(
    upload_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
    runtime: Runtime,
    graph: Annotated[ReviewIntelligenceGraph | None, Depends(get_optional_graph)],
    base_catalog: Annotated[AttributeCatalog, Depends(get_base_catalog)],
    body: ResponseUploadStartRequest | None = None,
) -> ResponseUploadStartResponse:
    """Start Case A (`view` or `replies`) or Case B (Agent 3 only, or Agent 3 -> Agent 4)."""
    options = body or ResponseUploadStartRequest()
    with _map_errors():
        return await start_response_upload(
            upload_id,
            background_tasks,
            session,
            settings,
            runtime,
            graph,
            base_catalog,
            mode=options.mode,
            auto_generate_replies=options.auto_generate_replies,
            demo=options.demo,
        )


@router.get(
    "/uploads/{upload_id}",
    response_model=ResponseUploadStatusResponse,
    responses=_ERRORS,
)
def get_upload_status(
    upload_id: uuid.UUID,
    session: DbSession,
) -> ResponseUploadStatusResponse:
    """Poll orchestration status (and `response_job_id` once ready) for an uploaded workbook."""
    with _map_errors():
        return get_response_upload_status(session, upload_id)


@router.get("/jobs/{job_id}", response_model=JobStatusResponse, responses=_ERRORS)
def get_job(job_id: uuid.UUID, session: DbSession) -> JobStatusResponse:
    """Status and counters of an Agent 4 job."""
    with _map_errors():
        return JobStatusResponse.from_job(get_response_job(session, job_id))


@router.get("/jobs/{job_id}/results", response_model=ResponseJobResults, responses=_ERRORS)
def get_job_results(job_id: uuid.UUID, session: DbSession) -> ResponseJobResults:
    """Per-review responses (current approval/publishing state) of a completed job."""
    with _map_errors():
        return get_response_job_results(session, job_id)


@router.get(
    "/jobs/{job_id}/excel",
    responses={**_ERRORS, 200: {"content": {_EXCEL_MEDIA_TYPE: {}}}},
    response_class=Response,
)
def download_job_excel(job_id: uuid.UUID, session: DbSession) -> Response:
    """PDF Agent 4 output workbook (Review Responses + Review Notes)."""
    with _map_errors():
        content = get_response_job_excel(session, job_id)
    return Response(
        content=content,
        media_type=_EXCEL_MEDIA_TYPE,
        headers={"Content-Disposition": f'attachment; filename="responses_{job_id}.xlsx"'},
    )


@router.get("/responses", response_model=list[ResponseItem])
def list_items(
    session: DbSession,
    approval_status: ApprovalStatus | None = None,
    job_id: uuid.UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[ResponseItem]:
    """Approval queue: filter by `approval_status=Pending` (and optionally a job)."""
    return list_response_items(
        session, approval_status=approval_status, job_id=job_id, limit=limit, offset=offset
    )


@router.get("/responses/{response_id}", response_model=ResponseItem, responses=_ERRORS)
def get_item(response_id: uuid.UUID, session: DbSession) -> ResponseItem:
    with _map_errors():
        return get_response_item(session, response_id)


@router.get(
    "/responses/{response_id}/history",
    response_model=list[ResponseItem],
    responses=_ERRORS,
)
def get_item_history(response_id: uuid.UUID, session: DbSession) -> list[ResponseItem]:
    """All versions for the same review, newest version first."""
    with _map_errors():
        return get_response_history(session, response_id)


@router.post(
    "/responses/{response_id}/regenerate",
    response_model=ResponseItem,
    responses=_ERRORS,
)
async def regenerate(
    response_id: uuid.UUID, session: DbSession, runtime: Runtime
) -> ResponseItem:
    """Explicitly regenerate a non-Approved, non-Published current response."""
    with _map_errors():
        return await regenerate_response(session, runtime, response_id)


@router.post("/responses/{response_id}/approve", response_model=ResponseItem, responses=_ERRORS)
async def approve(response_id: uuid.UUID, session: DbSession, runtime: Runtime) -> ResponseItem:
    """Pending -> Approved (also for Flagged replies: this is the human sign-off)."""
    with _map_errors():
        return await approve_response(session, runtime, response_id)


@router.post("/responses/{response_id}/reject", response_model=ResponseItem, responses=_ERRORS)
async def reject(
    response_id: uuid.UUID,
    session: DbSession,
    runtime: Runtime,
    body: ResponseReject | None = None,
) -> ResponseItem:
    """Pending or unpublished Approved -> Rejected; the reply leaves uniqueness history."""
    with _map_errors():
        return await reject_response(
            session, runtime, response_id, body.reason if body else None
        )


@router.patch("/responses/{response_id}", response_model=ResponseItem, responses=_ERRORS)
async def edit(
    response_id: uuid.UUID, body: ResponseEdit, session: DbSession, runtime: Runtime
) -> ResponseItem:
    """Replace the reply text; guardrail rules and uniqueness are re-checked and the reply
    returns to Pending, so it needs an explicit approval."""
    with _map_errors():
        return await edit_response(session, runtime, response_id, body.generated_response)


@router.post("/responses/{response_id}/publish", response_model=ResponseItem, responses=_ERRORS)
async def publish(response_id: uuid.UUID, session: DbSession, runtime: Runtime) -> ResponseItem:
    """Publish an Approved reply through the **Mock** GBP publisher (nothing reaches Google).

    A publish failure is returned as `publishing_status=Failed` with `error_details`.
    """
    with _map_errors():
        return await publish_response(session, runtime, response_id)


@router.get("/brand-voices/{brand_name}", response_model=BrandVoice, responses=_ERRORS)
def get_brand_voice(brand_name: str, session: DbSession) -> BrandVoice:
    with _map_errors():
        return read_brand_voice(session, brand_name)


@router.put("/brand-voices", response_model=BrandVoice)
async def put_brand_voice(voice: BrandVoice, session: DbSession) -> BrandVoice:
    """Create or replace a brand's voice (tone, guidelines, templates, thresholds)."""
    return await run_in_threadpool(save_brand_voice, session, voice)


@router.get("/gbp/locations", response_model=GBPLocations)
def list_gbp_locations(
    source: Annotated[MockGBPReviewSource, Depends(get_review_source)],
) -> GBPLocations:
    """Locations offered by the **Mock** GBP review source (no Google API call)."""
    return GBPLocations(location_ids=source.location_ids)


@router.post(
    "/gbp/import",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=JobCreated,
    responses={
        404: {"description": "Unknown GBP location"},
        422: {"description": "Invalid or duplicate GBP review data"},
        503: {"description": "Gemini or the Mock GBP source is not configured"},
    },
)
async def import_gbp_reviews(
    body: GBPImportRequest,
    background_tasks: BackgroundTasks,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
    graph: Annotated[ReviewIntelligenceGraph, Depends(get_graph)],
    base_catalog: Annotated[AttributeCatalog, Depends(get_base_catalog)],
    source: Annotated[MockGBPReviewSource, Depends(get_review_source)],
) -> JobCreated:
    """Import reviews from the **Mock** GBP source and start the review-intelligence analysis.

    When it completes, call `POST /response/jobs` with the returned job id to generate replies.
    """
    with _map_errors():
        reviews = await source.fetch_reviews(body.location_ids)
    if not reviews:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="The selected GBP locations have no reviews",
        )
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
        "mock_gbp",
    )
    return JobCreated(job_id=job_id, accepted=len(reviews), row_errors=[])
