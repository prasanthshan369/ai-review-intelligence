import asyncio

import pytest

from core.agents.review_intelligence.nodes import analyze_attributes
from core.attributes import AttributeCatalog
from core.config import Settings
from core.llm import GeminiClient
from core.schemas import ReviewAnalysis, ReviewInput, Sentiment


@pytest.mark.live
def test_live_restaurant_attribute_extraction() -> None:
    settings = Settings()
    api_key = settings.gemini_api_key.get_secret_value().strip()
    if not api_key or api_key == "your-gemini-api-key-here":
        pytest.skip("GEMINI_API_KEY is not configured for live tests")

    client = GeminiClient(settings)
    category = "Restaurant / Hotel"
    attributes = AttributeCatalog().get_attributes(category)

    review = ReviewInput(
        review_id="LIVE_ATTR_01",
        brand_name="Spice Garden",
        business_name="Spice Garden T Nagar",
        business_category=category,
        review_text=(
            "The staff were very friendly and helpful. The service was quick, "
            "but the waiting area was not clean. Prices are also slightly expensive."
        ),
        star_rating=3,
    )
    review_analysis = ReviewAnalysis(
        overall_sentiment=Sentiment.Mixed,
        overall_confidence=0.9,
        customer_experience=(
            "Friendly staff and quick service, but unclean waiting area and high prices."
        ),
        key_topics=["staff", "service", "cleanliness", "pricing"],
        positive_aspects=["friendly and helpful staff", "quick service"],
        negative_aspects=["unclean waiting area", "expensive prices"],
        complaint_categories=["Cleanliness", "Pricing"],
        customer_intent=(
            "Appreciated staff and speed, wants cleaner waiting area and fairer prices."
        ),
        ai_analysis=(
            "Mixed feedback praising staff and service speed while criticizing "
            "cleanliness and pricing."
        ),
    )

    result = asyncio.run(
        analyze_attributes(
            review,
            review_analysis,
            attributes,
            client,
            category=category,
        )
    )

    by_id = {item.attribute_id: item for item in result}
    assert by_id["staff_behaviour"].sentiment == Sentiment.Positive
    assert by_id["cleanliness"].sentiment == Sentiment.Negative
    assert by_id["pricing"].sentiment == Sentiment.Negative
    assert "food_quality" not in by_id
    assert "taste" not in by_id
    assert "portion_size" not in by_id
