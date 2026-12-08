"""Pydantic contracts for the Review Response Intelligence Agent (PDF Agent 4)."""

from datetime import datetime
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from core.schemas.enums import (
    ApprovalStatus,
    GuardrailCategory,
    GuardrailStatus,
    PublishingStatus,
    RowStatus,
    Sentiment,
)
from core.schemas.output import Agent3Output
from core.schemas.review import ReviewInput

# Upper bound kept in line with GBP's documented 4096-character reply limit (not live-verified).
MAX_RESPONSE_CHARS = 4096
# Prior replies quoted in the generation prompt are capped to keep the prompt small.
MAX_CONTEXT_EXAMPLE_CHARS = 500

_STRICT = ConfigDict(extra="forbid", str_strip_whitespace=True)
_ContextText = Annotated[str, Field(min_length=1, max_length=MAX_CONTEXT_EXAMPLE_CHARS)]


class BrandVoice(BaseModel):
    """Brand communication guidelines, templates and language preference (PDF FR 10-11, D)."""

    model_config = _STRICT

    brand_name: str = Field(..., min_length=1)
    tone: str = Field(default="warm and professional", min_length=1)
    communication_guidelines: str | None = None
    # Templates are style guidance for the LLM, never sent verbatim: the PDF rejects
    # random template selection as a uniqueness strategy.
    response_templates: list[str] = Field(default_factory=list)
    preferred_vocabulary: list[str] = Field(default_factory=list)
    avoid_phrases: list[str] = Field(default_factory=list)
    # None means reply in the review's own language (PDF FR 9).
    preferred_language: str | None = None
    # Per-brand overrides; None falls back to the global RESPONSE_* setting.
    similarity_threshold: float | None = Field(default=None, gt=0.0, le=1.0)
    auto_approve_positive: bool | None = None

    def resolve_similarity_threshold(self, default: float) -> float:
        """Return this brand's threshold, or `default` (RESPONSE_SIMILARITY_THRESHOLD)."""
        return default if self.similarity_threshold is None else self.similarity_threshold

    def resolve_auto_approve_positive(self, default: bool) -> bool:
        """Return this brand's auto-approve flag, or `default` (RESPONSE_AUTO_APPROVE_POSITIVE)."""
        return default if self.auto_approve_positive is None else self.auto_approve_positive


class ResponseRequest(BaseModel):
    """Agent 4 input for one review: the original review, its Agent 3 analysis and brand voice."""

    model_config = _STRICT

    review: ReviewInput
    # A Failed analysis is accepted here; the context node fails the row explicitly (M6).
    analysis: Agent3Output
    brand_voice: BrandVoice

    @model_validator(mode="after")
    def _validate_consistency(self) -> Self:
        if self.review.review_id != self.analysis.review_id:
            raise ValueError("review.review_id must match analysis.review_id")
        if self.review.brand_name != self.brand_voice.brand_name:
            raise ValueError("brand_voice.brand_name must match review.brand_name")
        return self


class GeneratedReply(BaseModel):
    """Structured LLM generation output, following the PDF section D prompt OUTPUT list."""

    model_config = _STRICT

    generated_response: str = Field(..., min_length=1, max_length=MAX_RESPONSE_CHARS)
    response_language: str = Field(..., min_length=1)
    contextual_relevance: float = Field(..., ge=0.0, le=1.0)
    approval_required: bool
    manual_review_reason: str | None = None

    @model_validator(mode="after")
    def _validate_manual_review_reason(self) -> Self:
        if self.approval_required and not self.manual_review_reason:
            raise ValueError("manual_review_reason is required when approval_required is true")
        return self


class GuardrailFinding(BaseModel):
    """One guardrail violation, raised either by a regex rule or by the LLM judge."""

    model_config = _STRICT

    source: Literal["rule", "llm"]
    category: GuardrailCategory
    reason: str = Field(..., min_length=1)


class LLMJudgeResult(BaseModel):
    """Structured output of the optional LLM guardrail judge."""

    model_config = _STRICT

    passed: bool
    findings: list[GuardrailFinding] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate_findings(self) -> Self:
        if self.passed == bool(self.findings):
            raise ValueError("passed must be true exactly when findings is empty")
        return self


class GuardrailOutcome(BaseModel):
    """Combined result of review-side rules, reply-side rules and the optional LLM judge."""

    model_config = _STRICT

    status: GuardrailStatus
    findings: list[GuardrailFinding] = Field(default_factory=list)
    approval_required: bool
    manual_review_reasons: list[str] = Field(default_factory=list)
    # Reply-side findings that regenerating the reply can remove (subset of `findings`).
    fixable_findings: list[GuardrailFinding] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate_consistency(self) -> Self:
        if (self.status == GuardrailStatus.Flagged) != bool(self.findings):
            raise ValueError("status must be Flagged exactly when findings exist")
        # PDF C: flagged responses always go to human approval.
        if self.status == GuardrailStatus.Flagged and not self.approval_required:
            raise ValueError("a Flagged outcome must require approval")
        if self.approval_required and not self.manual_review_reasons:
            raise ValueError("manual_review_reasons is required when approval_required is true")
        if any(finding not in self.findings for finding in self.fixable_findings):
            raise ValueError("fixable_findings must be a subset of findings")
        return self


class ApprovalDecision(BaseModel):
    """Whether a response needs human approval, is auto-approved, or waits as routine Pending."""

    model_config = _STRICT

    approval_required: bool
    auto_approved: bool
    reasons: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate_decision(self) -> Self:
        if self.approval_required and self.auto_approved:
            raise ValueError("a response cannot both require approval and be auto-approved")
        if self.approval_required and not self.reasons:
            raise ValueError("reasons are required when approval_required is true")
        return self


class ResponseContext(BaseModel):
    """Everything the reply generator needs for one review (PDF D prompt INPUT)."""

    model_config = _STRICT

    review: ReviewInput
    brand_voice: BrandVoice
    # Agent 3 fields, reused as-is: Agent 4 makes no second analysis call.
    sentiment: Sentiment
    customer_experience: str = Field(..., min_length=1)
    positive_aspects: list[str] = Field(default_factory=list)
    negative_aspects: list[str] = Field(default_factory=list)
    key_topics: list[str] = Field(default_factory=list)
    complaint_categories: list[str] = Field(default_factory=list)
    customer_intent: str = Field(..., min_length=1)
    # None: reply in the review's own language and script.
    target_language: str | None = None
    refund_requested: bool = False
    review_findings: list[GuardrailFinding] = Field(default_factory=list)
    # Brand replies to similar reviews, shown so the generator avoids repeating them.
    previous_responses: list[_ContextText] = Field(default_factory=list)
    # Approved replies, shown as style reference only, never to copy.
    approved_examples: list[_ContextText] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate_brand(self) -> Self:
        if self.review.brand_name != self.brand_voice.brand_name:
            raise ValueError("brand_voice.brand_name must match review.brand_name")
        return self


class UniquenessResult(BaseModel):
    """Embedding-similarity outcome against brand-scoped history (M1)."""

    model_config = _STRICT

    # Similarities are cosine scores clamped to [0, 1]; negative cosine counts as dissimilar.
    max_similarity: float = Field(..., ge=0.0, le=1.0)
    store_max_similarity: float = Field(..., ge=0.0, le=1.0)
    uniqueness_score: float = Field(..., ge=0.0, le=1.0)
    threshold: float = Field(..., gt=0.0, le=1.0)
    most_similar_response_id: str | None = None

    @model_validator(mode="after")
    def _validate_scores(self) -> Self:
        # Store history is a subset of brand history, so its maximum cannot be higher.
        if self.store_max_similarity > self.max_similarity:
            raise ValueError("store_max_similarity cannot exceed brand-level max_similarity")
        if self.uniqueness_score != round(1.0 - self.max_similarity, 4):
            raise ValueError("uniqueness_score must equal round(1 - max_similarity, 4)")
        return self

    @property
    def is_unique(self) -> bool:
        """PDF B.5: regenerate only when similarity exceeds the threshold."""
        return self.max_similarity <= self.threshold


class UniquenessCheck(BaseModel):
    """One draft's uniqueness outcome across brand, store and batch scopes."""

    model_config = _STRICT

    result: UniquenessResult
    # Kept so the accepted draft is stored without a second embedding call.
    vector: list[float] = Field(..., min_length=1)
    # Text of the closest prior reply, quoted in regeneration feedback.
    most_similar_text: str | None = None
    generic_phrases: list[str] = Field(default_factory=list)
    # True when the review has no GBP Location ID; store_max_similarity is then 0.0.
    store_check_skipped: bool = False

    @property
    def needs_regeneration(self) -> bool:
        """PDF B.5 (similarity above threshold) or B.7 (generic phrasing)."""
        return not self.result.is_unique or bool(self.generic_phrases)


class StoredResponse(BaseModel):
    """Qdrant payload for one generated response, stored at generation time."""

    model_config = _STRICT

    # Agent 4 generates this UUID; it is also the Qdrant point ID.
    response_id: UUID
    review_id: str = Field(..., min_length=1)
    brand_name: str = Field(..., min_length=1)
    business_name: str = Field(..., min_length=1)
    # Store identity for store-level filtering; optional because the PDF input allows it blank.
    gbp_location_id: str | None = None
    approval_status: ApprovalStatus
    generated_response: str = Field(..., min_length=1, max_length=MAX_RESPONSE_CHARS)
    response_language: str = Field(..., min_length=1)
    created_at: AwareDatetime


class SimilarityHit(BaseModel):
    """One stored response matched by vector search, with its clamped cosine similarity."""

    model_config = _STRICT

    response: StoredResponse
    similarity: float = Field(..., ge=0.0, le=1.0)


class AttemptRecord(BaseModel):
    """One generate-and-evaluate attempt inside the Agent 4 graph."""

    model_config = _STRICT

    attempt: int = Field(..., ge=1)
    reply: GeneratedReply
    uniqueness: UniquenessCheck
    # Rule, script and (when it ran) judge findings on this reply; all are regeneration-fixable.
    reply_findings: list[GuardrailFinding] = Field(default_factory=list)
    judge_error: str | None = None

    @property
    def needs_regeneration(self) -> bool:
        return self.uniqueness.needs_regeneration or bool(self.reply_findings)


class ResponseOutput(BaseModel):
    """Full Agent 4 result for one review; carries every PDF Agent 4 output Excel column."""

    model_config = _STRICT

    review_id: str = Field(..., min_length=1)
    business_name: str = Field(..., min_length=1)
    review_sentiment: Sentiment | None = None
    status: RowStatus
    # Same UUID as the Qdrant point id of the stored reply.
    response_id: UUID | None = None
    reply: GeneratedReply | None = None
    uniqueness: UniquenessResult | None = None
    # True when the review had no GBP Location ID, so no store-level history was checked.
    store_check_skipped: bool = False
    attempts: int = Field(default=0, ge=0)
    guardrail_status: GuardrailStatus | None = None
    guardrail_findings: list[GuardrailFinding] = Field(default_factory=list)
    approval_required: bool = False
    manual_review_reasons: list[str] = Field(default_factory=list)
    approval_status: ApprovalStatus = ApprovalStatus.Pending
    auto_approved: bool = False
    # The kept reply still failed uniqueness after the maximum attempts.
    low_uniqueness: bool = False
    publishing_status: PublishingStatus = PublishingStatus.Pending
    published_at: datetime | None = None
    # Reply id returned by the publisher (Mock GBP for now).
    published_reply_id: str | None = None
    error_details: str | None = None
    # Human approval workflow (Step 9).
    edited: bool = False
    reviewed_at: datetime | None = None
    rejection_reason: str | None = None
    processing_date: datetime

    @model_validator(mode="after")
    def _validate_row_status(self) -> Self:
        if self.status == RowStatus.Success:
            if self.reply is None or self.uniqueness is None or self.guardrail_status is None:
                raise ValueError("reply, uniqueness and guardrail_status are required on Success")
            if self.response_id is None:
                raise ValueError("response_id is required on Success")
            if self.attempts < 1:
                raise ValueError("attempts must be at least 1 on Success")
        elif not self.error_details:
            raise ValueError("error_details is required when status is Failed")
        elif self.approval_status != ApprovalStatus.Pending:
            raise ValueError("a Failed row cannot be approved or rejected")
        return self

    @model_validator(mode="after")
    def _validate_guardrails(self) -> Self:
        if (self.guardrail_status == GuardrailStatus.Flagged) != bool(self.guardrail_findings):
            raise ValueError("guardrail_status must be Flagged exactly when findings exist")
        # PDF C: flagged and sensitive responses always go to human approval.
        if self.guardrail_status == GuardrailStatus.Flagged and not self.approval_required:
            raise ValueError("a Flagged response must have approval_required set")
        if self.approval_required and not self.manual_review_reasons:
            raise ValueError("manual_review_reasons is required when approval_required is true")
        if self.low_uniqueness and not self.approval_required:
            raise ValueError("a low-uniqueness response must have approval_required set")
        return self

    @model_validator(mode="after")
    def _validate_auto_approval(self) -> Self:
        if self.auto_approved and (
            self.approval_required or self.approval_status != ApprovalStatus.Approved
        ):
            raise ValueError("auto_approved requires Approved status and no approval_required")
        return self

    @model_validator(mode="after")
    def _validate_review_fields(self) -> Self:
        if self.rejection_reason is not None and self.approval_status != ApprovalStatus.Rejected:
            raise ValueError("rejection_reason is only allowed on a Rejected response")
        if self.edited and self.status != RowStatus.Success:
            raise ValueError("only a Success response can be edited")
        return self

    @model_validator(mode="after")
    def _validate_publishing(self) -> Self:
        if self.publishing_status == PublishingStatus.Published:
            if self.approval_status != ApprovalStatus.Approved:
                raise ValueError("only an Approved response can be Published")
            if self.published_at is None:
                raise ValueError("published_at is required when Published")
        elif self.published_at is not None:
            raise ValueError("published_at must be empty unless Published")
        elif self.published_reply_id is not None:
            raise ValueError("published_reply_id must be empty unless Published")
        if self.publishing_status == PublishingStatus.Failed:
            if self.approval_status != ApprovalStatus.Approved:
                raise ValueError("only an Approved response can fail publishing")
            if not self.error_details:
                raise ValueError("error_details is required when publishing Failed")
        return self


def _summary_counts(results: list[ResponseOutput]) -> dict[str, int]:
    succeeded = sum(1 for item in results if item.status == RowStatus.Success)
    return {
        "total": len(results),
        "succeeded": succeeded,
        "failed": len(results) - succeeded,
        "flagged": sum(1 for item in results if item.guardrail_status == GuardrailStatus.Flagged),
        "approval_required": sum(1 for item in results if item.approval_required),
        "auto_approved": sum(1 for item in results if item.auto_approved),
        "low_uniqueness": sum(1 for item in results if item.low_uniqueness),
    }


class ResponseBatchResult(BaseModel):
    """Agent 4 bulk result: per-review outputs in input order plus summary counts."""

    model_config = _STRICT

    results: list[ResponseOutput]
    total: int = Field(..., ge=0)
    succeeded: int = Field(..., ge=0)
    failed: int = Field(..., ge=0)
    flagged: int = Field(..., ge=0)
    approval_required: int = Field(..., ge=0)
    auto_approved: int = Field(..., ge=0)
    low_uniqueness: int = Field(..., ge=0)

    @classmethod
    def from_results(cls, results: list[ResponseOutput]) -> "ResponseBatchResult":
        return cls(results=results, **_summary_counts(results))

    @model_validator(mode="after")
    def _validate_counts(self) -> Self:
        expected = _summary_counts(self.results)
        if any(getattr(self, name) != value for name, value in expected.items()):
            raise ValueError("summary counts must match results")
        ids = [item.review_id for item in self.results]
        if len(ids) != len(set(ids)):
            raise ValueError("results contain a duplicate review_id")
        return self


class PublishRequest(BaseModel):
    """What the publisher needs to post one approved reply to a GBP location."""

    model_config = _STRICT

    response_id: UUID
    review_id: str = Field(..., min_length=1)
    gbp_location_id: str | None = None
    reply_text: str = Field(..., min_length=1, max_length=MAX_RESPONSE_CHARS)


class PublishResult(BaseModel):
    """Publisher outcome: Published with a date and reply id, or Failed with an error."""

    model_config = _STRICT

    success: bool
    published_at: AwareDatetime | None = None
    published_reply_id: str | None = None
    error: str | None = None

    @model_validator(mode="after")
    def _validate_outcome(self) -> Self:
        if self.success and (self.published_at is None or self.error is not None):
            raise ValueError("a successful publish needs published_at and no error")
        if not self.success and (not self.error or self.published_at is not None):
            raise ValueError("a failed publish needs an error and no published_at")
        return self
