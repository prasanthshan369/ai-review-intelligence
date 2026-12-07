from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from core.schemas.enums import Sentiment


class ReviewAnalysis(BaseModel):
    """LLM review-level sentiment and intent analysis."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    overall_sentiment: Sentiment
    overall_confidence: float = Field(..., ge=0.0, le=1.0)
    customer_experience: str = Field(..., min_length=1)
    key_topics: list[str]
    positive_aspects: list[str]
    negative_aspects: list[str]
    complaint_categories: list[str]
    customer_intent: str = Field(..., min_length=1)
    ai_analysis: str = Field(..., min_length=1)


class AttributeSentiment(BaseModel):
    """LLM attribute-level sentiment extraction grounded in exact review evidence."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    attribute_id: str = Field(..., min_length=1)
    attribute: str = Field(..., min_length=1)
    parent_attribute: str | None = None
    attribute_category: str = Field(..., min_length=1)
    sentiment: Sentiment
    confidence: float = Field(..., ge=0.0, le=1.0)
    customer_feedback: str = Field(..., min_length=1)
    evidence: str = Field(..., min_length=1)
    recommended_improvement_area: str | None = None
    is_new: bool = False

    @model_validator(mode="after")
    def _validate_improvement_area(self) -> Self:
        if self.recommended_improvement_area is not None and self.sentiment not in (
            Sentiment.Negative,
            Sentiment.Mixed,
        ):
            raise ValueError(
                "recommended_improvement_area must be None unless sentiment is Negative or Mixed"
            )
        return self


class AttributeAnalysisResult(BaseModel):
    """LLM response wrapper containing attribute-level sentiments for a review."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    attributes: list[AttributeSentiment]

