import asyncio
import logging
from collections.abc import Callable
from datetime import UTC, date, datetime
from typing import Any, TypeVar

import pytest
from pydantic import BaseModel

from core.agents.review_intelligence import build_review_intelligence_graph, run_agent3
from core.attributes import AttributeCatalog
from core.llm import LLMRateLimitError, LLMResponseError, LLMServerError
from core.schemas import (
    AttributeAnalysisResult,
    AttributeDefinition,
    AttributeSentiment,
    ReviewAnalysis,
    ReviewInput,
    RowStatus,
    Sentiment,
)

T = TypeVar("T", bound=BaseModel)


class _FakeStructuredLLM:
    def __init__(
        self,
        *,
        review_outcomes: list[ReviewAnalysis | Exception] | None = None,
        attribute_outcomes: list[
            AttributeAnalysisResult | Exception | Callable[[str], AttributeAnalysisResult]
        ]
        | None = None,
    ) -> None:
        self._review_outcomes = list(review_outcomes or [])
        self._attribute_outcomes = list(attribute_outcomes or [])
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
        if response_model is ReviewAnalysis:
            outcome: Any = self._review_outcomes.pop(0)
        elif response_model is AttributeAnalysisResult:
            outcome = self._attribute_outcomes.pop(0)
            if callable(outcome):
                outcome = outcome(prompt)
        else:
            raise TypeError(f"Unsupported response_model: {response_model.__name__}")

        if isinstance(outcome, Exception):
            raise outcome
        if not isinstance(outcome, response_model):
            raise TypeError(f"Expected {response_model.__name__}, got {type(outcome).__name__}")
        return outcome


def _make_review(
    *,
    review_id: str = "R101",
    brand_name: str = "Spice Garden",
    business_category: str = "Restaurant / Hotel",
    review_text: str = (
        "Staff were very friendly and service was quick, "
        "but the waiting room was dirty and pricing felt expensive."
    ),
    business_description: str | None = "South Indian restaurant",
    reviewer_name: str | None = "Ananya Krishnan",
) -> ReviewInput:
    return ReviewInput(
        review_id=review_id,
        brand_name=brand_name,
        business_name=f"{brand_name} T Nagar",
        business_category=business_category,
        review_text=review_text,
        star_rating=3,
        business_description=business_description,
        gbp_location_id="loc_tnagar_01",
        reviewer_name=reviewer_name,
        review_date=date(2026, 12, 1),
    )


def _make_review_analysis(sentiment: Sentiment = Sentiment.Mixed) -> ReviewAnalysis:
    return ReviewAnalysis(
        overall_sentiment=sentiment,
        overall_confidence=0.91,
        customer_experience="Friendly staff and fast service, dirty waiting room, high pricing.",
        key_topics=["staff", "service", "cleanliness", "pricing"],
        positive_aspects=["friendly staff", "quick service"],
        negative_aspects=["dirty waiting room", "expensive pricing"],
        complaint_categories=["Cleanliness", "Pricing"],
        customer_intent="Wants cleaner waiting area and fairer pricing.",
        ai_analysis="Mixed review praising staff/service while flagging cleanliness and pricing.",
    )


def _make_attr(
    *,
    attribute_id: str,
    attribute: str,
    evidence: str,
    sentiment: Sentiment = Sentiment.Positive,
    recommended_improvement_area: str | None = None,
    attribute_category: str = "Restaurant / Hotel",
    is_new: bool = False,
) -> AttributeSentiment:
    return AttributeSentiment(
        attribute_id=attribute_id,
        attribute=attribute,
        parent_attribute=None,
        attribute_category=attribute_category,
        sentiment=sentiment,
        confidence=0.9,
        customer_feedback=f"Feedback on {attribute_id}.",
        evidence=evidence,
        recommended_improvement_area=recommended_improvement_area,
        is_new=is_new,
    )


def test_success_path_and_improvement_areas_deduped_in_order() -> None:
    review = _make_review(
        review_text=(
            "Staff were very friendly, cleanliness was poor in the waiting room, "
            "pricing felt expensive, and service quality was fast but rushed."
        )
    )
    attrs = AttributeAnalysisResult(
        attributes=[
            _make_attr(
                attribute_id="staff_behaviour",
                attribute="Staff Behaviour",
                evidence="Staff were very friendly",
                sentiment=Sentiment.Positive,
            ),
            _make_attr(
                attribute_id="cleanliness",
                attribute="Cleanliness",
                evidence="cleanliness was poor in the waiting room",
                sentiment=Sentiment.Negative,
                recommended_improvement_area="Deep-clean waiting room daily",
            ),
            _make_attr(
                attribute_id="pricing",
                attribute="Pricing",
                evidence="pricing felt expensive",
                sentiment=Sentiment.Negative,
                recommended_improvement_area="Review pricing tiers",
            ),
            _make_attr(
                attribute_id="service_quality",
                attribute="Service Quality",
                evidence="service quality was fast but rushed",
                sentiment=Sentiment.Mixed,
                recommended_improvement_area="Balance speed with service consistency",
            ),
            _make_attr(
                attribute_id="waiting_time",
                attribute="Waiting Time",
                evidence="rushed",
                sentiment=Sentiment.Mixed,
                recommended_improvement_area="Review pricing tiers",
            ),
        ]
    )
    fixed_dt = datetime(2026, 12, 7, 16, 15, tzinfo=UTC)
    fake_llm = _FakeStructuredLLM(
        review_outcomes=[_make_review_analysis()],
        attribute_outcomes=[attrs],
    )
    graph = build_review_intelligence_graph(fake_llm, max_corrections=1)

    output = asyncio.run(run_agent3(review, AttributeCatalog(), graph, now=lambda: fixed_dt))

    assert output.review_id == "R101"
    assert output.status == RowStatus.Success
    assert output.error is None
    assert output.analysis == _make_review_analysis()
    assert output.evidence_issues == []
    assert output.processing_date == fixed_dt
    assert [a.attribute_id for a in output.attributes] == [
        "staff_behaviour",
        "cleanliness",
        "pricing",
        "service_quality",
        "waiting_time",
    ]
    assert output.recommended_improvement_areas == [
        "Deep-clean waiting room daily",
        "Review pricing tiers",
        "Balance speed with service consistency",
    ]
    assert len(fake_llm.calls) == 2


def test_node1_llm_error_marks_failed_and_skips_node2() -> None:
    fixed_dt = datetime(2026, 12, 7, 16, 20, tzinfo=UTC)
    fake_llm = _FakeStructuredLLM(
        review_outcomes=[LLMRateLimitError("429 quota exceeded")],
        attribute_outcomes=[AttributeAnalysisResult(attributes=[])],
    )
    graph = build_review_intelligence_graph(fake_llm, max_corrections=1)

    output = asyncio.run(
        run_agent3(_make_review(), AttributeCatalog(), graph, now=lambda: fixed_dt)
    )

    assert output.status == RowStatus.Failed
    assert output.analysis is None
    assert output.attributes == []
    assert output.evidence_issues == []
    assert output.recommended_improvement_areas == []
    assert output.processing_date == fixed_dt
    assert output.error == "LLMRateLimitError: 429 quota exceeded"
    assert len(fake_llm.calls) == 1


def test_node2_llm_error_marks_failed() -> None:
    fake_llm = _FakeStructuredLLM(
        review_outcomes=[_make_review_analysis()],
        attribute_outcomes=[LLMServerError("503 service unavailable")],
    )
    graph = build_review_intelligence_graph(fake_llm, max_corrections=1)

    output = asyncio.run(run_agent3(_make_review(), AttributeCatalog(), graph))

    assert output.status == RowStatus.Failed
    assert output.analysis is None
    assert output.attributes == []
    assert output.evidence_issues == []
    assert output.error == "LLMServerError: 503 service unavailable"
    assert len(fake_llm.calls) == 2


def test_invalid_evidence_corrected_on_retry() -> None:
    initial_attrs = AttributeAnalysisResult(
        attributes=[
            _make_attr(
                attribute_id="staff_behaviour",
                attribute="Staff Behaviour",
                evidence="Staff were very friendly",
                sentiment=Sentiment.Positive,
            ),
            _make_attr(
                attribute_id="pricing",
                attribute="Pricing",
                evidence="prices were way too high",  # paraphrase not in review
                sentiment=Sentiment.Negative,
                recommended_improvement_area="Review pricing tiers",
            ),
        ]
    )
    corrected_attrs = AttributeAnalysisResult(
        attributes=[
            _make_attr(
                attribute_id="pricing",
                attribute="Pricing",
                evidence="pricing felt expensive",
                sentiment=Sentiment.Negative,
                recommended_improvement_area="Review pricing tiers",
            )
        ]
    )
    fake_llm = _FakeStructuredLLM(
        review_outcomes=[_make_review_analysis()],
        attribute_outcomes=[initial_attrs, corrected_attrs],
    )
    graph = build_review_intelligence_graph(fake_llm, max_corrections=1)

    output = asyncio.run(run_agent3(_make_review(), AttributeCatalog(), graph))

    assert output.status == RowStatus.Success
    assert output.evidence_issues == []
    assert [a.attribute_id for a in output.attributes] == ["staff_behaviour", "pricing"]
    assert output.attributes[1].evidence == "pricing felt expensive"
    assert output.recommended_improvement_areas == ["Review pricing tiers"]
    assert len(fake_llm.calls) == 3


def test_invalid_evidence_dropped_fills_evidence_issues_and_still_succeeds() -> None:
    initial_attrs = AttributeAnalysisResult(
        attributes=[
            _make_attr(
                attribute_id="staff_behaviour",
                attribute="Staff Behaviour",
                evidence="Staff were very friendly",
                sentiment=Sentiment.Positive,
            ),
            _make_attr(
                attribute_id="pricing",
                attribute="Pricing",
                evidence="overpriced bill",
                sentiment=Sentiment.Negative,
                recommended_improvement_area="Review pricing tiers",
            ),
        ]
    )
    still_bad_attrs = AttributeAnalysisResult(
        attributes=[
            _make_attr(
                attribute_id="pricing",
                attribute="Pricing",
                evidence="still fabricated quote",
                sentiment=Sentiment.Negative,
                recommended_improvement_area="Review pricing tiers",
            )
        ]
    )
    fake_llm = _FakeStructuredLLM(
        review_outcomes=[_make_review_analysis()],
        attribute_outcomes=[initial_attrs, still_bad_attrs],
    )
    graph = build_review_intelligence_graph(fake_llm, max_corrections=1)

    output = asyncio.run(run_agent3(_make_review(), AttributeCatalog(), graph))

    assert output.status == RowStatus.Success
    assert [a.attribute_id for a in output.attributes] == ["staff_behaviour"]
    assert output.evidence_issues == ["pricing: Invalid (not found in review)"]
    assert output.recommended_improvement_areas == []


def test_unknown_category_passes_empty_catalog_and_succeeds() -> None:
    review = _make_review(
        business_category="Coworking Space",
        business_description="Shared workspace with high-speed Wi-Fi.",
        review_text="Fast wifi speed made remote calls effortless.",
    )
    attrs = AttributeAnalysisResult(
        attributes=[
            _make_attr(
                attribute_id="wifi_speed",
                attribute="WiFi Speed",
                evidence="Fast wifi speed",
                sentiment=Sentiment.Positive,
                attribute_category="Coworking Space",
                is_new=True,
            )
        ]
    )
    fake_llm = _FakeStructuredLLM(
        review_outcomes=[_make_review_analysis(Sentiment.Positive)],
        attribute_outcomes=[attrs],
    )
    graph = build_review_intelligence_graph(fake_llm, max_corrections=1)

    output = asyncio.run(run_agent3(review, AttributeCatalog(), graph))

    assert output.status == RowStatus.Success
    assert len(output.attributes) == 1
    assert output.attributes[0].attribute_id == "wifi_speed"
    assert output.attributes[0].is_new is True
    assert output.attributes[0].attribute_category == "Coworking Space"
    node2_prompt = fake_llm.calls[1]["prompt"]
    assert "None configured: propose attributes from the business description and review" in (
        node2_prompt
    )


def test_non_llm_exception_propagates() -> None:
    fake_llm = _FakeStructuredLLM(
        review_outcomes=[RuntimeError("unexpected parser crash")],
    )
    graph = build_review_intelligence_graph(fake_llm, max_corrections=1)

    with pytest.raises(RuntimeError, match="unexpected parser crash"):
        asyncio.run(run_agent3(_make_review(), AttributeCatalog(), graph))


def test_brand_a_custom_attribute_scoped_to_brand_a_only() -> None:
    catalog = AttributeCatalog()
    catalog.add_custom_attribute(
        "Brand A",
        AttributeDefinition(
            attribute_id="valet_parking",
            name="Valet Parking",
            category="Restaurant / Hotel",
            parent_id=None,
        ),
    )

    def answer_attrs(prompt: str) -> AttributeAnalysisResult:
        if "valet_parking | Valet Parking" in prompt:
            return AttributeAnalysisResult(
                attributes=[
                    _make_attr(
                        attribute_id="valet_parking",
                        attribute="Valet Parking",
                        evidence="valet parking was seamless",
                        sentiment=Sentiment.Positive,
                    )
                ]
            )
        return AttributeAnalysisResult(
            attributes=[
                _make_attr(
                    attribute_id="staff_behaviour",
                    attribute="Staff Behaviour",
                    evidence="Staff were helpful",
                    sentiment=Sentiment.Positive,
                )
            ]
        )

    fake_llm = _FakeStructuredLLM(
        review_outcomes=[
            _make_review_analysis(Sentiment.Positive),
            _make_review_analysis(Sentiment.Positive),
        ],
        attribute_outcomes=[answer_attrs, answer_attrs],
    )
    graph = build_review_intelligence_graph(fake_llm, max_corrections=1)

    review_a = _make_review(
        review_id="RA_1",
        brand_name="Brand A",
        review_text="valet parking was seamless.",
    )
    review_b = _make_review(
        review_id="RB_1",
        brand_name="Brand B",
        review_text="Staff were helpful.",
    )

    out_a = asyncio.run(run_agent3(review_a, catalog, graph))
    out_b = asyncio.run(run_agent3(review_b, catalog, graph))

    assert out_a.attributes[0].attribute_id == "valet_parking"
    assert out_a.attributes[0].is_new is False
    assert out_b.attributes[0].attribute_id == "staff_behaviour"
    brand_a_prompt = fake_llm.calls[1]["prompt"]
    brand_b_prompt = fake_llm.calls[3]["prompt"]
    assert "valet_parking | Valet Parking" in brand_a_prompt
    assert "valet_parking | Valet Parking" not in brand_b_prompt


def test_logs_and_error_exclude_review_text_and_pii(caplog: pytest.LogCaptureFixture) -> None:
    secret_review = "SENSITIVE_REVIEW_BODY_999"
    secret_reviewer = "SENSITIVE_REVIEWER_PII_888"

    success_llm = _FakeStructuredLLM(
        review_outcomes=[_make_review_analysis()],
        attribute_outcomes=[
            AttributeAnalysisResult(
                attributes=[
                    _make_attr(
                        attribute_id="staff_behaviour",
                        attribute="Staff Behaviour",
                        evidence=secret_review,
                        sentiment=Sentiment.Positive,
                    )
                ]
            )
        ],
    )
    review = _make_review(
        review_id="R_SEC",
        review_text=f"{secret_review} and good service",
        reviewer_name=secret_reviewer,
    )
    failed_llm = _FakeStructuredLLM(
        review_outcomes=[LLMRateLimitError(f"rate limit while reading {review.review_text}")],
    )
    response_err_llm = _FakeStructuredLLM(
        review_outcomes=[
            LLMResponseError(
                f"Invalid structured response for ReviewAnalysis: input_value='{secret_review}'",
                raw_text=secret_review,
            )
        ],
    )

    with caplog.at_level(logging.DEBUG, logger="core.agents.review_intelligence"):
        success_out = asyncio.run(
            run_agent3(review, AttributeCatalog(), build_review_intelligence_graph(success_llm))
        )
        failed_out = asyncio.run(
            run_agent3(review, AttributeCatalog(), build_review_intelligence_graph(failed_llm))
        )
        response_err_out = asyncio.run(
            run_agent3(
                review, AttributeCatalog(), build_review_intelligence_graph(response_err_llm)
            )
        )

    assert success_out.status == RowStatus.Success
    assert failed_out.status == RowStatus.Failed
    assert response_err_out.status == RowStatus.Failed
    assert failed_out.error is not None
    assert response_err_out.error == (
        "LLMResponseError: Invalid structured response for ReviewAnalysis"
    )
    assert secret_review not in failed_out.error
    assert secret_review not in response_err_out.error
    assert caplog.records
    all_logs = " ".join(record.getMessage() for record in caplog.records)
    assert "R_SEC" in all_logs
    assert "Success" in all_logs
    assert "Failed" in all_logs
    assert secret_review not in all_logs
    assert secret_reviewer not in all_logs

