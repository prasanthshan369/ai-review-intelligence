import asyncio
import logging
from datetime import date
from typing import Any, TypeVar

import pytest
from pydantic import BaseModel

import core.agents.review_intelligence.nodes.evidence_check as evidence_check_module
from core.agents.review_intelligence.nodes import EvidenceOutcome, validate_and_correct
from core.agents.review_intelligence.prompts import build_evidence_correction_note
from core.llm import LLMRateLimitError
from core.schemas import (
    AttributeAnalysisResult,
    AttributeDefinition,
    AttributeSentiment,
    ReviewAnalysis,
    ReviewInput,
    Sentiment,
)
from core.validation import EvidenceCheck, EvidenceStatus

T = TypeVar("T", bound=BaseModel)


class _FakeStructuredLLM:
    def __init__(self, outcomes: list[AttributeAnalysisResult | Exception]) -> None:
        self._outcomes = list(outcomes)
        self.calls: list[dict[str, Any]] = []

    async def generate_structured(
        self,
        prompt: str,
        response_model: type[T],
        *,
        system_instruction: str | None = None,
        temperature: float = 0.2,
    ) -> T:
        self.calls.append(
            {
                "prompt": prompt,
                "response_model": response_model,
                "system_instruction": system_instruction,
                "temperature": temperature,
            }
        )
        outcome = self._outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        if not isinstance(outcome, response_model):
            raise TypeError(f"Expected {response_model.__name__}, got {type(outcome).__name__}")
        return outcome


def _make_review(
    review_text: str = "Staff were polite, but the waiting room was dirty and prices were high.",
) -> ReviewInput:
    return ReviewInput(
        review_id="R301",
        brand_name="CarePlus Clinic",
        business_name="CarePlus Clinic Adyar",
        business_category="Hospital / Healthcare",
        review_text=review_text,
        star_rating=3,
        business_description="Outpatient clinic",
        gbp_location_id="loc_adyar_01",
        reviewer_name="Private Reviewer Name",
        review_date=date(2026, 12, 1),
    )


def _make_review_analysis() -> ReviewAnalysis:
    return ReviewAnalysis(
        overall_sentiment=Sentiment.Mixed,
        overall_confidence=0.9,
        customer_experience="Polite staff, dirty waiting room, high prices.",
        key_topics=["staff", "cleanliness", "pricing"],
        positive_aspects=["polite staff"],
        negative_aspects=["dirty waiting room", "high prices"],
        complaint_categories=["Hygiene", "Pricing"],
        customer_intent="Wants cleaner waiting area and fairer pricing.",
        ai_analysis="Mixed review praising staff while criticizing cleanliness and pricing.",
    )


def _make_catalog() -> list[AttributeDefinition]:
    return [
        AttributeDefinition(
            attribute_id="staff_behaviour",
            name="Staff Behaviour",
            category="Hospital / Healthcare",
            parent_id=None,
        ),
        AttributeDefinition(
            attribute_id="cleanliness",
            name="Cleanliness",
            category="Hospital / Healthcare",
            parent_id=None,
        ),
        AttributeDefinition(
            attribute_id="pricing",
            name="Pricing",
            category="Hospital / Healthcare",
            parent_id=None,
        ),
    ]


def _make_attr(
    *,
    attribute_id: str,
    attribute: str,
    evidence: str,
    sentiment: Sentiment = Sentiment.Positive,
    recommended_improvement_area: str | None = None,
) -> AttributeSentiment:
    return AttributeSentiment(
        attribute_id=attribute_id,
        attribute=attribute,
        parent_attribute=None,
        attribute_category="Hospital / Healthcare",
        sentiment=sentiment,
        confidence=0.9,
        customer_feedback="Feedback summary.",
        evidence=evidence,
        recommended_improvement_area=recommended_improvement_area,
        is_new=False,
    )


def test_all_valid_returns_without_calling_llm() -> None:
    initial = [
        _make_attr(
            attribute_id="staff_behaviour",
            attribute="Staff Behaviour",
            evidence="Staff were polite",
        ),
        _make_attr(
            attribute_id="cleanliness",
            attribute="Cleanliness",
            evidence="waiting room was dirty",
            sentiment=Sentiment.Negative,
            recommended_improvement_area="Clean waiting room regularly",
        ),
    ]
    fake_llm = _FakeStructuredLLM([])

    outcome = asyncio.run(
        validate_and_correct(
            _make_review(),
            _make_review_analysis(),
            _make_catalog(),
            initial,
            fake_llm,
            category="Hospital / Healthcare",
            max_corrections=1,
        )
    )

    assert isinstance(outcome, EvidenceOutcome)
    assert outcome.attributes == initial
    assert outcome.dropped == []
    assert outcome.correction_attempts == 0
    assert fake_llm.calls == []


def test_correction_succeeds_keeps_earlier_valid_and_replaces_fixed() -> None:
    initial_valid = _make_attr(
        attribute_id="staff_behaviour",
        attribute="Staff Behaviour",
        evidence="Staff were polite",
    )
    initial_invalid = _make_attr(
        attribute_id="cleanliness",
        attribute="Cleanliness",
        evidence="waiting area was filthy",  # paraphrase not in review
        sentiment=Sentiment.Negative,
        recommended_improvement_area="Clean waiting room",
    )
    # Correction response alters staff_behaviour to invalid and adds unrelated pricing,
    # while fixing cleanliness: validator must keep initial_valid and ignore pricing.
    retried_result = AttributeAnalysisResult(
        attributes=[
            _make_attr(
                attribute_id="staff_behaviour",
                attribute="Staff Behaviour",
                evidence="hallucinated replacement quote",
            ),
            _make_attr(
                attribute_id="cleanliness",
                attribute="Cleanliness",
                evidence="waiting room was dirty",
                sentiment=Sentiment.Negative,
                recommended_improvement_area="Clean waiting room",
            ),
            _make_attr(
                attribute_id="pricing",
                attribute="Pricing",
                evidence="prices were high",
                sentiment=Sentiment.Negative,
                recommended_improvement_area="Review prices",
            ),
        ]
    )
    fake_llm = _FakeStructuredLLM([retried_result])

    outcome = asyncio.run(
        validate_and_correct(
            _make_review(),
            _make_review_analysis(),
            _make_catalog(),
            [initial_valid, initial_invalid],
            fake_llm,
            category="Hospital / Healthcare",
            max_corrections=1,
        )
    )

    assert outcome.correction_attempts == 1
    assert outcome.dropped == []
    assert [a.attribute_id for a in outcome.attributes] == ["staff_behaviour", "cleanliness"]
    assert outcome.attributes[0] == initial_valid
    assert outcome.attributes[1].evidence == "waiting room was dirty"

    assert len(fake_llm.calls) == 1
    prompt = fake_llm.calls[0]["prompt"]
    assert "Correction request:" in prompt
    assert "cleanliness" in prompt
    assert "staff_behaviour" not in prompt.split("Correction request:")[1]
    assert (
        "copy evidence verbatim from the review in its original language, or omit the attribute"
        in prompt
    )


def test_correction_still_wrong_drops_failing_attributes() -> None:
    valid_attr = _make_attr(
        attribute_id="staff_behaviour",
        attribute="Staff Behaviour",
        evidence="Staff were polite",
    )
    bad_attr = _make_attr(
        attribute_id="cleanliness",
        attribute="Cleanliness",
        evidence="waiting room was...",
        sentiment=Sentiment.Negative,
        recommended_improvement_area="Clean waiting room",
    )
    still_bad = AttributeAnalysisResult(
        attributes=[
            _make_attr(
                attribute_id="cleanliness",
                attribute="Cleanliness",
                evidence="fabricated still wrong quote",
                sentiment=Sentiment.Negative,
                recommended_improvement_area="Clean waiting room",
            )
        ]
    )
    fake_llm = _FakeStructuredLLM([still_bad])

    outcome = asyncio.run(
        validate_and_correct(
            _make_review(),
            _make_review_analysis(),
            _make_catalog(),
            [valid_attr, bad_attr],
            fake_llm,
            category="Hospital / Healthcare",
            max_corrections=1,
        )
    )

    assert outcome.attributes == [valid_attr]
    assert outcome.correction_attempts == 1
    assert len(outcome.dropped) == 1
    assert outcome.dropped[0].attribute_id == "cleanliness"
    assert outcome.dropped[0].status == EvidenceStatus.Invalid
    assert outcome.dropped[0].reason == "not found in review"


def test_max_corrections_zero_drops_without_calling_llm() -> None:
    valid_attr = _make_attr(
        attribute_id="staff_behaviour",
        attribute="Staff Behaviour",
        evidence="Staff were polite",
    )
    bad_attr = _make_attr(
        attribute_id="cleanliness",
        attribute="Cleanliness",
        evidence="nonexistent quote",
        sentiment=Sentiment.Negative,
        recommended_improvement_area="Clean waiting room",
    )
    fake_llm = _FakeStructuredLLM([])

    outcome = asyncio.run(
        validate_and_correct(
            _make_review(),
            _make_review_analysis(),
            _make_catalog(),
            [valid_attr, bad_attr],
            fake_llm,
            category="Hospital / Healthcare",
            max_corrections=0,
        )
    )

    assert outcome.attributes == [valid_attr]
    assert outcome.correction_attempts == 0
    assert len(outcome.dropped) == 1
    assert outcome.dropped[0].attribute_id == "cleanliness"
    assert outcome.dropped[0].status == EvidenceStatus.Invalid
    assert fake_llm.calls == []


def test_llm_error_during_correction_drops_failing_keeps_valid_and_does_not_raise(
    caplog: pytest.LogCaptureFixture,
) -> None:
    valid_attr = _make_attr(
        attribute_id="staff_behaviour",
        attribute="Staff Behaviour",
        evidence="Staff were polite",
    )
    bad_attr = _make_attr(
        attribute_id="pricing",
        attribute="Pricing",
        evidence="completely invented pricing quote",
        sentiment=Sentiment.Negative,
        recommended_improvement_area="Adjust prices",
    )
    fake_llm = _FakeStructuredLLM([LLMRateLimitError("429 quota exceeded")])

    with caplog.at_level(
        logging.DEBUG,
        logger="core.agents.review_intelligence.nodes.evidence_check",
    ):
        outcome = asyncio.run(
            validate_and_correct(
                _make_review(),
                _make_review_analysis(),
                _make_catalog(),
                [valid_attr, bad_attr],
                fake_llm,
                category="Hospital / Healthcare",
                max_corrections=1,
            )
        )

    assert outcome.attributes == [valid_attr]
    assert outcome.correction_attempts == 1
    assert len(outcome.dropped) == 1
    assert outcome.dropped[0].attribute_id == "pricing"
    assert outcome.dropped[0].status == EvidenceStatus.Invalid
    assert outcome.dropped[0].reason == "correction failed: LLMRateLimitError"

    warning_text = " ".join(
        rec.getMessage() for rec in caplog.records if rec.levelno == logging.WARNING
    )
    assert "pricing" in warning_text
    assert "LLMRateLimitError" in warning_text


def test_logs_never_contain_review_or_evidence_text(caplog: pytest.LogCaptureFixture) -> None:
    secret_review = "UNIQUE_SECRET_REVIEW_TEXT_777"
    secret_bad_evidence = "UNIQUE_SECRET_BAD_EVIDENCE_888"
    secret_good_evidence = "UNIQUE_SECRET_REVIEW"
    review = _make_review(review_text=f"{secret_review} and clean rooms")
    valid_attr = _make_attr(
        attribute_id="staff_behaviour",
        attribute="Staff Behaviour",
        evidence=secret_good_evidence,
    )
    bad_attr = _make_attr(
        attribute_id="pricing",
        attribute="Pricing",
        evidence=secret_bad_evidence,
        sentiment=Sentiment.Negative,
        recommended_improvement_area="Review prices",
    )
    fake_llm = _FakeStructuredLLM([AttributeAnalysisResult(attributes=[])])

    with caplog.at_level(
        logging.DEBUG,
        logger="core.agents.review_intelligence.nodes",
    ):
        outcome = asyncio.run(
            validate_and_correct(
                review,
                _make_review_analysis(),
                _make_catalog(),
                [valid_attr, bad_attr],
                fake_llm,
                category="Hospital / Healthcare",
                max_corrections=1,
            )
        )

    assert len(outcome.attributes) == 1
    assert len(outcome.dropped) == 1
    assert caplog.records
    all_logs = " ".join(rec.getMessage() for rec in caplog.records)
    assert "R301" in all_logs
    assert "pricing" in all_logs
    assert secret_review not in all_logs
    assert secret_bad_evidence not in all_logs
    assert secret_good_evidence not in all_logs
    assert "Private Reviewer Name" not in all_logs


def test_negative_max_corrections_rejected() -> None:
    fake_llm = _FakeStructuredLLM([])
    with pytest.raises(ValueError, match="max_corrections"):
        asyncio.run(
            validate_and_correct(
                _make_review(),
                _make_review_analysis(),
                _make_catalog(),
                [],
                fake_llm,
                category="Hospital / Healthcare",
                max_corrections=-1,
            )
        )


def test_build_evidence_correction_note_exported_from_prompts() -> None:
    note = build_evidence_correction_note(["pricing", "cleanliness"])
    assert "pricing, cleanliness" in note
    assert "copy evidence verbatim" in note
    assert not hasattr(evidence_check_module, "_build_correction_note")


def test_omitted_attribute_on_correction_moved_to_dropped_and_not_retried() -> None:
    valid_attr = _make_attr(
        attribute_id="staff_behaviour",
        attribute="Staff Behaviour",
        evidence="Staff were polite",
    )
    omitted_attr = _make_attr(
        attribute_id="pricing",
        attribute="Pricing",
        evidence="overpriced bill",
        sentiment=Sentiment.Negative,
        recommended_improvement_area="Review pricing",
    )
    fake_llm = _FakeStructuredLLM([AttributeAnalysisResult(attributes=[])])

    outcome = asyncio.run(
        validate_and_correct(
            _make_review(),
            _make_review_analysis(),
            _make_catalog(),
            [valid_attr, omitted_attr],
            fake_llm,
            category="Hospital / Healthcare",
            max_corrections=2,
        )
    )

    assert len(fake_llm.calls) == 1
    assert outcome.correction_attempts == 1
    assert outcome.attributes == [valid_attr]
    assert outcome.dropped == [
        EvidenceCheck(
            attribute_id="pricing",
            status=EvidenceStatus.Invalid,
            reason="omitted on correction",
        )
    ]


def test_omitted_attribute_not_retried_while_other_failing_attribute_retried() -> None:
    omitted_attr = _make_attr(
        attribute_id="pricing",
        attribute="Pricing",
        evidence="overpriced bill",
        sentiment=Sentiment.Negative,
        recommended_improvement_area="Review pricing",
    )
    still_bad_attr = _make_attr(
        attribute_id="cleanliness",
        attribute="Cleanliness",
        evidence="dirty lobby",
        sentiment=Sentiment.Negative,
        recommended_improvement_area="Clean lobby",
    )
    round1_result = AttributeAnalysisResult(
        attributes=[
            _make_attr(
                attribute_id="cleanliness",
                attribute="Cleanliness",
                evidence="still wrong quote",
                sentiment=Sentiment.Negative,
                recommended_improvement_area="Clean lobby",
            )
        ]
    )
    round2_result = AttributeAnalysisResult(
        attributes=[
            _make_attr(
                attribute_id="cleanliness",
                attribute="Cleanliness",
                evidence="waiting room was dirty",
                sentiment=Sentiment.Negative,
                recommended_improvement_area="Clean lobby",
            )
        ]
    )
    fake_llm = _FakeStructuredLLM([round1_result, round2_result])

    outcome = asyncio.run(
        validate_and_correct(
            _make_review(),
            _make_review_analysis(),
            _make_catalog(),
            [omitted_attr, still_bad_attr],
            fake_llm,
            category="Hospital / Healthcare",
            max_corrections=2,
        )
    )

    assert len(fake_llm.calls) == 2
    assert outcome.correction_attempts == 2
    assert [a.attribute_id for a in outcome.attributes] == ["cleanliness"]
    assert outcome.dropped == [
        EvidenceCheck(
            attribute_id="pricing",
            status=EvidenceStatus.Invalid,
            reason="omitted on correction",
        )
    ]
    second_correction = fake_llm.calls[1]["prompt"].split("Correction request:")[1]
    assert "cleanliness" in second_correction
    assert "pricing" not in second_correction
