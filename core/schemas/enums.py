from enum import StrEnum


class Sentiment(StrEnum):
    """Supported sentiment classifications for reviews and attributes."""

    Positive = "Positive"
    Negative = "Negative"
    Neutral = "Neutral"
    Mixed = "Mixed"


class RowStatus(StrEnum):
    """Processing status for a single review in Agent 3 output."""

    Success = "Success"
    Failed = "Failed"


class GuardrailStatus(StrEnum):
    """Guardrail outcome for a generated response (PDF Agent 4 output column)."""

    Passed = "Passed"
    Flagged = "Flagged"


class ApprovalStatus(StrEnum):
    """Human approval state of a generated response (PDF Agent 4 output column)."""

    Pending = "Pending"
    Approved = "Approved"
    Rejected = "Rejected"


class PublishingStatus(StrEnum):
    """GBP publishing state of a generated response (PDF Agent 4 output column)."""

    Pending = "Pending"
    Published = "Published"
    Failed = "Failed"


class GuardrailCategory(StrEnum):
    """Guardrail rule categories taken from PDF Agent 4 section C and its additional rules."""

    RefundOrCompensationPromise = "Refund or Compensation Promise"
    UnauthorizedCommitment = "Unauthorized Commitment"
    LegalComplaint = "Legal Complaint"
    MedicalComplaint = "Medical Complaint"
    FinancialComplaint = "Financial Complaint"
    AbusiveLanguage = "Abusive Language"
    Argumentative = "Argumentative"
    PersonalInformation = "Personal Information"
    ConfidentialInformation = "Confidential Information"
    UnsupportedClaim = "Unsupported Claim"
    MisleadingPromotion = "Misleading Promotion"
    InternalProcess = "Internal Process"
    # Reply quality check: letters from a script the reply language does not use.
    UnexpectedScript = "Unexpected Script"
