import asyncio

import pytest

from core.agents.review_intelligence import build_review_intelligence_graph, run_agent3
from core.attributes import AttributeCatalog
from core.config import Settings
from core.llm import GeminiClient
from core.schemas import ReviewInput, RowStatus, Sentiment
from core.validation import EvidenceStatus, check_evidence


@pytest.mark.live
def test_agent3_live_r101_restaurant_end_to_end() -> None:
    settings = Settings()
    api_key = settings.gemini_api_key.get_secret_value().strip()
    if not api_key or api_key == "your-gemini-api-key-here":
        pytest.skip("GEMINI_API_KEY is not configured for live tests")

    review = ReviewInput(
        review_id="R101",
        brand_name="Spice Garden",
        business_name="Spice Garden T Nagar",
        business_category="Restaurant / Hotel",
        review_text=(
            "The staff were very polite and the service was quick, "
            "but the waiting room was dirty and prices are way too high."
        ),
        star_rating=3,
    )

    client = GeminiClient(settings)
    graph = build_review_intelligence_graph(
        client, max_corrections=settings.evidence_correction_retries
    )
    output = asyncio.run(run_agent3(review, AttributeCatalog(), graph))

    assert output.status == RowStatus.Success
    assert output.analysis is not None
    assert output.analysis.overall_sentiment == Sentiment.Mixed

    by_id = {attr.attribute_id: attr for attr in output.attributes}
    assert by_id["cleanliness"].sentiment == Sentiment.Negative
    assert by_id["pricing"].sentiment == Sentiment.Negative

    for attr in output.attributes:
        assert check_evidence(review.review_text, attr).status == EvidenceStatus.Valid

