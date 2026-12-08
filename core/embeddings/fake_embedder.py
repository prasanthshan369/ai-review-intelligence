"""Deterministic offline embedder for dev and tests. Status: Mock (not semantic embeddings)."""

import hashlib
import math
import re
import unicodedata
from collections.abc import Sequence

_TOKEN_PATTERN = re.compile(r"\w+")


def _bucket(token: str, dimensions: int) -> int:
    # sha256 instead of hash(): Python's str hash is salted per process, which would make
    # vectors (and any data/qdrant history written with them) differ between runs.
    digest = hashlib.sha256(token.encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big") % dimensions


class FakeEmbedder:
    """Hashed bag-of-words over lowercase word tokens, L2-normalized.

    Identical text gives cosine 1.0, and replies sharing more words score higher. It has no
    notion of meaning: paraphrases with different words score low. Never use it for real data.
    """

    def __init__(self, dimensions: int) -> None:
        if dimensions < 1:
            raise ValueError("dimensions must be at least 1")
        self._dimensions = dimensions

    @property
    def dimensions(self) -> int:
        return self._dimensions

    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        return [self._embed_one(text) for text in texts]

    def _embed_one(self, text: str) -> list[float]:
        tokens = _TOKEN_PATTERN.findall(unicodedata.normalize("NFC", text).casefold())
        if not tokens:
            raise ValueError("Cannot embed text without word tokens")
        counts = [0.0] * self._dimensions
        for token in tokens:
            counts[_bucket(token, self._dimensions)] += 1.0
        norm = math.sqrt(sum(value * value for value in counts))
        return [value / norm for value in counts]
