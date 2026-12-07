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

