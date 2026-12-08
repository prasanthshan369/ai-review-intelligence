import asyncio
import math

import pytest
from pydantic import SecretStr

from core.agents.response_generator import cosine_similarity
from core.config import Settings
from core.embeddings import Embedder, FakeEmbedder, GeminiEmbedder, build_embedder


def _embed(embedder: FakeEmbedder, *texts: str) -> list[list[float]]:
    return asyncio.run(embedder.embed(list(texts)))


def test_fake_embedder_is_deterministic_and_normalized() -> None:
    embedder = FakeEmbedder(64)
    first, second = _embed(embedder, "Thank you for visiting!", "Thank you for visiting!")
    assert first == second
    assert len(first) == 64
    assert math.sqrt(sum(v * v for v in first)) == pytest.approx(1.0)
    assert _embed(FakeEmbedder(64), "Thank you for visiting!")[0] == first  # new instance


def test_identical_text_ignores_case_and_punctuation() -> None:
    a, b = _embed(FakeEmbedder(64), "Thank you for visiting!", "THANK you, for visiting")
    assert cosine_similarity(a, b) == pytest.approx(1.0)


def test_similar_wording_scores_higher_than_different_wording() -> None:
    base, similar, different = _embed(
        FakeEmbedder(256),
        "thank you for your valuable feedback",
        "thank you for your wonderful feedback",
        "our chef roasts fresh coffee beans every morning",
    )
    assert cosine_similarity(base, similar) > cosine_similarity(base, different)


def test_fake_embedder_rejects_text_without_tokens_and_bad_dimensions() -> None:
    with pytest.raises(ValueError, match="word tokens"):
        _embed(FakeEmbedder(8), "!!!")
    with pytest.raises(ValueError, match="dimensions"):
        FakeEmbedder(0)


def test_fake_embedder_satisfies_protocol() -> None:
    embedder: Embedder = FakeEmbedder(16)
    assert embedder.dimensions == 16


def test_factory_returns_fake_embedder_for_fake_provider() -> None:
    settings = Settings(response_embedding_provider="fake", response_embedding_dimensions=32)
    embedder = build_embedder(settings)
    assert isinstance(embedder, FakeEmbedder)
    assert embedder.dimensions == 32


def test_factory_returns_gemini_embedder_for_gemini_provider() -> None:
    settings = Settings(
        response_embedding_provider="gemini", gemini_api_key=SecretStr("test-key")
    )
    assert isinstance(build_embedder(settings), GeminiEmbedder)
