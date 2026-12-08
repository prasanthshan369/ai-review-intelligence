import logging
from dataclasses import dataclass

from core.agents.response_generator.vector_store import ResponseVectorStore
from core.config import Settings
from core.embeddings import Embedder, build_embedder
from core.llm import FakeStructuredLLM, GeminiClient
from core.llm.protocols import StructuredLLM

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ResponseDependencies:
    """External services the Agent 4 batch runner needs; owned and closed by the caller."""

    llm: StructuredLLM
    embedder: Embedder
    store: ResponseVectorStore

    async def close(self) -> None:
        await self.store.close()


def build_response_dependencies(settings: Settings) -> ResponseDependencies:
    """LLM by LLM_MODE, embedder by RESPONSE_EMBEDDING_PROVIDER, Qdrant store from settings.

    With LLM_MODE=fake and RESPONSE_EMBEDDING_PROVIDER=fake no API key is needed (Mock).
    In gemini mode a missing key raises `LLMConfigError`.
    """
    llm: StructuredLLM
    if settings.llm_mode == "fake":
        logger.warning("LLM_MODE=fake: Agent 4 replies and judge verdicts are mock")
        llm = FakeStructuredLLM()
    else:
        llm = GeminiClient(settings)
    return ResponseDependencies(
        llm=llm,
        embedder=build_embedder(settings),
        store=ResponseVectorStore.from_settings(settings),
    )
