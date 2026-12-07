from datetime import datetime
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from core.schemas.analysis import AttributeSentiment, ReviewAnalysis
from core.schemas.enums import RowStatus


class Agent3Output(BaseModel):
    """Full Agent 3 result for a single review."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    review_id: str = Field(..., min_length=1)
    status: RowStatus
    analysis: ReviewAnalysis | None = None
    attributes: list[AttributeSentiment] = Field(default_factory=list)
    evidence_issues: list[str] = Field(default_factory=list)
    recommended_improvement_areas: list[str] = Field(default_factory=list)
    processing_date: datetime
    error: str | None = None

    @model_validator(mode="after")
    def _validate_status_fields(self) -> Self:
        if self.status == RowStatus.Success and self.analysis is None:
            raise ValueError("analysis is required when status is Success")
        if self.status == RowStatus.Failed and not self.error:
            raise ValueError("error is required when status is Failed")
        return self


class AttributeImportance(BaseModel):
    """Aggregated mention counts and importance score for an attribute across a batch."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    business_name: str = Field(..., min_length=1)
    attribute_id: str
    attribute: str
    mention_count: int = Field(..., ge=0)
    positive_count: int = Field(..., ge=0)
    negative_count: int = Field(..., ge=0)
    neutral_count: int = Field(..., ge=0)
    mixed_count: int = Field(..., ge=0)
    importance: float = Field(..., ge=0.0, le=1.0)

    @model_validator(mode="after")
    def _validate_mention_count(self) -> Self:
        expected = (
            self.positive_count
            + self.negative_count
            + self.neutral_count
            + self.mixed_count
        )
        if self.mention_count != expected:
            raise ValueError(
                "mention_count must equal positive_count + negative_count "
                "+ neutral_count + mixed_count"
            )
        return self


class BatchAnalysisResponse(BaseModel):
    """Aggregated Agent 3 batch output with per-review results and attribute importance."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    results: list[Agent3Output]
    attribute_importance: list[AttributeImportance]
    recurring_positive: list[AttributeImportance] = Field(default_factory=list)
    recurring_negative: list[AttributeImportance] = Field(default_factory=list)
    total: int = Field(..., ge=0)
    succeeded: int = Field(..., ge=0)
    failed: int = Field(..., ge=0)

    @model_validator(mode="after")
    def _validate_counts(self) -> Self:
        if self.total != len(self.results) or self.total != self.succeeded + self.failed:
            raise ValueError("total must equal len(results) and succeeded + failed")
        actual_succeeded = sum(1 for item in self.results if item.status == RowStatus.Success)
        actual_failed = sum(1 for item in self.results if item.status == RowStatus.Failed)
        if self.succeeded != actual_succeeded or self.failed != actual_failed:
            raise ValueError("succeeded and failed must match Success and Failed result counts")
        return self

    @model_validator(mode="after")
    def _validate_unique_review_ids(self) -> Self:
        seen_ids: set[str] = set()
        for item in self.results:
            if item.review_id in seen_ids:
                raise ValueError(f"Duplicate review_id in results: {item.review_id}")
            seen_ids.add(item.review_id)
        return self

