import asyncio
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import pytest
from qdrant_client import AsyncQdrantClient

from core.agents.response_generator import (
    ContextUnavailableError,
    ResponseVectorStore,
    detect_language_hint,
    resolve_target_language,
)
from core.agents.response_generator.nodes import build_response_context
from core.embeddings import FakeEmbedder
from core.schemas import (
    MAX_CONTEXT_EXAMPLE_CHARS,
    Agent3Output,
    ApprovalStatus,
    BrandVoice,
    GuardrailCategory,
    ResponseContext,
    ResponseRequest,
    ReviewAnalysis,
    ReviewInput,
    RowStatus,
    Sentiment,
    StoredResponse,
)

DIMS = 64
BRAND = "ABC Cafe"
_NOW = datetime(2026, 12, 8, 10, 30, tzinfo=UTC)
EMBEDDER = FakeEmbedder(DIMS)

STAFF_REVIEW = "The staff were very friendly and the service was quick."


def _review(text: str = STAFF_REVIEW, **overrides: Any) -> ReviewInput:
    data: dict[str, Any] = {
        "review_id": "R201",
        "brand_name": BRAND,
        "business_name": "ABC Cafe - Anna Nagar",
        "business_category": "Restaurant / Hotel",
        "review_text": text,
        "star_rating": 5,
        "gbp_location_id": "locations/anna-nagar",
    }
    data.update(overrides)
    return ReviewInput(**data)


def _analysis(sentiment: Sentiment = Sentiment.Positive, **overrides: Any) -> ReviewAnalysis:
    data: dict[str, Any] = {
        "overall_sentiment": sentiment,
        "overall_confidence": 0.9,
        "customer_experience": "Friendly staff and quick service",
        "key_topics": ["staff_behaviour", "waiting_time"],
        "positive_aspects": ["staff were very friendly", "service was quick"],
        "negative_aspects": [],
        "complaint_categories": [],
        "customer_intent": "Praise",
        "ai_analysis": "Positive review of staff.",
    }
    data.update(overrides)
    return ReviewAnalysis(**data)


def _request(
    review: ReviewInput | None = None,
    analysis: ReviewAnalysis | None = None,
    *,
    failed_error: str | None = None,
    brand_voice: BrandVoice | None = None,
) -> ResponseRequest:
    review = review or _review()
    if failed_error is not None:
        agent3 = Agent3Output(
            review_id=review.review_id,
            status=RowStatus.Failed,
            processing_date=_NOW,
            error=failed_error,
        )
    else:
        agent3 = Agent3Output(
            review_id=review.review_id,
            status=RowStatus.Success,
            analysis=analysis or _analysis(),
            processing_date=_NOW,
        )
    return ResponseRequest(
        review=review, analysis=agent3, brand_voice=brand_voice or BrandVoice(brand_name=BRAND)
    )


def _stored(text: str, **overrides: Any) -> StoredResponse:
    data: dict[str, Any] = {
        "response_id": uuid4(),
        "review_id": "R100",
        "brand_name": BRAND,
        "business_name": "ABC Cafe - Anna Nagar",
        "gbp_location_id": "locations/anna-nagar",
        "approval_status": ApprovalStatus.Pending,
        "generated_response": text,
        "response_language": "English",
        "created_at": _NOW,
    }
    data.update(overrides)
    return StoredResponse(**data)


async def _seed(store: ResponseVectorStore, *responses: StoredResponse) -> None:
    for response in responses:
        [vector] = await EMBEDDER.embed([response.generated_response])
        await store.upsert(response, vector)


async def _vector(text: str = STAFF_REVIEW) -> list[float]:
    [vector] = await EMBEDDER.embed([text])
    return vector


def _run(test: Callable[[ResponseVectorStore], Awaitable[None]]) -> None:
    async def _main() -> None:
        store = ResponseVectorStore(
            AsyncQdrantClient(location=":memory:"), collection_name="ctx", dimensions=DIMS
        )
        await store.ensure_collection()
        try:
            await test(store)
        finally:
            await store.close()

    asyncio.run(_main())


class _ExplodingStore:
    """Any search call fails the test: proves the node skipped the store."""

    def __getattr__(self, name: str) -> Any:
        raise AssertionError(f"store.{name} must not be called")


def _build_without_store(request: ResponseRequest, **kwargs: Any) -> ResponseContext:
    options: dict[str, Any] = {"review_vector": None, "top_k": 3}
    options.update(kwargs)
    return asyncio.run(
        build_response_context(request, store=_ExplodingStore(), **options)  # type: ignore[arg-type]
    )


# --- Agent 3 mapping and M6 ---


def test_agent3_fields_are_mapped() -> None:
    context = _build_without_store(_request())

    assert context.review.review_id == "R201"
    assert context.sentiment == Sentiment.Positive
    assert context.customer_experience == "Friendly staff and quick service"
    assert context.positive_aspects == ["staff were very friendly", "service was quick"]
    assert context.negative_aspects == []
    assert context.key_topics == ["staff_behaviour", "waiting_time"]
    assert context.complaint_categories == []
    assert context.customer_intent == "Praise"
    assert context.target_language == "en"
    assert context.refund_requested is False
    assert context.review_findings == []


def test_failed_agent3_row_raises_without_store_call() -> None:
    request = _request(failed_error="Gemini rate limit")

    with pytest.raises(ContextUnavailableError, match="Agent 3 analysis failed: Gemini rate limit"):
        _build_without_store(request, review_vector=[0.1] * DIMS)


def test_negative_top_k_is_rejected() -> None:
    with pytest.raises(ValueError, match="top_k"):
        _build_without_store(_request(), top_k=-1)


# --- Guardrail hints ---


def test_refund_requested_true_for_refund_review() -> None:
    review = _review("Coffee was cold. I want a refund.", star_rating=2)
    context = _build_without_store(_request(review, _analysis(Sentiment.Negative)))

    assert context.refund_requested is True


def test_legal_and_financial_review_findings_are_carried() -> None:
    review = _review(
        "You charged me twice. Refund now or I'm going to consumer court!", star_rating=1
    )
    context = _build_without_store(_request(review, _analysis(Sentiment.Negative)))

    categories = {finding.category for finding in context.review_findings}
    assert categories == {GuardrailCategory.LegalComplaint, GuardrailCategory.FinancialComplaint}
    assert context.refund_requested is True


# --- History retrieval ---


def test_previous_responses_exclude_same_review_other_brands_and_rejected() -> None:
    async def scenario(store: ResponseVectorStore) -> None:
        await _seed(
            store,
            _stored("Thank you, our friendly staff loved serving you quickly."),
            _stored("Glad the service was quick, see you soon.", review_id="R150"),
            _stored("Own earlier reply about friendly staff.", review_id="R201"),
            _stored("Other brand reply about friendly staff.", brand_name="XYZ Diner"),
            _stored(
                "Rejected reply about friendly staff.",
                approval_status=ApprovalStatus.Rejected,
            ),
        )
        context = await build_response_context(
            _request(), store=store, review_vector=await _vector(), top_k=5
        )

        assert sorted(context.previous_responses) == [
            "Glad the service was quick, see you soon.",
            "Thank you, our friendly staff loved serving you quickly.",
        ]
        assert context.approved_examples == []

    _run(scenario)


def test_approved_examples_only_approved_and_deduped_from_previous() -> None:
    approved_text = "Thank you for praising our friendly staff and quick service!"

    async def scenario(store: ResponseVectorStore) -> None:
        await _seed(
            store,
            _stored(approved_text, approval_status=ApprovalStatus.Approved),
            _stored("A pending reply about our friendly staff.", review_id="R150"),
            _stored(
                "Approved reply for this same review.",
                review_id="R201",
                approval_status=ApprovalStatus.Approved,
            ),
        )
        context = await build_response_context(
            _request(), store=store, review_vector=await _vector(), top_k=5
        )

        assert context.approved_examples == [approved_text]
        # The approved reply is also Pending+Approved history; it is shown only once.
        assert context.previous_responses == ["A pending reply about our friendly staff."]

    _run(scenario)


def test_duplicate_texts_are_deduped_and_long_texts_capped() -> None:
    long_text = "friendly staff " * 60

    async def scenario(store: ResponseVectorStore) -> None:
        await _seed(
            store,
            _stored("Thanks for visiting our friendly staff!", review_id="R1"),
            _stored("thanks   for visiting our FRIENDLY staff!", review_id="R2"),
            _stored(long_text.strip(), review_id="R3"),
        )
        context = await build_response_context(
            _request(), store=store, review_vector=await _vector(), top_k=5
        )

        assert len(context.previous_responses) == 2
        capped = [text for text in context.previous_responses if text.endswith("…")]
        assert len(capped) == 1
        assert len(capped[0]) == MAX_CONTEXT_EXAMPLE_CHARS

    _run(scenario)


def test_no_review_vector_or_zero_top_k_skips_store() -> None:
    without_vector = _build_without_store(_request(), review_vector=None, top_k=3)
    zero_k = _build_without_store(_request(), review_vector=[0.1] * DIMS, top_k=0)

    for context in (without_vector, zero_k):
        assert context.previous_responses == []
        assert context.approved_examples == []


def test_context_rejects_example_longer_than_cap() -> None:
    context = _build_without_store(_request())
    data = context.model_dump()
    data["approved_examples"] = ["x" * (MAX_CONTEXT_EXAMPLE_CHARS + 1)]

    with pytest.raises(ValueError):
        ResponseContext.model_validate(data)


# --- Language hint ---


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("The food was excellent", "en"),
        (STAFF_REVIEW, "en"),
        ("Food romba nalla irundhuchu", None),
        ("The food was bahut accha", None),
        ("Excellent!", None),
        ("சாப்பாடு மிகவும் அருமையாக இருந்தது", "ta"),
        ("खाना बहुत स्वादिष्ट था", "hi"),
        ("భోజనం చాలా బాగుంది", "te"),
        ("ಊಟ ತುಂಬಾ ಚೆನ್ನಾಗಿತ್ತು", "kn"),
        ("ഭക്ഷണം വളരെ നല്ലതായിരുന്നു", "ml"),
        ("খাবার খুব ভালো ছিল", "bn"),
        ("The food was great, சாப்பாடு அருமை", None),
        ("12345 !!! 🙂", None),
    ],
)
def test_detect_language_hint(text: str, expected: str | None) -> None:
    assert detect_language_hint(text) == expected


def test_brand_preferred_language_overrides_hint() -> None:
    voice = BrandVoice(brand_name=BRAND, preferred_language="ta")

    assert resolve_target_language(voice, "en") == "ta"
    assert resolve_target_language(BrandVoice(brand_name=BRAND), "hi") == "hi"
    assert resolve_target_language(BrandVoice(brand_name=BRAND), None) is None


def test_context_uses_brand_language_over_review_script() -> None:
    voice = BrandVoice(brand_name=BRAND, preferred_language="English")
    review = _review("சாப்பாடு மிகவும் அருமையாக இருந்தது")

    context = _build_without_store(_request(review, brand_voice=voice))

    assert context.target_language == "English"


def test_tanglish_review_leaves_language_to_llm() -> None:
    context = _build_without_store(_request(_review("Food romba nalla irundhuchu")))

    assert context.target_language is None
