import asyncio
import logging
from datetime import UTC, datetime
from typing import Any, TypeVar

import pytest
from pydantic import BaseModel

from core.agents.review_intelligence import build_review_intelligence_graph, run_agent3_batch
from core.attributes import AttributeCatalog
from core.llm import LLMRateLimitError
from core.schemas import (
    AttributeAnalysisResult,
    AttributeSentiment,
    BatchAnalysisResponse,
    ReviewAnalysis,
    ReviewInput,
    RowStatus,
    Sentiment,
)

T = TypeVar("T", bound=BaseModel)


class _BatchFakeLLM:
    def __init__(self, handler: Any) -> None:
        self._handler = handler
        self.calls: list[dict[str, Any]] = []
        self.active_calls = 0
        self.max_active_calls = 0

    async def generate_structured(
        self,
        prompt: str,
        response_model: type[T],
        *,
        system_instruction: str | None = None,
        temperature: float = 0.2,
    ) -> T:
        self.active_calls += 1
        self.max_active_calls = max(self.max_active_calls, self.active_calls)
        try:
            self.calls.append({"prompt": prompt, "response_model": response_model})
            await asyncio.sleep(0)
            outcome = self._handler(prompt, response_model)
            if isinstance(outcome, Exception):
                raise outcome
            if not isinstance(outcome, response_model):
                raise TypeError(
                    f"Expected {response_model.__name__}, got {type(outcome).__name__}"
                )
            return outcome
        finally:
            self.active_calls -= 1


def _make_review(
    review_id: str,
    *,
    review_text: str = "Staff were polite, but prices were expensive.",
    reviewer_name: str = "Ananya Krishnan",
) -> ReviewInput:
    return ReviewInput(
        review_id=review_id,
        brand_name="Spice Garden",
        business_name="Spice Garden T Nagar",
        business_category="Restaurant / Hotel",
        review_text=review_text,
        star_rating=3,
        reviewer_name=reviewer_name,
    )


def _make_analysis(sentiment: Sentiment = Sentiment.Mixed) -> ReviewAnalysis:
    return ReviewAnalysis(
        overall_sentiment=sentiment,
        overall_confidence=0.9,
        customer_experience="Polite staff, expensive prices.",
        key_topics=["staff", "pricing"],
        positive_aspects=["polite staff"],
        negative_aspects=["expensive prices"],
        complaint_categories=["Pricing"],
        customer_intent="Wants fairer pricing.",
        ai_analysis="Mixed review praising staff while flagging pricing.",
    )


def _make_attrs() -> AttributeAnalysisResult:
    return AttributeAnalysisResult(
        attributes=[
            AttributeSentiment(
                attribute_id="staff_behaviour",
                attribute="Staff Behaviour",
                parent_attribute=None,
                attribute_category="Restaurant / Hotel",
                sentiment=Sentiment.Positive,
                confidence=0.95,
                customer_feedback="Staff were polite.",
                evidence="Staff were polite",
            ),
            AttributeSentiment(
                attribute_id="pricing",
                attribute="Pricing",
                parent_attribute=None,
                attribute_category="Restaurant / Hotel",
                sentiment=Sentiment.Negative,
                confidence=0.88,
                customer_feedback="Prices felt expensive.",
                evidence="prices were expensive",
                recommended_improvement_area="Review menu pricing",
            ),
        ]
    )


def test_batch_preserves_order_and_respects_concurrency_limit() -> None:
    reviews = [_make_review(f"R{i}") for i in range(1, 7)]

    def handle(_: str, model: type[BaseModel]) -> BaseModel:
        if model is ReviewAnalysis:
            return _make_analysis()
        return _make_attrs()

    fake_llm = _BatchFakeLLM(handle)
    graph = build_review_intelligence_graph(fake_llm, max_corrections=1)
    fixed_dt = datetime(2026, 12, 7, 16, 30, tzinfo=UTC)

    batch = asyncio.run(
        run_agent3_batch(
            reviews,
            AttributeCatalog(),
            graph,
            concurrency=2,
            recurring_min_mentions=2,
            now=lambda: fixed_dt,
        )
    )

    assert isinstance(batch, BatchAnalysisResponse)
    assert fake_llm.max_active_calls == 2
    assert [item.review_id for item in batch.results] == [f"R{i}" for i in range(1, 7)]
    assert batch.total == 6
    assert batch.succeeded == 6
    assert batch.failed == 0
    assert all(item.processing_date == fixed_dt for item in batch.results)
    assert [item.attribute_id for item in batch.recurring_positive] == ["staff_behaviour"]
    assert [item.attribute_id for item in batch.recurring_negative] == ["pricing"]


def test_batch_handles_llm_error_and_unexpected_runtime_error_per_row(
    caplog: pytest.LogCaptureFixture,
) -> None:
    reviews = [
        _make_review("R1", review_text="TAG_OK_1 Staff were polite, prices were expensive."),
        _make_review("R2", review_text="TAG_LLM_ERR Staff were polite, prices were expensive."),
        _make_review("R3", review_text="TAG_RUNTIME_ERR Staff were polite, prices were expensive."),
        _make_review("R4", review_text="TAG_OK_4 Staff were polite, prices were expensive."),
    ]

    def handle(prompt: str, model: type[BaseModel]) -> BaseModel:
        if "TAG_LLM_ERR" in prompt:
            raise LLMRateLimitError("429 quota exceeded")
        if "TAG_RUNTIME_ERR" in prompt:
            raise RuntimeError("unexpected bug")
        if model is ReviewAnalysis:
            return _make_analysis()
        return _make_attrs()

    fake_llm = _BatchFakeLLM(handle)
    graph = build_review_intelligence_graph(fake_llm, max_corrections=1)

    with caplog.at_level(logging.DEBUG, logger="core.agents.review_intelligence"):
        batch = asyncio.run(
            run_agent3_batch(
                reviews,
                AttributeCatalog(),
                graph,
                concurrency=2,
                recurring_min_mentions=2,
            )
        )

    assert batch.total == 4
    assert batch.succeeded == 2
    assert batch.failed == 2
    assert [r.status for r in batch.results] == [
        RowStatus.Success,
        RowStatus.Failed,
        RowStatus.Failed,
        RowStatus.Success,
    ]
    assert batch.results[1].error == "LLMRateLimitError: 429 quota exceeded"
    assert batch.results[2].error == "Unexpected error: RuntimeError"
    assert [item.attribute_id for item in batch.recurring_positive] == ["staff_behaviour"]
    assert [item.attribute_id for item in batch.recurring_negative] == ["pricing"]

    error_logs = [
        rec.getMessage() for rec in caplog.records if rec.levelno == logging.ERROR
    ]
    assert len(error_logs) == 1
    assert "R3" in error_logs[0]


def test_duplicate_review_ids_rejected_with_zero_llm_calls() -> None:
    fake_llm = _BatchFakeLLM(lambda *_: _make_analysis())
    graph = build_review_intelligence_graph(fake_llm, max_corrections=1)

    with pytest.raises(ValueError, match="Duplicate review_id"):
        asyncio.run(
            run_agent3_batch(
                [_make_review("R1"), _make_review("R1")],
                AttributeCatalog(),
                graph,
                concurrency=2,
            )
        )

    assert fake_llm.calls == []


def test_empty_batch_and_no_review_text_in_logs(caplog: pytest.LogCaptureFixture) -> None:
    fake_llm = _BatchFakeLLM(
        lambda _, model: _make_analysis() if model is ReviewAnalysis else _make_attrs()
    )
    graph = build_review_intelligence_graph(fake_llm, max_corrections=1)

    empty = asyncio.run(run_agent3_batch([], AttributeCatalog(), graph, concurrency=2))
    assert empty.total == 0
    assert empty.succeeded == 0
    assert empty.failed == 0
    assert empty.results == []
    assert empty.attribute_importance == []
    assert empty.recurring_positive == []
    assert empty.recurring_negative == []
    assert fake_llm.calls == []

    secret_review = "SENSITIVE_BATCH_REVIEW_BODY_555"
    secret_reviewer = "SENSITIVE_BATCH_PII_666"
    review = _make_review(
        "R_LOG",
        review_text=f"{secret_review} Staff were polite, prices were expensive.",
        reviewer_name=secret_reviewer,
    )
    with caplog.at_level(logging.DEBUG, logger="core.agents.review_intelligence"):
        batch = asyncio.run(run_agent3_batch([review], AttributeCatalog(), graph))

    assert batch.succeeded == 1
    all_logs = " ".join(rec.getMessage() for rec in caplog.records)
    assert "total=1 succeeded=1 failed=0" in all_logs
    assert secret_review not in all_logs
    assert secret_reviewer not in all_logs


def test_unexpected_runtime_error_message_with_review_text_never_in_caplog(
    caplog: pytest.LogCaptureFixture,
) -> None:
    secret_review = "CONFIDENTIAL_REVIEW_TEXT_FOR_RUNTIME_ERROR_42"
    review = _make_review("R_BOOM", review_text=secret_review)

    def handle(_: str, __: type[BaseModel]) -> BaseModel:
        raise RuntimeError(f"unexpected failure while parsing {secret_review}")

    fake_llm = _BatchFakeLLM(handle)
    graph = build_review_intelligence_graph(fake_llm, max_corrections=1)

    with caplog.at_level(logging.DEBUG, logger="core.agents.review_intelligence"):
        batch = asyncio.run(run_agent3_batch([review], AttributeCatalog(), graph))

    assert batch.total == 1
    assert batch.failed == 1
    assert batch.results[0].status == RowStatus.Failed
    assert batch.results[0].error == "Unexpected error: RuntimeError"

    error_records = [rec for rec in caplog.records if rec.levelno == logging.ERROR]
    assert len(error_records) == 1
    assert error_records[0].exc_info is None
    assert "R_BOOM" in error_records[0].getMessage()
    assert "RuntimeError" in error_records[0].getMessage()
    assert secret_review not in caplog.text
    assert all(secret_review not in rec.getMessage() for rec in caplog.records)


def test_run_agent3_batch_invokes_on_review_complete_per_review() -> None:
    reviews = [
        _make_review("R1", review_text="Staff were polite."),
        _make_review("R2", review_text="FAIL_THIS_REVIEW Staff were polite."),
    ]

    def handle(prompt: str, model: type[BaseModel]) -> BaseModel:
        if "FAIL_THIS_REVIEW" in prompt:
            raise LLMRateLimitError("rate limited")
        return _make_analysis() if model is ReviewAnalysis else _make_attrs()

    fake_llm = _BatchFakeLLM(handle)
    graph = build_review_intelligence_graph(fake_llm, max_corrections=1)
    seen: list[tuple[str, RowStatus]] = []

    async def _on_done(item: Any) -> None:
        await asyncio.sleep(0)
        seen.append((item.review_id, item.status))

    batch = asyncio.run(
        run_agent3_batch(reviews, AttributeCatalog(), graph, on_review_complete=_on_done)
    )

    assert batch.total == 2
    assert len(seen) == 2
    assert dict(seen) == {"R1": RowStatus.Success, "R2": RowStatus.Failed}


