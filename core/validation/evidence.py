import unicodedata
from collections.abc import Sequence
from enum import StrEnum

from pydantic import BaseModel, ConfigDict

from core.schemas.analysis import AttributeSentiment

_SURROUNDING_QUOTES = "\"'`\u201c\u201d\u2018\u2019"


class EvidenceStatus(StrEnum):
    """Validation outcome for an attribute's verbatim evidence quote."""

    Valid = "Valid"
    Invalid = "Invalid"
    Missing = "Missing"


class EvidenceCheck(BaseModel):
    """Evidence validation result containing only identifier, status, and reason."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    attribute_id: str
    status: EvidenceStatus
    reason: str | None = None


def normalize_for_match(text: str) -> str:
    """Normalize text for deterministic verbatim substring evidence matching."""
    # Gemini may alter spacing or casing; NFC + casefold normalizes both while
    # leaving caseless scripts such as Tamil unaffected.
    nfc = unicodedata.normalize("NFC", text)
    return " ".join(nfc.split()).strip().casefold()


def check_evidence(review_text: str, attribute: AttributeSentiment) -> EvidenceCheck:
    """Verify that an attribute's evidence quote appears verbatim in the review text."""
    cleaned = attribute.evidence.strip().strip(_SURROUNDING_QUOTES).strip()
    if not cleaned:
        return EvidenceCheck(
            attribute_id=attribute.attribute_id,
            status=EvidenceStatus.Missing,
            reason="missing evidence",
        )

    normalized_evidence = normalize_for_match(cleaned)
    if not normalized_evidence:
        return EvidenceCheck(
            attribute_id=attribute.attribute_id,
            status=EvidenceStatus.Missing,
            reason="missing evidence",
        )

    # Check substring match before flagging ellipsis so reviews that literally
    # include "..." or "…" pass when quoted verbatim.
    if normalized_evidence in normalize_for_match(review_text):
        return EvidenceCheck(
            attribute_id=attribute.attribute_id,
            status=EvidenceStatus.Valid,
            reason=None,
        )

    reason = "truncated" if ("..." in cleaned or "\u2026" in cleaned) else "not found in review"
    return EvidenceCheck(
        attribute_id=attribute.attribute_id,
        status=EvidenceStatus.Invalid,
        reason=reason,
    )


def check_all(
    review_text: str,
    attributes: Sequence[AttributeSentiment],
) -> list[EvidenceCheck]:
    """Validate evidence quotes for all extracted attributes against the review text."""
    return [check_evidence(review_text, attr) for attr in attributes]
