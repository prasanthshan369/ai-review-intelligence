import logging

from core.config import Settings
from core.embeddings.fake_embedder import FakeEmbedder
from core.embeddings.gemini_embedder import GeminiEmbedder
from core.embeddings.protocols import Embedder

logger = logging.getLogger(__name__)


def build_embedder(settings: Settings) -> Embedder:
    """Return the embedder selected by RESPONSE_EMBEDDING_PROVIDER."""
    if settings.response_embedding_provider == "fake":
        logger.warning("RESPONSE_EMBEDDING_PROVIDER=fake: embeddings are mock, not semantic")
        return FakeEmbedder(settings.response_embedding_dimensions)
    return GeminiEmbedder(settings)
