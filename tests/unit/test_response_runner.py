import asyncio
from collections.abc import Sequence

import pytest

from core.agents.response_generator import (
    ResponseDependencies,
    build_response_dependencies,
    run_response_batch,
)
from core.embeddings import FakeEmbedder
from core.llm import FakeStructuredLLM, LLMRateLimitError
from core.schemas import (
    GeneratedReply,
    GuardrailStatus,
    ResponseBatchResult,
    ResponseRequest,
    RowStatus,
    Sentiment,
)
from tests.unit.response_helpers import (
    CountingEmbedder,
    ScriptedLLM,
    dependencies,
    reply,
    request,
    settings,
)


def _per_review_reply(prompt: str) -> GeneratedReply:
    """Distinct reply per review text, so uniqueness passes unless a test wants otherwise."""
    review = prompt.split("<review>\n", 1)[1].split("\n</review>", 1)[0]
    return reply(f"Thanks for your note about {review}, we enjoyed reading it.")


def _batch(
    requests: Sequence[ResponseRequest], deps: ResponseDependencies, **overrides: object
) -> ResponseBatchResult:
    async def _main() -> ResponseBatchResult:
        try:
            return await run_response_batch(requests, deps=deps, settings=settings(**overrides))
        finally:
            await deps.close()

    return asyncio.run(_main())


def test_duplicate_review_ids_are_rejected() -> None:
    deps = dependencies(ScriptedLLM(_per_review_reply))

    with pytest.raises(ValueError, match="Duplicate review_id"):
        _batch([request("R1"), request("R1", "Excellent")], deps)


def test_empty_batch() -> None:
    result = _batch([], dependencies(ScriptedLLM(_per_review_reply)))

    assert result.total == 0 and result.results == []


def test_reviews_are_embedded_in_one_call_and_order_is_kept() -> None:
    embedder = CountingEmbedder()
    requests = [
        request("R1", "Good"),
        request("B1", "Fast service", brand="XYZ Diner"),
        request("R2", "Excellent"),
        request("B2", "Nice ambience", brand="XYZ Diner"),
    ]

    result = _batch(requests, dependencies(ScriptedLLM(_per_review_reply), embedder))

    assert [r.review_id for r in result.results] == ["R1", "B1", "R2", "B2"]
    # One call with all 4 review texts; every other call embeds a single draft.
    assert embedder.calls[0] == 4
    assert [size for size in embedder.calls if size > 1] == [4]
    assert result.succeeded == 4


def test_same_brand_reviews_see_earlier_replies_from_the_batch() -> None:
    same = reply("Thank you so much for visiting us, it was a pleasure.")
    other = reply("Our whole crew is smiling after reading your kind words.")
    llm = ScriptedLLM(lambda prompt: other if "REGENERATION:" in prompt else same)

    result = _batch([request("R1", "Good"), request("R2", "Good")], dependencies(llm))

    first, second = result.results
    assert first.attempts == 1
    assert second.attempts == 2
    assert second.reply is not None and second.reply.generated_response == other.generated_response


def test_same_brand_runs_sequentially_and_brands_run_concurrently() -> None:
    same_brand = ScriptedLLM(_per_review_reply, delay=0.05)
    two_brands = ScriptedLLM(_per_review_reply, delay=0.05)

    _batch([request("R1", "Good"), request("R2", "Excellent")], dependencies(same_brand))
    _batch(
        [request("R1", "Good"), request("B1", "Excellent", brand="XYZ Diner")],
        dependencies(two_brands),
    )

    assert same_brand.max_in_flight == 1
    assert two_brands.max_in_flight == 2


def test_concurrency_limit_caps_parallel_brands() -> None:
    llm = ScriptedLLM(_per_review_reply, delay=0.05)
    requests = [request(f"R{i}", "Good", brand=f"Brand {i}") for i in range(3)]

    _batch(requests, dependencies(llm), response_concurrency=1)

    assert llm.max_in_flight == 1


def test_embedding_failure_fails_every_row_without_llm_calls() -> None:
    llm = ScriptedLLM(_per_review_reply)
    embedder = CountingEmbedder(fail=LLMRateLimitError("quota"))

    requests = [request("R1", "Good"), request("R2", "Excellent")]

    result = _batch(requests, dependencies(llm, embedder))

    assert result.failed == 2
    assert {r.error_details for r in result.results} == {"Embedding failed: LLMRateLimitError"}
    assert llm.generation_prompts == []


def test_counts_cover_success_failed_and_flagged() -> None:
    requests = [
        request("R1", "Good"),
        request("R2", "Excellent", failed_error="LLM timeout"),
        request(
            "B1",
            "You charged me twice. Refund now or I'm going to consumer court!",
            brand="ABC Bank",
            stars=1,
            sentiment=Sentiment.Negative,
        ),
    ]

    result = _batch(requests, dependencies(ScriptedLLM(_per_review_reply)))

    assert (result.total, result.succeeded, result.failed) == (3, 2, 1)
    assert result.flagged == 1
    assert result.approval_required == 1
    assert result.auto_approved == 0
    assert result.low_uniqueness == 0
    bank = result.results[2]
    assert bank.status == RowStatus.Success
    assert bank.guardrail_status == GuardrailStatus.Flagged


def test_build_dependencies_fake_mode_needs_no_api_key() -> None:
    deps = build_response_dependencies(settings())

    assert isinstance(deps.llm, FakeStructuredLLM)
    assert isinstance(deps.embedder, FakeEmbedder)
    asyncio.run(deps.close())
