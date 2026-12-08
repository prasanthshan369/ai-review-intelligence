import logging
from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict, Field

from core.agents.review_intelligence.nodes.attribute_level import analyze_attributes
from core.agents.review_intelligence.prompts.attribute_level import (
    build_evidence_correction_note,
)
from core.agents.review_intelligence.prompts.review_level import DEFAULT_SUPPORTED_LANGUAGES
from core.llm.errors import LLMError
from core.llm.protocols import StructuredLLM
from core.schemas.analysis import AttributeSentiment, ReviewAnalysis
from core.schemas.attributes import AttributeDefinition
from core.schemas.review import ReviewInput
from core.validation.evidence import EvidenceCheck, EvidenceStatus, check_all

logger = logging.getLogger(__name__)


class EvidenceOutcome(BaseModel):
    """Result of evidence validation and bounded Node 2 correction retries."""

    model_config = ConfigDict(extra="forbid")

    attributes: list[AttributeSentiment]
    dropped: list[EvidenceCheck] = Field(default_factory=list)
    correction_attempts: int = Field(..., ge=0)


def _partition_initial_checks(
    review_text: str,
    initial_attributes: Sequence[AttributeSentiment],
) -> tuple[dict[str, AttributeSentiment], dict[str, EvidenceCheck]]:
    checks = check_all(review_text, initial_attributes)
    valid_by_id: dict[str, AttributeSentiment] = {}
    failing_by_id: dict[str, EvidenceCheck] = {}

    for attr, check in zip(initial_attributes, checks, strict=True):
        if check.status == EvidenceStatus.Valid:
            valid_by_id[attr.attribute_id] = attr
            failing_by_id.pop(attr.attribute_id, None)
        elif attr.attribute_id not in valid_by_id:
            failing_by_id[attr.attribute_id] = check

    return valid_by_id, failing_by_id


def _mark_retry_llm_error(
    failing_by_id: dict[str, EvidenceCheck],
    failing_ids: Sequence[str],
    error_type: str,
) -> None:
    for attr_id in failing_ids:
        failing_by_id[attr_id] = EvidenceCheck(
            attribute_id=attr_id,
            status=failing_by_id[attr_id].status,
            reason=f"correction failed: {error_type}",
        )


def _apply_correction_results(
    review_text: str,
    retried_attributes: Sequence[AttributeSentiment],
    valid_by_id: dict[str, AttributeSentiment],
    failing_by_id: dict[str, EvidenceCheck],
    failing_ids: Sequence[str],
) -> list[EvidenceCheck]:
    seen_retried_ids: set[str] = set()
    retried_checks = check_all(review_text, retried_attributes)
    for item, check in zip(retried_attributes, retried_checks, strict=True):
        # Keep previously valid attributes unchanged and ignore unrelated IDs.
        if item.attribute_id not in failing_by_id:
            continue
        seen_retried_ids.add(item.attribute_id)
        if check.status == EvidenceStatus.Valid:
            valid_by_id[item.attribute_id] = item
            del failing_by_id[item.attribute_id]
        else:
            failing_by_id[item.attribute_id] = check

    # The correction prompt explicitly permits omitting ungrounded attributes, so
    # do not waste remaining correction retries on IDs the model chose to omit.
    omitted: list[EvidenceCheck] = []
    for attr_id in failing_ids:
        if attr_id not in seen_retried_ids:
            prior_check = failing_by_id.pop(attr_id)
            omitted.append(
                EvidenceCheck(
                    attribute_id=attr_id,
                    status=prior_check.status,
                    reason="omitted on correction",
                )
            )
    return omitted


async def validate_and_correct(
    review: ReviewInput,
    review_analysis: ReviewAnalysis,
    catalog_attributes: Sequence[AttributeDefinition],
    initial_attributes: Sequence[AttributeSentiment],
    llm: StructuredLLM,
    *,
    category: str,
    max_corrections: int = 1,
    supported_languages: str = DEFAULT_SUPPORTED_LANGUAGES,
) -> EvidenceOutcome:
    """Validate attribute evidence quotes and retry failing attributes up to `max_corrections`."""
    if max_corrections < 0:
        raise ValueError("max_corrections must be >= 0")

    valid_by_id, failing_by_id = _partition_initial_checks(
        review.review_text, initial_attributes
    )

    if not failing_by_id:
        logger.info(
            "Evidence check completed review_id=%s valid_count=%d dropped_count=0 "
            "correction_attempts=0",
            review.review_id,
            len(valid_by_id),
        )
        return EvidenceOutcome(
            attributes=list(valid_by_id.values()),
            dropped=[],
            correction_attempts=0,
        )

    dropped: list[EvidenceCheck] = []
    correction_attempts = 0
    for attempt in range(1, max_corrections + 1):
        failing_ids = list(failing_by_id.keys())
        ids_csv = ", ".join(failing_ids)
        correction_attempts += 1
        logger.info(
            "Requesting evidence correction review_id=%s attempt=%d failing_count=%d "
            "attribute_ids=%s",
            review.review_id,
            attempt,
            len(failing_ids),
            ids_csv,
        )

        try:
            retried_attributes = await analyze_attributes(
                review,
                review_analysis,
                catalog_attributes,
                llm,
                category=category,
                correction_note=build_evidence_correction_note(failing_ids),
                supported_languages=supported_languages,
            )
        except LLMError as exc:
            error_type = type(exc).__name__
            logger.warning(
                "Evidence correction failed review_id=%s attempt=%d attribute_ids=%s "
                "error_type=%s",
                review.review_id,
                attempt,
                ids_csv,
                error_type,
            )
            _mark_retry_llm_error(failing_by_id, failing_ids, error_type)
            break

        dropped.extend(
            _apply_correction_results(
                review.review_text,
                retried_attributes,
                valid_by_id,
                failing_by_id,
                failing_ids,
            )
        )
        if not failing_by_id:
            break

    dropped.extend(failing_by_id.values())
    dropped_summary = ", ".join(
        f"{check.attribute_id}:{check.status.value}" for check in dropped
    )
    logger.info(
        "Evidence check finished review_id=%s valid_count=%d dropped_count=%d "
        "correction_attempts=%d dropped_statuses=[%s]",
        review.review_id,
        len(valid_by_id),
        len(dropped),
        correction_attempts,
        dropped_summary,
    )
    return EvidenceOutcome(
        attributes=list(valid_by_id.values()),
        dropped=dropped,
        correction_attempts=correction_attempts,
    )
