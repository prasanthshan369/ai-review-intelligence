import uuid
from datetime import date, datetime
from enum import StrEnum

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class JobStatus(StrEnum):
    """Lifecycle states for persisted processing jobs."""

    pending = "pending"
    running = "running"
    completed = "completed"
    failed = "failed"


class Base(DeclarativeBase):
    """Base declarative class for all ORM models."""


class TimestampMixin:
    """Reusable UTC creation and update timestamps populated by PostgreSQL."""

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class Brand(TimestampMixin, Base):
    """Customer brand owning stores and custom attributes."""

    __tablename__ = "brands"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)

    stores: Mapped[list["Store"]] = relationship(
        back_populates="brand",
        cascade="all, delete-orphan",
    )
    brand_attributes: Mapped[list["BrandAttribute"]] = relationship(
        back_populates="brand",
        cascade="all, delete-orphan",
    )


class Store(TimestampMixin, Base):
    """Store / business location belonging to a brand."""

    __tablename__ = "stores"
    __table_args__ = (
        UniqueConstraint("brand_id", "business_name", name="uq_stores_brand_business_name"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    brand_id: Mapped[int] = mapped_column(
        ForeignKey("brands.id", ondelete="CASCADE"),
        nullable=False,
    )
    business_name: Mapped[str] = mapped_column(String(255), nullable=False)
    business_category: Mapped[str] = mapped_column(String(255), nullable=False)
    gbp_location_id: Mapped[str | None] = mapped_column(String(255), nullable=True)

    brand: Mapped[Brand] = relationship(back_populates="stores")
    reviews: Mapped[list["Review"]] = relationship(
        back_populates="store",
        cascade="all, delete-orphan",
    )


class BrandAttribute(TimestampMixin, Base):
    """Custom trackable attribute configured for a brand and category."""

    __tablename__ = "brand_attributes"
    __table_args__ = (
        UniqueConstraint(
            "brand_id",
            "category",
            "attribute_id",
            name="uq_brand_attributes_brand_cat_attr",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    brand_id: Mapped[int] = mapped_column(
        ForeignKey("brands.id", ondelete="CASCADE"),
        nullable=False,
    )
    attribute_id: Mapped[str] = mapped_column(String(128), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    category: Mapped[str] = mapped_column(String(255), nullable=False)
    parent_id: Mapped[str | None] = mapped_column(String(128), nullable=True)

    brand: Mapped[Brand] = relationship(back_populates="brand_attributes")


class Job(TimestampMixin, Base):
    """Batch processing job tracking progress and final counts."""

    __tablename__ = "jobs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'running', 'completed', 'failed')",
            name="ck_jobs_status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    type: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=JobStatus.pending.value,
        server_default=JobStatus.pending.value,
    )
    total: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    succeeded: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    failed: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    input_filename: Mapped[str] = mapped_column(String(512), nullable=False)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Review(TimestampMixin, Base):
    """Normalized customer review persisted for Agent 3/4 workflows."""

    __tablename__ = "reviews"
    __table_args__ = (
        UniqueConstraint(
            "location_key",
            "external_review_id",
            name="uq_reviews_location_external_id",
        ),
        UniqueConstraint("content_fingerprint", name="uq_reviews_content_fingerprint"),
    )

    review_id: Mapped[str] = mapped_column(Text, primary_key=True)
    store_id: Mapped[int] = mapped_column(
        ForeignKey("stores.id", ondelete="CASCADE"),
        nullable=False,
    )
    external_review_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    location_key: Mapped[str] = mapped_column(String(512), nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    content_fingerprint: Mapped[str | None] = mapped_column(String(64), nullable=True)
    review_text: Mapped[str] = mapped_column(Text, nullable=False)
    star_rating: Mapped[int] = mapped_column(Integer, nullable=False)
    reviewer_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    review_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    business_description: Mapped[str | None] = mapped_column(Text, nullable=True)

    store: Mapped[Store] = relationship(back_populates="reviews")
    analysis: Mapped["ReviewAnalysisRecord | None"] = relationship(
        back_populates="review",
        cascade="all, delete-orphan",
        uselist=False,
    )
    attribute_sentiments: Mapped[list["AttributeSentimentRecord"]] = relationship(
        back_populates="review",
        cascade="all, delete-orphan",
    )


class JobReview(Base):
    """Association between a batch job and its reviews (new, updated, or reused)."""

    __tablename__ = "job_reviews"
    __table_args__ = (
        CheckConstraint(
            "disposition IN ('new', 'updated', 'reused', 'failed')",
            name="ck_job_reviews_disposition",
        ),
    )

    job_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("jobs.id", ondelete="CASCADE"),
        primary_key=True,
    )
    review_id: Mapped[str] = mapped_column(
        ForeignKey("reviews.review_id", ondelete="CASCADE"),
        primary_key=True,
        index=True,
    )
    disposition: Mapped[str] = mapped_column(String(32), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )


class ReviewAnalysisRecord(TimestampMixin, Base):
    """Persisted Agent 3 review-level result (including failed row metadata)."""

    __tablename__ = "review_analyses"

    review_id: Mapped[str] = mapped_column(
        ForeignKey("reviews.review_id", ondelete="CASCADE"),
        primary_key=True,
    )
    job_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("jobs.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    overall_sentiment: Mapped[str | None] = mapped_column(String(32), nullable=True)
    overall_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    customer_experience: Mapped[str] = mapped_column(
        Text, nullable=False, default="", server_default=""
    )
    key_topics: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )
    positive_aspects: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )
    negative_aspects: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )
    complaint_categories: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )
    recommended_improvement_areas: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )
    evidence_issues: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )
    customer_intent: Mapped[str] = mapped_column(
        Text, nullable=False, default="", server_default=""
    )
    ai_analysis: Mapped[str] = mapped_column(
        Text, nullable=False, default="", server_default=""
    )
    processed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    review: Mapped[Review] = relationship(back_populates="analysis")


class AttributeSentimentRecord(TimestampMixin, Base):
    """Persisted Agent 3 attribute-level sentiment row with batch importance."""

    __tablename__ = "attribute_sentiments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    review_id: Mapped[str] = mapped_column(
        ForeignKey("reviews.review_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    attribute_id: Mapped[str] = mapped_column(String(128), nullable=False)
    attribute: Mapped[str] = mapped_column(String(255), nullable=False)
    parent_attribute: Mapped[str | None] = mapped_column(String(255), nullable=True)
    attribute_category: Mapped[str] = mapped_column(String(255), nullable=False)
    sentiment: Mapped[str] = mapped_column(String(32), nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    customer_feedback: Mapped[str] = mapped_column(Text, nullable=False)
    evidence: Mapped[str] = mapped_column(Text, nullable=False)
    recommended_improvement_area: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_new: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    importance: Mapped[float] = mapped_column(
        Float, nullable=False, default=0.0, server_default="0.0"
    )

    review: Mapped[Review] = relationship(back_populates="attribute_sentiments")



class BrandVoiceRecord(TimestampMixin, Base):
    """Agent 4 brand voice (tone, guidelines, templates, thresholds) stored as validated JSON."""

    __tablename__ = "brand_voices"

    brand_id: Mapped[int] = mapped_column(
        ForeignKey("brands.id", ondelete="CASCADE"),
        primary_key=True,
    )
    # BrandVoice fields except brand_name (the brand row owns the name).
    config: Mapped[dict[str, object]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default="{}"
    )


class ResponseRecord(TimestampMixin, Base):
    """Persisted Agent 4 result for one review (versioned; one `is_current` row per review)."""

    __tablename__ = "responses"
    __table_args__ = (
        CheckConstraint("status IN ('Success', 'Failed')", name="ck_responses_status"),
        CheckConstraint(
            "approval_status IN ('Pending', 'Approved', 'Rejected')",
            name="ck_responses_approval_status",
        ),
        CheckConstraint(
            "publishing_status IN ('Pending', 'Published', 'Failed')",
            name="ck_responses_publishing_status",
        ),
        Index(
            "uq_responses_current_review",
            "review_id",
            unique=True,
            postgresql_where=text("is_current = true"),
            sqlite_where=text("is_current = 1"),
        ),
    )

    # For Success rows this is also the Qdrant point id of the stored reply.
    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    review_id: Mapped[str] = mapped_column(
        ForeignKey("reviews.review_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    job_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("jobs.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    version: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default="1"
    )
    is_current: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true", index=True
    )
    superseded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    superseded_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("responses.id", ondelete="SET NULL"),
        nullable=True,
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    review_sentiment: Mapped[str | None] = mapped_column(String(32), nullable=True)
    generated_response: Mapped[str | None] = mapped_column(Text, nullable=True)
    response_language: Mapped[str | None] = mapped_column(String(64), nullable=True)
    uniqueness_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    # Full GeneratedReply / UniquenessResult, kept so the domain object round-trips.
    reply: Mapped[dict[str, object] | None] = mapped_column(JSONB, nullable=True)
    uniqueness: Mapped[dict[str, object] | None] = mapped_column(JSONB, nullable=True)
    store_check_skipped: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    guardrail_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    guardrail_findings: Mapped[list[dict[str, object]]] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )
    approval_required: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    manual_review_reasons: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )
    approval_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="Pending", server_default="Pending", index=True
    )
    auto_approved: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    low_uniqueness: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    publishing_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="Pending", server_default="Pending"
    )
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    published_reply_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    error_details: Mapped[str | None] = mapped_column(Text, nullable=True)
    edited: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    processed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class JobResponse(Base):
    """Association between an Agent 4 job and its responses (generated, reused, or skipped)."""

    __tablename__ = "job_responses"
    __table_args__ = (
        CheckConstraint(
            "disposition IN ('generated', 'reused', 'skipped_protected', 'failed')",
            name="ck_job_responses_disposition",
        ),
    )

    job_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("jobs.id", ondelete="CASCADE"),
        primary_key=True,
    )
    response_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("responses.id", ondelete="CASCADE"),
        primary_key=True,
        index=True,
    )
    disposition: Mapped[str] = mapped_column(String(32), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
