"""Simulated-AI demo jobs ("Try with sample data"): markers and runtime switching."""

import asyncio
import uuid
from datetime import UTC, datetime

from qdrant_client import AsyncQdrantClient

from api.db.models import Job
from api.schemas import JobStatusResponse
from api.services.demo import (
    DEMO_INPUT_PREFIX,
    build_demo_review_graph,
    demo_input_name,
    is_demo_input,
)
from api.services.response_jobs import ResponseRuntime
from core.agents.response_generator import ResponseDependencies, ResponseVectorStore
from core.embeddings import FakeEmbedder
from core.llm import FakeStructuredLLM
from core.publishing import MockGBPPublisher
from tests.unit.response_helpers import settings


def test_demo_marker_round_trip() -> None:
    name = demo_input_name("sample_reviews.xlsx")
    assert name == f"{DEMO_INPUT_PREFIX}sample_reviews.xlsx"
    assert demo_input_name(name) == name
    assert is_demo_input(name)
    assert not is_demo_input("reviews.xlsx")
    assert not is_demo_input(None)


def test_job_status_reports_demo_flag() -> None:
    now = datetime.now(UTC)

    def job(input_filename: str) -> Job:
        return Job(
            id=uuid.uuid4(),
            type="agent3",
            status="completed",
            total=1,
            succeeded=1,
            failed=0,
            input_filename=input_filename,
            created_at=now,
        )

    assert JobStatusResponse.from_job(job(demo_input_name("s.xlsx"))).is_demo is True
    assert JobStatusResponse.from_job(job("s.xlsx")).is_demo is False


def test_demo_graph_builds_without_gemini() -> None:
    config = settings(llm_mode="gemini")
    assert build_demo_review_graph(config) is not None


def test_simulated_runtime_swaps_models_and_keeps_store() -> None:
    async def _main() -> None:
        config = settings()
        store = ResponseVectorStore(
            AsyncQdrantClient(location=":memory:"), collection_name="c", dimensions=64
        )
        live = ResponseRuntime(
            deps=ResponseDependencies(llm=object(), embedder=FakeEmbedder(64), store=store),  # type: ignore[arg-type]
            publisher=MockGBPPublisher(),
            settings=config,
        )
        demo = live.simulated()
        assert isinstance(demo.deps.llm, FakeStructuredLLM)
        assert isinstance(demo.deps.embedder, FakeEmbedder)
        assert demo.deps.embedder is not live.deps.embedder
        assert demo.deps.embedder.dimensions == config.response_embedding_dimensions
        assert demo.deps.store is store
        await store.close()

    asyncio.run(_main())
