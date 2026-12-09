from pydantic import BaseModel, ConfigDict, Field

from core.schemas.review import ReviewInput

SHEET1_NAME = "Review Summary"
SHEET1_COLUMNS = [
    "Review ID",
    "Business Name",
    "Business Category",
    "Overall Sentiment",
    "Overall Sentiment Score",
    "Customer Experience",
    "Key Topics",
    "Positive Aspects",
    "Negative Aspects",
    "Customer Intent",
    "Complaint Category",
    "AI Analysis",
    "Processing Date",
]
# Appended after the 13 PDF Sheet 1 columns so Agent 3 exports can feed Agent 4 directly.
SHEET1_EXTRA_COLUMNS = [
    "Brand Name",
    "Review Text",
    "Star Rating",
    "GBP Location ID",
    "Reviewer Name",
    "Review Date",
    "Business Description",
]

SHEET2_NAME = "Attribute-Level Sentiment"
SHEET2_COLUMNS = [
    "Review ID",
    "Attribute",
    "Sentiment",
    "Customer Feedback",
    "Attribute ID",
    "Parent Attribute",
    "Attribute Category",
    "Sentiment Confidence",
    "Evidence / Review Text",
    "Attribute Importance",
    "Recommended Improvement Area",
]


class RowError(BaseModel):
    """Validation or duplicate-ID error recorded for a single Excel data row."""

    model_config = ConfigDict(extra="forbid")

    row_number: int = Field(..., ge=2)
    review_id: str | None = None
    reason: str = Field(..., min_length=1)


class ReadResult(BaseModel):
    """Validated reviews and per-row errors parsed from an input Excel file."""

    model_config = ConfigDict(extra="forbid")

    reviews: list[ReviewInput]
    errors: list[RowError] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class ReviewSummaryRow(BaseModel):
    """Serialized Excel row representation for Sheet 1 (Review Summary)."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, populate_by_name=True)

    review_id: str = Field(..., alias="Review ID")
    business_name: str = Field(..., alias="Business Name")
    business_category: str = Field(..., alias="Business Category")
    overall_sentiment: str | None = Field(default=None, alias="Overall Sentiment")
    overall_sentiment_score: float | None = Field(
        default=None, ge=0.0, le=1.0, alias="Overall Sentiment Score"
    )
    customer_experience: str = Field(default="", alias="Customer Experience")
    key_topics: str = Field(default="", alias="Key Topics")
    positive_aspects: str = Field(default="", alias="Positive Aspects")
    negative_aspects: str = Field(default="", alias="Negative Aspects")
    customer_intent: str = Field(default="", alias="Customer Intent")
    complaint_category: str = Field(default="", alias="Complaint Category")
    ai_analysis: str = Field(..., alias="AI Analysis")
    processing_date: str = Field(..., alias="Processing Date")


class AttributeSentimentRow(BaseModel):
    """Serialized Excel row representation for Sheet 2 (Attribute-Level Sentiment)."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, populate_by_name=True)

    review_id: str = Field(..., alias="Review ID")
    attribute: str = Field(..., alias="Attribute")
    sentiment: str = Field(..., alias="Sentiment")
    customer_feedback: str = Field(..., alias="Customer Feedback")
    attribute_id: str = Field(..., alias="Attribute ID")
    parent_attribute: str | None = Field(default=None, alias="Parent Attribute")
    attribute_category: str = Field(..., alias="Attribute Category")
    sentiment_confidence: float = Field(..., ge=0.0, le=1.0, alias="Sentiment Confidence")
    evidence_review_text: str = Field(..., alias="Evidence / Review Text")
    attribute_importance: float = Field(..., ge=0.0, le=1.0, alias="Attribute Importance")
    recommended_improvement_area: str | None = Field(
        default=None, alias="Recommended Improvement Area"
    )



RESPONSE_SHEET_NAME = "Review Responses"
# Exact PDF Agent 4 "Output Excel" column order.
RESPONSE_OUTPUT_COLUMNS = [
    "Review ID",
    "Business Name",
    "Review Sentiment",
    "Generated Response",
    "Response Uniqueness Score",
    "Language",
    "Guardrail Status",
    "Approval Status",
    "Publishing Status",
    "Published Date",
    "Error Details",
]


class ResponseOutputRow(BaseModel):
    """Serialized Excel row for the PDF Agent 4 output sheet (Review Responses).

    Every field except Review ID is optional: an invalid input row carries only its
    Review ID (when readable) and Error Details.
    """

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, populate_by_name=True)

    review_id: str | None = Field(default=None, alias="Review ID")
    business_name: str | None = Field(default=None, alias="Business Name")
    review_sentiment: str | None = Field(default=None, alias="Review Sentiment")
    generated_response: str | None = Field(default=None, alias="Generated Response")
    response_uniqueness_score: float | None = Field(
        default=None, ge=0.0, le=1.0, alias="Response Uniqueness Score"
    )
    language: str | None = Field(default=None, alias="Language")
    guardrail_status: str | None = Field(default=None, alias="Guardrail Status")
    approval_status: str | None = Field(default=None, alias="Approval Status")
    publishing_status: str | None = Field(default=None, alias="Publishing Status")
    published_date: str | None = Field(default=None, alias="Published Date")
    error_details: str | None = Field(default=None, alias="Error Details")
