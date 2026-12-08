import asyncio
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import pytest
from qdrant_client import AsyncQdrantClient

from core.agents.response_generator import (
    BatchMemory,
    ResponseVectorStore,
    UniquenessChecker,
    build_regeneration_feedback,
    cosine_similarity,
    find_generic_phrases,
    low_uniqueness_reason,
    pick_best,
)
from core.embeddings import FakeEmbedder
from core.schemas import (
    ApprovalStatus,
    BrandVoice,
    StoredResponse,
    UniquenessCheck,
    UniquenessResult,
)

DIMS = 64
BRAND = "ABC Cafe"
ANNA_NAGAR = "locations/anna-nagar"
T_NAGAR = "locations/t-nagar"
VOICE = BrandVoice(brand_name=BRAND)

REPLY = "We are glad our staff made your visit to ABC Cafe so pleasant, Priya!"
OTHER_REPLY = "Great coffee starts with fresh beans and we roast ours every morning."


class _Ctx:
    def __init__(self, store: ResponseVectorStore) -> None:
        self.store = store
        self.embedder = FakeEmbedder(DIMS)
        self.checker = UniquenessChecker(self.embedder, store, default_threshold=0.85)
        self.batch = BatchMemory()

    async def vector(self, text: str) -> list[float]:
        return (await self.embedder.embed([text]))[0]

    async def seed(self, text: str, **overrides: Any) -> StoredResponse:
        stored = _stored(text, **overrides)
        await self.store.upsert(stored, await self.vector(text))
        return stored

    async def add_to_batch(self, text: str, *, response_id: str, **overrides: Any) -> None:
        data: dict[str, Any] = {
            "review_id": f"R-{response_id}",
            "brand_name": BRAND,
            "gbp_location_id": ANNA_NAGAR,
        }
        data.update(overrides)
        self.batch.add(response_id=response_id, vector=await self.vector(text), text=text, **data)

    async def check(
        self,
        text: str,
        *,
        voice: BrandVoice = VOICE,
        gbp_location_id: str | None = ANNA_NAGAR,
        review_id: str = "R-new",
    ) -> UniquenessCheck:
        return await self.checker.check(
            text,
            review_id=review_id,
            brand_voice=voice,
            brand_name=BRAND,
            gbp_location_id=gbp_location_id,
            batch=self.batch,
        )


def _stored(text: str, **overrides: Any) -> StoredResponse:
    data: dict[str, Any] = {
        "response_id": uuid4(),
        "review_id": f"R-{uuid4().hex[:6]}",
        "brand_name": BRAND,
        "business_name": "ABC Cafe - Anna Nagar",
        "gbp_location_id": ANNA_NAGAR,
        "approval_status": ApprovalStatus.Pending,
        "generated_response": text,
        "response_language": "English",
        "created_at": datetime(2026, 12, 8, 10, 30, tzinfo=UTC),
    }
    data.update(overrides)
    return StoredResponse(**data)


def _run(scenario: Callable[[_Ctx], Awaitable[None]]) -> None:
    async def _main() -> None:
        store = ResponseVectorStore(
            AsyncQdrantClient(location=":memory:"), collection_name="responses", dimensions=DIMS
        )
        await store.ensure_collection()
        try:
            await scenario(_Ctx(store))
        finally:
            await store.close()

    asyncio.run(_main())


def _check(
    max_similarity: float,
    *,
    generic: list[str] | None = None,
    similar_text: str | None = "Thank you for your valuable feedback.",
) -> UniquenessCheck:
    return UniquenessCheck(
        result=UniquenessResult(
            max_similarity=max_similarity,
            store_max_similarity=0.0,
            uniqueness_score=round(1.0 - max_similarity, 4),
            threshold=0.85,
        ),
        vector=[1.0],
        most_similar_text=similar_text,
        generic_phrases=generic or [],
    )


# --- Comparison scopes -------------------------------------------------------------


def test_empty_history_and_batch_is_fully_unique() -> None:
    async def _scenario(ctx: _Ctx) -> None:
        check = await ctx.check(REPLY)
        assert check.result.max_similarity == 0.0
        assert check.result.store_max_similarity == 0.0
        assert check.result.uniqueness_score == 1.0
        assert check.result.is_unique is True
        assert check.needs_regeneration is False
        assert check.most_similar_text is None
        assert check.vector == await ctx.vector(REPLY)

    _run(_scenario)


def test_exact_duplicate_in_brand_history_needs_regeneration() -> None:
    async def _scenario(ctx: _Ctx) -> None:
        prior = await ctx.seed(REPLY, gbp_location_id=T_NAGAR)
        check = await ctx.check(REPLY)
        assert check.result.max_similarity == pytest.approx(1.0, abs=1e-4)
        assert check.result.store_max_similarity == 0.0  # it was a sister store's reply
        assert check.result.most_similar_response_id == str(prior.response_id)
        assert check.most_similar_text == REPLY
        assert check.needs_regeneration is True

    _run(_scenario)


def test_same_batch_duplicate_is_caught_with_empty_qdrant() -> None:
    # PDF A: similar reviews in one batch must not get the same reply.
    async def _scenario(ctx: _Ctx) -> None:
        await ctx.add_to_batch(REPLY, response_id="batch-1")
        check = await ctx.check(REPLY)
        assert check.result.max_similarity == pytest.approx(1.0)
        assert check.result.store_max_similarity == pytest.approx(1.0)
        assert check.result.most_similar_response_id == "batch-1"
        assert check.needs_regeneration is True

    _run(_scenario)


def test_other_brands_identical_reply_is_ignored() -> None:
    async def _scenario(ctx: _Ctx) -> None:
        await ctx.seed(REPLY, brand_name="XYZ Bakery")
        await ctx.add_to_batch(REPLY, response_id="other", brand_name="XYZ Bakery")
        assert (await ctx.check(REPLY)).result.max_similarity == 0.0

    _run(_scenario)


def test_rejected_reply_is_ignored() -> None:
    async def _scenario(ctx: _Ctx) -> None:
        await ctx.seed(REPLY, approval_status=ApprovalStatus.Rejected)
        assert (await ctx.check(REPLY)).result.is_unique is True

    _run(_scenario)


@pytest.mark.parametrize("location", [None, "", "   "])
def test_store_check_skipped_without_location(location: str | None) -> None:
    async def _scenario(ctx: _Ctx) -> None:
        await ctx.seed(REPLY)
        await ctx.add_to_batch(REPLY, response_id="batch-1")
        check = await ctx.check(REPLY, gbp_location_id=location)
        assert check.store_check_skipped is True
        assert check.result.store_max_similarity == 0.0
        assert check.result.max_similarity == pytest.approx(1.0, abs=1e-4)  # brand still runs

    _run(_scenario)


def test_store_max_never_exceeds_brand_max_with_batch_matches() -> None:
    async def _scenario(ctx: _Ctx) -> None:
        await ctx.seed(OTHER_REPLY, gbp_location_id=T_NAGAR)
        await ctx.add_to_batch(REPLY, response_id="same-store")
        check = await ctx.check(REPLY)
        assert check.store_check_skipped is False
        assert check.result.store_max_similarity == pytest.approx(1.0)
        assert check.result.store_max_similarity <= check.result.max_similarity
        assert check.result.most_similar_response_id == "same-store"

    _run(_scenario)


# --- Threshold ----------------------------------------------------------------------


def test_threshold_boundary_equal_is_unique_above_is_not() -> None:
    async def _scenario(ctx: _Ctx) -> None:
        await ctx.seed("We are glad our staff made your visit pleasant")
        draft = "We are glad our team made your evening pleasant"
        similarity = (await ctx.check(draft)).result.max_similarity
        assert 0.0 < similarity < 1.0

        at = BrandVoice(brand_name=BRAND, similarity_threshold=similarity)
        below = BrandVoice(brand_name=BRAND, similarity_threshold=similarity - 1e-6)
        assert (await ctx.check(draft, voice=at)).result.is_unique is True
        assert (await ctx.check(draft, voice=below)).result.is_unique is False

    _run(_scenario)


def test_brand_voice_threshold_override_beats_default() -> None:
    async def _scenario(ctx: _Ctx) -> None:
        await ctx.seed(REPLY)
        lenient = BrandVoice(brand_name=BRAND, similarity_threshold=1.0)
        default_check = await ctx.check(REPLY)
        override_check = await ctx.check(REPLY, voice=lenient)
        assert default_check.result.threshold == 0.85
        assert default_check.result.is_unique is False
        assert override_check.result.threshold == 1.0
        assert override_check.result.is_unique is True

    _run(_scenario)


# --- Generic phrases ------------------------------------------------------------------


def test_generic_phrase_alone_triggers_regeneration() -> None:
    async def _scenario(ctx: _Ctx) -> None:
        check = await ctx.check("Thank you for your valuable feedback, Priya!")
        assert check.result.is_unique is True
        assert "thank you for your valuable feedback" in check.generic_phrases
        assert check.needs_regeneration is True

    _run(_scenario)


def test_brand_avoid_phrases_are_merged() -> None:
    async def _scenario(ctx: _Ctx) -> None:
        voice = BrandVoice(brand_name=BRAND, avoid_phrases=["cheap prices"])
        check = await ctx.check("Our CHEAP   prices keep you coming back!", voice=voice)
        assert check.generic_phrases == ["cheap prices"]
        assert check.needs_regeneration is True

    _run(_scenario)


def test_generic_matching_is_case_and_space_insensitive() -> None:
    found = find_generic_phrases("THANK  you for\nsharing   your EXPERIENCE with us.")
    assert found == ["thank you for sharing your experience"]


def test_specific_reply_has_no_generic_phrases_and_blank_extras_ignored() -> None:
    assert find_generic_phrases(REPLY, ["", "   "]) == []


def test_duplicate_extra_phrase_reported_once() -> None:
    found = find_generic_phrases("Thank you for your feedback", ["thank you for your feedback"])
    assert found == ["thank you for your feedback"]


# --- Pure helpers ----------------------------------------------------------------------


def test_feedback_names_similar_reply_and_generic_phrase() -> None:
    feedback = build_regeneration_feedback(
        _check(0.93, generic=["thank you for your valuable feedback"])
    )
    assert '"Thank you for your valuable feedback."' in feedback
    assert '"thank you for your valuable feedback"' in feedback
    assert "0.93" in feedback and "0.85" in feedback
    assert "opening" in feedback and "sentence structure" in feedback
    assert "vocabulary" in feedback
    assert "random" not in feedback.casefold()


def test_feedback_is_empty_for_acceptable_draft() -> None:
    assert build_regeneration_feedback(_check(0.4)) == ""


def test_pick_best_prefers_lowest_similarity_then_fewer_generic_then_earliest() -> None:
    assert pick_best([_check(0.95), _check(0.88), _check(0.91)]) == 1
    assert pick_best([_check(0.9, generic=["a", "b"]), _check(0.9, generic=["a"])]) == 1
    assert pick_best([_check(0.9), _check(0.9)]) == 0
    with pytest.raises(ValueError):
        pick_best([])


def test_low_uniqueness_reason_mentions_similarity_and_attempts() -> None:
    reason = low_uniqueness_reason(_check(0.91), attempts=3)
    assert reason == "Low uniqueness: similarity 0.91 exceeds threshold 0.85 after 3 attempts"


def test_low_uniqueness_reason_for_generic_only_draft() -> None:
    reason = low_uniqueness_reason(_check(0.2, generic=["thank you for your feedback"]), attempts=2)
    assert reason == (
        "Low uniqueness: generic phrasing (thank you for your feedback) after 2 attempts"
    )


def test_low_uniqueness_reason_rejects_acceptable_draft_and_bad_attempts() -> None:
    with pytest.raises(ValueError):
        low_uniqueness_reason(_check(0.4), attempts=3)
    with pytest.raises(ValueError):
        low_uniqueness_reason(_check(0.95), attempts=0)


# --- remember() ------------------------------------------------------------------------


def test_remember_writes_pending_to_qdrant_and_batch() -> None:
    async def _scenario(ctx: _Ctx) -> None:
        stored = _stored(REPLY)
        await ctx.checker.remember(stored, await ctx.vector(REPLY), ctx.batch)

        assert await ctx.store.retrieve(stored.response_id) == stored
        assert len(ctx.batch) == 1
        assert (await ctx.check(REPLY)).needs_regeneration is True

    _run(_scenario)


def test_remember_rejects_non_pending() -> None:
    async def _scenario(ctx: _Ctx) -> None:
        stored = _stored(REPLY, approval_status=ApprovalStatus.Approved)
        with pytest.raises(ValueError, match="Pending"):
            await ctx.checker.remember(stored, await ctx.vector(REPLY), ctx.batch)
        assert len(ctx.batch) == 0
        assert await ctx.store.retrieve(stored.response_id) is None

    _run(_scenario)


# --- Construction + cosine --------------------------------------------------------------


def test_checker_rejects_dimension_mismatch_and_bad_threshold() -> None:
    store = ResponseVectorStore(
        AsyncQdrantClient(location=":memory:"), collection_name="responses", dimensions=DIMS
    )
    with pytest.raises(ValueError, match="dimensions"):
        UniquenessChecker(FakeEmbedder(DIMS + 1), store, default_threshold=0.85)
    with pytest.raises(ValueError, match="threshold"):
        UniquenessChecker(FakeEmbedder(DIMS), store, default_threshold=0.0)


@pytest.mark.parametrize(
    ("a", "b", "expected"),
    [([1.0, 0.0], [1.0, 0.0], 1.0), ([1.0, 0.0], [0.0, 1.0], 0.0), ([1.0, 0.0], [-1.0, 0.0], 0.0)],
)
def test_cosine_similarity_is_clamped(a: list[float], b: list[float], expected: float) -> None:
    assert cosine_similarity(a, b) == pytest.approx(expected)


def test_cosine_similarity_rejects_length_mismatch() -> None:
    with pytest.raises(ValueError):
        cosine_similarity([1.0], [1.0, 0.0])


# --- Same review is not its own history (Step 4 fix) ----------------------------------


def test_rerun_of_review_ignores_its_own_earlier_reply_in_qdrant() -> None:
    async def _scenario(ctx: _Ctx) -> None:
        await ctx.seed(REPLY, review_id="R201")
        assert (await ctx.check(REPLY, review_id="R201")).result.max_similarity == 0.0
        other = await ctx.check(REPLY, review_id="R202")
        assert other.result.max_similarity == pytest.approx(1.0, abs=1e-4)
        assert other.needs_regeneration is True

    _run(_scenario)


def test_rerun_of_review_ignores_its_own_earlier_reply_in_batch() -> None:
    async def _scenario(ctx: _Ctx) -> None:
        await ctx.add_to_batch(REPLY, response_id="r201-reply", review_id="R201")
        assert (await ctx.check(REPLY, review_id="R201")).result.max_similarity == 0.0
        other = await ctx.check(REPLY, review_id="R202")
        assert other.result.max_similarity == pytest.approx(1.0)
        assert other.result.store_max_similarity == pytest.approx(1.0)

    _run(_scenario)
