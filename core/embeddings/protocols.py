from collections.abc import Sequence
from typing import Protocol


class Embedder(Protocol):
    """Structural interface for async text embedders, so callers and tests can swap fakes."""

    @property
    def dimensions(self) -> int: ...

    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """Return one vector per input text, in input order."""
        ...
