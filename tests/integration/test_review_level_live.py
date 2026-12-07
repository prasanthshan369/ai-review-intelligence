import asyncio

import pytest

from core.agents.review_intelligence.nodes import analyze_review
from core.config import Settings
from core.llm import GeminiClient
from core.schemas import ReviewAnalysis, ReviewInput, Sentiment


def _build_live_client() -> GeminiClient:
    settings = Settings()
    api_key = settings.gemini_api_key.get_secret_value().strip()
    if not api_key or api_key == "your-gemini-api-key-here":
        pytest.skip("GEMINI_API_KEY is not configured for live tests")
    return GeminiClient(settings)


@pytest.mark.live
def test_live_mixed_sentiment_review() -> None:
    client = _build_live_client()
    review = ReviewInput(
        review_id="LIVE_MIXED_01",
        brand_name="CarePlus Clinic",
        business_name="CarePlus Clinic Adyar",
        business_category="Hospital / Healthcare",
        review_text=(
            "The staff were very friendly and helpful. The service was quick, "
            "but the waiting area was not clean. Prices are also slightly expensive."
        ),
        star_rating=3,
    )

    result = asyncio.run(analyze_review(review, client))

    assert isinstance(result, ReviewAnalysis)
    assert result.overall_sentiment == Sentiment.Mixed
    assert 0.0 <= result.overall_confidence <= 1.0


@pytest.mark.live
def test_live_sarcastic_five_star_negative_review() -> None:
    client = _build_live_client()
    review = ReviewInput(
        review_id="LIVE_SARCASM_02",
        brand_name="CarePlus Clinic",
        business_name="CarePlus Clinic Adyar",
        business_category="Hospital / Healthcare",
        review_text="Waited 2 hours for a 5 minute check-up. Wonderful time management!",
        star_rating=5,
    )

    result = asyncio.run(analyze_review(review, client))

    assert isinstance(result, ReviewAnalysis)
    assert result.overall_sentiment in {Sentiment.Negative, Sentiment.Mixed}
    assert 0.0 <= result.overall_confidence <= 1.0


@pytest.mark.live
def test_live_tamil_review_returns_english_output() -> None:
    client = _build_live_client()
    review = ReviewInput(
        review_id="LIVE_TAMIL_03",
        brand_name="Spice Garden",
        business_name="Spice Garden T Nagar",
        business_category="Restaurant / Hotel",
        review_text="சாப்பாடு ரொம்ப நல்லா இருந்துச்சு, ஆனா பில் ரொம்ப அதிகம்",
        star_rating=3,
    )

    result = asyncio.run(analyze_review(review, client))

    assert isinstance(result, ReviewAnalysis)
    assert result.overall_sentiment == Sentiment.Mixed
    letters = [ch for ch in result.customer_experience if ch.isalpha()]
    assert letters
    assert all(ch.isascii() for ch in letters)

