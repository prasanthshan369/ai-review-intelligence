import uuid
from datetime import date, datetime
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field

from api.db.models import Job, JobStatus
from api.services.demo import is_demo_input
from core.schemas.attributes import AttributeDefinition
from core.schemas.excel_rows import RowError
from core.schemas.output import BatchAnalysisResponse
from core.schemas.response import MAX_RESPONSE_CHARS, ResponseOutput
from core.schemas.review import ReviewInput


class UploadSummary(BaseModel):
    """Deduplication and processing breakdown for an uploaded review batch."""

    model_config = ConfigDict(extra="forbid")

    total_reviews: int = Field(..., ge=0)
    new_reviews: int = Field(..., ge=0)
    already_processed: int = Field(..., ge=0)
    updated_reviews: int = Field(..., ge=0)
    failed_reviews: int = Field(..., ge=0)
    reviews_sent_to_gemini: int = Field(..., ge=0)


class JobCreated(BaseModel):
    """Response payload returned when an Agent 3 batch job is accepted."""

    model_config = ConfigDict(extra="forbid")

    job_id: uuid.UUID
    accepted: int = Field(..., ge=0)
    row_errors: list[RowError] = Field(default_factory=list)
    summary: UploadSummary | None = None


class JobStatusResponse(BaseModel):
    """Status and progress counters for a persisted processing job."""

    model_config = ConfigDict(extra="forbid")

    job_id: uuid.UUID
    type: str
    status: JobStatus
    total: int = Field(..., ge=0)
    succeeded: int = Field(..., ge=0)
    failed: int = Field(..., ge=0)
    error: str | None = None
    created_at: datetime
    finished_at: datetime | None = None
    input_filename: str | None = None
    # True for "Try with sample data" jobs: simulated AI results, no live model.
    is_demo: bool = False

    @classmethod
    def from_job(cls, job: Job) -> Self:
        """Build `JobStatusResponse` from an ORM `Job` entity."""
        return cls(
            job_id=job.id,
            type=job.type,
            status=JobStatus(job.status),
            total=job.total,
            succeeded=job.succeeded,
            failed=job.failed,
            error=job.error,
            created_at=job.created_at,
            finished_at=job.finished_at,
            input_filename=job.input_filename,
            is_demo=is_demo_input(job.input_filename),
        )


class AttributeCreate(BaseModel):
    """Request payload to add a custom attribute for a brand and category."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    attribute_id: str = Field(..., min_length=1, max_length=128)
    name: str = Field(..., min_length=1, max_length=255)
    category: str = Field(..., min_length=1, max_length=255)
    parent_id: str | None = Field(default=None, min_length=1, max_length=128)

    def to_definition(self) -> AttributeDefinition:
        """Convert into a domain `AttributeDefinition`."""
        return AttributeDefinition(
            attribute_id=self.attribute_id,
            name=self.name,
            category=self.category,
            parent_id=self.parent_id,
        )


class BrandAttributeItem(AttributeDefinition):
    """Attribute definition annotated with whether it is custom to the queried brand."""

    is_custom: bool


class ReviewContext(BaseModel):
    """Lightweight original review metadata paired with completed Agent 3 results."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    review_id: str = Field(..., min_length=1)
    business_name: str = Field(..., min_length=1)
    star_rating: int = Field(..., ge=1, le=5)
    review_text: str = Field(..., min_length=1)
    reviewer_name: str | None = None
    review_date: date | None = None

    @classmethod
    def from_review_input(cls, review: ReviewInput) -> Self:
        """Project a `ReviewInput` into `ReviewContext`."""
        return cls(
            review_id=review.review_id,
            business_name=review.business_name,
            star_rating=review.star_rating,
            review_text=review.review_text,
            reviewer_name=review.reviewer_name,
            review_date=review.review_date,
        )


class JobResultsResponse(BatchAnalysisResponse):
    """Completed Agent 3 batch output including per-review context metadata."""

    reviews: list[ReviewContext] = Field(default_factory=list)
    # PDF A.6: configured attributes each review did not mention (no sentiment assumed).
    not_mentioned_attributes: dict[str, list[str]] = Field(default_factory=dict)


class HealthResponse(BaseModel):
    """Service and database readiness payload."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["ok"] = "ok"
    database: Literal["ok", "error"]


class PasscodeVerifyRequest(BaseModel):
    """Shared demo passcode submission."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    passcode: str = Field(..., min_length=1, max_length=256)


class TokenResponse(BaseModel):
    """Signed JWT issued after verifying the shared demo passcode."""

    model_config = ConfigDict(extra="forbid")

    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int = Field(..., ge=1)
    expires_at: datetime


class AuthSessionResponse(BaseModel):
    """Authenticated session metadata."""

    model_config = ConfigDict(extra="forbid")

    authenticated: Literal[True] = True
    expires_at: datetime



class ResponseJobCreate(BaseModel):
    """Start Agent 4 on the reviews of a completed Agent 3 job (reusing its stored analysis)."""

    model_config = ConfigDict(extra="forbid")

    review_intelligence_job_id: uuid.UUID


class ResponseJobCreated(BaseModel):
    """Accepted Agent 4 job, or a no-op when all reviews already have protected/reusable replies."""

    model_config = ConfigDict(extra="forbid")

    job_id: uuid.UUID | None = None
    accepted: int = Field(..., ge=0)
    skipped_published: list[str] = Field(default_factory=list)
    message: str | None = None


class ResponseItem(ResponseOutput):
    """One stored Agent 4 response with its row id (approval actions) and review context."""

    id: uuid.UUID
    review: ReviewContext
    version: int = 1
    is_current: bool = True
    superseded_at: datetime | None = None
    superseded_by_id: uuid.UUID | None = None
    created_at: datetime | None = None
    job_disposition: str | None = None

    @classmethod
    def build(
        cls,
        row_id: uuid.UUID,
        output: ResponseOutput,
        review: ReviewInput,
        *,
        version: int = 1,
        is_current: bool = True,
        superseded_at: datetime | None = None,
        superseded_by_id: uuid.UUID | None = None,
        created_at: datetime | None = None,
        job_disposition: str | None = None,
    ) -> Self:
        return cls.model_validate(
            {
                **output.model_dump(),
                "id": row_id,
                "review": ReviewContext.from_review_input(review),
                "version": version,
                "is_current": is_current,
                "superseded_at": superseded_at,
                "superseded_by_id": superseded_by_id,
                "created_at": created_at,
                "job_disposition": job_disposition,
            }
        )


class ResponseJobResults(BaseModel):
    """Completed Agent 4 job: per-review responses plus the bulk summary counts."""

    model_config = ConfigDict(extra="forbid")

    results: list[ResponseItem]
    total: int = Field(..., ge=0)
    succeeded: int = Field(..., ge=0)
    failed: int = Field(..., ge=0)
    flagged: int = Field(..., ge=0)
    approval_required: int = Field(..., ge=0)
    auto_approved: int = Field(..., ge=0)
    low_uniqueness: int = Field(..., ge=0)


class GBPImportRequest(BaseModel):
    """GBP location ids to import reviews from (Mock GBP source)."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    location_ids: list[str] = Field(..., min_length=1, max_length=50)


class GBPLocations(BaseModel):
    """Locations available from the Mock GBP review source."""

    model_config = ConfigDict(extra="forbid")

    location_ids: list[str]
    source: Literal["mock"] = "mock"


class ResponseReject(BaseModel):
    """Optional reason recorded with a rejection."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    reason: str | None = Field(default=None, max_length=1000)


class ResponseEdit(BaseModel):
    """Human-edited reply text; it returns to Pending and needs explicit approval."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    generated_response: str = Field(..., min_length=1, max_length=MAX_RESPONSE_CHARS)


class ResponseUploadCreated(BaseModel):
    """Result of uploading and inspecting an Excel workbook for Agent 4."""

    model_config = ConfigDict(extra="forbid")

    upload_id: uuid.UUID
    detected_kind: Literal["agent3_export", "raw_reviews"]
    format_version: str | None = None
    review_count: int = Field(..., ge=0)
    valid_count: int = Field(..., ge=0)
    row_errors: list[RowError] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    summary: UploadSummary | None = None


class ResponseUploadStartRequest(BaseModel):
    """Options when starting a validated upload: Case A mode or Case B auto-chaining."""

    model_config = ConfigDict(extra="forbid")

    mode: Literal["view", "replies"] = "replies"
    auto_generate_replies: bool = False
    demo: bool = False


class ResponseUploadStartResponse(BaseModel):
    """Accepted job reference(s) after starting a validated Agent 4 upload."""

    model_config = ConfigDict(extra="forbid")

    upload_id: uuid.UUID
    detected_kind: Literal["agent3_export", "raw_reviews"]
    review_intelligence_job_id: uuid.UUID | None = None
    response_job_id: uuid.UUID | None = None


class ResponseUploadStatusResponse(BaseModel):
    """Live orchestration status for a two-step Agent 4 upload."""

    model_config = ConfigDict(extra="forbid")

    upload_id: uuid.UUID
    detected_kind: Literal["agent3_export", "raw_reviews"]
    status: Literal["ready", "analyzing", "generating", "completed", "failed"]
    review_intelligence_job_id: uuid.UUID | None = None
    response_job_id: uuid.UUID | None = None
    error: str | None = None
    warnings: list[str] = Field(default_factory=list)

