from pydantic import BaseModel, ConfigDict, Field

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


class ReviewSummaryRow(BaseModel):
    """Serialized Excel row representation for Sheet 1 (Review Summary)."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, populate_by_name=True)

    review_id: str = Field(..., alias="Review ID")
    business_name: str = Field(..., alias="Business Name")
    business_category: str = Field(..., alias="Business Category")
    overall_sentiment: str = Field(..., alias="Overall Sentiment")
    overall_sentiment_score: float = Field(..., ge=0.0, le=1.0, alias="Overall Sentiment Score")
    customer_experience: str = Field(..., alias="Customer Experience")
    key_topics: str = Field(..., alias="Key Topics")
    positive_aspects: str = Field(..., alias="Positive Aspects")
    negative_aspects: str = Field(..., alias="Negative Aspects")
    customer_intent: str = Field(..., alias="Customer Intent")
    complaint_category: str = Field(..., alias="Complaint Category")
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

