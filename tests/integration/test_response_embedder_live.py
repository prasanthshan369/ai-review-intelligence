import asyncio
import math

import pytest

from core.agents.response_generator import cosine_similarity
from core.config import Settings
from core.embeddings import GeminiEmbedder

TEXTS = ["Thank you for visiting ABC Cafe!", "Our team loved serving you."]


@pytest.mark.live
def test_live_gemini_embeds_two_texts_in_one_call() -> None:
    settings = Settings()
    api_key = settings.gemini_api_key.get_secret_value().strip()
    if not api_key or api_key == "your-gemini-api-key-here":
        pytest.skip("GEMINI_API_KEY is not configured for live tests")

    vectors = asyncio.run(GeminiEmbedder(settings).embed(TEXTS))

    assert len(vectors) == 2
    for vector in vectors:
        assert len(vector) == settings.response_embedding_dimensions
        # Truncated Gemini embeddings (output_dimensionality < full size) may not be
        # unit-length; Qdrant cosine normalises anyway. A loose bound catches broken vectors.
        assert math.sqrt(sum(v * v for v in vector)) == pytest.approx(1.0, abs=0.05)
    print(f"cosine={cosine_similarity(vectors[0], vectors[1]):.4f}")
